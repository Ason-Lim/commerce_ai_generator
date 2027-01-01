"""레시피를 연 뒤 짧게 이어지는 말을 앞 이야기에 잇는다 (2026-12-26 사용자 '연속 대화도 시험해 주세요').

실제 AI 로 재니 끊기던 말 (밀푀유나베·수제비·파스타·스테이크·김치)
- '네 명이야' → 음식 이름으로 읽었다 · '둘은 조금 먹어' → 4 - 2 = 2명으로 셈했다
- '버섯은 있어' → '팽이는 없고 표고만 있어' → 못 알아들었다
- '역시 밀키트 살래' · '밀푀유나베라고 했잖아' → 못 알아들었다

나눈 일 (읽기만 한다. 기록·분량 계산은 레시피 쪽이 하던 대로)
- people: 먹는 사람 수 + 이어진 재료 말 · light: 적게(많이) 먹는 사람
- stock / plan: 재료마다 있고 없음. 넓은 말('버섯')은 종류를 모른다고 밝히고, '표고만'이면 같은 종류의 나머지는 없음
- broth: 레시피에 든 육수 내는 법 · buy_again: 사 먹기로 돌아가기 · insisted: 앞서 말한 음식을 다시 짚는 말
음식 이름으로 가르는 코드는 없다. AI 호출 없음.
"""

from __future__ import annotations

import math
import re

_N = {"혼자": 1, "하나": 1, "둘": 2, "셋": 3, "넷": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8}
_N |= {"한": 1, "두": 2, "세": 3, "네": 4}
_COUNT = r"(?:(?P<a>혼자|하나|둘|셋|넷|다섯|여섯)|(?P<b>한|두|세|네|다섯|여섯|일곱|여덟|\d{1,3})\s*(?:명|사람|식구|인\s*가족|인분)|(?P<c>한|두|세|네|다섯|여섯)\s*분)"
_LEAD = r"^(?:(?:아|음|네|응|그럼|근데|그런데|그리고|참|그중에?|우리는?|저희는?|가족은?|가족이|성인|어른|총|모두|전부|다\s*해서|합쳐서)\s*,?\s*)*"
_PEOPLE = re.compile(
    _LEAD + _COUNT + r"(?:이서|이야|이에요|예요|이요|요|이고요?|이거든요?|인데요?|이|가)?"
    r"(?:\s*(?:같이\s*|함께\s*)?(?:먹|드실|드시)\S*(?:\s*(?:거야|거예요|거에요|건데|거고|예정이에요))?)?(?:[\s,.!~]+(?P<rest>.+)|[\s,.!~]*)$"
)
_LIGHT = re.compile(
    _LEAD + r"(?:(?:아이|애|애들|아이들|부모님)\s*)?" + _COUNT + r"(?:은|는|이|가)?\s*"
    r"(?:(?:아이|애|아기|유아|초등학생|어린이)\S{0,3}\s*)?(?P<how>조금|적게|덜|반만|반쯤|소식|양이\s*적|많이|잘)\S{0,2}\s*(?:먹|드|해|하)?\S{0,5}[.!~\s]*$"
)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def _n(m: re.Match) -> int:
    w = m["a"] or m["b"] or m["c"]
    return _N.get(w) or int(w)


def people(text: str | None) -> tuple[int, str] | None:
    """'네 명이야' → (4, '') · '성인 넷이고 버섯은 집에 있어' → (4, '버섯은 집에 있어'). 뒤에 다른 부탁이 붙으면 None."""
    from app.services.recipe_chat import servings as sv

    if len(t := sv.digits(_t(text))) > 60 or not (m := _PEOPLE.match(t)):
        return None
    rest = (m["rest"] or "").strip()
    return (_n(m), rest) if 1 <= _n(m) <= sv.MAX_SERVINGS and (not rest or stock(rest)) else None


_PIECES = re.compile(r"^(?:(?:그럼|그러면|이거|이걸|그걸|집에서)\s*)*(\d{1,3})\s*개\s*(?:를|은|는|로|분량)?\s*(?:만드는|만들)\s*.{0,14}$")


def pieces(text: str | None) -> int | None:
    """'30개 만드는 방법' → 30. 음식 이름이 든 말('쿠키 30개 만드는 법')은 레시피 길이 받는다."""
    m = _PIECES.match(_t(text))
    return int(m[1]) if m and re.search(r"방법|만드는\s*법|순서|레시피|만들래|만들려|만들고\s*싶", _t(text)) and 1 <= int(m[1]) <= 100 else None


def light(text: str | None) -> tuple[int, bool] | None:
    """'둘은 조금 먹어' → (2, 적게). 많이 먹는다면 (2, 많이)."""
    if len(t := _t(text)) > 40 or not (m := _LIGHT.match(t)):
        return None
    return _n(m), m["how"] in ("많이", "잘")


def light_md(n: int, more: bool, now: int) -> tuple[str, int | None]:
    """조금(많이) 드시는 분을 반 그릇 차이로 본 제안. 4인분과 같다고도, 정확한 양이라고도 하지 않는다."""
    who = f"{now}명 중 {n}명이" if n < now else "모두"
    want = max(1, math.ceil(now + (n if more else -n) / 2))
    how = "반 그릇쯤 더 드신다고" if more else "반 그릇쯤 드신다고"
    base = f"{who} {'많이' if more else '조금'} 드시는군요. "
    if want == now:
        return (
            base
            + f"{how} 보면 지금 **{now}인분** 그대로가 알맞아요. 얼마나 드시는지는 제 짐작이니 달라지면 알려 주세요.",
            None,
        )
    return (
        base + f"{how} 보면 **{want}인분** 정도가 알맞아요. 얼마나 드시는지는 제 짐작이라 "
        f"레시피는 아직 {now}인분 그대로 두었어요.",
        want,
    )


# ── 집에 있는 재료 ──
_CLAUSE = re.compile(
    r"(?P<w>[가-힣][가-힣 ,]{0,24}?)\s*(?P<j>은|는|이|가|도|만)?\s+(?:(?:집에|냉장고에|지금|이미|다|둘\s*다|조금)\s*)*"
    r"(?P<v>있|없)(?P<e>고요?|어요?|는데요?|지만|네요?|습니다|음|거든요?|으니까?)(?=[\s,.!~]|$)[\s,.!~]*"
)
# '생크림은 백오십 미리 남아 있어요'·'우유가 조금 남아 있어' — 양을 말한 문장은 남은 양을 적는 길이 받는다 (2026-12-26)
_MEASURED = re.compile(
    r"[가-힣](?:은|는|을|를)\s|(?:^|\s)(?:남아|남은|남겨|조금|약간|많이|넉넉히|충분히|거의|얼마|반|절반)(?=\s|$)|"
    r"\s(?:[한두세네반])?(?:미리|밀리|밀리리터|리터|그램|그람|킬로|키로|큰술|작은술|스푼|숟가락|컵|봉지|팩|병|통|캔|마리|포기|개|장|쪽|줌|모|알|대|단)(?:\s*(?:정도|쯤|가량|남아|남은|만큼))?$"
)
_BEFORE = re.compile(r"^(?:(?:집에|냉장고에|근데|그런데|그리고|아|음|참)\s*,?\s+)+")
_AND = re.compile(r"\s*,\s*|(?<=[가-힣]{2})(?:이랑|하고|와|과)\s+|(?<=[가-힣]{2})랑\s+")
_KINDS = {
    "버섯": re.compile(r"버섯$|^(?:팽이|표고|느타리|새송이|양송이|목이|만가닥)$"),
    "고기": re.compile(r"고기$|^(?:삼겹살|목살|등심|안심|차돌박이|우삼겹|한우|한돈)$"),
    "치즈": re.compile(r"치즈$"),
}


def stock(text: str | None) -> list[tuple[str, bool, bool]] | None:
    """[(재료, 있나, '만'을 붙였나)] — 문장이 모두 있다·없다로만 이어질 때."""
    t, out, at = _BEFORE.sub("", _t(text)), [], 0
    if not 3 <= len(t) <= 60:
        return None
    while at < len(t):
        if not (m := _CLAUSE.match(t, at)):
            return None
        if _MEASURED.search(m["w"]):
            return None
        out += [(w.strip(), m["v"] == "있", m["j"] == "만") for w in _AND.split(m["w"]) if w.strip()]
        at = m.end()
    return out or None


_EXTRA = re.compile(
    r"^(?:(?:집에|냉장고에|그리고|참|아)\s+)*(?P<w>[가-힣]{1,8}(?: [가-힣]{2,8})??)(?:이|가|은|는|도)?\s+(?P<n>[가-힣\d][가-힣\d.\s]{0,8}?\s*[a-zA-Z가-힣]{1,4})"
    r"\s*(?:정도|쯤|가량)?\s*(?:있|남았|남아\s*있)(?:어|어요|습니다|는데|는데요|네|네요)?[\s.!~]*$"
)


def extra(text: str | None, names: list[str], food) -> tuple[str, str] | None:
    """'버터 50g 있어요' — 지금 레시피에 없는 재료와 양이면 (버터, 50g). 레시피에 있는 재료면 None."""
    from app.services.recipe_chat import parsing

    if not (m := _EXTRA.match(_t(text))) or not (found := parsing.stock_amounts(m["n"])):
        return None
    word = re.sub(r"(?<=[가-힣]{2})(?:은|는|이|가|도)$", "", m["w"])
    if any(_fits(word, n) or word in n for n in names) or not food(word):
        return None
    return word, found[0][2]


def extra_md(word: str, amount: str, title: str) -> str:
    return (
        f"**{word} {amount}** 있으시군요. {_j(word, '은/는')} 이 **{title}** 레시피의 재료에는 없어서 재료 기록에는 적지 않았어요. "
        f"꼭 넣지 않아도 되는 재료예요. 넣어 보고 싶으시면 어울리는지 물어봐 주세요."
    )


def _core(name: str) -> str:
    return re.sub(r"\([^)]*\)", "", name).strip()


def _fits(word: str, name: str) -> bool:
    c = _core(name)
    if len(word) < 2:
        return c == word
    return (
        c == word
        or c.replace(" ", "") == word.replace(" ", "")
        or c.endswith(word)
        or c.startswith(word + " ")
        or c == word + "버섯"
        or (len(c) >= 2 and word.endswith(c))
    )


def _kind(name: str) -> str | None:
    last = _core(name).split()[-1:] or [""]
    return next((k for k, rx in _KINDS.items() if rx.search(last[0]) or rx.search(_core(name))), None)


def _j(word: str, pair: str) -> str:
    a, b = pair.split("/")
    return word + (a if "가" <= word[-1] <= "힣" and (ord(word[-1]) - 0xAC00) % 28 else b)


def plan(got: list[tuple[str, bool, bool]], names: list[str], food) -> dict | None:
    """{'put': [(재료 이름, 있나)], 'say': [안내], 'chips': []}. 레시피가 하던 대로면 되는 말('깻잎은 없어요')은 None."""
    put: dict[str, bool] = {}
    say, chips, swap = [], [], None
    for word, have, only in got:
        hits = [n for n in names if _fits(word, n)]
        if word in _KINDS:
            hits = [n for n in names if _kind(n) == word]
            if have and len(hits) > 1:
                say.append(
                    f"{_j(word, '이/가')} 집에 있으시군요. 이 레시피에는 **{'·'.join(hits)}**{'이' if _j(hits[-1], '이/가')[-1] == '이' else '가'} 들어가요. "
                    "어떤 것이 있는지 알려 주시면 종류별로 적어 둘게요. 양은 아직 모르는 것으로 둘게요."
                )
                chips += [f"{hits[0]}만 있어", f"{' '.join(_j(h, '이랑/랑') for h in hits[:-1])} {hits[-1]} 있어"]
                continue
            if have and hits:
                say.append(
                    f"종류는 말씀하지 않으셔서 레시피에 있는 {_j(hits[0], '으로/로')} 적었어요. 다른 {_j(word, '이라/라')}면 알려 주세요."
                )
        elif len(hits) > 1 and hits[0] != word:
            return None  # 버터가 둘인 레시피 — 어느 것인지 묻는 길이 따로 있다
        if not hits:
            if len(word) < 2 or not (food(word) or _kind(word)):
                return None
            kin = [n for n in names if _kind(word) and _kind(n) == _kind(word)]
            if have and only and kin and _kind(word) == "버섯":  # 버섯끼리는 바꿔 써도 되니 자리를 바꿔 둔다
                new = word if word.endswith("버섯") else word + "버섯"
                put |= {n: False for n in kin[1:] if n not in put}
                swap = (kin[0], new)
                say.append(
                    f"레시피의 {_j(kin[0], '을/를')} **{new}**으로 바꿔 두었어요. 양은 비슷하게 넣으시면 돼요. 버섯마다 향과 익는 시간은 조금 달라요."
                )
            elif have and kin:
                say.append(f"{_j(word, '은/는')} 레시피의 **{'·'.join(kin)}** 자리에 쓰실 수 있는지 봐 드릴게요.")
                chips.append(f"{kin[0]} 대신 {word} 넣어도 돼?")
                if only:
                    put |= {n: False for n in kin if n not in put}
            elif have:
                say.append(f"{_j(word, '은/는')} 이 레시피의 재료표에 없어요. 넣고 싶으시면 어울리는지 봐 드릴게요.")
                chips.append(f"{word} 넣어도 돼?")
            else:
                say.append(f"{_j(word, '은/는')} 이 레시피에 들어가지 않아서 없어도 그대로 만드실 수 있어요.")
            continue
        for n in hits:
            put[n] = have
        if only and have and (k := _kind(hits[0])):
            put |= {n: False for n in names if _kind(n) == k and n not in put}
    if swap:
        put[swap[0]] = True  # 자리를 바꾼 재료는 집에 있다 ('팽이는 없고 표고만 있어'의 팽이 자리)
    plain = len(got) == 1 and len(put) == 1 and not say  # 재료 하나만 말했다 — 레시피가 하던 답 그대로
    if plain and not got[0][1]:
        return None
    return {"put": list(put.items()), "say": say, "chips": chips, "plain": plain, "swap": swap} if put or say else None


# ── 하던 일을 바꾸거나 바로잡는 말 ──
_HM = r"^(?:(?:아니|음|아|그냥|역시|에이|차라리|아무래도|그럼|그러면|이번엔|귀찮아|귀찮은데|귀찮다|어렵네|어려워|힘들어|힘들겠다|안\s*되겠다|생각해\s*보니)[\s,.]*)*"
_BUY = re.compile(
    _HM + r"(?:(?P<kit>밀키트|완제품|간편식|완성품|파는\s*거)(?:으로|로|를|을|나)?\s*"
    r"(?:사\s*먹|사서\s*먹|살|사고|사야|할|주문|구매|먹을|찾아|추천|볼|보여|낫|나을)\S*(?:\s*(?:해\s*)?(?:줘|주세요|싶\S*|겠\S*|래요?))?"
    r"|사\s*먹을\S*|(?:사는|사\s*먹는)\s*(?:게|편이|쪽이|거로|걸로)\s*(?:더\s*)?(?:낫|나을|좋|편하|할)\S*(?:\s*(?:것\s*)?같\S*)?)[.!~\s]*$"
)
_INSIST = re.compile(
    r"^(?:(?:아니|아이참|아|참)[\s,.]*)*(?P<x>[가-힣]{2,10}?)(?:이)?(?:라고|라니까|라구|라\s*했)(?:요|\s*(?:했|말했|얘기했|이야기했|말씀드렸)\S*|\s*몇\s*번\S*.*)?[.!?~\s]*$"
)


def buy_again(text: str | None) -> str | None:
    """'역시 밀키트 살래' → '밀키트' · '그냥 사 먹을래' → ''. 아니면 None."""
    m = _BUY.match(_t(text)) if len(_t(text)) <= 40 else None
    return None if m is None else re.sub(r"파는\s*거", "", m["kit"] or "")


def insisted(text: str | None) -> str | None:
    """'밀푀유나베라고 했잖아' → '밀푀유나베'."""
    m = _INSIST.match(_t(text)) if len(_t(text)) <= 40 else None
    if not m:
        return None
    x = m["x"]  # '라볶이라니까'를 '라볶'으로 자르지 않는다
    return x + "이" if re.search(r"(?:볶|구|말|오|둥)$", x) and x + "이라" in _t(text) else x


# ── 레시피에 든 육수를 묻는 말 ──
# 양과 시간은 요리 자료로 확인한 범위: 다시마·가쓰오부시(Asia Society, 일본무역진흥기구 JETRO), 멸치·다시마(한국 요리 책) — 2026-12-26
_BROTH = re.compile(
    r"^(?:(?:그럼|그런데|근데|그|이)\s+)*(?:(?P<dish>[가-힣 ]{2,12}?)\s+)?(?:육수|국물|밑국물)\s*(?:은|는|를|을|도)?\s*"
    r"(?:어떻게\s*(?:만들|내|우려|해)|만드는|내는|우리는|비법|비결|레시피|뭘로|무엇으로|뭐로|직접\s*(?:만들|내)).{0,20}$"
)
_JAPAN = re.compile(r"나베|샤브|스키야키|오뎅|우동")


def broth(text: str | None, title: str) -> bool:
    """'육수는 어떻게 만들어?' — 지금 연 레시피의 육수. 다른 요리 이름을 붙였으면 아니다."""
    m = _BROTH.match(_t(text)) if len(_t(text)) <= 40 else None
    flat = title.replace(" ", "")
    return bool(m) and (not m["dish"] or m["dish"].replace(" ", "") in flat or flat in m["dish"].replace(" ", ""))


def broth_md(title: str, amount: str | None) -> str:
    lead = f"**{title}**에 들어가는 육수는 **{amount}**예요. " if amount else f"**{title}**에 쓰는 육수예요. "
    if _JAPAN.search(title):
        how = (
            "다시마와 가쓰오부시로 맑게 내면 잘 어울려요.\n\n**물 1L 기준**: 다시마 10×10cm 1장, 가쓰오부시 20g\n"
            "1. 찬물에 다시마를 넣고 약한 불로 천천히 데워요. 시간이 있으면 20~30분 먼저 불려도 좋아요.\n"
            "2. 끓기 직전에 다시마를 건져요.\n"
            "3. 한 번 끓으면 불을 끄고 가쓰오부시를 넣어 2분쯤 우려요.\n"
            "4. 체에 걸러요. 간은 재료가 다 익은 뒤에 맞추세요."
        )
    else:
        how = (
            "멸치와 다시마로 내면 두루 어울려요.\n\n**물 1L 기준**: 국물용 멸치 20g(15마리쯤), 다시마 손바닥 반만 한 것 1장\n"
            "1. 멸치는 머리와 내장을 떼고, 물에 다시마와 함께 10분쯤 담가요.\n"
            "2. 중불에 올려 작은 거품이 올라오면 다시마를 먼저 건져요.\n"
            "3. 멸치만 5~10분 더 끓이고 건져요. 오래 끓이면 쓴맛이 날 수 있어요."
        )
    return lead + how + "\n\n시판 육수를 쓰셔도 돼요. 간이 되어 있으면 간장과 소금을 줄이세요."
