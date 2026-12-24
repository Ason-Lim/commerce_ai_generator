"""찾던 식품을 기억하고, 피하겠다는 식품은 찾지 않는다 (2026-12-23 새 문장 125차례 측정).

측정에서 두 가지가 되풀이됐다.
- '견과류는 싫고'에 견과류를, '떡은 말고'에 떡을 찾았다 — 피하려는 이름이 문장에서 하나뿐인 식품 이름이라서다.
- '단백질 간식 찾아줘' 다음의 '만 원 안쪽으로'에 무엇을 찾는지 다시 물었다 — 찾던 식품은 상품을 보여 줬을 때만 남았다.

그래서 찾은 식품과 말한 취향을 상품이 없었을 때도 적어 두고(state['want_food']), 이름 없이 조건만 더한 말은 그 식품으로 잇는다.
피할 이름은 기존 '빼기'(buy_conds.out)에 넘긴다. 상품명으로만 거르며 원재료는 판매처에서 확인하도록 알린다. AI 호출 없음.
"""

from __future__ import annotations

import re

from app.services.commerce import made_out

# 피하겠다는 말. '없는'은 넣지 않는다 — '설탕 없는 요거트'는 그대로 찾는 편이 낫다
_AVOID = re.compile(
    r"싫|별로|질색|극혐|말고|제외|빼(?!빼로)|패스|아웃|치아라|치워|왜\s*(?:자꾸\s*)?나와|(?:안|못)\s*먹|턱\S*\s*아파"
)
_NOT_AVOID = re.compile(
    r"(?:싫|별로)\S*\s*(?:건|것은|게|거는)?\s*(?:아[니닌]|않)|(?:안|못)\s*먹\S*\s*(?:건|게)\s*아[니닌]"
)
_GENERIC = ("간식", "과자", "안주", "디저트", "간편식", "밀키트", "음료", "선물세트", "반찬")
_BUDGET = re.compile(r"(?:\d|[일이삼사오육칠팔구십백천만]+\s*(?:오)?천?)\s*(?:만|천)?\s*\d*\s*(?:천|백)?\s*원")
_TASTY = re.compile(r"^(?:맵|매운|매콤|짜|짠|달|단|느끼|기름)")
_ASK = re.compile(r"왜|이유|얼마|어때|뭐야|뭔가요|무엇|차이|방법|어떻게|레시피|만드는|비교|정리|다시\s*말|[?？]")
_NOT_NAME = {
    "너무",
    "크게",
    "아무",
    "선물",
    "배달",
    "포장",
    "게",
    "건",
    "거",
    "것",
    "걸",
    "좀",
    "면",
}  # 식품 표에 걸리지만 여기서는 식품 이름이 아닌 말
_INGREDIENT = {"크림", "견과", "견과류", "유제품"}
_WITHOUT = re.compile(
    r"(?P<w>견과류|견과|땅콩|유제품|우유|치즈|크림|계란|달걀|새우|초콜릿)\S?\s*(?:없는|안\s*들어간|안\s*든|들어가지\s*않은)\s+(?=(?:간식|과자|안주|디저트|간편식|밀키트|반찬))"
)  # 넓은 종류를 찾을 때만 — '설탕 없는 요거트'는 그대로 찾는다
_FEEL_BAD = re.compile(
    r"퍽퍽|질긴|질기|딱딱|기름진|비린|비리"
)  # 상품명으로는 알 수 없는 느낌 — 적어 두고 확인하라고 알린다
_LIKED = re.compile(r".*(?:자체|좋은데|좋지만|괜찮은데|괜찮지만)")
_WISH = re.compile(r"[했았었였](?:으면|음)")  # '고소했으면'·'바삭했으면 좋겠어' — 바라는 맛이지 상품 이름이 아니다
_HERE = ("price_total_budget", "shopping", "clarify_product", "out_fixed", "want_ask", "cond_show", "cond_ask_budget", "cond_back_unknown")


def _clean(text: str | None) -> str:
    return " ".join((text or "").replace("뺴", "빼").split())


def _clauses(t: str) -> list[str]:
    """쉼표·문장 끝과 '싫고·말고·빼고' 뒤에서 나눈다."""
    t = re.sub(r"((?:찾아|보여|추천해|골라)\s?(?:줘|주세요))\s+", r"\1, ", t)
    t = re.sub(r"(이고)\s+", r"\1, ", t)
    t = re.sub(r"((?:싫|말|빼|별로(?:이|라|)|제외하)고)\s+", r"\1, ", t)
    return [c.strip() for c in re.split(r"[,.!?~…]+", t) if c.strip()]


def _names(clause: str) -> list[str]:
    """피하는 말 앞의 식품 이름 — '치즈 들어간 거 왜 나와' → 치즈."""
    from app.services.chat import out_say, taste_pref

    m = _AVOID.search(clause)
    if not m or _NOT_AVOID.search(clause):
        return []
    before = _LIKED.sub("", clause[: m.start()])  # '견과 자체는 좋은데 조각은 별로' — 견과를 피하는 말이 아니다
    got: list[str] = []
    for w in reversed(
        re.findall(r"[가-힣]+", before)
    ):  # 피하는 말에 가장 가까운 이름, 그리고 '아몬드랑 호두는'처럼 이어 말한 이름
        if got and not re.search(r"(?:이랑|랑|이나|나|하고|과|와)$", w):
            break
        bare = out_say._strip(w)
        name = (
            bare
            if bare in _INGREDIENT
            else None
            if taste_pref.read(w) or _TASTY.match(w)
            else out_say._name(re.sub(r"이고$", "", w))
        )
        if name and _sure(name):
            got.insert(0, name)
        elif got:
            break
    return list(dict.fromkeys(got))


def _sure(name: str) -> bool:
    """정말 식품 이름인가 — '늦게까지'의 '게'처럼 글자가 겹친 말은 아니다."""
    from app.services.chat import followup, out_say, search_gate

    if name in _NOT_NAME or name.endswith(("까지", "부터", "는데")):
        return False
    return name in _INGREDIENT or name in out_say._FORMS or bool(followup.family(name)) or search_gate.known_food(name)


def split(text: str | None) -> tuple[list[str], str]:
    """(피할 식품 이름, 피하는 절을 뺀 나머지 말)."""
    out: list[str] = []
    rest = []
    text = made_out.strip_cut(_clean(text))
    if (m := _WITHOUT.search(text)) and not _ASK.search(text[m.start() :]):  # '유제품 없는 간식'에 유제품을 찾았다 (2026-12-24)
        out.append(m["w"])
        text = text[: m.start()] + text[m.end() :]
    for c in _clauses(text):
        names = _names(c)
        out += names
        if not names:
            rest.append(c)
    return list(dict.fromkeys(out)), ". ".join(rest)


def named(text: str | None) -> bool:
    """찾아 달라는 식품 이름이 있는 말인가."""
    from app.services.chat import search_gate

    words = [w for w in re.findall(r"[가-힣]+", text or "") if w not in _NOT_NAME and not _TASTY.match(w)]
    return any(g in w for w in words for g in _GENERIC) or any(
        search_gate._food(w) or search_gate._JOSA.sub("", w) in search_gate._known_words() for w in words
    )


# 조건을 잇는 말에 흔한 낱말 — 이 밖의 낱말이 남으면 새 식품 이름일 수 있어 받지 않는다 ('프레첼 만 원 이하로')
_FILLER = re.compile(
    r"^(?:그\s*중|그럼|그러면|아까|앞에서|말한|같은|그\s*조건|조건|그대로|느낌|안쪽|안에|이내|이하|아래|미만|넘|까지|배송비|배송|포함|합쳐|정도|"
    r"예산|가격|쪽|위주|좀|조금|너무|강한|많은|많이|덜|안|더|다른|바꿔|골라|보여|찾아|추천|들어간|들어|왜|나와|이번|것|거|건|걸|게|만|원|괜찮|좋|있어도|돼|되|해|한|그건|이건|진짜|제일)"
)


def leftover(text: str | None) -> list[str]:
    """취향·예산·피하는 말·이음말을 뺀 뒤 남는 낱말."""
    from app.services.chat import search_gate

    t = _FEEL_BAD.sub(" ", _BUDGET.sub(" ", split(text)[1]))
    t = re.sub(r"지\s*(?:는\s*|도\s*)?않\S*", " ", t)  # '너무 달지 않은 걸로'의 '않은' (2026-12-24)
    return [
        w
        for w in re.findall(r"[가-힣A-Za-z]{2,}", t)
        if not (_FILLER.match(w) and len(w) <= 6)
        and not _TASTY.match(w)
        and not _AVOID.match(w)
        and not _any_taste(w)
        and not search_gate._meta_word(w)
    ]


def _any_taste(w: str) -> bool:
    from app.services.chat import taste_pref

    return bool(re.search(taste_pref._ANY_SAY, w))


def hits(query: str | None, out: list[str]) -> bool:
    """찾으려는 말이 피하겠다는 이름인가."""
    q = "".join((query or "").split())
    return bool(q) and any(w in q for w in out)


def conditions_only(text: str | None) -> dict | None:
    """식품 이름 없이 취향·예산·빼기만 말했나 — {'taste', 'budget', 'out', 'feel'}. 묻는 말이나 새 이름이 있으면 None."""
    from app.services.chat import taste_pref

    t = _clean(text)
    out, rest = split(t)
    if (
        not t
        or len(t) > 45
        or (_ASK.search(t) and not re.search(r"왜\s*(?:자꾸\s*)?나와", t))
        or named(rest)
        or leftover(t)
    ):
        return None
    taste = {k: v for k, v in (taste_pref.read(t) or {}).items() if k in ("want", "avoid", "strong", "weak", "prefer")}
    budget = bool(_BUDGET.search(t))
    feel = [] if taste.get("avoid") else _FEEL_BAD.findall(t) if _AVOID.search(t) else []
    return {"taste": taste, "budget": budget, "out": out, "feel": feel} if taste or budget or out or feel else None


def live(state: dict | None) -> dict | None:
    """이어 갈 찾던 식품 — 바로 앞 차례가 찾기 답일 때만. 상품을 보여 준 목록이 있으면 그 목록의 길이 받는다."""
    w = (state or {}).get("want_food") or None
    last = str((((state or {}).get("turns") or [{}])[-1] or {}).get("stage") or "")
    return w if w and w.get("food") and last in _HERE else None


def wish(text: str | None) -> bool:
    """'밍밍한 건 말고 고소했으면'처럼 식품 이름 없이 바라는 맛만 말했나."""
    got = conditions_only(text)
    return bool(got and got["taste"].get("want") and _WISH.search(text or ""))


def waiting(state: dict | None) -> dict | None:
    """바라는 맛을 듣고 식품을 물어본 바로 다음 차례면 그 취향."""
    w = (state or {}).get("want_food") or {}
    stages = [str((t or {}).get("stage") or "") for t in ((state or {}).get("turns") or [])[-2:]]
    asked = stages[-1:] == ["want_ask"] or stages == ["want_ask", "clarify_product"]  # 사이에 예산만 더 말한 때도
    return w["taste"] if w.get("taste") and not w.get("food") and asked else None


def just_food(text: str | None) -> bool:
    """물어본 식품에 답한 짧은 말인가 ('과자'·'과자로 찾아줘')."""
    t = _clean(text)
    return bool(t) and len(t) <= 20 and named(t) and not _ASK.search(t) and not _AVOID.search(t)


def ask_food(taste: dict) -> str:
    from app.services.chat import taste_pref

    said = "·".join(f"{taste_pref.ATTRS[k]['label']}한" for k in taste.get("want") or [])
    return f"**{said}** 쪽으로 볼게요. 어떤 식품을 찾으세요? '과자'나 '간식'처럼 종류만 말씀하셔도 돼요."


def put(state: dict, food: str, text: str) -> dict:
    """찾은 식품을 적는다. 다른 식품이면 취향은 새로 시작한다."""
    from app.services.chat import taste_pref

    old = state.get("want_food") or {}
    taste = old.get("taste") or {} if old.get("food") == food else {}
    if got := taste_pref.read(text):
        taste = taste_pref.merge(taste, got)
    return dict(
        state,
        want_food=dict(
            {"food": food, "taste": taste},
            **({"feel": old["feel"]} if taste is not None and old.get("food") == food and old.get("feel") else {}),
        ),
    )


def query(food: str, taste: dict) -> str:
    """찾을 말 — 좋아하는 맛 하나만 앞에 붙인다 (여럿을 붙이면 상품이 나오지 않는다)."""
    from app.services.chat import taste_pref

    want = [taste_pref.ATTRS[k]["label"] for k in taste.get("want") or []]
    return f"{want[-1]}한 {food}" if want and want[-1] not in food else food


def lead(
    food: str, taste: dict, lines: list[str], out: list[str], feel: list[str] | None = None, first: bool = False
) -> str:
    from app.services.chat import taste_pref

    said = [x for x in (taste_pref.label(taste), *lines) if x]
    if out and not any(w in x for x in lines for w in out):
        said.append(f"{'·'.join(out)} 빼기")
    said += [f"{w}{'' if w[-1] in '긴진린' else '한'} 것 피하기" for w in feel or []]
    head = f"말씀하신 취향으로 **{food}** 쪽을 찾아봤어요." if first else f"찾으시던 **{food}** 그대로 이어서 봤어요."
    md = f"{head}\n\n지금 조건: {' · '.join(said)}"
    return md + ("\n\n맛과 식감은 상품명에 적힌 것만 볼 수 있어요." if taste or feel else "")


def ask(out: list[str]) -> str:
    return (
        f"**{'·'.join(out)}**{_eun(out[-1])} 빼고 볼게요. 어떤 식품을 찾으세요? '바삭한 간식'처럼 맛만 말씀하셔도 돼요."
    )


def _eun(w: str) -> str:
    return "은" if (ord(w[-1]) - 0xAC00) % 28 else "는"
