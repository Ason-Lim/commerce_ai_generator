"""한 재료에서 함께 나오는 부위는 따로 살 재료로 적지 않는다 (2026-12-28 사용자 PDF '전복 내장만 따로 파나요?').

무엇이 잘못됐나: 전복죽 재료표에 '전복 4마리'와 '전복 내장 4개'가 따로 있어, 있는지 두 번 묻고 '구매할 재료 2'로 적었다.
내장은 그 전복에서 떼어 쓰는 것이다. AI 가 쓴 재료표를 살 것의 목록으로 그대로 쓴 것이 까닭이라 모든 레시피가 같았다.
규칙: 재료표에 'X'와 'X의 부위'가 함께 있으면 X 한 줄만 둔다. 무엇을 어떻게 쓰는지는 만드는 순서에 그대로 남는다.
식품 이름으로 가르지 않는다. 노른자처럼 개수가 뜻이 있는 것은 재료표에 두고 살 때만 합친다 (service._shop_whole).
"""

from __future__ import annotations

import re

_PARTS = r"내장|머리|대가리|껍질|껍데기|꼬리|뼈|아가미|삶은\s*물|데친\s*물|불린\s*물|우린\s*물|씻은\s*물|뜨물"
_PART = re.compile(rf"^(?P<whole>.+?)\s*(?:의\s*)?(?P<part>{_PARTS})$")
_BOTH = re.compile(r"^(?P<whole>.+?)\s*(?P<part>살|몸통|내장)$")
# '활전복'과 '전복 내장'은 같은 전복이다. 이미 손질해 파는 것('깐 새우')에는 부위가 없으니 따로 둔다
_PLAIN = re.compile(r"^(?:(?:활|통|냉동|냉장|신선한|국산|국내산|껍질째)\s*|생\s+)")
_TRIMMED = re.compile(r"손질|순살|깐|자숙|살$")
_COUNT = re.compile(r"^\s*(?:약\s*)?(\d+(?:\.\d+)?)\s*(?:개|마리|미)\s*$")


def _bare(name: str | None) -> str:
    return re.sub(r"\s+", "", re.sub(r"\([^)]*\)", "", name or ""))


def _whole(name: str | None) -> str:
    return re.sub(r"\s+", "", _PLAIN.sub("", re.sub(r"\([^)]*\)", "", name or "").strip()))


def part_of(name: str | None, names: list[str]) -> str | None:
    """'전복 내장'이 재료표의 어느 재료에서 나오는가 — '전복'. 없으면 None."""
    m = _PART.match(re.sub(r"\([^)]*\)", "", name or "").strip())
    if not m:
        return None
    whole = _whole(m["whole"])
    return next((n for n in names if n != name and whole and _whole(n) == whole and not _TRIMMED.search(n)), None)


def _from_two_parts(rows: list[dict]) -> list[dict]:
    """'전복 살 4개'와 '전복 내장 4개'만 있고 전복이 없으면 '전복 4마리' — 같은 수일 때만."""
    seen: dict[str, dict[str, dict]] = {}
    for r in rows:
        if m := _BOTH.match(re.sub(r"\([^)]*\)", "", r.get("name") or "").strip()):
            seen.setdefault(_whole(m["whole"]), {})[m["part"]] = r
    for whole, parts in seen.items():
        flesh = parts.get("살") or parts.get("몸통")
        if not flesh or not (guts := parts.get("내장")) or any(_whole(r.get("name")) == whole for r in rows):
            continue
        a, b = (_COUNT.match(x.get("amount") or "") for x in (flesh, guts))
        if a and b and a[1] == b[1]:
            rows = [dict(r, name=whole, amount=f"{a[1]}마리") if r is flesh else r for r in rows if r is not guts]
    return rows


def merge(record: dict) -> dict:
    """재료표에서 다른 재료에 딸린 부위 줄을 뺀다. 바꿀 것이 없으면 받은 그대로."""
    before = [r for r in record.get("ingredients") or [] if isinstance(r, dict)]
    rows = _from_two_parts(before)
    names = [r.get("name") or "" for r in rows]
    rows = [r for r in rows if not part_of(r.get("name"), names)]
    return record if len(rows) == len(before) else dict(record, ingredients=rows)


# ── '전복 내장만 따로 파나요?' ───────────────────────────────────────────────────────────────────────────────────
_SELLS = re.compile(
    r"(?:따로|별도로|그것만|만)?\s*(?:파나|팔아|팔까|파는\s*(?:데|곳|거|것|게)|판매\s*(?:하|되)|살\s*수\s*(?:있|없)|구할\s*수\s*(?:있|없)|구매\s*(?:할\s*수|가능))"
)


def sells(text: str | None) -> bool:
    """살 수 있는지 묻는 말인가 — 전에는 레시피에서 그 재료가 나온 줄만 되풀이했다."""
    t = " ".join((text or "").split())
    return len(t) <= 40 and bool(_SELLS.search(t))


def asked_part(text: str | None, names: list[str]) -> tuple[str, str] | None:
    """'전복 내장만 따로 파나요?' → ('전복', '내장') — 전복이 재료표에 있을 때."""
    flat = " ".join((text or "").split())
    for n in sorted(names, key=len, reverse=True):
        whole = _whole(n)
        if len(whole) >= 1 and (
            m := re.search(rf"(?<![가-힣]){re.escape(whole)}\s*(?:의\s*)?(?P<p>내장|머리|껍질|껍데기|꼬리|뼈)", flat)
        ):
            return n, m["p"]
    return None


def part_md(whole: str, part: str, amount: str | None) -> str:
    from app.services.chat.talk_gate import josa

    name = _whole(whole)
    need = f"레시피의 {name} {amount}" if amount and amount != "약간" else f"레시피에 쓰는 {name}"
    return (
        f"**따로 사지 않으셔도 돼요.** {part}{josa(part, '은', '는')} {name}{josa(name, '을', '를')} 손질할 때 나와요. "
        f"{need}{josa(need, '을', '를')} 손질하지 않은 통째로 사시면 함께 쓸 수 있어요.\n\n"
        f"이미 손질된 상품은 {part}{josa(part, '이', '가')} 빠져 있을 수 있으니 상품 설명을 확인해 주세요. {part}만 파는 상품이 있는지도 찾아봤어요."
    )
