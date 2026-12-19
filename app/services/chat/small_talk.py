"""가벼운 말 — '너 먹잘알이야'·'존맛탱 찾을 수 있어?'·'배고파'·'다 거기서 거기네' (2026-12-19 시험 PDF '너 먹잘알이야').

전에는 첫 인사·사용법으로 대화가 처음으로 돌아간 듯 보이거나('안녕하세요! … 이렇게 물어보세요'), 말 전체를 검색했다
('먹잘알이야'·'피곤해'·'노맛이면 책임져').

지키는 것
- 검색하지 않는다. 대화 상태(조건·보던 후보·구매 보류)를 지우지 않는다.
- 짧게 받고 질문은 하나만. 같은 종류가 이어지면 다른 말로 (되풀이 금지).
- 솔직하게: 직접 먹어 보지 못한다, 맛은 숫자(평점)로 바꾸지 않는다, 맛을 보장하지 않는다.
- 음식이 기분을 낫게 한다는 말을 하지 않는다. 유행어(존맛탱)는 손님이 먼저 썼을 때만 받는다. 이모지 없음.
- 식품 이름이나 조건이 함께 있으면 받지 않는다 — '존맛탱 떡볶이 1만원 이하'는 검색·조건이 받는다.
"""

from __future__ import annotations

import re

_END = r"[\s?？!.~ㅋㅎ]*$"
_PERSONA = re.compile(
    r"먹잘알|맛잘알|먹고수|맛\s*고수|(?:음식|먹는\s*거|맛있는\s*거)\s*(?:좀\s*)?(?:잘\s*알아|잘\s*알지|많이\s*알아)|"
    r"(?:너|넌)\s*(?:추천|고르는\s*거)\s*(?:잘\s*해|잘하|자신\s*있)|(?:너|넌)\s*(?:잘\s*골라|잘\s*찾아)\s*(?:줘|줄\s*수|주나)"
)
_PRAISE = re.compile(
    r"(?:너|넌)?\s*(?:먹잘알|맛잘알)(?:이네|인정|맞네|이구나)|(?:잘|제법)\s*(?:하네|고르네|찾네)|센스\s*있네|똑똑하네"
)
_TASTY = re.compile(r"존맛\S*|JMT|jmt|찐\s*맛|찐으로\s*맛있|개\s*맛있|겁나\s*맛있")
_TASTY_ASK = re.compile(r"찾(?:을|아)|추천|알려|있어|있나|골라|뭐\s*(?:야|있)")
_HUNGRY = re.compile(
    r"^(?:아\s*)?(?:배\s*고파|배\s*고프다|배\s*고픈데|출출해|출출하다|출출한데|입이\s*심심(?:해|하다|한데))" + _END
)
_BLAME = re.compile(r"(?:노맛|맛\s*없으면|맛없으면|실패하면)\S*\s*(?:네가|니가|너가)?\s*(?:책임|환불|어떡|어쩔)")
_SAMEY = re.compile(r"다\s*거기서\s*거기|다\s*비슷비슷|다\s*비슷하네|다\s*똑같네|그게\s*그거네|뻔하네|다\s*고만고만")
_TIRED = re.compile(
    r"^(?:아\s*)?(?:피곤해|피곤하다|지친다|지쳤어|야근\s*(?:중|해|했어)|퇴근했어|퇴근\s*길이야|오늘\s*바빴어)" + _END
)
_OUT = re.compile(
    r"(?:날씨|미세\s*먼지|로또|주식|코인|비트코인|환율|운세|뉴스|축구|야구)\S*\s*(?:어때|알려|추천|뭐야|번호|전망|맞춰|봐\s*줘)"
)
_GREET = re.compile(r"^\s*(?:안녕(?:하세요)?|하이|헬로|ㅎㅇ|반가워(?:요)?)" + _END)
_FOODISH = re.compile(
    r"떡볶이|간식|과자|과일|고기|국|찌개|반찬|라면|빵|케이크|레시피|요리|밥|커피|차\b|음료|원\b|만\s*원"
)

KINDS = ("persona", "praise", "tasty", "hungry", "blame", "samey", "tired", "out", "greet")


def _shown(state: dict) -> dict | None:
    if (state or {}).get("mode") != "shopping":
        return None
    return next((s for s in reversed(state.get("seen") or []) if s.get("cards")), None)


def detect(text: str, state: dict) -> dict | None:
    t = " ".join((text or "").split())
    if not t or len(t) > 40:
        return None
    from app.services.chat import guess, search_gate

    if guess.active(state):
        return None                     # 음식 맞히기 중의 말은 그 놀이가 받는다
    shown = _shown(state)
    kind = None
    if _OUT.search(t) and not _FOODISH.search(t):
        kind = "out"
    elif _BLAME.search(t):
        kind = "blame"
    elif _SAMEY.search(t) and shown:
        kind = "samey"
    elif _PRAISE.search(t) and (shown or state.get("turns")):
        kind = "praise"
    elif _PERSONA.search(t):
        kind = "persona"
    elif _TASTY.search(t) and _TASTY_ASK.search(t):
        rest = _TASTY.sub(" ", t)
        if not rest.strip() or search_gate.before(rest) or not _FOODISH.search(rest) and len(rest.split()) <= 3:
            kind = "tasty"
    elif _HUNGRY.match(t):
        kind = "hungry"
    elif _TIRED.match(t):
        kind = "tired"
    elif _GREET.match(t) and (state.get("turns") or []):
        kind = "greet"  # 대화 중의 '안녕' — 첫 인사로 되돌리지 않는다
    if kind is None:
        return None
    prev = state.get("small_talk") or {}
    last = ((state.get("turns") or [{}])[-1] or {}).get("stage") or ""
    n = int(prev.get("n") or 0) + 1 if last.startswith("small_talk") else 0
    return {"kind": kind, "n": n, "jmt": bool(re.search(r"존맛", t)), "shown": shown}


def answer(got: dict, label: str | None) -> tuple[str, list[str]]:
    """(글, 버튼). label: 보던 후보의 검색어 — 있으면 그 후보를 이어 간다."""
    k, n, shown = got["kind"], got["n"], got.get("shown")
    keep = f"보던 **{label}** 후보는 그대로 있어요." if shown and label else ""
    on_list = ["가격 낮은 순으로", "두 개만 비교해 줘"]
    start = ["요즘 뜨는 간식 알려 줘", "내 마음 맞춰봐"]
    if k == "persona" and not shown:
        if n == 0:
            return (
                "직접 먹어 보지는 못해요. 대신 **요즘 검색 관심이 늘어난 식품**, **100g당 가격**, 말씀하신 "
                "**인원·예산·취향 조건**은 꼼꼼히 따져 드릴 수 있어요.\n\n오늘은 간식이 당겨요, 든든한 한 끼가 필요해요?",
                [*start, "바로 먹는 간식"],
            )
        return ("말보다 한 번 골라 보는 게 빠르겠죠. 질문 몇 개로 지금 당기는 음식을 같이 좁혀 볼까요?", start)
    if k in ("persona", "praise"):
        if shown:
            return (f"고마워요. {keep} 조금 더 좁혀 볼까요?", on_list)
        return ("고마워요. 말씀하신 취향은 이어서 기억할게요. 다음엔 무엇을 볼까요?", start)
    if k == "tasty":
        head = "좋아요, 같이 찾아봐요. " if got.get("jmt") else ""
        if shown:
            return (
                f"{head}{keep} 맛 평가는 확인한 자료가 없어 순위를 매기지 않아요. "
                "대신 맛 구성·용량·가격으로 좁혀 드릴게요.",
                on_list,
            )
        return (
            f"{head}맛있다는 건 사람마다 달라서 평점 같은 숫자로 바꾸지는 않을게요. 취향부터 맞춰 볼게요 — "
            "**달달한 간식**, **매콤한 음식**, **든든한 한 끼** 중 어느 쪽이에요?",
            start,
        )
    if k == "hungry":
        if n:
            return (
                "그럼 이렇게 해 볼까요? 지금 **절대 안 당기는 맛**(너무 단 것·매운 것 등)만 알려 주시면 그건 빼고 볼게요.",
                start,
            )
        return (
            "출출하시군요. 바로 먹을 **간식**이 필요해요, 든든한 **한 끼**가 필요해요?",
            ["바로 먹는 간식", "뭐 먹지"],
        )
    if k == "blame":
        return (
            "맛까지 보장해 드릴 수는 없어요. 대신 처음 드시는 거라면 **작은 구성**부터 보시는 게 부담이 적어요. "
            "취향과 먼 후보는 같이 걸러 볼게요.",
            ["맛만 볼래"],
        )
    if k == "samey":
        return (
            "비슷해 보이셨군요. 이번엔 **맛이나 먹는 방식이 다른 쪽**으로 바꿔 볼까요? "
            "원하는 쪽(예: 매콤한 쪽·바삭한 쪽·국물 있는 쪽)을 말씀해 주시면 그쪽으로 찾을게요.",
            ["다른 종류로 다시 찾아줘", "오늘은 안 살래"],
        )
    if k == "tired":
        return (
            "오늘 고생 많으셨어요. 뭐 하나 가볍게 골라 드릴까요? 바로 먹을 간식이든 간단한 한 끼든 편하게 말씀해 주세요."
            + (f" {keep}" if keep else ""),
            ["바로 먹는 간식", "내 마음 맞춰봐"],
        )
    if k == "out":
        if n:
            return ("그 분야는 제가 정확히 답할 수 없어요. 먹거리 쪽이라면 언제든 이어서 도와드릴게요.", start)
        return (
            "그건 제가 답할 수 없는 분야예요. 대신 **식품 찾기·가격 비교·레시피**는 도와드릴 수 있어요."
            + (f" {keep}" if keep else ""),
            on_list if shown else [*start, "제철 과일 추천해줘"],
        )
    # greet
    if shown:
        return (f"네, 안녕하세요. {keep} 이어서 볼까요, 새로 찾을까요?", on_list)
    return ("네, 안녕하세요. 이어서 이야기해요. 무엇을 볼까요?", start)


def generic(label: str | None, shown: bool) -> tuple[str, list[str]]:
    """AI 가 '잡담'으로 본, 규칙에 없는 말 — 첫 인사·사용법으로 되돌리지 않고 짧게 받는다."""
    if shown and label:
        return (
            f"네, 편하게 말씀하세요. 보던 **{label}** 후보는 그대로 있어요. 이어서 볼까요, 새로 찾을까요?",
            ["가격 낮은 순으로", "두 개만 비교해 줘"],
        )
    return (
        "네, 편하게 말씀하세요. 음식 고민이라면 무엇이든 같이 골라 볼게요. 지금 당기는 게 있어요?",
        ["요즘 뜨는 간식 알려 줘", "내 마음 맞춰봐", "바로 먹는 간식"],
    )
