"""2026-12-17 사용자 PDF 3개 — 방금 보여 준 상품을 두고 한 말을 새 상품 검색으로 보내지 않는다.

'추천한 거 중에서 가장 매운 거랑 순한 거' → '추천한' 검색, '모른다고 해' → '모른다고' 검색, '양념이 포함된 것만 다시 보여줘' →
양념장 상품, '첫번째 상품 이력번호 조사해 줘'·'아직 구매하지 않아서 번호가 없어요' → 같은 안내 되풀이.

답의 근거는 상품명 표기뿐 — 표기가 없으면 '모르겠어요'라고 말한다 (종류·이름으로 맵기나 양념 여부를 짐작하지 않는다).
"""

from __future__ import annotations

import re

from app.services.chat import blocks as B
from app.services.chat.ref_intent import _CIRCLED, _KO, _ORD_ANY, circled

_THING = r"(?:거|것|꺼|상품|제품|애)(?:들)?"
# 보여 준 상품을 가리키는 말 — 뒤의 말은 그 상품들에 대한 것
POINT = re.compile(
    rf"(?:추천\s*(?:한|했던|해\s*준|해\s*주신|된)|보여\s*(?:준|주신)|(?:위|앞)(?:에|에서|의)?(?:\s*추천한|\s*보여\s*준|\s*나온)?)\s*{_THING}"
)
AMONG = re.compile(rf"^(?:그|이)\s*중(?:에서?|엔)?\s|{POINT.pattern}\s*(?:중|가운데|에서|들?\s*중)")
NO_GUESS = re.compile(
    r"(?:추측|짐작|단정)\S{0,2}\s*(?:하지|짓지|말고|마|금지)|지어내지\s*(?:마|말)|모르면\s*모른다|모른다고\s*(?:해|말|답|알려)"
)
_FIND = re.compile(r"(?:추천|찾아)\s*(?:해\s*)?(?:줘|주세요|줄래|봐)")
_BOUGHT_NOT = re.compile(
    r"(?:구매|구입|주문)\S{0,3}\s*(?:하지\s*않|안\s*했|전이)|(?:사지|받지)\s*(?:않|못)|안\s*(?:샀|사서|받)|번호\S{0,2}\s*(?:없|몰라|모르)"
)

# 상품명으로만 나누는 특징. sides: 이름 → (묻는 말, 상품명 표기). 앞의 것부터 본다 ('안매운'을 매운맛으로 읽지 않게)
TRAITS: dict[str, dict] = {
    "spicy": {
        "name": "매운 정도",
        "sides": {
            "순한맛": (
                r"순한|안\s*매운|덜\s*매운|맵지\s*않",
                r"순한|안\s*매운|덜\s*매운|맵지\s*않|마일드",
            ),
            "매운맛": (
                r"매운|매콤|얼큰|칼칼|맵",
                r"매운|매콤|얼큰|칼칼|청양|땡초|불닭|화끈|마라(?!탕면사리)",
            ),
        },
        "check": "판매처 상세의 맵기 표시와 원재료명(고춧가루·고추·고추장)",
    },
    "seasoned": {
        "name": "양념 여부",
        "sides": {
            "양념 안 함": (
                r"생\s*갈비|생\s*고기|생으로|무양념|비양념|양념\s*(?:안|없|이?\s*안)",
                r"생\s*갈비|생\s*고기|무양념|비양념|양념\s*(?:안|없)",
            ),
            "양념": (r"양념|재운", r"양념|재운|소스\s*포함"),
        },
        "check": "판매처 상세의 식품 유형(양념육·포장육)과 원재료명",
    },
}
_ONLY = re.compile(
    rf"^(?P<w>.{{1,14}}?)(?:이|가)?\s*(?P<rel>포함된|포함한|들어간|들어\s*있는|표기된|적힌|있는|된|인)?\s*(?:{_THING}\s*)?만\s*"
    r"(?:다시|따로|좀)?\s*(?:보여|골라|추려|남겨|알려|찾아|추천)\S*(?:\s*(?:줘|주세요|줄래\S*))?\s*[?.!~]*$"
)
# 상품명 표기로 거를 수 없는 말 — 다른 길이 받는다
_NOT_WORD = re.compile(
    r"^(?:더\s*)?(?:싼|비싼|저렴한|좋은|큰|작은|다른|새로운|맛있는|이|그|저|이런|그런|추천한?|위에?)$"
)


# '양념 함량은 몇 %야?' — 제품 안의 비율 (상품 수의 비율과 다르다)
_CONTENT = re.compile(r"함량|몇\s*(?:%|퍼센트|프로)|(?:고기|양념|원육)\s*비율")


def base(state: dict) -> dict | None:
    """가장 최근에 상품을 보여 준 묶음 (못 찾은 검색은 묶음을 남기지 않는다)."""
    if (state or {}).get("mode") != "shopping":
        return None
    return next((s for s in reversed(state.get("seen") or []) if s.get("cards")), None)


def trait_of(text: str) -> str | None:
    for key, t in TRAITS.items():
        if any(re.search(ask, text) for ask, _ in t["sides"].values()):
            return key
    return None


def side(trait: str, title: str) -> str | None:
    """상품명에 적힌 쪽 — 표기가 없으면 None (모름)."""
    return next((s for s, (_a, rx) in TRAITS[trait]["sides"].items() if re.search(rx, title or "")), None)


def asked_side(trait: str, text: str) -> str | None:
    return next((s for s, (ask, _r) in TRAITS[trait]["sides"].items() if re.search(ask, text)), None)


def nth(text: str) -> int | None:
    m = _ORD_ANY.search(text)
    if not m:
        return None
    return (
        _KO.get(m["ko"] or "")
        or _KO.get(m["ko2"] or "")
        or (int(m["num"]) if m["num"] else 0)
        or (_CIRCLED.index(m["c"]) + 1 if m["c"] else 0)
    ) or None


def detect(text: str, state: dict) -> dict | None:
    """{'kind': 'trace'|'trace_none'|'no_guess'|'only'|'trait', …} 또는 None."""
    from app.services.chat import followup
    from app.services.livestock import trace

    t = " ".join((text or "").split())
    if not t or len(t) > 70:
        return None
    last = ((state.get("turns") or [{}])[-1] or {}).get("stage")
    shown = base(state)
    if trace.find_number(t, expecting=last == "trace_ask") is None:
        if last in ("trace_ask", "shown_trace") and _BOUGHT_NOT.search(t):
            return {"kind": "trace_none"}
        if (
            shown
            and trace.asks_trace(t)
            and (nth(t) or POINT.search(t) or re.search(r"카드|이\s*(?:고기|상품|제품)", t))
        ):
            return {"kind": "trace", "n": nth(t)}
    if NO_GUESS.search(t):
        return {"kind": "no_guess", "trait": trait_of(t) or (state.get("shown_trait") if shown else None)}
    if not shown or followup.parse(t):
        return None
    body = followup.strip_lead(t)
    trait = trait_of(body)
    if m := _ONLY.match(body):
        word = m["w"].strip()
        if trait:
            return {"kind": "only", "trait": trait, "side": asked_side(trait, body)}
        if not _NOT_WORD.match(word) and " " not in word and len(word) >= 2:
            hit = followup.include_view(shown["cards"], [word])
            if hit or (m["rel"] or "").startswith(("포함", "들어", "표기", "적힌", "인")):
                return {"kind": "only", "word": word}
    pointed = bool(AMONG.search(t) or POINT.search(t))
    if trait == "seasoned" and _CONTENT.search(t) and not _FIND.search(t):
        return {"kind": "trait", "trait": trait, "content": True}
    if trait and pointed and (AMONG.search(t) or not _FIND.search(t)):
        return {"kind": "trait", "trait": trait}
    return None


def unanswerable(text: str, state: dict) -> bool:
    """다른 길이 아무도 받지 않은, 보여 준 상품에 대한 말 — 검색하지 않고 모른다고 답한다."""
    t = " ".join((text or "").split())
    if not base(state) or len(t) > 70 or not AMONG.search(t):
        return False
    return bool(POINT.search(t)) or not _FIND.search(t)


# ── 답 ────────────────────────────────────────────────────────────────────────────────
def _no(c: dict, i: int) -> str:
    return circled(int(c.get("rank") or i))


def groups(trait: str, cards: list[dict]) -> tuple[dict[str, list], list]:
    by: dict[str, list] = {s: [] for s in TRAITS[trait]["sides"]}
    unknown = []
    for i, c in enumerate(cards, 1):
        s = side(trait, c.get("title") or "")
        (by[s] if s else unknown).append((_no(c, i), c))
    return by, unknown


def trait_md(trait: str, label: str, cards: list[dict]) -> str:
    t = TRAITS[trait]
    by, unknown = groups(trait, cards)
    n = len(cards)
    check = f"{t['check']}에서 확인해 주세요."
    if len(unknown) == n:
        names = "\n".join(f"- {m} {c.get('title') or ''}" for m, c in unknown[:10])
        return (
            f"**모르겠어요.** 앞서 보여 드린 **{label}** {n}개는 상품명에 {t['name']}를 알 수 있는 표기가 없어요. "
            f"이름만 보고 추측하지 않을게요.\n{names}\n\n{check}"
        )
    lines = [f"앞서 보여 드린 **{label}** {n}개를 **상품명 표기로만** 나눠 봤어요. 새로 찾지는 않았어요."]
    for s, rows in by.items():
        lines.append(
            f"- **{s}** 표기 {len(rows)}개"
            + (": " + " / ".join(f"{m} {c.get('title') or ''}" for m, c in rows) if rows else "")
        )
    if unknown:
        lines.append(f"- **모름** {len(unknown)}개: {' '.join(m for m, _c in unknown)} — 상품명에 표기가 없어요")
    if trait == "spicy":
        from app.services.chat import heat_label

        heat = [(m, h) for i, c in enumerate(cards, 1) if (h := heat_label.say(heat_label.read(c.get("title")))) for m in [_no(c, i)]]
        if heat:
            lines.append("\n**판매자 맵기 표기**(상품명에 적힌 값 · 저희가 확인한 값은 아니에요)")
            lines += [f"- {m} {h}" for m, h in heat]
            lines.append(heat_label.NO_CROSS)
        lines.append("\n표기만으로는 어느 것이 얼마나 더 매운지 견줄 수 없어, 순위는 매기지 않았어요.")
    return "\n".join(lines) + f"\n\n모르는 것은 {check}"


TRACE_WHY = "이력번호는 포장된 고기마다 붙는 번호라, 저희가 받는 상품 정보(상품명·가격·배송 표시)에는 들어 있지 않아요."
TRACE_BEFORE = (
    "**사기 전에는** 판매처 상세에 이력번호나 등급판정 내용이 적혀 있는지 보고, 없으면 판매자에게 물어보세요.\n\n"
    "**받은 뒤에는** 포장 라벨의 번호(12자리 숫자 또는 L로 시작하는 15자리)를 알려 주시면 사육지·도축일·등급 기록을 찾아 드릴게요."
)


CONTENT_MD = (
    "제품 안의 **고기·양념 함량**은 상품명에 적혀 있지 않아 **모르겠어요.** 양념이 든 제품은 중량에 양념이 포함될 수 있어, "
    "고기만의 100g당 가격은 원재료명과 함량을 봐야 알 수 있어요."
)


def nth_card(n: int | None, shown: dict | None) -> dict | None:
    cards = (shown or {}).get("cards") or []
    return next((c for i, c in enumerate(cards, 1) if int(c.get("rank") or i) == n), None) if n else None


def trace_md(got: dict, shown: dict | None) -> str:
    if got["kind"] == "trace_none":
        return (
            "괜찮아요. 사기 전이면 번호가 없는 게 자연스러워요 — 그래서 지금은 이력을 조회할 수 없어요.\n\n"
            "고르실 때는 상품명의 등급 표기와 판매처 상세의 등급판정 내용을 보시고, 받으신 뒤 포장 라벨의 번호를 "
            "알려 주시면 사육지·도축일·등급 기록을 찾아 드릴게요."
        )
    n, cards = got.get("n"), (shown or {}).get("cards") or []
    card = nth_card(n, shown)
    if n and not card:
        return f"방금 보여 드린 상품은 {len(cards)}개예요. 몇 번째 상품인지 다시 알려 주세요."
    what = f"**{circled(n)} {card.get('title') or ''}**" if card else "앞서 보여 드린 상품"
    return f"{what} — 이력번호는 **지금 확인할 수 없어요.** {TRACE_WHY}\n\n{TRACE_BEFORE}"


def no_guess_md(trait: str | None, shown: dict | None, label: str) -> str:
    head = "네, 확인되지 않은 것은 추측하지 않고 **모른다고** 말씀드릴게요."
    if trait and shown:
        return head + "\n\n" + trait_md(trait, label, shown["cards"])
    return head + " 저는 상품명·가격·중량·배송 표시처럼 확인된 정보로만 견줘요."


def unanswerable_blocks(label: str, shown: dict) -> list:
    return [
        B.text(
            f"앞서 보여 드린 **{label}** {len(shown['cards'])}개를 두고 물으신 거죠? 그 내용은 저희가 가진 정보"
            "(상품명·가격·중량·배송 표시)로는 확인할 수 없어 **모르겠어요.** 판매처 상세에서 확인해 주세요. "
            "가격·중량·배송으로는 바로 다시 견줘 드릴 수 있어요."
        ),
        B.chips(["가격 낮은 순으로", f"{label} 상품 다시 보기"]),
    ]
