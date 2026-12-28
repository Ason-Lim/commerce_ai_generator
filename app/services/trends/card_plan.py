"""홈 카드 문구 틀과 하루 상황 (2026-12-01 사용자 요청).

"비슷한 문구가 계속 반복" → 칸마다 틀을 늘리고(최종 30종 검토안), 그날 상황에 맞는 틀을 먼저 고른다.

- 하루 상황(context): 요일(주말), 행사 달력(설·발렌타인·화이트데이·김장…, tags.season_events), 스포츠 일정
  (data/sports_calendar.csv — 대표팀 경기 날), 날씨(home_cards.notable_weather).
- 틀(Tpl): 칸 · 배지 · 아이콘 · 문장 · 맞는 키워드 종류(kinds) · 필요한 상황(when).
  키워드 종류는 tags.tags_for(과일·수산·정육·간식·요리·선물…)와 품종 목록·직구 품목표로 정한다.
- 고르는 순서: 그날 상황에 맞는 틀 → 최근 7일 같은 칸에서 쓰지 않은 틀 → (날짜로 돌림) → 그래도 없으면 쓴 틀도.
- 같은 식품 묶기(canon): '귤'·'감귤'처럼 고르는 법 저장본의 별칭은 한 식품으로 본다 (키워드 7일 반복 방지에 씀).

문장 규칙: 홈 카드 허용 표현표(home_cards.BANNED — 긴급성·가격 단정·구매 강요 금지)를 지킨다. 표에 없는 사실(후기·재구매율·
영양 성분)은 묻지 않는다. 술은 넣지 않는다.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.services.trends import card_fit, side_combo, use_pick

ROOT = Path(__file__).resolve().parents[3]
SPORTS_FILE = ROOT / "data" / "sports_calendar.csv"
TEMPLATE_REPEAT_DAYS = 7      # 같은 칸에서 같은 틀을 쉬는 날 수
KEYWORD_REPEAT_DAYS = 7       # 같은 식품(별칭 묶음)을 쉬는 날 수

SLOT_RISING, SLOT_EVENT, SLOT_LIFE, SLOT_FIND = "지금 오르는", "때·행사", "오늘의 생활", "알뜰·발견"

# 키워드 종류: tags.tags_for 의 태그(fruit·seafood·meat·snack·cook·gift·health) + 아래 추가 종류
FRESH = frozenset({"fruit", "seafood", "meat", "cook"})
_OIL = re.compile(r"오일|올리브유|들기름|참기름|식용유|간장|된장|고추장|소금|식초|액젓")
_CUT = re.compile(r"한우|소고기|돼지고기|삼겹살|목살|등심|갈비|안심|양고기|오리")
_MOCHI = re.compile(r"딸기|귤|샤인머스(?:캣|켓)|키위|청포도|망고|블루베리")   # 과일 모찌에 흔히 넣는 생과일 (2026-12-03)
# 말리거나 가공한 것 — 생물용 틀(산지·흠과·생물/냉동·고르는 법·시세)을 붙이지 않는다 ('해각포 말고 지금 제철인 수산물' 방지)
_PROCESSED = re.compile(r"포$|채$|말랭이|말린|^마른|^건|건조|훈제|진미|어묵|맛살|통조림|캔$|젓$|젓갈|장$|즙$|청$|칩$|과자|빵$|떡$|잼$|분말|가루")


# 2026-12-18: '국내산 냉동블루베리만'처럼 수입·냉동이 흔한 식품엔 원산지 틀을 쓰지 않는다
_IMPORTED = re.compile(r"냉동|수입|바나나|망고|블루베리|아보카도|체리|자몽|레몬|라임|파인애플|오렌지|크랜베리|석류|연어|노르웨이|칠레|호주산|미국산|LA갈비|양갈비|양고기")


@dataclass(frozen=True)
class Tpl:
    id: str
    slot: str
    badge: str
    icon: str
    text: str                      # {kw}·{group}·{ro} 자리
    note: str
    purpose: str                   # 질문 목적 — 하루 4장·연이은 날에 같은 목적이 겹치지 않게 (2026-12-01 검토 반영)
    route: str                     # 실제 대화 경로 — shop(상품 비교·예산·시세·직구 칸) · food(식품 상담) · kimchi · recipe
    kinds: frozenset | None = None  # 맞는 키워드 종류 (None = 아무 키워드)
    when: str | None = None        # 필요한 상황 ('weekend' 등) — None 이면 평소 틀
    kind: str = "product"          # product | recipe(검증이 요리 이름을 정한 뒤 문장을 만든다) | menu(재료로 메뉴를 고름)
    avoid: frozenset = frozenset()  # 이 종류면 쓰지 않음 ('도시락 반찬으로 그릭요거트' 방지 — 간식·선물)
    # 2026-12-28: 카드에 보이는 짧은 제목 — 누르면 답이 되묻는 카드(선물·가족 식사·처음·메뉴)만. 보내는 말은 text 그대로다.
    # 답이 정말 되묻는지는 검증(verify_trend_examples)이 보고, 아니면 제목을 빼고 text 를 보인다
    title: str | None = None


def _k(*xs: str) -> frozenset:
    return frozenset(xs)


# 생물이 아닌 것 — 제철·생물/냉동·고르는 법·신선 보관을 묻지 않는다 (2026-12-28: '과일선물세트 제철이 언제야?'·'김 생물이랑 냉동')
_NOT_FRESH = _k("giftset", "health", "seasoning", "side", "dried", "ready", "frozen", "processed", "drink", "grain", "prepared")


# ── 틀 (2026-12-01 검토 2차) ─────────────────────────────────────────────────
# 대화 경로 검사(tests/test_home_card_plan_2026_12_01.py::test_every_text_reaches_its_route)로 확인한 문장만 둔다.
# 뺀 것: 산지 추천·'○○ 말고 제철인 것'·흠과 대 정품·가격 차이 이유·맛 설명·단맛·식감 조건·대용량 판단 — 답할 기능이 없음.
# '얼마나 사야 해?'(필요량)는 김장 계획만 답한다 → 김장 밖 행사 문장에서 뺐다.
# 2026-12-28 사용자: 네 장 중 세 장이 '2~3개 비교해서 추천해 줘'로 끝났다 — 칸마다 주제에 맞는 말로 묻고 끝말도 나눈다.
#   ① 지금 오르는: '요즘 …'으로 시작, 보여줘·알려줘 / ② 때·행사: 언제 누구와 먹는지, 추천해 줘 / ③ 날씨(home_cards): 찾아줘 / '비교해서'는 ④에만
TEMPLATES: tuple[Tpl, ...] = (
    # ① 지금 오르는 — 많이 찾는 것을 둘러보고, 처음이면 가볍게 시작하게 / 산지·제철 — 신선식품이 오를 때
    Tpl("r_show", SLOT_RISING, "지금 오르는", "TrendingUp",
        "요즘 많이 찾는 {kw}, 어떤 상품이 있는지 보여줘", "오르는 검색어 · {kw}", "둘러보기", "shop"),
    Tpl("r_basket", SLOT_RISING, "지금 오르는", "TrendingUp",
        "요즘 많이 찾는 {kw}, 이번 주에 먹을 만큼만 보여줘", "오르는 검색어 · 이번 주 장보기", "장보기", "shop",
        _k("common"), avoid=_k("seasoning", "giftset")),
    Tpl("r_first", SLOT_RISING, "지금 오르는", "TrendingUp",
        "요즘 뜨는 {kw}, 처음 사 보는데 어떤 걸 추천해?", "오르는 검색어 · 첫 구매", "첫 구매", "shop",
        avoid=_k("giftset", "common", "seasoning", "seafood", "meat", "cook"), title="요즘 뜨는 {kw}, 처음이라면?"),
    # 2026-12-28 사용자 '전복을 여러 번 사 본 고객은?' — 자주 사는 신선식품은 경험을 정하지 않고 무엇부터 맞출지 묻는다
    Tpl("r_use", SLOT_RISING, "지금 오르는", "TrendingUp",
        "요즘 많이 찾는 {kw}, 나한테 맞는 걸로 보여줘", "오르는 검색어 · 나에게 맞게", "맞춤", "shop",
        _k("seafood", "meat", "cook"), avoid=_NOT_FRESH, title="요즘 뜨는 {kw}, 어떤 걸로 고를까?"),
    Tpl("r_howto", SLOT_RISING, "지금 오르는", "TrendingUp",
        "요즘 뜨는 {kw}, 맛있게 먹는 법 알려줘", "오르는 검색어 · 먹는 법", "조리", "food",
        _k("snack", "cook", "processed", "special"), avoid=_k("giftset", "health", "seasoning", "common", "drink")),
    Tpl("r_variety", SLOT_RISING, "지금 오르는", "TrendingUp",
        "요즘 많이 찾는 {kw}, 품종별 차이 알려주고 상품도 보여줘", "오르는 검색어 · 품종별", "품종", "food", _k("variety")),
    # 2026-12-18 사용자 '메인 카드가 단조롭다' — 그날 새로 생긴 대화 기능(맛보기 → 작은 구성부터)으로 가는 문장
    Tpl("r_trial", SLOT_RISING, "지금 오르는", "TrendingUp",
        "요즘 뜨는 {kw}, 맛만 보게 작은 구성으로 보여줘", "오르는 검색어 · 맛보기", "맛보기", "shop",
        _k("snack", "side", "ready", "processed"), avoid=_k("giftset", "health", "seasoning", "common", "special", "grain")),
    Tpl("s_season", SLOT_RISING, "산지·제철", "MapPin",
        "{kw} 제철이 언제야? 지금 사도 괜찮아?", "제철 · 언제 맛있나", "제철", "food",
        _k("season_now"), avoid=_NOT_FRESH | _k("imported")),   # 이달에 나온다는 자료가 있을 때만 — 전복은 자료가 없어 답을 거절했다
    Tpl("s_frozen", SLOT_RISING, "산지·제철", "MapPin",
        "{kw} 생물이랑 냉동 중에 뭘 살까? 냉동은 어떻게 해동해?", "생물·냉동 · 해동", "생물·냉동", "food",
        _k("seafood"), avoid=_NOT_FRESH),
    Tpl("s_chilled", SLOT_RISING, "산지·제철", "MapPin",
        "{kw} 냉장이랑 냉동 중에 뭘 살까? 냉동은 어떻게 해동해?", "냉장·냉동 · 해동", "생물·냉동", "food",
        _k("meat"), avoid=_NOT_FRESH | _k("egg")),   # 고기는 '생물'이라고 하지 않는다
    # ② 때·행사 — 행사별 문장은 EVENT_TEXTS, 경기 날은 SPORTS_TEXT, 행사 없는 날은 아래 평일·주말 식탁과 선물
    Tpl("d_dinner", SLOT_EVENT, "평일 식탁", "Utensils",
        "평일 저녁 반찬으로 {kw} 괜찮은 거 2~3개 추천해 줘", "{wd}요일 · 평일 저녁", "일상", "shop",
        _k("side", "lunchbox", "seafood", "meat"), when="weekday",
        avoid=_k("snack", "giftset", "gift", "health", "seasoning", "special", "ready")),
    Tpl("d_lunchbox", SLOT_EVENT, "평일 식탁", "Utensils",
        "도시락 반찬으로 {kw} 추천해 줘", "{wd}요일 · 도시락", "도시락", "shop", _k("lunchbox"), when="weekday",
        avoid=_k("snack", "giftset", "gift", "health", "special")),
    Tpl("d_easy", SLOT_EVENT, "평일 식탁", "Utensils",
        "퇴근하고 금방 차려 먹을 {kw} 추천해 줘", "{wd}요일 · 간편식", "간편", "shop", _k("ready"), when="weekday",
        avoid=_k("giftset", "gift", "health")),
    Tpl("d_solo", SLOT_EVENT, "혼자 한 끼", "Utensils",
        "혼자 먹을 {kw}, 한 번에 먹기 좋은 양으로 추천해 줘", "{wd}요일 · 혼자 한 끼", "1인분", "shop", _k("ready"),
        avoid=_k("snack", "giftset", "gift", "health")),
    Tpl("d_family", SLOT_EVENT, "주말 식탁", "Utensils",
        "주말 점심으로 온 가족이 먹을 {kw} 추천해 줘", "{wd}요일 · 온 가족 한 끼", "가족", "shop", _k("ready"), when="weekend",
        avoid=_k("giftset", "gift", "health", "common"), title="주말에 온 가족 {kw}, 몇 인분 살까?"),
    Tpl("d_special", SLOT_EVENT, "주말 식탁", "Utensils",
        "주말 저녁에 특별하게 먹을 {kw} 추천해 줘", "{wd}요일 · 주말 별미", "별미", "shop", _k("special"), when="weekend",
        avoid=_k("giftset", "gift", "health")),
    Tpl("e_gift", SLOT_EVENT, "선물 고르기", "Gift",
        "{gift} 추천해 줘", "선물 고르기 · 받는 분과 예산", "선물", "shop", _k("gift", "giftset"),
        title="{gift}, 누구께 드릴까?"),
    # ③ 오늘의 식탁 (레시피 — {kw} 자리에 검증이 찾은 요리 이름)
    Tpl("l_recipe", SLOT_LIFE, "오늘의 식탁", "ChefHat", "{kw} 레시피 알려줘", "{wd}요일 · 집에서 만들기",
        "레시피", "recipe", kind="recipe"),
    Tpl("l_one", SLOT_LIFE, "오늘의 식탁", "ChefHat", "{kw} 1인분 레시피랑 살 재료 알려줘", "{wd}요일 · 1인분 요리",
        "1인분", "recipe", kind="recipe"),
    Tpl("l_steps", SLOT_LIFE, "오늘의 식탁", "ChefHat", "{kw} 레시피, 재료 준비부터 순서대로 알려줘",
        "{wd}요일 · 재료 준비와 조리", "준비·조리", "recipe", kind="recipe"),
    Tpl("l_weekend", SLOT_LIFE, "주말 식탁", "Coffee", "주말에 여유 있게 {kw} 해 먹으려는데 레시피랑 살 재료 알려줘",
        "{wd}요일 · 주말 요리", "주말 요리", "recipe", when="weekend", kind="recipe"),
    # 2026-12-28: 요리 이름 대신 메뉴를 고르게 한다 — 답의 메뉴에서 '첫 번째 걸로'라고 하면 레시피로 이어진다
    Tpl("l_menu", SLOT_LIFE, "오늘의 식탁", "ChefHat", "{kw}{ro} 만들 수 있는 메뉴 세 가지 추천해 줘", "{wd}요일 · 메뉴 고르기",
        "메뉴", "recipe", kind="menu", title="{kw}{ro} 뭐 해 먹을까?"),
    # ④ 고르는 법 · 알뜰 장보기 · 보관·활용 · 꿀조합 · 해외 직구
    Tpl("f_first", SLOT_FIND, "고르는 법", "Lightbulb",
        "{kw} 처음 사 보는데 뭘 보고 골라야 해?", "고르는 법 · 첫 구매", "고르기", "food", FRESH,
        avoid=_NOT_FRESH | _k("common")),
    Tpl("f_pick", SLOT_FIND, "고르는 법", "Lightbulb",
        "맛있는 {kw} 고르는 법 알려줘", "고르는 법 · 장보기 전에", "고르기", "food", FRESH,
        avoid=_NOT_FRESH | _k("season_off")),   # 늘 사는 식품에 '처음 사 보는데'라고 묻지 않는다
    Tpl("f_variety", SLOT_FIND, "고르는 법", "Lightbulb",
        "{kw} 품종마다 맛이 어떻게 달라? 입맛에 맞는 걸 고르고 싶어", "고르는 법 · 품종과 맛", "품종", "food",
        _k("variety")),
    Tpl("f_cut", SLOT_FIND, "고르는 법", "Lightbulb",
        "구이용 {kw} 부위별로 고르는 법 알려줘", "고르는 법 · 부위", "고르기", "food", _k("cut"), avoid=_k("giftset", "cutname")),
    Tpl("f_usage", SLOT_FIND, "고르는 법", "Lightbulb",
        "{kw} 용도별로 고르는 법 알려줘", "고르는 법 · 용도별", "고르기", "food", _k("oil"), avoid=_k("giftset", "side")),
    Tpl("f_100g", SLOT_FIND, "알뜰 장보기", "Wallet",
        "{kw} 용량이 제각각인데 100g당 가격으로 비교해서 추천해 줘", "알뜰 장보기 · 100g당", "비교", "shop",
        avoid=_k("giftset", "gift", "health", "drink", "snack", "ready")),   # 포춘쿠키·오란다, 간편식·밀키트(육수까지 든 무게)는 예산으로 묻는다
    Tpl("f_kamis", SLOT_FIND, "알뜰 장보기", "Wallet",
        "{kw} 요즘 시세 알려주고 상품도 추천해 줘", "알뜰 장보기 · 공공 시세", "시세", "shop", _k("market"),
        avoid=_k("processed", "giftset")),   # 2026-12-02: KAMIS 시세가 있는 식품에만 (kinds_of 의 market)
    Tpl("f_budget", SLOT_FIND, "알뜰 장보기", "Wallet",
        "{kw} 2만 원 안쪽으로 추천해 줘", "알뜰 장보기 · 예산 2만 원", "예산", "shop", _k("snack", "fruit", "ready"),
        avoid=_k("giftset", "health")),
    # 2026-12-28: 답이 둘을 나란히 놓고 어느 쪽인지 묻는다 (chat/make_or_buy.py)
    Tpl("f_make", SLOT_FIND, "만들까 살까", "Utensils",
        "{kw}, 직접 만들까 밀키트로 살까?", "만들까 살까 · 직접 만들기와 밀키트", "만들기·사기", "shop", _k("makekit"),
        avoid=_k("giftset", "side", "snack")),
    Tpl("f_origin", SLOT_FIND, "원산지", "MapPin",
        "국내산 {kw}만 골라서 추천해 줘", "원산지 · 상품명 표기", "원산지", "shop", _k("fruit", "seafood", "meat"),
        avoid=_k("processed", "direct", "imported", "giftset", "side", "ready")),
    Tpl("f_store", SLOT_FIND, "보관·활용", "Package",
        "{kw} 사 오면 오래 두고 먹는 보관법 알려줘", "보관·활용 · 신선 보관", "보관", "food",
        _k("fruit", "cook", "seafood"), avoid=_NOT_FRESH),
    Tpl("f_freeze", SLOT_FIND, "보관·활용", "Package",
        "대용량 {kw} 냉동할 때 소분·해동하는 법 알려줘", "보관·활용 · 소분과 해동", "보관", "food",
        _k("meat", "seafood"), avoid=_NOT_FRESH),
    Tpl("f_pair", SLOT_FIND, "꿀조합", "Sparkles",
        "{kw}{rang} 같이 먹기 좋은 거 알려줘", "꿀조합 · 곁들임", "곁들임", "food",
        _k("combo"), avoid=_k("giftset", "health", "seasoning", "drink"), title="{kw}, 뭐랑 먹으면 좋을까?"),   # 곁들임 표에 있는 식품만 (side_combo.py)
    # 2026-12-03 사용자: 과일 모찌가 유행 — 모찌에 흔히 넣는 생과일이면 만드는 법·재료로 (레시피 참고본 house_dessert)
    Tpl("f_mochi", SLOT_FIND, "요즘 디저트", "Sparkles",
        "{kw} 모찌 만드는 법이랑 필요한 재료 알려줘", "요즘 디저트 · 과일 모찌", "디저트", "recipe", _k("mochi"),
        avoid=_k("processed", "season_off")),
    Tpl("f_direct", SLOT_FIND, "해외 직구", "Globe",
        "{kw} 해외 직구 상품이랑 국내 상품 같이 보여줘", "해외 직구 · 국내와 비교", "직구", "shop", _k("direct")),
)
BY_ID = {t.id: t for t in TEMPLATES}


@dataclass(frozen=True)
class Text:
    text: str
    purpose: str
    route: str
    kinds: frozenset | None = None    # 맞는 식품 종류 (None = 선물 묶음이 아닌 것)
    title: str | None = None          # 카드에 보이는 짧은 제목 (Tpl.title 과 같음)


_GIFT = _k("giftset", "health")


def _food(text: str, purpose: str = "상차림", route: str = "shop", kinds: frozenset | None = None, title: str | None = None) -> Text:
    return Text(text, purpose, route, kinds, title)


# ② 행사별 문장 (행사 달력 이름 앞부분으로 찾음). {kw}{ro} = 조사 '(으)로'. 그 행사에 그 식품을 왜 찾는지가 드러나게 쓴다.
# 2026-12-28: 달력의 모든 행사에 문장을 두고, 선물 묶음은 선물 문장으로만 묻는다 ('가족이 함께 먹을 한우선물세트' 방지).
EVENT_TEXTS: dict[str, list[Text]] = {
    "김장": [Text("김장용 {kw}, 뭘 보고 고르고 얼마나 사야 해?", "고르기", "food"),
             Text("{kw}{ro} 김장하려는데 4인 가족이면 얼마나 사고 양념 재료는 뭐가 필요해?", "필요량", "kimchi")],
    "설날": [_food("설 명절 {kw} 고르는 법이랑 같이 준비할 것 알려줘", "고르기", "food"),
             _food("설 명절에 가족이 함께 먹을 {kw} 추천해 줘", title="설에 온 가족 {kw}, 몇 인분 살까?"),
             _food("설 선물로 드릴 {kw} 추천해 줘", "선물", kinds=_GIFT, title="설에 보낼 {kw}, 누구께 드릴까?"),
             _food("설날 부모님께 드릴 {kw}, 10만 원 안에서 추천해 줘", "예산", kinds=_GIFT)],
    "추석": [_food("추석 명절 {kw} 고르는 법이랑 같이 준비할 것 알려줘", "고르기", "food"),
             _food("추석에 가족이 함께 먹을 {kw} 추천해 줘", title="추석에 온 가족 {kw}, 몇 인분 살까?"),
             _food("추석 선물로 드릴 {kw} 추천해 줘", "선물", kinds=_GIFT, title="추석에 보낼 {kw}, 누구께 드릴까?"),
             _food("추석에 부모님께 드릴 {kw}, 10만 원 안에서 추천해 줘", "예산", kinds=_GIFT)],
    "신정": [_food("새해 첫날 {kw} 고르는 법이랑 같이 준비할 것 알려줘", "고르기", "food"),
             _food("새해 첫날 아침에 먹을 {kw} 추천해 줘")],
    "발렌타인": [Text("발렌타인데이에 줄 {kw} 괜찮은 거 2~3개 추천해 줘", "선물", "shop"),
                Text("발렌타인데이에 줄 {kw}, 3만 원 안에서 추천해 줘", "예산", "shop")],
    "화이트": [Text("화이트데이에 줄 {kw} 괜찮은 거 2~3개 추천해 줘", "선물", "shop"),
              Text("화이트데이에 줄 {kw}, 3만 원 안에서 추천해 줘", "예산", "shop")],
    "크리스마스": [Text("크리스마스 홈파티 상에 올릴 {kw} 추천해 줘", "상차림", "shop"),
                 Text("크리스마스 {kw}, 5만 원 안에서 추천해 줘", "예산", "shop"),
                 Text("크리스마스에 4명이 나눠 먹을 {kw} 추천해 줘", "인원", "shop")],
    "연말": [Text("연말 모임에서 나눠 먹기 좋은 {kw} 추천해 줘", "상차림", "shop"),
             Text("연말 모임 {kw}, 5만 원 안에서 추천해 줘", "예산", "shop"),
             Text("연말 모임에 4명이 나눠 먹을 {kw} 추천해 줘", "인원", "shop")],
    "동지": [_food("동지에 가족이 함께 먹을 {kw} 추천해 줘", title="동지에 온 가족 {kw}, 몇 인분 살까?"),
             Text("동지 {kw} 고르는 법이랑 같이 준비할 것 알려줘", "고르기", "food")],
    "정월대보름": [_food("정월대보름 {kw} 고르는 법이랑 같이 준비할 것 알려줘", "고르기", "food"),
                  _food("정월대보름에 먹을 {kw} 추천해 줘")],
    "삼겹살": [Text("삼겹살데이에 구워 먹을 {kw} 고르는 법 알려줘", "고르기", "food"),
              Text("삼겹살데이 저녁에 구워 먹을 {kw} 추천해 줘", "상차림", "shop")],
    "장 담그기": [Text("장 담그기용 {kw} 고르는 법이랑 같이 준비할 것 알려줘", "고르기", "food")],
    "초복": [_food("초복에 기운 나게 먹을 {kw} 추천해 줘", "보양")],
    "중복": [_food("중복에 온 가족이 먹을 {kw} 추천해 줘", "보양", title="중복에 온 가족 {kw}, 몇 인분 살까?")],
    "말복": [_food("말복에 든든하게 먹을 {kw} 추천해 줘", "보양")],
    "입학": [_food("새 학기 아이 간식으로 {kw} 추천해 줘", "간식")],
    "어린이날": [_food("어린이날 아이와 함께 먹을 {kw} 추천해 줘", "간식")],
    "어버이날": [_food("어버이날 부모님께 드릴 {kw} 추천해 줘", "선물", kinds=_GIFT),
                _food("어버이날 부모님께 드릴 {kw}, 10만 원 안에서 추천해 줘", "예산", kinds=_GIFT)],
    "여름방학": [_food("여름방학에 아이 간식으로 먹을 {kw} 추천해 줘", "간식")],
    "매실": [_food("매실청 담글 {kw} 고르는 법이랑 필요한 재료 알려줘", "고르기", "food"),
             _food("매실청 담그기 좋은 {kw} 추천해 줘", "담그기")],
    "블랙데이": [_food("블랙데이에 집에서 먹을 {kw} 추천해 줘")],
    "오이데이": [_food("오이데이에 무쳐 먹을 {kw} 고르는 법 알려줘", "고르기", "food")],
    "할로윈": [_food("할로윈에 아이들과 나눠 먹을 {kw} 추천해 줘", "간식")],
    "가래떡데이": [_food("가래떡데이에 구워 먹을 {kw} 추천해 줘")],
    "빼빼로데이": [_food("빼빼로데이에 나눠 줄 {kw} 추천해 줘", "선물")],
    "수능": [_food("수능 보는 수험생에게 줄 {kw} 추천해 줘", "선물")],
}
EVENT_GENERIC = Text("{ev} 준비로 {kw} 사려는데 고르는 법이랑 같이 살 것 알려줘", "고르기", "food")


def texts_for(event_name: str, kinds: frozenset) -> list[Text]:
    """그 행사 문장 가운데 이 식품에 맞는 것 — 선물 묶음은 선물 문장만, 먹을 것은 먹는 문장만."""
    texts = event_texts(event_name)
    if kinds & _GIFT and any(x.kinds for x in texts):
        return [x for x in texts if x.kinds]
    return [x for x in texts if x.kinds is None or x.kinds & kinds]


# 2026-12-17 사용자: 연말 모임 카드가 LA갈비·케이크만 돌았다 (달력 메모의 나머지는 와인·홈파티라 빠짐) — 사용자 자료(연말 모임·홈파티
#   음식 목록)에서 상품으로 살 수 있는 것만. 홈 카드 품목으로만 쓰고 행사 달력(순위 태그·트렌드 글 기준)은 그대로 둔다
EVENT_MORE_ITEMS: dict[str, tuple[str, ...]] = {
    "연말": ("밀푀유나베", "대방어회", "족발", "감바스", "양갈비", "보쌈", "과메기", "스테이크", "훈제연어", "어묵탕", "굴", "피자"),
    "크리스마스": ("파스타", "감바스", "훈제연어", "양갈비", "피자", "브리치즈"),
    # 2026-12-28: 달력 메모에 '선물세트'·'간식'처럼 묶음 말만 있어 카드가 한두 가지만 돌던 행사
    "설날": ("한우선물세트", "과일선물세트", "곶감", "약과", "만두"),
    "추석": ("한우선물세트", "과일선물세트", "약과", "한과"),
    "어버이날": ("한우선물세트", "과일선물세트", "홍삼선물세트"),
    "입학": ("구운계란", "스트링치즈", "요거트", "약과"),
    "여름방학": ("요거트", "찰옥수수", "만두"),
}
# 행사 달력 메모에 있어도 상품어가 아닌 말 — ② 카드 품목으로 쓰지 않는다 ('설 선물로 과일선물 보내려는데' 방지)
NOT_ITEMS = frozenset({"선물", "선물세트", "과일선물", "외식", "홈파티", "졸업꽃", "간식", "도시락", "부럼", "와인",
                       # 달력 메모의 설명과 식품 아닌 것 — 2026-12-28: '김장용 첫한파가당김'이 카드로 나왔다
                       "첫한파가당김", "김장시작신호", "중복기준", "말복기준", "대략", "학교마다다름", "매실청설탕", "빼빼로만들기", "초콜릿키트",
                       "건기식", "카네이션", "장미", "향수", "나물", "수능선물"})
EVENT_ICON = {"발렌타인": "Heart", "화이트": "Heart"}

# ② 경기 날 (대표팀 경기) — 품목은 일정 파일의 items(날마다 돌림). 술은 넣지 않는다. 목적도 돌린다(응원·예산).
SPORTS_TEXT = [Text("오늘 {match} 경기 보면서 먹을 {kw} 2~3개 추천해 줘", "응원", "shop"),
               Text("{match} 경기 응원 간식으로 {kw}, 2만 원 안에서 추천해 줘", "예산", "shop")]

# 비슷한 소재 묶음 — 별칭(canon)보다 넓게: 연달아 '귤'·'한라봉'이 나오지 않게. 문장에는 원래 키워드(세부 품종)를 쓴다.
MATERIAL_GROUPS = {
    "감귤류": ("귤", "감귤", "한라봉", "천혜향", "레드향", "황금향", "만감"),
    "딸기": ("딸기", "설향", "금실", "킹스베리", "죽향", "매향", "장희"),
    "배추·김장": ("배추", "절임배추", "쪽파", "생강", "고춧가루", "새우젓", "생새우"),
    "굴·조개": ("굴", "꼬막", "홍합", "가리비", "바지락", "매생이"),
    "방어·회": ("방어", "대방어", "참치회", "광어", "연어"),
    "게·새우": ("대게", "꽃게", "킹크랩", "홍게", "새우", "대하"),
    "초콜릿·사탕": ("초콜릿", "사탕", "캔디", "마시멜로"),
    "떡·한과": ("떡", "약과", "한과", "떡국떡", "찹쌀떡", "정과"),
    "소고기": ("한우", "소고기", "등심", "갈비", "LA갈비"),
    "돼지고기": ("삼겹살", "목살", "돼지고기", "족발", "보쌈"),
}


def material(kw: str) -> str:
    """대표 소재 — 묶음에 들면 묶음 이름, 아니면 같은 식품 이름(canon)."""
    name = canon(kw)
    for group, words in MATERIAL_GROUPS.items():
        if any(w == name or w in (kw or "") for w in words):
            return group
    return name


def _rang(word: str) -> str:
    """'(이)랑' — 받침 있으면 '이랑'."""
    last = (word or " ")[-1]
    return "이랑" if "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 else "랑"


def fill(text: str, kw: str, **extra) -> str:
    """틀 문장 채우기 — {kw}·{ro}·{rang} + 그 밖 자리(ev·match)."""
    gift = kw if re.search(r"세트$|선물", kw) else f"{kw} 선물"          # '한우선물세트 선물' 방지
    return text.format(kw=kw, ro=_ro(kw), rang=_rang(kw), gift=gift, **extra)


def _ro(word: str) -> str:
    last = (word or " ")[-1]
    if "가" <= last <= "힣":
        jong = (ord(last) - 0xAC00) % 28
        return "로" if jong in (0, 8) else "으로"
    return "으로" if word.lower().endswith(("kg", "g")) else "로"


# ── 키워드 종류 ─────────────────────────────────────────────────────────────
@lru_cache(maxsize=1)
def _variety_crops() -> frozenset:
    p = ROOT / "app" / "services" / "reference" / "variety_crops.json"
    try:
        return frozenset((json.loads(p.read_text(encoding="utf-8")).get("crops") or {}).keys())
    except (OSError, ValueError):
        return frozenset()


@lru_cache(maxsize=1)
def _direct_labels() -> tuple[str, ...]:
    try:
        from app.services.direct_buy import items

        out = []
        for i in items.ITEMS:
            out += [w for w in re.split(r"[ ()·,]", getattr(i, "label", "") or "") if len(w) >= 2]
        return tuple(out)
    except Exception:  # noqa: BLE001 — 품목표가 없으면 직구 틀을 쓰지 않음
        return ()


def kinds_of(kw: str, tags: list[str] | None = None, day: dt.date | None = None) -> frozenset:
    """키워드 종류 — tags.tags_for 결과 + variety·direct·oil·cut + 쓰이는 모습(card_fit.forms) + 철(day 가 있을 때 season_now·season_off)."""
    if tags is None:
        from app.services.trends import tags as _tags

        tags = _tags.tags_for(kw, events=[])
    out = set(tags or [])
    if _PROCESSED.search(kw) or "snack" in out:      # 가공품·간식은 생물·요리 재료 종류에서 뺀다
        out -= {"fruit", "seafood", "meat", "cook"}
        out.add("processed")
    form = card_fit.forms(kw, out)
    if "giftset" in form:                            # 선물 묶음은 안에 든 것이 무엇이든 선물이다
        return frozenset({"gift", "giftset"})
    out |= form
    if form & {"seasoning", "side"}:                 # '고춧가루'·'간장게장'은 요리 재료·생물로 묻지 않는다
        out -= {"fruit", "seafood", "meat"}
    if day is not None and (now := card_fit.in_season(kw, day)) is not None:
        out.add("season_now" if now else "season_off")
    name = canon(kw)
    if name in _variety_crops():
        out.add("variety")
    if any(lbl == name or lbl in kw for lbl in _direct_labels()):
        out.add("direct")
    if _OIL.search(kw):
        out.add("oil")
    if _CUT.search(kw):
        out.add("cut")
        if re.search(r"삼겹살|목살|등심|안심|갈비", kw):
            out.add("cutname")                       # 이미 부위 이름 — '삼겹살 부위별로'라고 묻지 않는다
    # 2026-12-18 사용자: 모찌 카드는 생과일일 때만 — 냉동 과일은 녹으며 물이 나와 피가 질척해져 만들기 까다롭다
    if "fruit" in out and _MOCHI.search(kw) and not re.search(r"냉동|얼린|동결", kw):
        out.add("mochi")
    if _IMPORTED.search(kw):
        out.add("imported")
    if side_combo.combo(kw):
        out.add("combo")
    if has_market(kw):
        out.add("market")
    return frozenset(out)


def has_market(kw: str) -> bool:
    """'요즘 시세'를 보여 줄 수 있는 식품인가 — '시세' 문구 카드는 이때만 쓴다 (2026-12-02 사용자).
    '냉동블루베리'처럼 냉동·냉장이 붙은 이름에는 쓰지 않는다 (사용자: 시세는 '블루베리'처럼 원물 이름에만)."""
    if re.search(r"냉동|냉장", kw):
        return False
    try:
        from app.services.public_price import market

        return market.summary(kw, with_flow=False) is not None
    except Exception:  # noqa: BLE001 — 시세 자료를 못 읽으면 시세 카드를 쓰지 않는다
        return False


# ── 같은 식품 묶기 ──────────────────────────────────────────────────────────
def canon(kw: str) -> str:
    """'귤10kg' → '감귤' (크기 떼고, 고르는 법 저장본의 별칭이면 대표 이름)."""
    k = re.sub(r"\d+(?:\.\d+)?\s*(?:kg|g|ml|l|개|입|박스|구|포기)?$", "", kw or "", flags=re.IGNORECASE).strip() or kw
    try:
        from app.services.ai import guides

        hit = guides.find(k, "")
        return hit[0] if hit else k
    except Exception:  # noqa: BLE001
        return k


# ── 하루 상황 ───────────────────────────────────────────────────────────────
def load_sports(path: Path | None = None) -> list[dict]:
    p = path or SPORTS_FILE
    try:
        with open(p, encoding="utf-8-sig", newline="") as fh:
            return [r for r in csv.DictReader(fh) if (r.get("date") or "").strip()]
    except OSError:
        return []


def sports_on(day: dt.date, rows: list[dict] | None = None) -> list[dict]:
    """그날 경기 (술 품목은 뺀다)."""
    from app.services.trends.tags import ALCOHOL

    out = []
    for r in load_sports() if rows is None else rows:
        if r.get("date") != day.isoformat():
            continue
        items = [x.strip() for x in re.split(r"[·,]", r.get("items") or "") if x.strip() and not ALCOHOL.search(x)]
        out.append(dict(r, items=items))
    return out


def context(day: dt.date) -> set[str]:
    """그날 상황 태그 — 'weekend' (토·일) 또는 'weekday'."""
    return {"weekend"} if day.weekday() >= 5 else {"weekday"}


def event_texts(event_name: str) -> list[Text]:
    for stem, texts in EVENT_TEXTS.items():
        if event_name.startswith(stem) or stem in event_name:
            return texts
    return []


def event_items(event_name: str, items: list[str]) -> list[str]:
    """달력 품목 + 홈 카드용 추가 품목 (겹치면 하나만)."""
    out = [display(i) for i in items]
    return out + [i for i in EVENT_MORE_ITEMS.get(event_stem(event_name), ()) if i not in out]


def event_stem(event_name: str) -> str:
    """행사 묶음 이름 — '크리스마스이브'·'크리스마스'는 '크리스마스' 하나로, '연말'·'연말 모임'은 '연말'로."""
    return next((stem for stem in EVENT_TEXTS if event_name.startswith(stem) or stem in event_name), event_name)


# 먹을 것은 그날이 가까워야 장을 보고, 선물과 담그는 일은 미리 준비한다 (2026-12-28: '블랙데이에 먹을 짜장면'이 4주 전부터 나왔다)
EVENT_LEAD_DAYS = 14
_EARLY_EVENTS = frozenset({"설날", "추석", "발렌타인", "화이트", "어버이날", "김장", "장 담그기"})


def event_due(event_name: str, d_day: int | None) -> bool:
    """이 행사를 지금 꺼낼 때인가 — 진행 중이거나 날짜를 모르면 그대로 둔다."""
    return not isinstance(d_day, int) or d_day <= EVENT_LEAD_DAYS or event_stem(event_name) in _EARLY_EVENTS


def event_icon(event_name: str) -> str:
    return next((icon for stem, icon in EVENT_ICON.items() if stem in event_name), "CalendarDays")


def event_item_ok(item: str, event_name: str) -> bool:
    """행사 품목으로 쓸 말인가 — 일반 말 제외, 문장 틀이 있는 행사(EVENT_TEXTS)면 식품 태그가 없어도(팥죽) 쓴다."""
    from app.services.trends import tags as _tags

    if item.replace(" ", "") in NOT_ITEMS:
        return False
    return bool(_tags.tags_for(item, events=[])) or event_stem(event_name) in EVENT_TEXTS


def display(item: str) -> str:
    """달력 품목은 소문자로 정리돼 있다 — 'la갈비' → 'LA갈비'."""
    return re.sub(r"[a-z]+", lambda m: m.group(0).upper(), item)


# ── 틀 고르기 (완화 순서) ───────────────────────────────────────────────────
# 지키는 순서 (뒤에 적힌 것부터 푼다):
#   ① 그날 상황 틀(주말 등)을 먼저   ② 오늘 다른 칸과 같은 질문 목적 피하기   ③ 어제와 같은 칸·같은 목적 피하기
#   ④ 최근 7일 같은 틀 쉬기  ← 후보가 모자라면 이것부터 푼다
# 풀지 않는 것: 키워드 종류에 안 맞는 틀, 대화 경로가 확인되지 않은 문장(애초에 TEMPLATES 에 없음), 지난 근거(날씨 예보 등).
RELAX_TPL, RELAX_PURPOSE_YESTERDAY, RELAX_PURPOSE_TODAY = "같은 틀 휴식", "어제 같은 목적", "오늘 같은 목적"


def pool_size(slot: str, kinds: frozenset, ctx: set[str]) -> int:
    return sum(1 for t in TEMPLATES if t.slot == slot and fits(t, kinds) and (t.when is None or t.when in ctx))


def fits(t: Tpl, kinds: frozenset) -> bool:
    return (t.kinds is None or bool(t.kinds & kinds)) and not (t.avoid & kinds)


def choose(slot: str, kinds: frozenset, day: dt.date, recent: set[str] | frozenset = frozenset(), n: int = 0,
           ctx: set[str] | None = None, used_today: set[str] | frozenset = frozenset(),
           purposes_today: set[str] | frozenset = frozenset(),
           purposes_yesterday: set[str] | frozenset = frozenset(),
           asked: set[str] | frozenset = frozenset()) -> Tpl | None:
    """asked: 이 식품으로 최근에 이미 쓴 틀 — 똑같은 질문이 되므로 다른 틀이 있으면 쓰지 않는다 (2026-12-17). 칸·키워드에 맞는 틀 하나 (위 순서). 같은 순위 안에서는 날짜·후보 순서로 돌린다. 푼 규칙은 relaxed() 로."""
    ctx = context(day) if ctx is None else ctx
    pool = [t for t in TEMPLATES if t.slot == slot and fits(t, kinds) and (t.when is None or t.when in ctx)]
    if not pool:
        return None
    recent = resting(recent, len(pool))
    k = (day.toordinal() + n) % len(pool)
    pool = pool[k:] + pool[:k]

    def rank(t: Tpl) -> tuple:
        return (t.id in asked, t.when != "weekend", t.purpose in purposes_today, t.purpose in purposes_yesterday,
                t.id in recent or t.id in used_today)

    return sorted(pool, key=rank)[0]   # sorted 는 안정 정렬 — 같은 순위는 돌린 순서 그대로


def resting(recent, n_pool: int) -> set[str]:
    """쉬는 틀 — recent 가 {틀: 며칠 전} 이면 쉬는 기간을 '쓸 수 있는 틀 수 − 1'(최대 7일)로 줄여 본다.
    (검토 2차: 칸에 맞는 틀이 8개보다 적으면 7일 쉬기를 매일 지킬 수 없다 — 지킬 수 있는 만큼만 규칙으로 둔다)"""
    if isinstance(recent, dict):
        rest = max(1, min(TEMPLATE_REPEAT_DAYS, n_pool - 1))
        return {k for k, age in recent.items() if age <= rest}
    return set(recent or ())


def relaxed(t: Tpl, recent=frozenset(), purposes_today=frozenset(), purposes_yesterday=frozenset(),
            n_pool: int | None = None) -> list[str]:
    """고른 틀이 어긴(=후보가 모자라 푼) 규칙들."""
    recent = resting(recent, n_pool if n_pool is not None else len(TEMPLATES))
    out = []
    if t.id in recent:
        out.append(RELAX_TPL)
    if t.purpose in purposes_yesterday:
        out.append(RELAX_PURPOSE_YESTERDAY)
    if t.purpose in purposes_today:
        out.append(RELAX_PURPOSE_TODAY)
    return out


def render(t: Tpl, kw: str, day: dt.date, kinds: frozenset = frozenset(), relax: list[str] | None = None) -> dict:
    wd = "월화수목금토일"[day.weekday()]
    note = t.note.format(kw=kw, wd=wd)
    if t.slot in (SLOT_FIND, SLOT_LIFE) and "season_now" in kinds:     # 왜 오늘 이 식품인지 — 출처 있는 달만
        note = f"{note} · {day.month}월에 나오는 식품"
    return {"slot": t.slot, "category": t.badge, "icon": t.icon, "keyword": kw,
            "question": fill(t.text, kw), **titled(t, kw),
            "note": note, "kind": t.kind, "tpl": t.id, "purpose": t.purpose,
            "material": material(kw), "family": card_fit.family(kw, kinds), "relaxed": list(relax or [])}


def titled(t: Tpl | Text, kw: str) -> dict:
    """카드 줄에 넣을 {'title': 짧은 제목} — 제목이 없는 문장이면 빈 dict (화면은 question 을 보인다)."""
    if getattr(t, "id", "") == "r_use" and (own := use_pick.title(kw)):      # '전복, 구이로 할까 죽으로 할까?' — 쓰임 표가 있는 식품만
        return {"title": own}
    return {"title": fill(t.title, kw)} if t.title else {}


def recipe_question(dish: str, tpl: str | None = None) -> str:
    t = BY_ID.get(tpl or "")
    return fill(t.text, dish) if t and t.kind in ("recipe", "menu") else f"{dish} 레시피 알려줘"


def purpose_of(row: dict) -> str | None:
    if row.get("purpose"):
        return row["purpose"]
    t = BY_ID.get(row.get("tpl") or "")
    return t.purpose if t else None


def recent_history(folder: Path, today: dt.date, days: int = TEMPLATE_REPEAT_DAYS) -> dict:
    """최근 며칠 예시 파일 → {"tpl": {틀 id: 며칠 전}, "food": 같은 식품·소재, "purpose_yesterday": {칸: 목적}}."""
    tpls, foods, yesterday = {}, set(), {}
    for d in range(1, days + 1):
        f = folder / f"trend_examples_{(today - dt.timedelta(days=d)).isoformat()}.json"
        try:
            rows = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for r in rows if isinstance(rows, list) else []:
            if not isinstance(r, dict):
                continue
            if r.get("tpl"):
                tpls[r["tpl"]] = min(tpls.get(r["tpl"], d), d)
            for k in (r.get("keyword"), r.get("ingredient")):
                if k:
                    foods |= {k, canon(k), material(k)}
            if d == 1 and (p := purpose_of(r)):
                yesterday[r.get("slot") or r.get("category")] = p
    return {"tpl": tpls, "food": foods, "purpose_yesterday": yesterday}


QUESTION_REPEAT_DAYS = 30     # 같은 질문(틀+식품)을 쉬는 날 수
RELAX_QUESTION = "같은 질문 30일"


def long_history(folder: Path, today: dt.date, days: int = QUESTION_REPEAT_DAYS) -> dict:
    """최근 한 달 예시 → {"age": {식품: 며칠 전}, "asked": {식품: {틀 id …}}} — 일주일만 보면 '사과 품종'이 8일마다 돌아온다."""
    age: dict[str, int] = {}
    asked: dict[str, set] = {}
    for d in range(1, days + 1):
        try:
            rows = json.loads((folder / f"trend_examples_{(today - dt.timedelta(days=d)).isoformat()}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for r in rows if isinstance(rows, list) else []:
            if not (isinstance(r, dict) and r.get("keyword")):
                continue
            for k in {r["keyword"], canon(r["keyword"])}:
                age.setdefault(k, d)
                if r.get("tpl"):
                    asked.setdefault(k, set()).add(r["tpl"])
    return {"age": age, "asked": asked}


# ── 대화 경로 (카드가 약속한 기능으로 가는지) ─────────────────────────────────
def route_of(text: str) -> str | None:
    """대화 서비스와 같은 순서로 판단한 경로 — hot · kimchi · food · shop · recipe · nlu(애매: 레시피 AI 가 가름).

    services/chat/service.py _handle_turn 의 순서(요즘 뜨는 식품 → 김장 계획 → 식품 상담 → 레시피/쇼핑)를 따른다.
    대화 서비스를 불러올 수 없는 환경이면 None — 홈 예시 만들기(scripts/update_trend_examples.py)는 맥의 시스템 파이썬
    (표준 라이브러리만)으로 돈다. 12-02 10:00 여기서 pydantic 을 못 불러 예시 만들기가 멈췄다.
    틀·행사·경기 문장의 경로는 테스트(test_every_text_reaches_its_route)가 미리 확인한다.
    """
    try:
        from app.services.chat import food_tips, hot as hot_mod, kimchi_plan, make_or_buy
        from app.services.chat.service import _looks_like_shopping
        from app.services.recipe_chat import parsing
    except ImportError:
        return None

    if hot_mod.is_hot_request(text):
        return "hot"
    if make_or_buy.dish(text):
        return "shop"
    if side_combo.asked(text):
        return "food"
    if kimchi_plan.detect(text):
        return "kimchi"
    if food_tips.is_food_question(text):
        return "food"
    if _looks_like_shopping(text):
        return "shop"
    return "recipe" if parsing.is_recipe_request(text) else "nlu"
