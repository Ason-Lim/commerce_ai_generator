"""넓은 부탁 — '전통 식품 쪽으로', '꾸준히 잘 나가는 식품' (2026-12-22, 세 묶음 측정에서 놓친 것).

전에는 '전통'·'잠깐'·'유행'을 상품으로 찾거나 식품 이름만 되물었다. 넓은 부탁에는 사람이 정리한 표에서 종류를 보여 주고,
손님이 고르면 그 이름으로 찾는다. 원칙
- 판매량·재구매 자료는 받지 않는다. '꾸준히 잘 팔린다'고 말하지 않고 **'일상에서 쓰기 좋은 후보'**라고 이름을 바꿔 말한다.
- 표의 설명은 무엇인지와 어떻게 쓰는지만. 효능·인기·순위는 적지 않는다. AI 호출·검색 없음.
"""

from __future__ import annotations

import re

# 전통 식품 — 무리 · 이름 · 무엇인지 (검색은 이름으로)
TRAD = [
    ("간식", "약과", "밀가루 반죽에 꿀·기름을 넣어 빚어 튀긴 과자"),
    ("간식", "유과", "찹쌀 반죽을 튀겨 부풀린 뒤 조청과 고물을 묻힌 과자"),
    ("간식", "강정", "곡식·견과를 조청으로 굳힌 과자"),
    ("간식", "양갱", "팥앙금을 한천으로 굳힌 과자 (부드러운 편)"),
    ("간식", "인절미", "찹쌀떡에 콩고물을 묻힌 떡 (말랑한 편)"),
    ("간식", "절편", "멥쌀떡을 납작하게 눌러 썬 떡"),
    ("음료", "식혜", "엿기름으로 삭힌 쌀 음료"),
    ("음료", "수정과", "생강·계피를 달인 물에 곶감을 넣은 음료"),
    ("반찬", "장아찌", "채소를 간장·된장 등에 절인 반찬 (오래 두고 먹는 편)"),
    ("반찬", "김부각", "김에 찹쌀풀을 발라 말려 튀긴 반찬"),
    ("반찬", "젓갈", "생선·새우 등을 소금에 삭힌 것"),
    ("장", "된장", "콩으로 쑨 메주를 발효한 장"),
    ("장", "고추장", "고춧가루·찹쌀·메주로 담근 장"),
]
# 목록에 붙이는 짧은 말 — 만드는 법(TRAD) 대신 맛·식감·쓰는 곳. 흔한 모습일 뿐 상품마다 다르다 (2026-12-23 사용자 의견: 사전식 설명은 고르는 데 도움이 안 된다)
SHORT = {
    "약과": "달고 촉촉한 과자",
    "유과": "가볍게 바삭한 과자",
    "강정": "고소하고 바삭한 과자",
    "양갱": "부드럽고 단 간식",
    "인절미": "말랑하고 콩고물이 고소한 떡",
    "절편": "담백하고 쫀득한 떡",
    "식혜": "달고 시원하게 마시는 쌀 음료",
    "수정과": "계피와 생강 향이 나는 단 음료",
    "장아찌": "짭짤한 밥반찬 · 고기에 곁들이기",
    "김부각": "바삭한 밥반찬 · 간식",
    "젓갈": "짭짤한 밥반찬",
    "된장": "찌개 · 나물 무침",
    "고추장": "비빔밥 · 떡볶이 · 양념",
}
FIRST = ("약과", "유과", "양갱", "식혜", "수정과", "장아찌", "김부각", "된장", "고추장")  # 처음에 보일 것 — 나머지는 무리를 고르면
TRAD_KEEP = ("약과", "양갱", "장아찌", "김부각", "된장", "고추장")  # 철이나 명절이 아니어도 쓰는 것
# 일상에서 쓰기 좋은 후보 — 이름 · 쓰는 곳 · 쓰임 (사람이 정리한 흔한 쓰임. 판매량·검색량 근거가 아니다)
DAILY = [
    ("계란", {"아침", "저녁", "반찬"}, ["계란말이", "계란찜", "볶음밥"]),
    ("두부", {"저녁", "반찬"}, ["된장찌개", "두부부침", "두부조림"]),
    ("김", {"아침", "반찬"}, ["밥에 싸 먹기", "김밥", "김자반"]),
    ("참치캔", {"아침", "저녁"}, ["참치마요덮밥", "김치찌개", "주먹밥"]),
    ("냉동만두", {"저녁", "간식"}, ["만둣국", "군만두", "라면에 넣기"]),
    ("어묵", {"저녁", "반찬"}, ["어묵볶음", "어묵탕"]),
    ("김치", {"저녁", "반찬"}, ["김치찌개", "김치볶음밥", "두부김치"]),
    ("오트밀", {"아침"}, ["우유에 불려 먹기", "죽처럼 끓이기"]),
    ("식빵", {"아침", "간식"}, ["토스트", "샌드위치", "프렌치토스트"]),
    ("고구마", {"아침", "간식"}, ["찐 고구마", "고구마구이"]),
]
# 과자를 콕 집어 물은 말 — 유행과 상관없이 흔히 두고 먹는 과자 (2026-12-23)
COOKIES = [
    ("쌀과자", {"간식"}, ["단맛이 적은 바삭한 과자", "차와 함께"]),
    ("크래커", {"간식"}, ["치즈나 잼 얹어 먹기", "그대로 먹기"]),
    ("누룽지 과자", {"간식"}, ["고소하고 단단한 과자"]),
    ("김부각", {"간식"}, ["짭짤하고 바삭한 과자", "밥반찬으로도"]),
    ("웨하스", {"간식"}, ["가볍게 부서지는 단 과자"]),
    ("약과", {"간식"}, ["달고 쫀득한 전통 과자"]),
]
_TRAD = re.compile(
    r"전통\S{0,3}\s*(?:식품|간식|음식|먹거리|과자|디저트|다과|쪽|거|것|걸)?|한식\s*쪽|옛날\s*(?:과자|간식)"
)
_STEADY = re.compile(
    r"꾸준|스테디|오래\s*(?:찾|사랑|팔|인기)|(?:계속|늘)\s*잘\s*(?:팔|나가)|유행\s*(?:안|타지|안\s*타|타는\s*(?:거|것)\s*말고|말고)|"
    r"(?:반짝|잠깐)\S{0,6}\s*.{0,8}말고|계절\s*안\s*타|(?:평소|일상)\s*장\s*보기"
)
_ASKING = re.compile(r"추천|보여|찾|보고\s*싶|알려|식품\S{0,2}\s*(?:\S+\s+)?좀[\s.]|쪽으로|로\s*바꾸|거로|걸로|있어|뭐|(?:간식|식품|음식|반찬)\s*(?:으로|로)\s*[.!~]*$")


# '냉장고에 두고 여러 끼 활용할 상품' — 잘 팔리는지를 묻는 말이 아니라 쓰임이 여럿인 것을 찾는 말 (2026-12-22)
_STOCK = re.compile(
    r"(?:여러|몇)\s*(?:끼|번|요리|메뉴)\S{0,2}\s*.{0,6}(?:활용|쓸|먹을|두고)|두고\s*두고|두루\s*(?:쓰|활용)"
)


def read(text: str) -> str | None:
    """'traditional' · 'steady' · None. 콕 집은 식품 이름이 있으면(한과나 …) 그 이름으로 찾게 둔다."""
    from app.services.chat import search_gate

    t = " ".join((text or "").split())
    if t and re.search(r"차이|뭐가\s*달라|어떻게\s*달라", t) and len(diff_names(t)) >= 2:
        return "diff"
    if not t or len(t) > 80 or not _ASKING.search(t) or re.search(r"차이|뭐가\s*달라|왜", t):
        return None
    if search_gate.new_food(t, None) and not re.search(r"(?:간식|식품|반찬|음식)\s*(?:추천|보여|찾)", t):
        return None
    if _TRAD.search(t) and not re.search(r"전통\s*시장|전통주", t):
        return "traditional"
    if _STEADY.search(t):
        return "steady"
    if _STOCK.search(t) and re.search(r"추천|뭐|골라|보여|알려", t):
        return "stock"
    return None


def stock(text: str) -> tuple[str, list[str], list[str]]:
    """쓰임이 여럿인 식품 — 표에 적은 쓰임만."""
    want = _want(text) & {"아침", "저녁", "반찬", "간식"}
    rows = [r for r in DAILY if len(r[2]) >= 3 and (not want or r[1] & want)]
    rows.sort(key=lambda r: "저녁" not in r[1])
    md = "한 가지로 **여러 끼에 나눠 쓰기 좋은 것**을 쓰임으로 골랐어요. 인기나 판매량을 본 것은 아니에요.\n"
    md += "\n".join(f"- **{n}** — {' · '.join(u)}" for n, _w, u in rows[:4])
    md += "\n\n며칠까지 두고 드실 수 있는지는 제품마다 달라요. 포장의 보관 방법과 소비기한을 확인해 주세요."
    if not want:
        md += "\n\n주로 **아침에 쓰실까요, 저녁 반찬으로 쓰실까요?**"
    return md, [f"{r[0]} 찾아줘" for r in rows[:4]], [r[0] for r in rows[:4]]


HANGWA = "한과", "우리 전통 과자를 묶어 부르는 이름이에요. 유과·약과·강정·다식 등이 모두 한과에 들어가요"


def diff_names(t: str) -> list[str]:
    names = [n for _g, n, _w in TRAD] + [HANGWA[0]]
    return [n for n in names if re.search(rf"(?<![가-힣]){n}", t)]


def diff(text: str) -> tuple[str, list[str], list[str]]:
    """'한과랑 유과랑 약과 차이' — 표에 적힌 만드는 법만. 맛·건강의 낫고 못함은 말하지 않는다."""
    names = diff_names(text)
    what = {n: w for _g, n, w in TRAD} | {HANGWA[0]: HANGWA[1]}
    md = "만드는 법으로 나눠 보면 이래요.\n" + "\n".join(f"- **{n}** — {what[n]}" for n in names)
    if any(re.search(r"어르신|치아|부드러", text) for _ in [0]):
        md += "\n\n딱딱한 정도는 상품마다 달라요. 치아가 약하신 분께 드리려면 상세 설명에서 식감을 확인해 주세요."
    rows = [n for n in names if n != HANGWA[0]]
    return md, [f"{n} 찾아줘" for n in rows[:4]], rows


def _want(t: str) -> set[str]:
    return {w for w in ("간식", "반찬", "음료", "장", "아침", "저녁") if re.search(rf"(?<![가-힣]){w}", t)}


# 딱딱한 것을 빼 달라는 말 — 표의 설명에 부드럽거나 말랑하다고 적은 간식과 음료만 남긴다 (2026-12-22)
_NO_HARD = re.compile(
    r"(?:딱딱|단단|질긴|질기)\S*\s*(?:(?:거|것|건|걸)\S{0,2}\s*)?(?:빼|말고|싫|제외|안|못|힘들|않)|치아|이가\s*(?:약|안\s*좋)|부드러운|말랑"
)
_TENDER = ("양갱", "인절미", "절편", "식혜", "수정과")
TENDER_NOTE = (
    "\n\n유과·강정·약과·김부각처럼 단단하거나 바삭한 편인 것은 뺐어요. 떡은 말랑해도 달라붙을 수 있으니 치아가 약하신 분께는 작게 잘라 드리세요. "
    "딱딱한 정도는 상품마다 달라 상세 설명을 확인해 주세요."
)


def _grouped(rows: list[tuple]) -> str:
    md, group = "", None
    for g, name, _what in rows:
        if g != group:
            md += f"\n**{g}**"
            group = g
        md += f"\n- **{name}** — {SHORT[name]}"
    return md


def traditional(text: str) -> tuple[str, list[str], list[str]]:
    """처음에는 무리마다 몇 가지만, '간식만'처럼 무리를 고르면 그 무리를 모두 보여 준다."""
    want = _want(text) & {"간식", "반찬", "음료", "장"}
    tender = bool(_NO_HARD.search(text))
    if tender:
        rows = [r for r in TRAD if r[1] in _TENDER]
    else:
        rows = [r for r in TRAD if (r[0] in want if want else r[1] in FIRST)]
    groups = [g for g in ("간식", "음료", "반찬", "장") if g in want]
    md = (f"**전통 식품** 가운데 **{'·'.join(groups)}**만 모았어요.\n" if groups and not tender else "**전통 식품**을 종류별로 추렸어요.\n") + _grouped(rows)
    md += (TENDER_NOTE if tender else "") + "\n\n달거나 짠 정도는 상품마다 달라요. 고르실 때 원재료·영양정보를 확인해 주세요."
    names, more = [r[1] for r in rows], []
    if want or tender:
        md += "\n\n마음에 드는 이름을 고르시면 상품을 찾아 드릴게요."
    else:
        md += "\n\n**간식, 음료, 반찬, 장 가운데 어느 쪽을 찾으세요?** 바로 이름을 고르셔도 돼요."
        more = ["간식만 보여줘", "반찬만 보여줘"]
    return md, [*(f"{n} 찾아줘" for n in names), *more], names


NO_SALES = "실제로 **꾸준히 잘 팔리는지**는 판매량·재구매 자료를 받지 않아서 말씀드릴 수 없어요."


def in_traditional(text: str) -> bool:
    """'전통 식품' 바로 뒤의 '꾸준히 잘 팔리는 거' — 전통 식품 안에서 고를 말인가. 장보기나 끼니를 말하면 아니다."""
    return not re.search(r"장\s*보기|평소|일상|일반|전통\S*\s*(?:\S+\s*)?말고|과자|스낵", text) and not _want(text) & {"아침", "저녁"}


def steady_traditional(text: str, seen: list[str] | None = None) -> tuple[str, list[str], list[str]]:
    """보던 전통 식품 안에서 — 판매 근거는 없으니 '철이나 명절이 아니어도 쓰는 것'만 말한다."""
    want = _want(text) & {"간식", "반찬", "음료", "장"}
    before = {g for g, n, _w in TRAD if n in (seen or [])}
    if not want and len(before) == 1:  # '반찬만 보여줘' 다음이면 반찬 안에서
        want = before
    rows = [r for r in TRAD if (not want or r[0] in want) and r[1] in TRAD_KEEP] or [r for r in TRAD if r[0] in want]
    md = "보시던 **전통 식품** 안에서, 유행이나 명절과 상관없이 먹고 쓰기 좋은 것으로 골랐어요.\n" + _grouped(rows)
    md += f"\n\n{NO_SALES}\n\n전통 식품 말고 **평소 장보기에서 고를 것**을 찾으셨으면 말씀해 주세요."
    names = [r[1] for r in rows]
    return md, [*(f"{n} 찾아줘" for n in names), "평소 장보기용으로 보여줘"], names


def steady(text: str, uses: int = 0) -> tuple[str, list[str], list[str]]:
    """일상에서 쓰기 좋은 후보 — uses 가 있으면 쓰임이 그만큼 있는 것만. 할 수 있는 답을 먼저, 모르는 것은 뒤에 한 문장."""
    want = _want(text) & {"아침", "저녁", "반찬", "간식"}
    if want == {"간식"} and "식품" in text:  # '식품과 간식' — 간식만 보자는 말이 아니다
        want = set()
    rows = [r for r in DAILY if (not want or r[1] & want) and len(r[2]) >= uses] or DAILY
    if re.search(r"과자|스낵", text) and not re.search(r"식품|간식", text):
        rows = COOKIES
    rows = rows[:6]
    cookies, more = rows[0] in COOKIES, []
    md = "유행과 상관없이 " + (
        "**맛과 식감이 서로 다른 과자**로 골랐어요.\n" if cookies else "**일상에서 쓰기 좋은 후보**로 골랐어요. 여러 요리에 쓰이는지를 봤어요.\n"
    )
    md += "\n".join(f"- **{n}** — {' · '.join(u)}" for n, _w, u in rows)
    md += f"\n\n{NO_SALES}"
    if want or cookies:
        md += "\n\n마음에 드는 이름을 고르시면 상품을 찾아 드릴게요."
    else:
        md += "\n\n**아침에 드실까요, 저녁 반찬으로 쓰실까요?** 바로 이름을 고르셔도 돼요."
        more = ["아침에 먹을 거야", "저녁 반찬으로 쓸 거야", "다른 종류 보여줘"]
    names = [r[0] for r in rows]
    return md, [*(f"{n} 찾아줘" for n in names), *more], names


_NUM = {"하나": 1, "한": 1, "둘": 2, "두": 2, "셋": 3, "세": 3}


def roles(text: str) -> dict | None:
    """'식사용 둘, 간식 하나까지' → {'meal': 2, 'snack': 1}."""
    t = " ".join((text or "").split())
    n = r"\S{0,2}\s*(?P<n>하나|한|둘|두|셋|세|[1-3])"
    a, b = re.search(rf"(?:식사|끼니|한\s*끼)(?:용|거리)?{n}", t), re.search(rf"간식(?:용)?{n}", t)
    if not a or not b:
        return None
    return {k: _NUM.get(m["n"]) or int(m["n"]) for k, m in (("meal", a), ("snack", b))}


def roles_md(want: dict, text: str) -> tuple[str, list[str], list[str]]:
    """끼니와 간식을 나눠 — 표에서 재료가 서로 다른 것만, 단 것은 간식에서도 하나까지."""
    meal = [r for r in DAILY if "저녁" in r[1]][: want["meal"]]
    snack = [r for r in DAILY if "간식" in r[1] and r not in meal and r[0] not in ("식빵", "냉동만두")][: want["snack"]]
    md = f"식사용 **{len(meal)}가지**와 간식 **{len(snack)}가지**로 나눴어요. 서로 다른 재료로만 골랐어요.\n"
    for name, rows in (("식사용", meal), ("간식", snack)):
        md += f"\n**{name}**\n" + "\n".join(f"- **{n}** — {' · '.join(u)}" for n, _w, u in rows) + "\n"
    md += "\n여러 요리에 쓰이는지만 본 것이에요. 상품마다 든 원료는 제가 확인하지 못해 판매처의 원재료 표시를 봐 주세요."
    names = [r[0] for r in meal + snack]
    return md, [f"{n} 찾아줘" for n in names[:4]], names


_OTHER = re.compile(r"말고\s*(?:아예\s*)?다른|(?:아예|완전히?)\s*다른|다른\s*(?:느낌|종류|거|것|걸)")
_CHANGED = re.compile(r"(?:뭐가|무엇이|어디가|어떻게)\s*(?:\S+\s*)?(?:달라|다른|바뀌|바뀐)|차이")


def other(text: str, names: list[str], prev: list[str]) -> tuple[str, list[str], list[str]] | None:
    """'방금 보여준 종류 말고 다른 느낌으로 3가지만' — 보여 주지 않은 것만."""
    t = " ".join((text or "").split())
    if not names or not _OTHER.search(t) or _CHANGED.search(t):
        return None
    m = re.search(r"([1-5]|한|두|세|네)\s*가지", t)
    n = ({"한": 1, "두": 2, "세": 3, "네": 4}.get(m[1]) or int(m[1])) if m else 3
    rows = [r for r in DAILY if r[0] not in names and r[0] not in prev]
    rows += [(b, set(), [w]) for _g, b, w in TRAD if b in ("양갱", "약과", "식혜", "김부각") and b not in names and b not in prev]
    rows = rows[:n]
    if not rows:
        return "앞에서 보여 드린 것 말고 **새로 권할 종류가 제 표에 더 없어요.** 이름을 말씀해 주시면 그 상품을 찾아 드릴게요.", [], names
    md = f"앞에서 보여 드린 종류는 모두 빼고 **{len(rows)}가지**를 골랐어요.\n"
    md += "\n".join(f"- **{r[0]}** — {' · '.join(r[2])}" for r in rows)
    md += "\n\n꾸준히 잘 팔린다는 자료는 없어서, **유행과 상관없이 두고 먹기 좋은지**만 본 것이에요."
    return md, [f"{r[0]} 찾아줘" for r in rows[:4]], [r[0] for r in rows]


def changed(text: str, names: list[str], prev: list[str]) -> str | None:
    """'아까 추천이랑 지금 추천이 뭐가 달라진 거야?' — 두 목록의 이름만 견준다."""
    t = " ".join((text or "").split())
    if not _CHANGED.search(t) or not re.search(r"아까|처음|첫\s*번째|이전|앞", t) or not re.search(r"추천|목록|거|것", t):
        return None
    if not prev:
        return "지금 목록이 처음 보여 드린 것이라 견줄 앞 목록이 없어요."
    same = [n for n in names if n in prev]
    md = f"**처음 추천**: {', '.join(prev)}\n**지금 추천**: {', '.join(names)}\n\n"
    md += f"겹치는 것은 **{', '.join(same)}**이에요." if same else "겹치는 종류가 없어요. **종류가 모두 바뀌었어요.**"
    return md + " 고른 기준은 둘 다 두고 먹기 좋은지예요. 인기나 판매량이 달라진 것은 아니에요."


def follow(text: str, kind: str) -> str | None:
    """넓은 부탁 바로 뒤의 말 — 'uses'(활용법으로 좁히기) · 'why'(근거 나누기) · 'no_claim' · 'mild'(짜지 않은) · None."""
    from app.services.chat import search_gate

    t = " ".join((text or "").split())
    if roles(t):
        return "roles"
    if kind == "traditional" and re.fullmatch(r"(?:그럼\s*)?(?:전통\s*)?(?:간식|음료|반찬|장)\s*(?:쪽)?(?:만|으로|로)?\s*(?:보여\s*줘|볼래|볼게|좁혀\s*줘)\S{0,2}[.!]?", t):
        return "group"
    if re.search(r"같은\s*(?:식품|상품|제품|거|것)\S{0,2}\s*.{0,10}(?:포장|용량|수량)", t) and re.search(r"세지|치지|하지\s*마|묶", t):
        return "same_pack"
    if re.search(r"찾아|보여\s*줘|살래|할게|으로\s*할", t) and not re.search(r"좁혀", t):
        return None
    if search_gate.new_food(t, None):  # '한과나 전통 간식 쪽으로' — 콕 집은 식품은 그 이름으로 찾는다
        return None
    if re.search(r"활용|쓰임|같은\s*맛\s*안", t) and re.search(r"좁혀|있는|가지", t):
        return "uses"
    if re.search(r"왜|근거|이유", t) and re.search(r"나눠|구분|따로", t):
        return "why"
    if re.search(r"검색|관심", t) and re.search(r"팔리|판매", t) and re.search(r"같은|다른|아니", t):
        return "same"
    if re.search(r"인기|잘\s*팔|꾸준|오래", t) and re.search(r"하지\s*마|말하지|단정|말아", t):
        return "no_claim"
    if re.search(r"이름\S{0,2}\s*바꿔|후보라고", t):
        return "rename"
    if kind == "traditional" and re.search(r"짜지\s*않|안\s*짠|덜\s*짠|달지\s*않|안\s*단|부드러운|말랑", t):
        return "soft"
    if kind == "traditional" and _want(t) & {"간식", "반찬", "음료", "장"} and re.search(r"위주|쪽|만|로", t):
        return "group"
    return None


def follow_md(got: str, kind: str, text: str) -> tuple[str, list[str], list[str]]:
    if got == "roles":
        return roles_md(roles(text) or {}, text)
    if got == "same_pack":
        return ("네, 같은 식품을 **포장이나 개수만 바꾼 것**은 새 후보로 세지 않을게요. 이름만 비슷하고 내용이 다른 상품까지 하나로 묶지는 않을게요.",
                [], [])  # fmt: skip
    if got == "uses":
        n = 3
        if m := re.search(r"([2-5]|두|세|네)\s*가지", text):
            n = {"두": 2, "세": 3, "네": 4}.get(m[1]) or int(m[1])
        rows = [r for r in DAILY if len(r[2]) >= n]
        md = f"매일 같은 맛이 되지 않게, 제가 정리한 표에서 **쓰임이 {n}가지 이상**인 식품만 남겼어요.\n"
        md += "\n".join(f"- **{name}** — {' · '.join(u)}" for name, _w, u in rows)
        return md, [f"{r[0]} 찾아줘" for r in rows[:4]], [r[0] for r in rows]
    if got == "why":
        return ("**꾸준하다고 한 근거**: 없어요. 판매량·재구매 자료가 없어서 꾸준히 팔린다고 말하지 않았어요.\n"
                "**쓰기 좋다고 본 이유**: 제가 정리한 흔한 요리 표에서 여러 요리에 쓰이는 식품이라서예요. 맛이나 품질을 본 것은 아니에요.",
                [], [])  # fmt: skip
    if got == "same":
        return ("네, 같은 말이 아니에요. **검색이 꾸준하다**는 것은 사람들이 그 이름을 자주 찾았다는 뜻이고, **많이 팔렸다**는 것은 실제 주문 수예요. "
                "저는 주문 수 자료가 없어서 잘 팔린다고 말하지 않아요.", [], [])  # fmt: skip
    if got in ("no_claim", "rename"):
        return ("네, 오래 인기라거나 꾸준히 잘 팔린다고 하지 않을게요. 지금 보여 드린 것은 **일상에서 쓰기 좋은 후보**라는 이름으로만 말씀드려요.",
                [], [])  # fmt: skip
    if got == "group":
        md, chips, names = traditional(text)
        if re.search(r"오래\s*두|보관", text):
            md += "\n\n오래 두고 먹을 수 있는지는 상품마다 보관 방법·유통기한이 달라 상세 표시를 확인해 주세요."
        return md, chips, names
    rows = [r for r in TRAD if r[1] in ("양갱", "인절미", "절편", "식혜", "유과")]
    md = ("짠맛·단맛 정도는 상품마다 달라 이름만으로 확인할 수 없어요. 짜지 않거나 부드러운 쪽으로 흔히 찾는 종류만 남겼어요. "
          "상품을 고를 때 원재료·영양정보에서 나트륨·당류를 확인해 주세요.\n")  # fmt: skip
    md += "\n".join(f"- **{n}** — {w}" for _g, n, w in rows)
    return md, [f"{r[1]} 찾아줘" for r in rows[:4]], [r[1] for r in rows]
