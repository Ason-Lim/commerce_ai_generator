"""음식 이름 없이 끼니와 형편만 말한 문장 — '출근 전에 5분 아침', '퇴근하고 혼자 저녁', '자기 전에 배고파' (2027-01-01 사용자가 준 설계 글).

전에는 '출근'·'퇴근'·'마시'로 상품을 검색하거나 "어떤 식품인지 알 수 없다"고 답했다.
- 끼니·시간·사람·속 편함을 읽어 만들 만한 음식을 세 가지 말한다. 상품은 찾지 않고, 단추를 누르면 레시피를 연다.
- 아는 말을 덜어 내고 남는 말이 있으면 맡지 않는다 (식품 이름·예산·처음 보는 조건은 예전 길).
- 야식·브런치는 저장한 자료(late_night_talk·brunch_talk)가 먼저다. 여기서는 그 길이 받지 않은 말만 받는다.
- 검색한 시각으로 끼니를 짐작하지 않는다. 음식은 흔한 집밥 이름만 쓰고 효능·열량은 말하지 않는다.
"""

from __future__ import annotations

import re

STAGE = "meal_scene"
MOST = 45

_MEAL = {
    "아침": r"아침\s*(?:식사|밥)?|조식|출근\s*(?:하기\s*)?(?:전에?|길에?)",
    "점심": r"점심\s*(?:식사|밥|시간)?|(?<!브)런치",
    "저녁": r"저녁\s*(?:식사|밥)?|퇴근\s*(?:하고|후에?|길에?)",
    "자기 전": r"(?:자기|잠자기|잠들기)\s*(?:바로\s*)?전에?|(?:밤|새벽)에",
    "브런치": r"브런치",
    "안주": r"(?:야식으로\s*(?:먹을\s*)?)?(?:혼술|술)?\s*안주(?:로|용)?|혼술",
}
MEAL = {k: re.compile(p) for k, p in _MEAL.items()}
_QUICK = r"(?:5|10|오|십)\s*분\s*(?:안에|이내|만에|짜리|컷)?|간단(?:하게|히|한)|간편(?:하게|히|한)|빨리|빠르게|빠른|금방|귀찮\S*|급하게"
_ALONE = r"혼자(?:서)?|혼밥|나\s*혼자|일\s*인분|1\s*인분?"
_MILD = r"속\s*(?:이\s*)?편(?:한|하게|안한)|부담\s*(?:없는|없이|안\s*되는)|자극\s*(?:적은|없는|안\s*되는)"
_APPETITE = r"(?:입맛|밥맛|식욕)\S{0,2}\s*(?:없\S*|떨어\S*)"
_SLEEPY = r"(?:먹으면|먹고\s*(?:나면|나서)?)\s*(?:너무\s*|자꾸\s*|맨날\s*|항상\s*)?(?:졸려\S*|졸리\S*|졸음\S*)"
_PEOPLE = r"(?:두|세|네|다섯|[2-9])\s*(?:명|사람|분)\S{0,2}"
_DRY = r"술\s*(?:을\s*)?(?:안|못)\s*(?:마시는|먹는)\s*(?:사람|친구|손님|분)?\S{0,2}(?:\s*(?:위한|먹을))?"
_SKIP = re.compile(
    r"^(?:나는|난|저는|전)?\s*(?:평일에?는?|주말에?는?|요즘|보통|원래|매일|거의|늘)?\s*(?P<m>아침|점심|저녁)(?:은|을|밥은|밥을)?\s*(?:거의|잘|보통|항상|매일|늘|자주)?\s*(?:안\s*먹\S*|못\s*먹\S*|거르\S*|걸러\S*|굶\S*)\s*[.!~]*$"
)
_DRANK = re.compile(
    r"^(?:나|저)?\s*(?:어제|어젯밤|오늘|방금)\S{0,2}\s*(?:(?:소주|맥주|와인|막걸리|위스키|술)\S{0,2}\s*(?:\S+\s*){0,2}(?:마셨\S*|먹었\S*)|주량\S{0,2}\s*넘\S*.{0,20})\s*[.!~]*$"
)
_CAPACITY = re.compile(
    r"^(?:나|저|내|제|나는|저는)?\s*주량\S{0,2}\s*(?:한\s*)?(?:소주|맥주|와인|막걸리|위스키)\s*(?:\S+\s*){1,3}[.!~]*$"
)
_ASKS = r"뭐|뭘|무엇|먹을\s*만한|먹을만한|먹을|먹기|먹지|먹고\s*싶\S*|먹|배고\S*|출출\S*|추천\S*|알려\S*|골라\S*|있어\S*|있지|있나\S*|있을까\S*|없어\S*|좋은|좋을까\S*|할\s*만한|할만한|해\s*먹|음식|메뉴|식사|끼니|요리|거|것|게|걸|건"
_CARRY = r"그냥|좀|오늘|내일|지금|[월화수목금토일]요일|이따|매일|평일|주말|요즘|직장인|회사원|자취생|혼자\s*사는|엄마|아빠|부모님|남편|아내|해|줘|주세요|할까|하지|인데|는데|데|에는|에|는|은|이|가|을|를|도|로|으로|의|만|요|때|날|딱|나|저|내|제|몸이|찌뿌둥\S*|하고|고"


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def read(text: str | None) -> dict | None:
    """{'kind': 'food'|'skip'|'drank'|'capacity'|'sleepy', 'meal', 'quick', 'alone', 'mild', 'dry', 'appetite'} 또는 None."""
    t = _t(text)
    if not 3 <= len(t) <= MOST or re.search(r"[?？]", t) and re.search(r"왜|먹어도", t):
        return None
    if m := _SKIP.match(t):
        return {"kind": "skip", "meal": m["m"]}
    if _CAPACITY.match(t):
        return {"kind": "capacity"}
    if _DRANK.match(t):
        return {"kind": "drank"}
    left, got = t, {"kind": "food"}
    for name, p in (
        ("sleepy", _SLEEPY), ("dry", _DRY), ("mild", _MILD), ("appetite", _APPETITE), ("quick", _QUICK), ("alone", _ALONE), ("people", _PEOPLE),
    ):  # fmt: skip
        new = re.sub(p, " ", left)
        got[name], left = new != left, new
    got["meal"] = None
    for k, p in MEAL.items():
        new = p.sub(" ", left)
        if new != left:
            got["meal"], left = k, new  # '퇴근하고 저녁'은 뒤에 적은 말이 같은 끼니다
    asks = re.search(_ASKS, left)
    named = re.search(r"아침|점심|저녁", t)  # '퇴근하고'만으로는 무엇을 찾는지 모른다
    left = re.sub(r"[\s?？.!~,]+", " ", re.sub(_ASKS, " ", left))
    if any(w and not re.fullmatch(rf"(?:{_CARRY})+", w) for w in left.split()):
        return None
    if (
        got["people"] or got["meal"] == "브런치"
    ):  # 인원을 말한 끼니는 끼니 짜는 대화, 브런치는 저장한 자료가 맡는다 — '일요일 브런치 두 명'만 여기서
        return got if got["people"] and got["meal"] == "브런치" and not asks else None
    if got["sleepy"]:
        return dict(got, kind="sleepy") if got["meal"] in ("아침", "점심", "저녁") else None
    if got["appetite"] or got["mild"] or got["dry"] and got["meal"] == "안주":
        return got
    if got["quick"] and (got["meal"] or asks):
        return got
    # 끼니만 말한 것('저녁 뭐 먹지')은 배고픈 정도부터 묻는 예전 길이 있다 — 형편을 같이 말했을 때만 맡는다
    when = re.search(r"출근|퇴근|직장인|회사원|자취생", t)
    if got["meal"] == "자기 전":
        return got if re.search(r"자기\s*(?:바로\s*)?전|잠", t) and asks else None
    return (
        got
        if got["meal"] and ((got["alone"] or when) and (named or asks) or got["meal"] == "안주" and "혼술" in t)
        else None
    )


_DISH = {  # 앞의 셋을 먼저 말하고, '다른 거'에 뒤의 것을 말한다
    "아침": ("간장계란밥", "누룽지", "토스트", "주먹밥", "계란국", "바나나"),
    "점심": ("볶음밥", "비빔국수", "샌드위치", "유부초밥", "참치마요덮밥", "잔치국수"),
    "저녁": ("된장찌개", "제육볶음", "두부조림", "계란말이", "미역국", "불고기"),
    "자기 전": ("계란찜", "연두부", "바나나", "누룽지", "삶은 계란"),
    "안주": ("계란말이", "두부김치", "어묵탕", "치즈 플레이트", "골뱅이무침", "감자전"),
    "브런치": ("프렌치토스트", "아보카도 토스트", "스크램블에그", "팬케이크", "샌드위치"),
    None: ("간장계란밥", "참치마요덮밥", "비빔국수", "유부초밥", "주먹밥", "계란국"),
}
_FAST = {
    "점심": ("참치마요덮밥", "유부초밥", "샌드위치", "주먹밥", "비빔국수"),
    "저녁": ("김치볶음밥", "참치마요덮밥", "계란국", "간장계란밥", "비빔국수"),
    "안주": ("두부김치", "치즈 플레이트", "어묵탕", "계란말이"),
}
_SOLO = {"저녁": ("김치볶음밥", "순두부찌개", "간장계란밥", "참치마요덮밥", "잔치국수")}
_SOFT = ("계란찜", "흰죽", "두부조림", "계란국", "연두부")
_LIGHT = ("비빔국수", "오이냉국", "누룽지", "잔치국수", "계란찜")
_HOT = {"김치볶음밥", "순두부찌개", "비빔국수", "제육볶음", "두부김치", "골뱅이무침", "두부조림"}
_MORE = re.compile(
    r"^(?:그럼\s*|또\s*)?(?:다른|딴|또|더)\s*(?:거|것|건|걸|음식|메뉴|요리)?\S{0,3}\s*(?:는|은|도)?\s*(?:없어|있어|뭐\s*있어|추천\S*|알려\S*|보여\S*)?\S{0,2}\s*(?:줘|주세요)?\s*[?.!~]*$"
)
_NO_HOT = re.compile(
    r"^(?:그럼\s*|나\s*|저\s*)?(?:안\s*매운|맵지\s*않은|덜\s*매운|매운\s*(?:건|거|것은|음식은|거는)\s*(?:싫|말고|빼|못))\S{0,4}\s*(?:걸로|거|것|음식|메뉴)?\S{0,2}\s*(?:추천\S*|알려\S*|없어|있어|먹어\S*)?\s*(?:해\s*)?(?:줘|주세요)?\s*[?.!~]*$"
)
NO_COOK = {"바나나", "삶은 계란", "누룽지", "연두부", "치즈 플레이트"}  # 레시피가 아니라 사서 바로 먹는 것


def follow(text: str | None, was: dict | None) -> dict | None:
    """바로 앞 답에 이어 '다른 거'·'안 매운 걸로' — 보여 준 것은 빼고 같은 형편으로 다시 고른다."""
    t = _t(text)
    if not was or was.get("kind") != "food" or len(t) > 25:
        return None
    if _NO_HOT.match(t):
        return dict(was, calm=True)
    return dict(was) if _MORE.match(t) else None


def pick(got: dict) -> tuple[list[str], str]:
    """(말할 음식 셋까지, 고른 까닭)."""
    meal = got.get("meal")
    if got.get("mild"):
        dishes, lead = _SOFT, "맵지 않고 기름이 적은 쪽으로 골랐어요."
    elif got.get("appetite"):
        dishes, lead = _LIGHT, "한 그릇을 다 드시려 하기보다 조금씩 드세요. 가볍게 넘어가는 것으로 골랐어요."
    elif got.get("quick") and meal in _FAST:
        dishes, lead = _FAST[meal], "손이 적게 가는 것으로 골랐어요."
    elif got.get("alone") and meal in _SOLO:
        dishes, lead = _SOLO[meal], "한 그릇으로 끝나는 것으로 골랐어요."
    else:
        dishes = _DISH[meal]
        lead = {
            "아침": "바로 만들어 먹기 쉬운 것으로 골랐어요.",
            "점심": "한 그릇이나 한 손으로 먹기 쉬운 것으로 골랐어요.",
            "저녁": "밥과 함께 먹기 좋은 것으로 골랐어요.",
            "자기 전": "적은 양으로 끝낼 수 있는 것으로 골랐어요. 누우면 속이 쓰린 편이면 눕기 3시간 전까지 드시는 것이 좋아요.",
            "안주": "집에서 만들기 쉬운 것으로 골랐어요.",
            "브런치": "함께 나눠 먹기 좋은 것으로 골랐어요. 레시피를 열면 인원을 바꿀 수 있어요.",
            None: "손이 적게 가는 것으로 골랐어요.",
        }[meal]
    if got.get("dry"):
        lead = "술 없이 음식만으로도 맛있게 먹을 수 있는 것으로 골랐어요."
    shown = got.get("shown") or []
    return [d for d in dishes if d not in shown and not (got.get("calm") and d in _HOT)][:3], lead


def answer(got: dict) -> tuple[str, list[str]]:
    kind, meal = got["kind"], got.get("meal")
    if kind == "skip":
        return (
            f"{meal}은 잘 안 드시는군요. 억지로 드실 필요는 없고, 드시고 싶은 날에 간단히 먹을 것을 찾아 드릴게요.",
            [f"5분 안에 먹을 {meal}", "간장계란밥 레시피 알려줘"],
        )
    if kind == "capacity":
        return (
            "주량은 많이 마셨을 때를 기준으로 말하는 양이라, **마셔도 안전한 양이라는 뜻은 아니에요.** 그보다 적게 드시는 편이 좋아요. 곁들일 안주를 찾으세요?",
            ["혼술 안주 추천", "술 마신 다음 날 먹기 좋은 음식"],
        )
    if kind == "drank":
        return "지금 불편한 데가 있으세요? 물을 조금씩 드시고, 상태에 맞는 음식을 골라 드릴게요.", [
            "숙취가 있는데 뭐 먹지", "속이 쓰린데 뭐 먹지", "속이 메스꺼운데 뭐 먹지",
        ]  # fmt: skip
    if kind == "sleepy":
        return (
            f"왜 졸린지는 제가 알 수 없어요. {meal}에 양을 조금 줄이고, 밥이나 면만 드시기보다 단백질 반찬과 채소를 같이 드셔 보세요.\n\n"
            "양과 상관없이 늘 심하게 졸리면 진료를 받아 보세요.",
            ["두부조림 레시피 알려줘", "비빔밥 레시피 알려줘"],
        )
    dishes, lead = pick(got)
    if not dishes:
        return "이 조건으로 알려 드릴 음식은 여기까지예요. 드시고 싶은 재료나 음식 이름을 말씀해 주세요.", []
    if got.get("calm"):
        lead = "맵지 않은 것만 골랐어요."
    md = (
        lead
        + "\n\n"
        + "\n".join(f"- **{d}**" for d in dishes)
        + "\n\n'다른 거'나 '안 매운 걸로'라고 말씀하시면 바꿔 드릴게요."
    )
    if got.get("appetite"):
        md += " 입맛 없는 것이 오래가거나 살이 빠지면 진료를 받아 보세요."
    return md, [f"{d} 찾아줘" if d in NO_COOK else f"{d} 레시피 알려줘" for d in dishes]
