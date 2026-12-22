"""몇 사람의 사정과 모두 몇 명인지를 나눈다 (2026-12-22 고난도 측정: '한 명이 알러지 있어서'에 4명이 1명으로 바뀌었다).

- whole(text): '한 명은 매운 걸 못 먹어'처럼 일부의 사정을 말한 절과 '나머지 셋'을 지운 글 — 모두 몇 명인지는 여기서만 읽는다.
- some(text): 그 사정들 [(몇 명, 사정)] — 손님 말을 그대로 옮긴다. 알레르기는 적지 않는다 (건강 정보).
"""

from __future__ import annotations

import re

_N = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5}
# 'N명은/이' 뒤가 먹고 모이는 말이면 모두의 수일 수 있다 — '네 명이 먹을 건데 매운 건 못 먹어'
_SOME = re.compile(
    r"(?<![가-힣\d])(?P<n>\d|한|두|세|네|다섯)\s*(?:명|사람|분)(?:만|은|이|이서|한테|에게)?(?:은|는)?\s+"
    r"(?!먹|드실|드시|드셔|모|같이|함께|있|올|오|와|더|못\s*(?:와|온|오)|안\s*(?:와|온|오)|빠|늘|줄|기준|분량|살|사는|차릴|이야)"
    r"(?P<w>[^.,!?]{0,30}?(?:싫|못\s*먹|안\s*먹|알레르기|알러지|알레지|좋아|취향|입맛|가려|가리|채식|비건|별로|덜\s|약해|원해|먹고\s*싶)[^.,!?]{0,12})"
)
_REST = re.compile(r"나머지\s*(?:\d|한|두|세|네|셋|넷|둘|하나|다섯)\s*(?:명|사람|분)?\S{0,3}")
_ALLERGY = re.compile(r"알레르기|알러지|알레지")


def whole(text: str | None) -> str:
    return _REST.sub(" ", _SOME.sub(" ", text or ""))


def some(text: str | None) -> list[dict]:
    out = []
    for m in _SOME.finditer(" ".join((text or "").split())):
        if not _ALLERGY.search(m["w"]):
            n = int(m["n"]) if m["n"].isdigit() else _N[m["n"]]
            out.append({"n": n, "say": re.sub(r"\s*(?:고|는데|지만|니까)$", "", m["w"]).strip()})
    return out
