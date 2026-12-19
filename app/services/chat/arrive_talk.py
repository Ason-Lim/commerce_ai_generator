"""도착·배송 질문 — 확인할 수 있는 것과 없는 것을 나누고, 조건은 그대로 이어 간다 (2026-12-18 시험 PDF '없으면 직접 사러 갈게').

시험: '오늘 저녁에 먹을 국물 음식, 데우기만' → '빨리 받고 싶지만 로켓 상품만 보라는 뜻은 아니야' → '실제 도착일을 모르면
가장 빠르다고 고르면 안 되겠네?' → '오늘 받을 수 있다고 확인된 것만 남겨줘' → '없으면 직접 사러 갈게'.
같은 로켓배송 안내를 되풀이하거나 '알아듣지 못했어요'로 답했다.

원칙 (GPT·그록 의견 반영)
- 도착 예정일은 받지 않는 자료다. '오늘 도착이 확인된 상품이 없다' ≠ '오늘 도착하는 상품이 없다' — 앞의 것만 말한다.
- 로켓배송 표시로 도착을 대신 판단하지 않는다. 손님이 화면에서 본 도착일은 '손님이 알려 준 정보'로 따로 적는다.
- 직접 사러 가겠다고 하면 온라인 추천을 멈추고, 기억한 조건으로 매장에서 볼 것만 짧게 정리한다.
- 질문에 먼저 답한다 ('맞아요'·'아니요'). 조건(혼자·큰 묶음 빼기·데우기만·오늘 저녁)은 그대로 둔다. AI 호출 없음.
"""

from __future__ import annotations

import re

_ORD = r"(?:첫|두|세|네|다섯|여섯|[1-9])\s*번\s*째|[1-9]\s*번|[①-⑨]"
_WHEN = r"오늘|내일|모레|글피|다음\s*주|\d+\s*일\s*(?:뒤|후)"

_KINDS = (
    (
        # 2026-12-19 시험 PDF: '두 번째 상품은 판매처에서 모레 온다고 하네' — 손님이 확인한 도착일을 그 상품에 적는다
        "told_item",
        re.compile(
            rf"(?:{_ORD})\S*\s*(?:상품|거|것|세트)?\S*\s*.{{0,14}}(?:{_WHEN})\s*(?:에|쯤)?\s*(?:온|와|도착|받|배송)"
        ),
    ),
    (
        "recompare",
        re.compile(
            r"남은\s*(?:걸로|것으로|거로|거|것|상품)\S*\s*(?:만\s*)?(?:으로\s*)?(?:다시\s*)?(?:비교|견줘|견주|정리)"
        ),
    ),
    (
        # '두 번째랑 네 번째 상품은 빼줘' · '그건 빼고, 브랜드가 달라도 내 조건은 유지해 줘'
        "drop",
        re.compile(
            rf"(?:{_ORD})\S*\s*(?:(?:랑|하고|와|과|,)\s*(?:{_ORD})\S*\s*)*(?:상품|거|것|세트)?\S*\s*(?:은|는)?\s*(?:빼|제외)"
            r"|^(?:그건|그거|그것|그\s*상품)\s*(?:은|는)?\s*(?:빼|제외)"
        ),
    ),
    (
        "keep_conds",
        re.compile(
            # '조건은 그대로 유지하고' — 묻는 말('가격 조건은 그대로지?')과 다른 요청이 붙은 말('브랜드는 달라도 되는데 선물 포장은 필요해')은 받지 않는다
            r"^(?:그리고\s*)?(?:내\s*)?조건\S*\s*(?:은|는)?\s*(?:그대로\s*)?(?:유지(?:해|하고|해\s*줘|해줘|하자)?|그대로\s*(?:둬|두고|해\s*줘|해줘))\s*[.!]?$"
        ),
    ),
    (
        # '도착일 확인된 게 없으면 그렇다고 알려줘' · '확인된 게 없으면 그렇다고 바로 말해줘. 억지로 추천하지 말고.'
        "confirmed_only",
        re.compile(
            r"도착\S*\s*(?:이|가)?\s*확인된\s*(?:게|것|거|상품)\S*\s*(?:없으면|만)"
            r"|확인된\s*(?:게|것|거|상품)\s*(?:이\s*)?없으면\s*(?:그렇다고|없다고|그냥)|억지로\s*추천"
        ),
    ),
    (
        "no_rocket_only",
        re.compile(
            r"로켓\S*\s*(?:상품|배송)?\S*\s*만\s*(?:보라는|보자는|고르라는)\s*(?:뜻|말|건)\S*\s*(?:은|는)?\s*아니"
        ),
    ),
    (
        "cant_rank",
        re.compile(
            r"(?:도착\S*|배송\S*)\s*(?:을|를|이|가)?\s*모르면\s*.{0,14}(?:빠르|빨리)\S*\s*.{0,10}(?:안\s*되|못|말아야|안\s*돼)"
        ),
    ),
    (
        "today_only",
        re.compile(
            r"오늘\s*(?:받을\s*수\s*있|도착(?:한다고|하는|이)?|올\s*수\s*있)\S*\s*.{0,10}(?:확인된|확실한)\s*(?:것|거|상품)\S*\s*만"
            # 그록 시나리오 B·C·E: '오늘 밤 안에 받을 수 있는 것만'·'오늘 받을 수 있는 것만 보여줘' ('확인된' 없이)
            r"|오늘\s*(?:밤\s*|저녁\s*)?(?:안에|중에|중으로|까지)?\s*(?:받을\s*수\s*있|도착할\s*수\s*있|도착하는|올\s*수\s*있|오는)\S*\s*(?:것|거|상품)\S*\s*만"
        ),
    ),
    (
        "go_store",
        re.compile(
            r"(?:직접|내가)\s*(?:사러|사서|가서|살게|사\s*올게)|(?:마트|편의점)\S*\s*(?:가서|가서\s*살|갈게|가볼게|가\s*볼게)"
        ),
    ),
    (
        "tomorrow_ok",
        re.compile(
            r"오늘\s*(?:안\s*되면|못\s*받으면|어려우면)\s*.{0,8}내일\S*\s*(?:먹어도|받아도|도)\s*(?:돼|괜찮)"
            # 그록 시나리오 D: '사실 내일 받아도 괜찮아. 급하진 않아.' (예전에는 '급하시군요'로 거꾸로 답했다)
            r"|내일\s*(?:받아도|와도|도착해도|먹어도)\s*(?:돼|괜찮|상관)|급하(?:진|지는|지)\s*않|안\s*급해"
        ),
    ),
    (
        "fast_first",
        re.compile(
            r"빠른\s*배송\S*\s*(?:위주|우선|순|먼저|부터)|(?:빨리|먼저)\s*(?:오는|받는|도착하는)\s*(?:거|것|순|상품)\S*\s*(?:위주|먼저|부터|으로|순)"
        ),
    ),
    (
        "servings",
        re.compile(
            r"^(?:\d|한|두|세)\s*인분\s*(?:정도|짜리)?\s*(?:면|이면|로|으로)?\s*(?:충분|돼|괜찮|될\s*것)\S*\s*[.!]?$"
        ),
    ),
    (
        "i_check_ship",
        re.compile(
            r"배송\S*\s*(?:은|는)?\s*(?:내가|제가)\s*(?:확인|볼)\S*\s*.{0,10}(?:음식|상품)\S*\s*만\s*(?:골라|봐|추천)"
        ),
    ),
    (
        "told_today",
        re.compile(r"(?:내|제)\s*화면\S*\s*.{0,10}(?:오늘|내일)\s*도착\S*\s*(?:이라고|으로)?\s*(?:나와|떠|돼|되어)"),
    ),
    (
        "store_what",
        re.compile(r"(?:편의점|마트|매장)\S*\s*(?:에서)?\s*(?:뭘|무엇을|뭐를|뭐)\s*(?:보면|사면|사야|고르면)"),
    ),
    ("stop", re.compile(r"^(?:됐어|됐어요|괜찮아)\S*\s*[.,]?\s*(?:내가|제가)\s*(?:알아볼게|찾아볼게|볼게)\S*$")),
)


def read(text: str) -> str | None:
    t = " ".join((text or "").split())
    if not t or len(t) > 60:
        return None
    return next((k for k, rx in _KINDS if rx.search(t)), None)


_KO_ORD = {"첫": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6}
_CIRCLE = "①②③④⑤⑥⑦⑧⑨"


def ordinals(text: str) -> list[int]:
    """'두 번째랑 네 번째' → [1, 3] (0부터)."""
    out = []
    for m in re.finditer(_ORD, text or ""):
        w = m.group(0)
        if w in _CIRCLE:
            n = _CIRCLE.index(w) + 1
        elif w[0].isdigit():
            n = int(w[0])
        else:
            n = _KO_ORD.get(re.match(r"[가-힣]+", w).group(0), 0)
        if n and n - 1 not in out:
            out.append(n - 1)
    return out


def when_of(text: str) -> str | None:
    m = re.search(_WHEN, text or "")
    return re.sub(r"\s+", " ", m.group(0)) if m else None


def _day_n(word: str | None) -> int | None:
    if not word:
        return None
    w = word.replace(" ", "")
    if w.startswith("오늘"):
        return 0
    if w.startswith("내일"):
        return 1
    if w.startswith("모레"):
        return 2
    if w.startswith("글피"):
        return 3
    if w.startswith("다음주"):
        return 7
    m = re.match(r"(\d+)일", w)
    return int(m.group(1)) if m else None


def too_late(told: str | None, deadline: str | None) -> bool:
    a, b = _day_n(told), _day_n(deadline)
    return a is not None and b is not None and a > b


_SERV = {"한": 1, "두": 2, "세": 3}


def remember(kind: str, conds: dict, text: str = "") -> dict:
    c = dict(conds or {})
    t = " ".join((text or "").split())
    if re.search(r"로켓\S*\s*(?:아니어도|아니라도|말고도|아니여도|상관\s*없)", t):
        c["rocket_only"] = False
    if kind == "servings" and (m := re.match(r"(\d|한|두|세)\s*인분", t)):
        n = int(m.group(1)) if m.group(1).isdigit() else _SERV[m.group(1)]
        c["servings"] = n
        if n <= 3:
            c["no_big"] = True
    if kind == "no_rocket_only":
        c["rocket_only"] = False
    elif kind == "today_only":
        c["arrive_today_only"] = True
    elif kind in ("tomorrow_ok", "i_check_ship"):
        c.pop("arrive_today_only", None)
        if kind == "tomorrow_ok" and c.get("deadline", "").startswith("오늘"):
            c["deadline"] = "내일"
        if kind == "i_check_ship":
            c.pop("deadline", None)
            c["ship_by_user"] = True
    elif kind == "go_store":
        c["offline"] = True
    return c


def _what(conds: dict, food: str | None) -> str:
    """기억한 조건으로 매장에서 찾을 것 한 줄."""
    bits = []
    if conds.get("servings") and not conds.get("solo"):
        bits.append(f"{conds['servings']}인분 정도의")
    elif conds.get("solo") or conds.get("no_big"):
        bits.append("혼자 먹을 작은 용량의")
    name = food or ("데워 먹는 완제품" if conds.get("heat_only") else "찾으시던 식품")
    if name in ("즉석국", "국물"):
        name = "즉석국·탕·찌개"
    elif name == "즉석찌개":
        name = "즉석 찌개"
    bits.append(name)
    out = " ".join(bits)
    if conds.get("heat_only"):
        out += ", 추가 재료 없이 데우기만 하는 제품"
    if conds.get("not_hot"):
        out += ", 맵지 않은 것"
    if conds.get("low_sodium"):
        out += ", 영양 표시에서 나트륨이 낮은 것"
    return out


def answer(kind: str, conds: dict, food: str | None, has_list: bool) -> tuple[str, bool]:
    """(답, 보던 상품 카드를 다시 보여 줄지)."""
    if kind == "no_rocket_only":
        return (
            "네, **로켓배송 여부로 제한하지 않을게요.** 중요한 건 "
            + (f"{conds['deadline']} 전에" if conds.get("deadline") else "필요한 때에 맞춰")
            + " 받을 수 있는지인데, 배송 방식 표시만 보고 더 빠르다고 고르지는 않을게요. 다른 조건은 그대로 둘게요."
        ), has_list
    if kind == "cant_rank":
        return (
            "**맞아요.** 도착 예정 정보가 없으면 어느 상품이 가장 빠른지 견줄 수 없어요. "
            "지금은 음식과 구성이 맞는지까지만 판단할 수 있어요."
        ), False
    if kind == "today_only":
        return (
            "현재 자료로는 **오늘 도착이 확인된 상품을 남길 수 없어요.** 오늘 배송되는 상품이 없다는 뜻은 아니고, "
            "제가 확인할 근거가 없다는 뜻이에요. 말씀하신 기준에 맞춰 도착일을 모르는 상품은 추천 목록에서 뺐어요. "
            + (
                f"{conds['deadline']}에 꼭 필요하시면 가까운 매장에서 사시는 쪽이 더 확실해요."
                if conds.get("deadline")
                else "꼭 오늘 필요하시면 가까운 매장에서 사시는 쪽이 더 확실해요."
            )
        ), False
    if kind == "go_store":
        return (
            "그럼 직접 사시는 쪽으로 정리할게요. 온라인 추천은 여기서 멈출게요.\n\n"
            f"**찾으실 것**: {_what(conds, food)}\n"
            "**매장에서 볼 것**: 조리법(추가 재료·해동이 필요한지)과 한 팩 분량\n\n"
            "매장 재고와 영업시간은 제가 확인하지 못해요. 가시기 전에 지도 앱에서 영업시간을 확인하시면 헛걸음을 줄일 수 있어요."
        ), False
    if kind == "tomorrow_ok":
        return (
            "그럼 **오늘 도착 조건은 풀고**, 다른 조건은 그대로 둘게요. "
            "다만 내일 도착 여부도 지금 자료로는 확인하지 못해요 — 판매처에서 주소 기준 도착 예정일을 봐 주세요."
        ), has_list
    if kind == "i_check_ship":
        return (
            "네, 도착일은 고객님이 확인하시는 것으로 두고 **음식과 구성만** 견줄게요. 다른 조건은 그대로예요."
        ), has_list
    if kind == "told_today":
        return (
            "고객님 화면에서는 오늘 도착으로 나오는군요. 제가 확인한 정보와 구분해서 **'고객님이 확인한 도착일'**로 둘게요. "
            "그 상품이 말씀하신 조건에 맞는지는 함께 볼게요 — 몇 번째 상품인지 알려 주세요."
        ), False
    if kind == "store_what":
        return (
            f"**{_what(conds, food)}**을 보시면 돼요. 제품명만 보지 말고 조리법에서 추가 재료나 해동이 필요한지 확인해 주세요. "
            "특정 매장에서 파는지는 제가 확인하지 못했어요."
        ), False
    if kind == "fast_first":
        return (
            "도착 예정 정보가 없어서 **빠른 순으로 고를 근거가 없어요.** 로켓배송 표시만 보고 더 빠르다고 고르지도 않을게요. "
            "다른 조건은 그대로 두고, 도착 예정일은 판매처에서 주소 기준으로 확인해 주세요."
        ), has_list
    if kind == "servings":
        n = conds.get("servings")
        return (
            f"네, **{n}인분 정도**로 볼게요. 큰 묶음은 빼고, 다른 조건은 그대로예요."
            + ("" if has_list else " 찾으시는 음식 이름을 말씀해 주세요.")
        ), has_list
    if kind == "stop":
        return "네, 여기서 멈출게요.", False
    return "", False
