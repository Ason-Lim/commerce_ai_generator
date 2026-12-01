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

ROOT = Path(__file__).resolve().parents[3]
SPORTS_FILE = ROOT / "data" / "sports_calendar.csv"
TEMPLATE_REPEAT_DAYS = 7      # 같은 칸에서 같은 틀을 쉬는 날 수
KEYWORD_REPEAT_DAYS = 7       # 같은 식품(별칭 묶음)을 쉬는 날 수

SLOT_RISING, SLOT_EVENT, SLOT_LIFE, SLOT_FIND = "지금 오르는", "때·행사", "오늘의 생활", "알뜰·발견"

# 키워드 종류: tags.tags_for 의 태그(fruit·seafood·meat·snack·cook·gift·health) + 아래 추가 종류
FRESH = frozenset({"fruit", "seafood", "meat", "cook"})
_OIL = re.compile(r"오일|올리브유|들기름|참기름|식용유|간장|된장|고추장|소금|식초|액젓")
_CUT = re.compile(r"한우|소고기|돼지고기|삼겹살|목살|등심|갈비|안심|양고기|오리")
# 말리거나 가공한 것 — 생물용 틀(산지·흠과·생물/냉동·고르는 법·시세)을 붙이지 않는다 ('해각포 말고 지금 제철인 수산물' 방지)
_PROCESSED = re.compile(r"포$|채$|말랭이|말린|^건|건조|훈제|진미|어묵|맛살|통조림|캔$|젓$|젓갈|장$|즙$|청$|칩$|과자|빵$|떡$|잼$|분말|가루")


@dataclass(frozen=True)
class Tpl:
    id: str
    slot: str
    badge: str
    icon: str
    text: str                      # {kw}·{group}·{ev}·{match} 자리
    note: str
    kinds: frozenset | None = None  # 맞는 키워드 종류 (None = 아무 키워드)
    when: str | None = None        # 필요한 상황 ('weekend' 등) — None 이면 평소 틀
    kind: str = "product"          # product | recipe (recipe 는 검증이 요리 이름을 정한 뒤 문장을 만든다)


def _k(*xs: str) -> frozenset:
    return frozenset(xs)


# ── 최종 30종 검토안 (2026-12-01) — 번호는 검토안 번호 ──────────────────────────
TEMPLATES: tuple[Tpl, ...] = (
    # ① 지금 오르는 · 산지·제철
    Tpl("r_compare", SLOT_RISING, "지금 오르는", "TrendingUp",
        "요즘 많이 찾는 {kw}, 어떤 맛인지 알려주고 3개만 비교해 줘", "오르는 검색어 · {kw}"),                       # 1
    Tpl("r_howto", SLOT_RISING, "지금 오르는", "TrendingUp",
        "요즘 뜨는 {kw}, 어떻게 먹으면 맛있어?", "오르는 검색어 · 먹는 법", _k("snack", "cook")),                 # 2
    Tpl("r_variety", SLOT_RISING, "지금 오르는", "TrendingUp",
        "{kw} 품종별로 나눠서 보여줘", "오르는 검색어 · 품종별", _k("variety")),                                  # 3
    Tpl("s_origin", SLOT_RISING, "산지·제철", "MapPin",
        "제철 {kw}, 맛있는 산지랑 같이 추천해 줘", "제철 · 산지", _k("fruit", "seafood")),                         # 4
    Tpl("s_more", SLOT_RISING, "산지·제철", "MapPin",
        "{kw} 말고 지금 제철인 {group} 또 뭐 있어?", "제철 · 이번 달", _k("fruit", "seafood")),                    # 5
    Tpl("s_blemish", SLOT_RISING, "산지·제철", "MapPin",
        "{kw} 흠과랑 정품 중에 뭐가 나아?", "산지 직송 · 흠과와 정품", _k("fruit")),                                # 6
    Tpl("s_frozen", SLOT_RISING, "산지·제철", "MapPin",
        "{kw} 생물이랑 냉동 중에 뭘 살까?", "생물·냉동 · 나눠 보기", _k("seafood", "meat")),                        # 7
    # ② 때·행사 — 행사별 문장은 EVENT_TEXTS, 경기 날은 SPORTS_TEXT
    Tpl("e_gift", SLOT_EVENT, "때·행사", "Gift",
        "어른께 드릴 {kw} 선물, 5만 원 안에서 골라줘", "선물 고르기 · 예산"),                                      # 10
    # ③ 오늘의 식탁 (레시피 — {kw} 자리에 검증이 찾은 요리 이름)
    Tpl("l_recipe", SLOT_LIFE, "오늘의 식탁", "ChefHat", "{kw} 레시피 알려줘", "{wd}요일 · 제철 재료 레시피",
        kind="recipe"),
    Tpl("l_one", SLOT_LIFE, "오늘의 식탁", "ChefHat", "{kw} 1인분 레시피랑 살 재료 알려줘", "{wd}요일 · 1인분 요리",
        kind="recipe"),                                                                                              # 13
    Tpl("l_steps", SLOT_LIFE, "오늘의 식탁", "ChefHat", "{kw} 레시피, 손질부터 순서대로 알려줘",
        "{wd}요일 · 손질과 조리", kind="recipe"),                                                                    # 14
    Tpl("l_weekend", SLOT_LIFE, "주말 식탁", "Coffee", "주말에 여유 있게 {kw} 해 먹으려는데 레시피랑 살 재료 알려줘",
        "{wd}요일 · 주말 요리", when="weekend", kind="recipe"),
    # ④ 고르는 법 · 알뜰 장보기 · 보관·활용 · 내 취향대로 · 해외 직구
    Tpl("f_first", SLOT_FIND, "고르는 법", "Lightbulb",
        "{kw} 처음 사 보는데 뭘 보고 골라야 해?", "고르는 법 · 첫 구매", FRESH),                                   # 18
    Tpl("f_variety", SLOT_FIND, "고르는 법", "Lightbulb",
        "{kw} 품종마다 맛이 어떻게 달라? 입맛에 맞는 걸 고르고 싶어", "고르는 법 · 품종과 맛", _k("variety")),         # 19
    Tpl("f_cut", SLOT_FIND, "고르는 법", "Lightbulb",
        "구이용 {kw}, 부위마다 맛이 어떻게 달라?", "고르는 법 · 부위", _k("cut")),                                  # 20
    Tpl("f_usage", SLOT_FIND, "고르는 법", "Lightbulb",
        "{kw}, 용도별로 따로 사야 해?", "고르는 법 · 용도별", _k("oil")),                                           # 21
    Tpl("f_gap", SLOT_FIND, "알뜰 장보기", "Wallet",
        "같은 1kg {kw}인데 가격 차이가 왜 나?", "알뜰 장보기 · 상품 비교", _k("fruit", "seafood", "meat")),          # 22
    Tpl("f_100g", SLOT_FIND, "알뜰 장보기", "Wallet",
        "{kw} 용량이 제각각인데 100g당으로 비교해 줘", "알뜰 장보기 · 100g당"),                                      # 23
    Tpl("f_kamis", SLOT_FIND, "알뜰 장보기", "Wallet",
        "{kw} 요즘 시세로 보면 어느 가격대가 적당해?", "알뜰 장보기 · 공공 시세", FRESH),                            # 24
    Tpl("f_budget", SLOT_FIND, "알뜰 장보기", "Wallet",
        "{kw} 2만 원 안쪽으로 괜찮은 거 골라줘", "알뜰 장보기 · 예산", _k("snack", "gift", "fruit")),                # 25
    Tpl("f_bulk", SLOT_FIND, "알뜰 장보기", "Wallet",
        "혼자 먹을 건데 {kw} 대용량이 정말 나은지 봐줘", "알뜰 장보기 · 소포장과 대용량"),                            # 26
    Tpl("f_store", SLOT_FIND, "보관·활용", "Package",
        "{kw} 사 오면 오래 두고 먹는 보관법 알려줘", "보관·활용 · 신선 보관", _k("fruit", "cook")),                   # 27
    Tpl("f_freeze", SLOT_FIND, "보관·활용", "Package",
        "대용량 {kw} 냉동할 때 소분·해동하는 법 알려줘", "보관·활용 · 소분과 해동", _k("meat", "seafood")),           # 28
    Tpl("f_taste", SLOT_FIND, "내 취향대로", "Sparkles",
        "{kw} 중에 너무 달지 않고 씹는 맛 있는 거 찾아줘", "내 취향대로 · 단맛과 식감", _k("snack")),                # 29
    Tpl("f_direct", SLOT_FIND, "해외 직구", "Globe",
        "해외에서 많이 먹는 {kw}, 직구랑 국내 상품 비교해 줘", "해외 직구 · 국내와 비교", _k("direct")),             # 30
)
BY_ID = {t.id: t for t in TEMPLATES}

# ② 행사별 문장 (행사 달력 이름 앞부분으로 찾음). {kw}{ro} = 조사 '(으)로'.
EVENT_TEXTS: dict[str, list[str]] = {
    "김장": ["김장용 {kw}, 뭘 보고 고르고 얼마나 사야 해?",                                                        # 8
             "{kw}{ro} 김장하려는데 4인 가족이면 얼마나 사고 양념 재료는 뭐가 필요해?"],
    "설날": ["설 명절에 쓸 {kw}, 가족 모임 인원에 맞게 얼마나 사야 해?",
             "설 명절 {kw} 고르는 법이랑 같이 준비할 것 알려줘"],
    "추석": ["추석에 쓸 {kw}, 가족 모임 인원에 맞게 얼마나 사야 해?",
             "추석 명절 {kw} 고르는 법이랑 같이 준비할 것 알려줘"],
    "발렌타인": ["발렌타인데이에 줄 {kw}, 직접 만들기랑 완제품 중에 뭐가 나아?",
                "발렌타인데이 {kw} 선물, 3만 원 안에서 2~3개 비교해 줘"],
    "화이트": ["화이트데이에 줄 {kw}, 너무 달지 않은 걸로 2~3개 비교해 줘",
              "화이트데이 {kw} 선물, 포장 예쁜 걸로 3만 원 안에서 골라줘"],
    "크리스마스": ["크리스마스 홈파티에 {kw} 준비하려는데 4명이면 얼마나 사야 해?"],
    "연말": ["연말 모임 4~6명, {kw} 준비하려는데 얼마나 사야 하고 같이 차릴 메뉴는 뭐가 좋아?"],                   # 11
    "동지": ["동지에 {kw} 준비하려는데 4인분이면 얼마나 사야 해?"],
    "정월대보름": ["정월대보름에 {kw} 준비하려는데 얼마나 사야 해?"],
    "삼겹살": ["삼겹살데이에 {kw} 구워 먹으려는데 4명이면 얼마나 사야 해?"],
}
EVENT_GENERIC = "{ev} 준비로 {kw} 사려는데 고르는 법이랑 같이 살 것 알려줘"
# 행사 달력 메모에 있어도 상품어가 아닌 말 — ② 카드 품목으로 쓰지 않는다 ('설 선물로 과일선물 보내려는데' 방지)
NOT_ITEMS = frozenset({"선물", "선물세트", "과일선물", "외식", "홈파티", "졸업꽃", "간식", "도시락", "부럼", "와인"})


def event_item_ok(item: str, event_name: str) -> bool:
    """행사 품목으로 쓸 말인가 — 일반 말 제외, 문장 틀이 있는 행사(EVENT_TEXTS)면 식품 태그가 없어도(팥죽) 쓴다."""
    from app.services.trends import tags as _tags

    if item.replace(" ", "") in NOT_ITEMS:
        return False
    return bool(_tags.tags_for(item, events=[])) or event_stem(event_name) in EVENT_TEXTS


def display(item: str) -> str:
    """달력 품목은 소문자로 정리돼 있다 — 'la갈비' → 'LA갈비'."""
    return re.sub(r"[a-z]+", lambda m: m.group(0).upper(), item)
EVENT_ICON = {"발렌타인": "Heart", "화이트": "Heart"}

# ② 경기 날 (대표팀 경기) — 품목은 일정 파일의 items. 술은 넣지 않는다.
SPORTS_TEXT = ["오늘 {match} 경기 보면서 먹을 {kw}, 데우기만 하면 되는 걸로 2~3개 비교해 줘",
               "{match} 경기 응원하며 먹을 {kw}, 4명이면 얼마나 사야 해?"]

# 그룹 말 ({group}) — s_more
GROUP_WORD = {"fruit": "과일", "seafood": "수산물"}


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


def kinds_of(kw: str, tags: list[str] | None = None) -> frozenset:
    """키워드 종류 — tags.tags_for 결과 + variety·direct·oil·cut."""
    if tags is None:
        from app.services.trends import tags as _tags

        tags = _tags.tags_for(kw, events=[])
    out = set(tags or [])
    if _PROCESSED.search(kw) or "snack" in out:      # 가공품·간식은 생물 종류에서 뺀다
        out -= {"fruit", "seafood", "meat"}
        out.add("processed")
    name = canon(kw)
    if name in _variety_crops():
        out.add("variety")
    if any(lbl == name or lbl in kw for lbl in _direct_labels()):
        out.add("direct")
    if _OIL.search(kw):
        out.add("oil")
    if _CUT.search(kw):
        out.add("cut")
    return frozenset(out)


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
    """그날 상황 태그 — 'weekend' (토·일)."""
    return {"weekend"} if day.weekday() >= 5 else set()


def event_texts(event_name: str) -> list[str]:
    for stem, texts in EVENT_TEXTS.items():
        if event_name.startswith(stem) or stem in event_name:
            return texts
    return []


def event_stem(event_name: str) -> str:
    """행사 묶음 이름 — '크리스마스이브'·'크리스마스'는 '크리스마스' 하나로, '연말'·'연말 모임'은 '연말'로."""
    return next((stem for stem in EVENT_TEXTS if event_name.startswith(stem) or stem in event_name), event_name)


def event_icon(event_name: str) -> str:
    return next((icon for stem, icon in EVENT_ICON.items() if stem in event_name), "CalendarDays")


# ── 틀 고르기 ───────────────────────────────────────────────────────────────
def fits(t: Tpl, kinds: frozenset) -> bool:
    return t.kinds is None or bool(t.kinds & kinds)


def choose(slot: str, kinds: frozenset, day: dt.date, recent: set[str] | frozenset = frozenset(), n: int = 0,
           ctx: set[str] | None = None, used_today: set[str] | frozenset = frozenset()) -> Tpl | None:
    """칸·키워드에 맞는 틀 하나. 상황 틀 → 최근 7일 안 쓴 틀 → 쓴 틀. 같은 순위 안에서는 날짜·후보 순서로 돌린다."""
    ctx = context(day) if ctx is None else ctx
    pool = [t for t in TEMPLATES if t.slot == slot and fits(t, kinds) and (t.when is None or t.when in ctx)]
    if not pool:
        return None
    k = (day.toordinal() + n) % len(pool)
    pool = pool[k:] + pool[:k]

    def rank(t: Tpl) -> tuple[int, int, int]:
        return (0 if t.when else 1, 1 if t.id in recent else 0, 1 if t.id in used_today else 0)

    return sorted(pool, key=rank)[0]   # sorted 는 안정 정렬 — 같은 순위는 돌린 순서 그대로


def render(t: Tpl, kw: str, day: dt.date, kinds: frozenset = frozenset()) -> dict:
    group = next((GROUP_WORD[x] for x in ("fruit", "seafood") if x in kinds), "제철 식품")
    wd = "월화수목금토일"[day.weekday()]
    return {"category": t.badge, "icon": t.icon, "keyword": kw,
            "question": t.text.format(kw=kw, group=group, ro=_ro(kw)),
            "note": t.note.format(kw=kw, wd=wd), "kind": t.kind, "tpl": t.id}


def recipe_question(dish: str, tpl: str | None = None) -> str:
    t = BY_ID.get(tpl or "")
    return t.text.format(kw=dish, group="", ro=_ro(dish)) if t and t.kind == "recipe" else f"{dish} 레시피 알려줘"


def recent_history(folder: Path, today: dt.date, days: int = TEMPLATE_REPEAT_DAYS) -> dict:
    """최근 며칠 예시 파일 → {"tpl": {칸 배지 상관없이 쓴 틀 id}, "food": {같은 식품 이름(별칭 묶음)}}."""
    tpls, foods = set(), set()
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
                tpls.add(r["tpl"])
            for k in (r.get("keyword"), r.get("ingredient")):
                if k:
                    foods |= {k, canon(k)}
    return {"tpl": tpls, "food": foods}
