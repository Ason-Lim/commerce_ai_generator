"""홈 예시 카드 하루 4칸 (창 3-C 마지막, 2026-11-22 — claude/home_cards_pool_2026-11-22.md §0·§2).

칸 성격 (사용자 결정 11-22 21:49):
  ① 지금 오르는 것 — 하루 단위 순위에서 오르는 키워드. 홈 '지금 순위' 급상승 상위 6과 겹치지 않게.
  ② 때·행사       — 행사 달력의 준비 기간(−28일 … 끝)에 든 행사와 그 품목.
  ③ 오늘의 생활    — 눈에 띄는 날씨(한파·폭염)일 때만 날씨 카드, 평소엔 제철 재료 레시피 카드.
  ④ 알뜰·발견      — 제철 품목 고르는 법·보관·포장 크기 비교 (가격 단정 없음).

표준 라이브러리만 쓴다 — scripts/update_trend_examples.py 가 launchd 의 /usr/bin/python3 로 이 모듈을 읽는다.
홈 응답(/api/trend-examples)은 저장된 파일만 읽는다. 날씨도 매일 아침 한 번 받아 var/weather/ 에 둔 것만 쓴다.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

# 칸 이름 = 화면 카드 머리말, icon = lucide 이름 (frontend/src/ChatWindow.tsx ICONS 에 있어야 함)
SLOT_RISING, SLOT_EVENT, SLOT_LIFE, SLOT_FIND = "지금 오르는", "때·행사", "오늘의 생활", "알뜰·발견"
SLOTS = (SLOT_RISING, SLOT_EVENT, SLOT_LIFE, SLOT_FIND)
ICON = {SLOT_RISING: "TrendingUp", SLOT_EVENT: "CalendarDays", SLOT_LIFE: "ChefHat", SLOT_FIND: "Lightbulb",
        "cold": "Snowflake", "heat": "Sun", "snow": "CloudSnow", "rain": "CloudRain"}
SURGE_TOP = 6          # 홈 '지금 순위' 급상승 칸 수 (home_rankings.LIMITS['home']['surge'])
WEEKDAY = "월화수목금토일"

# ---- 문구 검사: 허용 표현표 (설계 home_rankings_design §8) — 긴급성·가격 단정·구매 강요 없음 ----
BANNED = re.compile(r"서두르|마지막\s*기회|놓치지|지금\s*(?:바로|당장)|품절\s*임박|마감\s*임박|한정\s*수량|"
                    r"가장\s*싸|제일\s*싸|최저가|지금이\s*(?:가장|제일|적기|최적)|싸요|저렴해요|올랐어요|내렸어요|"
                    r"장바구니|주문하세요|구매하세요|사세요")


def copy_ok(text: str) -> bool:
    return not BANNED.search(text or "")


# ---- ① 급상승 상위 6 (홈 '지금 순위'와 같은 파일·같은 거름 — surge.public_view) ----
def surge_dir(env=None) -> Path:
    source = os.environ if env is None else env
    return Path(source.get("TREND_SURGE_DIR") or ROOT / "var" / "trends")


def surge_top(n: int = SURGE_TOP, folder: Path | None = None) -> list[str]:
    """최신 급상승 리포트에서 홈에 보이는 앞 n개 키워드 (status surging·new, 리포트 순서)."""
    files = sorted((folder or surge_dir()).glob("surge_????-??-??.json"))
    if not files:
        return []
    try:
        report = json.loads(files[-1].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = [it.get("keyword") for it in report.get("items") or [] if it.get("status") in ("surging", "new")]
    return [k for k in out if k][:n]


# ---- ③ 날씨 (Open-Meteo, 서울 기준 — 사용자 위치 안 씀) ----
COLD_MIN = -5.0        # 아침 최저 이하 → 한파
COLD_DROP = 8.0        # 전날보다 아침 최저가 이만큼 이상 내려가면 → 갑자기 추움
HEAT_MAX = 33.0        # 낮 최고 이상 → 폭염
SNOW_CM = 1.0          # 하루 적설 이상 → 눈 (2026-12-01)
RAIN_MM = 5.0          # 하루 강수량 이상 → 비 (2026-12-01)
RAIN_PROB = 70         # 또는 강수 확률 이상이면서 1mm 이상


def weather_dir(env=None) -> Path:
    source = os.environ if env is None else env
    return Path(source.get("WEATHER_DIR") or ROOT / "var" / "weather")


def load_weather(day: dt.date, folder: Path | None = None) -> dict | None:
    try:
        return json.loads(((folder or weather_dir()) / f"{day.isoformat()}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def notable_weather(w: dict | None) -> dict | None:
    """눈에 띄는 날씨면 {kind, label, note}, 아니면 None. 경계값 포함(≤ −5, 하강 ≥ 8, ≥ 33)."""
    if not w:
        return None
    tmin, tmax, ymin = w.get("today_min"), w.get("today_max"), w.get("yesterday_min")
    place = w.get("place") or "서울"
    fmt = lambda x: f"{x:g}℃".replace("-", "−")  # noqa: E731
    if isinstance(tmax, (int, float)) and tmax >= HEAT_MAX:
        return {"kind": "heat", "label": "폭염", "note": f"{place} 낮 최고 {fmt(tmax)} 예보"}
    if isinstance(tmin, (int, float)) and tmin <= COLD_MIN:
        return {"kind": "cold", "label": "한파", "note": f"{place} 아침 최저 {fmt(tmin)} 예보"}
    if isinstance(tmin, (int, float)) and isinstance(ymin, (int, float)) and ymin - tmin >= COLD_DROP:
        return {"kind": "cold", "label": "갑자기 추워요",
                "note": f"{place} 아침 최저 {fmt(tmin)} 예보 · 어제보다 {ymin - tmin:g}℃ 낮음"}
    # 2026-12-01: 눈·비 (fetch_weather 가 강수량·적설·확률을 저장한 날만)
    snow, rain, prob = w.get("today_snow_cm"), w.get("today_precip_mm"), w.get("today_precip_prob")
    if isinstance(snow, (int, float)) and snow >= SNOW_CM:
        return {"kind": "snow", "label": "눈 소식", "note": f"{place} 적설 {snow:g}cm 예보"}
    if isinstance(rain, (int, float)) and (rain >= RAIN_MM or (rain >= 1 and isinstance(prob, (int, float))
                                                                and prob >= RAIN_PROB)):
        return {"kind": "rain", "label": "비 소식", "note": f"{place} 강수량 {rain:g}mm 예보"}
    return None


# 날씨 카드 후보: (키워드 = 상품 검색으로 검증할 말, 질문). 상품어를 문장 앞에 둔다 (첫 상품어로 검색).
# 2026-12-28: 끝말은 '찾아줘' — 다른 칸과 겹치지 않게. 단팥죽만 '추천해 줘'('찾아줘'면 대화가 끓이는 법으로 읽는다)
WEATHER_CARDS = {
    "cold": [("어묵", "어묵, 추운 날 어묵탕 끓이려는데 국물용으로 괜찮은 거 찾아줘"),
             ("유자차", "유자차, 추운 날 따뜻하게 마실 거 찾아줘"),
             ("고구마", "고구마, 추운 날 구워 먹을 호박고구마 3kg 찾아줘"),
             ("사골곰탕", "사골곰탕, 추운 날 데워 먹기 좋은 거 찾아줘"),
             ("단팥죽", "단팥죽, 추운 날 간식으로 데워 먹을 거 추천해 줘"),
             ("호빵", "호빵, 추운 날 아이 간식으로 쪄 먹을 거 찾아줘"),
             ("순대국", "순대국, 추운 날 집에서 데워 먹을 거 찾아줘"),
             ("밀푀유나베", "밀푀유나베, 추운 날 온 가족이 먹을 밀키트 찾아줘"),
             ("갈비탕", "갈비탕, 추운 날 든든하게 데워 먹을 거 찾아줘")],
    "heat": [("수박", "수박, 더운 날 시원하게 먹을 거 고르는 법 알려줘"),
             ("냉면", "냉면, 더운 날 집에서 끓여 먹을 물냉면 밀키트 찾아줘"),
             ("콩국수", "콩국수, 더운 날 집에서 해 먹을 콩물 찾아줘"),
             ("아이스홍시", "아이스홍시, 더운 날 간식으로 괜찮은 거 찾아줘"),
             ("미숫가루", "미숫가루, 더운 날 시원하게 타 먹을 거 찾아줘")],
    # 2026-12-01 (검토안 12번 · 사용자 '날씨에 따라') — 눈·비 오는 날
    # 2026-12-17 사용자: 비 오는 날이 수제비·칼국수·부침가루만 돌았다 — 사용자 자료(비·눈 오는 날 음식 목록)로 넓힌다
    "snow": [("호떡믹스", "호떡믹스, 눈 오는 날 집에서 구워 먹을 거 찾아줘"),
             ("감자탕", "감자탕, 눈 오는 날 집에서 끓여 먹을 밀키트 찾아줘"),
             ("붕어빵", "붕어빵, 눈 오는 날 간식으로 데워 먹을 냉동 붕어빵 찾아줘"),
             ("우동", "우동, 눈 오는 날 뜨끈하게 끓여 먹을 거 찾아줘"),
             ("호빵", "호빵, 눈 오는 날 간식으로 쪄 먹을 거 찾아줘"),
             ("부대찌개", "부대찌개, 눈 오는 날 저녁에 끓여 먹을 밀키트 찾아줘"),
             ("어묵", "어묵, 눈 오는 날 어묵탕 끓이려는데 국물용으로 괜찮은 거 찾아줘"),
             ("돼지국밥", "돼지국밥, 눈 오는 날 데워 먹기 좋은 거 찾아줘"),
             ("군고구마", "군고구마, 눈 오는 날 간식으로 데워 먹을 거 찾아줘"),
             ("샤브샤브", "샤브샤브, 눈 오는 날 여럿이 먹을 밀키트 찾아줘"),
             ("잔치국수", "잔치국수, 눈 오는 날 간단히 끓여 먹을 거 찾아줘"),
             ("군밤", "군밤, 눈 오는 날 간식으로 까먹을 거 찾아줘"),
             ("유자차", "유자차, 눈 오는 날 따뜻하게 마실 거 찾아줘")],
    "rain": [("부침가루", "부침가루, 비 오는 날 집에서 해물파전 부치려는데 괜찮은 거 찾아줘"),
             ("칼국수", "칼국수, 비 오는 날 집에서 끓여 먹을 거 찾아줘"),
             ("김치전", "김치전, 비 오는 날 데워 먹기 좋은 냉동 김치전 찾아줘"),
             ("짬뽕", "짬뽕, 비 오는 날 얼큰하게 끓여 먹을 밀키트 찾아줘"),
             ("감자전", "감자전, 비 오는 날 집에서 부쳐 먹을 거 찾아줘"),
             ("떡볶이", "떡볶이 밀키트, 비 오는 날 간식으로 끓여 먹을 거 찾아줘"),
             ("수제비", "수제비, 비 오는 날 집에서 끓여 먹을 밀키트 찾아줘"),
             ("해물파전", "해물파전, 비 오는 날 데워 먹을 냉동 제품 찾아줘"),
             ("삼계탕", "삼계탕, 비 오는 날 뜨끈하게 데워 먹을 거 찾아줘"),
             ("잔치국수", "잔치국수, 비 오는 날 간단히 끓여 먹을 거 찾아줘"),
             ("감자탕", "감자탕, 비 오는 날 집에서 끓여 먹을 밀키트 찾아줘"),
             ("우동", "우동, 비 오는 날 뜨끈하게 끓여 먹을 거 찾아줘")],
}
# 누르면 '몇 분이 드시나요?'를 되묻는 날씨 카드의 짧은 제목 (card_plan.Tpl.title 과 같음, 2026-12-28)
WEATHER_TITLES = {("cold", "밀푀유나베"): "추운 날 온 가족 밀푀유나베, 몇 인분 살까?",
                  ("snow", "샤브샤브"): "눈 오는 날 여럿이 샤브샤브, 몇 인분 살까?"}
# 비슷한 음식 묶음 — 칼국수 다음 날 수제비처럼 이어지지 않게 (card_plan.MATERIAL_GROUPS 의 재료 묶음과 따로)
WEATHER_FORM = {k: form for form, kws in {
    "국수": ("칼국수", "수제비", "잔치국수", "우동", "짬뽕", "냉면", "콩국수"),
    "부침개": ("부침가루", "김치전", "감자전", "해물파전"),
    "탕·찌개": ("감자탕", "부대찌개", "돼지국밥", "순대국", "사골곰탕", "갈비탕", "삼계탕", "밀푀유나베", "샤브샤브", "어묵"),
    "겨울 간식": ("호떡믹스", "붕어빵", "호빵", "군고구마", "고구마", "군밤", "단팥죽", "떡볶이"),
}.items() for k in kws}
WEATHER_FORM_DAYS = 2      # 같은 묶음을 쉬는 날 수


def stale_ok(w: dict | None, day: dt.date | None) -> bool:
    """예보가 그날 것인가 — date 가 다르거나 fetched_at 날짜가 예보 날짜와 다르면 False (값이 없으면 판단하지 않음)."""
    if not w or day is None:
        return bool(w)
    if w.get("date") and w["date"] != day.isoformat():
        return False
    got = str(w.get("fetched_at") or "")[:10]
    return not (got and w.get("date") and got != w["date"])


def weather_cards(w: dict | None, exclude: set[str] = frozenset(), day: dt.date | None = None,
                  ages: dict[str, int] | None = None) -> list[dict]:
    """2026-12-01: day 가 있으면 첫 후보를 날짜로 돌린다 (추운 날이 이어지면 매일 '어묵'만 나오지 않게).
    검토 2차: 근거 유효기간 — 예보 파일의 날짜가 그날이 아니거나, 그날 받은 예보가 아니면(어제 받은 파일) 쓰지 않는다.
    지역은 서울 기준이고 카드 설명에 지역을 적는다 (사용자 위치는 쓰지 않음)."""
    if not stale_ok(w, day):
        return []
    nw = notable_weather(w)
    if not nw:
        return []
    pairs = list(enumerate(WEATHER_CARDS[nw["kind"]]))
    if day is not None and pairs:
        k = day.toordinal() % len(pairs)
        pairs = pairs[k:] + pairs[:k]
    if ages:
        # 2026-12-17: 날짜로만 돌리면 검사에서 떨어진 자리를 늘 같은 음식이 채웠다 — 나온 지 오래된 것(안 나온 것) 먼저,
        #   그제·어제 나온 묶음은 뒤로
        forms = {WEATHER_FORM.get(x) for x, n in ages.items() if n <= WEATHER_FORM_DAYS} - {None}
        pairs.sort(key=lambda p: (WEATHER_FORM.get(p[1][0]) in forms, -ages.get(p[1][0], 999)))
    return [{"category": SLOT_LIFE, "icon": ICON[nw["kind"]], "keyword": kw, "question": q,
             "note": f"{nw['label']} · {nw['note']}", "kind": "product", "tpl": f"w_{nw['kind']}_{i}",
             **({"title": t} if (t := WEATHER_TITLES.get((nw["kind"], kw))) else {})}
            for i, (kw, q) in pairs if kw not in exclude]


# ---- ③ 레시피 카드 (평소) — 재료 키워드만 정하고, 실제 요리 이름은 검증 단계가 레시피 서비스에서 찾는다 ----
def recipe_question(dish: str, tpl: str | None = None) -> str:
    """tpl(레시피 틀 id, card_plan)이 있으면 그 문장 — 없으면 예전 '<요리> 레시피 알려줘'."""
    if tpl:
        from app.services.trends import card_plan

        return card_plan.recipe_question(dish, tpl)
    return f"{dish} 레시피 알려줘"


def recipe_cards(ingredients: list[str], day: dt.date) -> list[dict]:
    note = f"{WEEKDAY[day.weekday()]}요일 · 집에서 만들기"
    return [{"category": SLOT_LIFE, "icon": ICON[SLOT_LIFE], "keyword": kw,
             "question": recipe_question(kw), "note": note, "kind": "recipe", "ingredient": kw}
            for kw in ingredients]


# ---- ③ 레시피가 없을 때 받침 카드 (2026-11-29) — 방어·대게·과메기처럼 공공 레시피에 없는 제철 재료도
#      ③칸이 비지 않게, 같은 재료로 '먹는 법' 상품 카드를 레시피 후보 뒤에 둔다 (검증은 상품 검색으로).
COOK_FALLBACK = 3


def cook_question(kw: str) -> str:
    return f"{kw}, 집에서 맛있게 먹는 법이랑 같이 살 재료 알려줘"


def cook_cards(ingredients: list[str], day: dt.date) -> list[dict]:
    note = f"{WEEKDAY[day.weekday()]}요일 · 집에서 먹는 법"
    return [{"category": SLOT_LIFE, "icon": ICON[SLOT_LIFE], "keyword": kw, "question": cook_question(kw),
             "note": note, "kind": "product", "ingredient": kw}
            for kw in ingredients[:COOK_FALLBACK]]


# ---- ② 행사 ----
def event_note(ev: dict) -> str:
    """달력 사실만 — 행사 이름 + D-day 또는 기간 (긴급성·가격 말 없음)."""
    d = ev.get("d_day")
    if isinstance(d, int) and d > 0:
        return f"{ev['event']} D-{d}"
    if isinstance(d, int) and d == 0:
        return f"오늘 {ev['event']}"
    end = ev.get("end_date") or ev.get("date")
    try:
        e = dt.date.fromisoformat(end)
        return f"{ev['event']} 기간 · {e.month}/{e.day}까지"
    except (TypeError, ValueError):
        return ev["event"]


def order_events(events: list[dict]) -> list[dict]:
    """다가오는 행사(가까운 순) 먼저, 진행 중인 기간 행사는 그다음."""
    return sorted(events, key=lambda e: (0, e["d_day"]) if e.get("d_day", -1) >= 0 else (1, -e.get("d_day", 0)))


# ---- ④ 알뜰·발견 — 고르는 법·보관·포장 크기 (가격 단정 없음) ----
FIND_TEMPLATES = ["{kw} 맛있는 거 고르는 법이랑 보관법 알려줘",
                  "{kw} 1~2인 가구는 소포장이랑 대용량 중 뭐가 나아?",
                  "{kw} 처음 사 보는데 뭘 보고 골라야 해?"]


def find_question(kw: str, day: dt.date, n: int = 0) -> str:
    """n = 칸 안 후보 순서 — 후보마다 틀이 돌아가 같은 문장이 줄지어 나오지 않게."""
    return FIND_TEMPLATES[(day.toordinal() + n) % len(FIND_TEMPLATES)].format(kw=kw)
