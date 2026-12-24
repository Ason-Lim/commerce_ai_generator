"""알레르기를 말한 부분은 남기지 않는다 (2026-12-24 사용자 요청).

알레르기 정보는 받지 않는 것이 원칙인데, '견과 알레르기 있는 동료 선물로 3만 원 이하'처럼 예산과 함께 말하면
예산을 말한 원문(buy_conds.said)으로 문장 전체가 대화 기록에 남았다. 실수 신호·분야 검수 기록에도 원문이 남았다.

- 지우는 것: 누가 무슨 알레르기가 있다는 말 ('견과 알레르기 있는'). 나머지 말(동료 선물, 3만 원 이하)은 그대로 둔다.
- 지우지 않는 것: '알레르기 표시 보여줘'처럼 표시를 묻는 말, '알레르기는 없어'·'아니야'.
- 답을 만드는 데는 쓰지 않는다. 저장하기 직전에만 부른다 (이번 차례의 안전 안내는 원문으로 정한다).
- 위급·식품 안전 접수(cs/tickets)는 사람이 처리해야 하므로 여기서 다루지 않는다.
"""

from __future__ import annotations

import re

HIDDEN = "(알레르기 내용 가림)"
_WORD = r"(?:알레르기|알러지|알레지|앨러지)"
_JOIN = r"(?:이랑|랑|이나|나|하고|와|과|에)?\s*[·/,]?\s*"
_FOOD = (
    r"견과류?|땅콩|아몬드|호두|잣|캐슈넛?|피스타치오|우유|유제품|유당|치즈|계란|달걀|난류|밀가루|밀|글루텐|메밀|대두|콩|두유"
    r"|갑각류|조개류?|해산물|해물|새우|꽃게|게|굴|전복|홍합|오징어|고등어|생선|복숭아|토마토|키위|망고|사과|과일|참깨|깨"
    r"|돼지고기|소고기|닭고기|아황산류?"
)
# '표시·성분을 알려 달라'와 '없다·아니다'는 건강 정보를 말한 것이 아니다
_NOT_MINE = (
    r"(?!\s*(?:유발|표시|표기|성분|정보|물질|주의|안내|확인|케어|프리))"
    r"(?!\S{0,3}\s*(?:없|아니|아냐|안\s*(?:써|적)))"
)
_TAIL = r"(?:이나|은|는|이|가|도|라서|라|인데|인|예요|이에요|이야|야|있\S*)?(?:\s*(?:좀|조금|많이|아주|너무))?(?:\s*(?:있|심하|심해|심한|때문)[가-힣]*)?"
_SAID = re.compile(rf"(?:(?:{_FOOD}){_JOIN})*(?:[가-힣]{{1,8}}\s*)?{_WORD}{_NOT_MINE}{_TAIL}")


def _spans(text: str) -> list[tuple[int, int]]:
    out = []
    for m in _SAID.finditer(text):
        a = m.start()
        head = re.match(rf"((?:(?:{_FOOD}){_JOIN})*)([가-힣]+)\s+(?={_WORD})", m[0])
        if head and re.search(r"(?:[가는은이도고서데]|한테|에게|중에)$", head[2]) and not re.fullmatch(_FOOD, head[2]):
            a += head.end()  # '친구가 알레르기 있어'의 '친구가'는 식품이 아니다
        out.append((a, m.end()))
    return out


def told(text: str | None) -> list[str]:
    """알레르기가 있다고 말한 부분들."""
    return [text[a:b] for a, b in _spans(text)] if text else []


def _tidy(text: str) -> str:
    return re.sub(r"\s+([,.!?])", r"\1", re.sub(r"\s+", " ", text)).lstrip(" ,.!?·").rstrip(" ,·")


def scrub(text: str | None, mark: str = "") -> str:
    """알레르기를 말한 부분을 뺀(또는 mark 로 바꾼) 문장. 그런 말이 없으면 그대로."""
    text = text or ""
    for a, b in reversed(got := _spans(text)):
        text = f"{text[:a]} {mark} {text[b:]}"
    return _tidy(text) if got else text


def clean(state, said: str | None):
    """저장할 대화 상태에서 이번 말(said)의 알레르기 부분만 뺀 사본. 상품 안내문은 건드리지 않는다."""
    parts = sorted({*told(said), *told(" ".join((said or "").split()))}, key=len, reverse=True)
    if not parts:
        return state

    def walk(v):
        if isinstance(v, str):
            # 상품 안내문은 이번 말보다 길고 이번 말을 담고 있지 않다 — 손님 말을 옮긴 글만 고친다
            if len(v) > len(said) + 20 and said not in v or not any(p in v for p in parts):
                return v
            for p in parts:
                v = v.replace(p, " ")
            return _tidy(v)
        if isinstance(v, dict):
            return {k: walk(x) for k, x in v.items()}
        return [walk(x) for x in v] if isinstance(v, (list, tuple)) else v

    return walk(state)
