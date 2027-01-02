"""말만 다르고 같은 것을 묻는 말인지 (2027-01-03 사용자 '로메인 손질하는 순서, 로메인 손질법이 같은 답변이 나와요').

글자로만 견주어 '손질하는 순서'와 '손질법'을 다른 물음으로 보고 함께 권했다. 여기서는 물음을 셋으로 나눠 견준다.
- 갈래(kind): 하는 법(법·방법·순서·요령·'어떻게') · 차이 · 종류
- 하는 일(act): 손질(씻기·다듬기) · 보관 · 고르기 · 굽기 ... 표에 없는 일은 낱말 그대로
- 대상(what): 남은 낱말. 식품 이름으로 가르는 코드는 없다.
확실하지 않으면 다른 물음으로 본다 — 권할 것을 잘못 없애는 것보다 낫다.
"""

from __future__ import annotations

import re
from typing import NamedTuple


class Aim(NamedTuple):
    kind: str
    act: str
    what: frozenset[str]


_ACTS = {
    "손질": r"손질|씻|세척|다듬|헹구|헹궈",
    "보관": r"보관|저장",
    "고르기": r"고르|고를|골라|선택",
    "굽기": r"굽|구워|구우|구울|구이",
    "끓이기": r"끓이|끓여|끓일",
    "삶기": r"삶",
    "데치기": r"데치|데쳐",
    "볶기": r"볶는|볶을|볶아",
    "찌기": r"찌는|쪄|찔",
    "튀기기": r"튀기|튀겨",
    "넣기": r"넣|쌓|올리|올려",
    "먹기": r"먹|즐기",
    "쓰기": r"쓰는|써(?!는|기)|활용|사용",
    "만들기": r"만드|만들",
    "녹이기": r"녹이|녹여|해동",
    "썰기": r"썰|써는|자르|잘라",
    "없애기": r"없애|제거|줄이|줄여|잡는|잡아|빼|막는|막아|벗기|벗겨|까는|닦",
}
_ACT = {k: re.compile(rf"^(?:{v})") for k, v in _ACTS.items()}
_GLUED = re.compile(r"^(?P<what>[가-힣]{2,}?)(?P<act>손질|세척|보관|구이)$")  # '고등어구이 순서'
# '고등어 비늘 제거법'은 고등어 손질의 한 부분이다 — 손질을 알려 준 뒤에는 같은 답이 된다
_PART = re.compile(r"^(?:비늘|내장|지느러미|껍질|껍데기|밑동|꼭지|뿌리|심지|씨|흙)$")
# 꾸미는 말이 하나 더 붙어도 답이 같은 일 — '샌드위치 로메인 손질법'과 '로메인 손질법'. 만들기는 '버터'와 '가향 버터'가 다르다
_LOOSE = {"손질", "보관", "고르기", "썰기"}
_APART = re.compile(r"냉동|냉장|실온|상온|얼려|얼린|말려|말린|건조|남은|익힌|삶은|생으로")

_TAIL = re.compile(
    r"\s*(?:(?:좀|더|도|자세히|다시)\s*)*(?:(?:알려|설명해|가르쳐|말해|보여)\s*(?:줘|주세요|줄래|주실래|주라|달라|봐)\S*|알려|궁금\S*|부탁\S*|(?:이|가)?\s*(?:뭐|무엇|어떻게\s*(?:돼|되))\S*)?\s*[.!?~]*$"
)
_HOW_END = re.compile(r"(?P<head>.*?)(?:하는|하기)?\s*(?:방법|법|순서|요령|비법)(?:을|를|이|은|도|좀)?$")
_KIND_END = re.compile(r"(?P<head>.*?)\s*(?P<k>차이|종류)(?:점|들)?(?:을|를|이|가|은|는|도)?$")
_HOW_ASK = re.compile(r"(?<![가-힣])(?:어떻게|어케)(?![가-힣])")
_JUNK = re.compile(
    r"^(?:그럼|그러면|그리고|근데|그런데|혹시|아|음|네|좀|잘|더|제대로|올바르게|올바른|깨끗하게|깨끗이|맛있게|쉽게|쉬운|간단히|간단하게|간단한|신선하게|싱싱하게|오래|기본|좋은|집에서|이거|이건|그거|그건|이걸|그걸|것|거"
    r"|(?:해|하|되|돼)(?:는|면|야|요|나요|나|지|죠|세요|줘|주세요|고|)|하는|해야|되나요)$"
)
# 이름에 붙는 큰 갈래 — '로메인 상추'와 '로메인'은 같다. 그것뿐이면 남겨 둔다
_CLASS = re.compile(r"^(?:상추|야채|채소|생선|버섯|고기|과일|치즈|해산물)$")


def _how(act: str, words: list[str]) -> Aim:
    words = [w for w in words if not _ACT[act].match(w)]  # '고등어 구이 굽는 법'
    rest = [w for w in words if not _PART.match(re.sub(r"(?:을|를)$", "", w))]
    return (
        Aim("법", "손질", _plain(rest))
        if act == "없애기" and rest and len(rest) < len(words)
        else Aim("법", act, _plain(words))
    )


def _plain(words: list[str], whole: bool = False) -> frozenset[str]:
    got = [re.sub(r"(?<=[가-힣]{2})(?:을|를|의|은|는|이랑|랑|하고|과|와)$", "", w) for w in words if not _JUNK.match(w)]
    return frozenset(got if whole else [w for w in got if not _CLASS.match(w)] or got)


def aim(text: str | None) -> Aim | None:
    """'로메인 손질하는 순서 알려줘' → (하는 법, 손질, {로메인}). 이런 꼴의 물음이 아니면 None."""
    t = _TAIL.sub("", " ".join(re.sub(r"[^가-힣A-Za-z0-9 ]", " ", text or "").split()))
    if m := _KIND_END.match(t):
        return Aim(m["k"], "", _plain(m["head"].split(), whole=m["k"] == "차이"))
    if m := _HOW_END.match(t):
        words = m["head"].split()
    elif _HOW_ASK.search(t):
        words = _HOW_ASK.sub(" ", t).split()
    else:
        return None
    words = [w for w in words if not _JUNK.match(w)]
    for i in range(len(words) - 1, -1, -1):  # 하는 일은 끝에 가깝다 — '비린내 없애고 굽는 법'은 굽기
        if act := next((k for k, rx in _ACT.items() if rx.match(words[i])), None):
            return _how(act, words[:i] + words[i + 1 :])
        if g := _GLUED.match(words[i]):
            act = next(k for k, rx in _ACT.items() if rx.match(g["act"]))
            return _how(act, [*words[:i], g["what"], *words[i + 1 :]])
    if words and re.search(r"(?:는|은)$", words[-1]) and len(words) > 1:  # 표에 없는 일 — '김밥 마는 법'
        return Aim("법", words[-1], _plain(words[:-1]))
    return Aim("법", "", _plain(words))


def same(a: str | None, b: str | None) -> bool:
    """두 물음의 답이 같아질 물음인지."""
    x, y = aim(a), aim(b)
    if x is None or y is None or x.kind != y.kind:
        return False
    if x.what == y.what:  # '샌드위치 순서'처럼 하는 일을 말하지 않았으면 만들기·넣기로 읽는다
        return x.act == y.act or ("" in (x.act, y.act) and {x.act, y.act} <= {"", "만들기", "넣기"})
    return (
        x.act == y.act
        and x.act in _LOOSE
        and (x.what <= y.what or y.what <= x.what)
        and not any(_APART.search(w) for w in x.what ^ y.what)
    )


def distinct(asks: list[str], before: list[str] | None = None) -> list[str]:
    """앞의 것이나 이미 물은 것(before)과 같은 물음을 뺀 목록."""
    out: list[str] = []
    for n in asks:
        if not any(same(n, o) for o in [*(before or []), *out]):
            out.append(n)
    return out
