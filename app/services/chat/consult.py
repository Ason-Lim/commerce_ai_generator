"""보여 준 후보 위에서 이어지는 상담 — 조건 정리·조건별 비교·큰 묶음 빼기 (2026-12-18 시험 PDF '그래, 그 조건으로 비교해 줘').

시험에서 '혼자 먹을 즉석국, 너무 맵지 않게 → 만 원 안쪽 → 큰 묶음은 말고 → 지금 조건? → 그 조건으로 비교해 줘'가
매운 메뉴가 섞인 세트, 예산 밖 상품, '묶음' 검색, '비교' 검색으로 끝났다.

공통 규칙
1. 조건은 한 곳(buy_conds + 보던 목록의 빼기 조건)에 모으고, 새 말은 바뀐 부분만 고친다 (talk_gate.remember).
2. 상품마다 조건별로 **맞음 / 안 맞음 / 확인 못 함**을 매긴다. 근거는 상품명 표기와 표시 가격뿐이다.
3. 맞는 후보가 없으면 그 사실을 먼저 말한다. 조건 밖 상품을 추천처럼 보이지 않는다.
4. '비교해 줘'·'지금 조건?'·'큰 묶음은 말고'는 검색어가 아니라 보던 후보에 대한 일이다. AI 호출 없음.
"""

from __future__ import annotations

import re

_STATUS = re.compile(
    r"(?:지금|현재)\s*(?:어떤|무슨|무엇|뭔)\s*조건|조건\S*\s*(?:정리|뭐야|뭐였|알려|보여|확인)|어떤\s*조건으로\s*(?:보고|찾고|고르고)"
)
_COMPARE = re.compile(
    r"(?:그|이|지금|그런|이런|말한)\s*조건\S*\s*(?:으로|대로)?\s*(?:비교|견줘|견주)|^(?:그래\S*\s*)?(?:한\s*번\s*)?(?:비교|견줘)\s*(?:해\s*)?(?:줘|주세요|봐|볼래)"
    r"|(?:후보|상품|이것들|저것들|셋|둘)\S*\s*(?:끼리\s*)?(?:비교|견줘)"
)


def read(text: str) -> str | None:
    """'status' | 'compare' | 'no_big' | None — 보던 후보가 있을 때만 부른다."""
    from app.services.chat import talk_gate

    t = " ".join((text or "").split())
    if not t or len(t) > 40:
        return None
    if _STATUS.search(t):
        return "status"
    if _COMPARE.search(t) and not re.search(r"쿠팡|컬리|네이버|마트|판매처|브랜드|\bvs\b", t):
        return "compare"
    if talk_gate.NO_BIG.search(t):
        return "no_big"
    return None


_MANY = re.compile(r"(\d{1,2})\s*종|기획\s*세트|대용량|업소용|(\d{1,3})\s*(?:개입|입|팩|봉|개)(?!\s*월)")


def big(card: dict) -> bool | None:
    """큰 묶음인가 — True(큰 묶음) · False(작은 구성) · None(표기로 모름)."""
    title = card.get("title") or ""
    w = card.get("weight_g")
    if w and w >= 1500:
        return True
    if v := card.get("volume_ml"):  # 2026-12-30 사이트: '대용량 말고'에 간장 1.8L 2개가 남았다. 물은 원래 큰 묶음으로 산다
        from app.services.chat import explain

        limit = explain._bulk_limits("", title)[1]
        if v > limit or limit == explain.BULK_ML and v >= 3000:
            return True
    for m in _MANY.finditer(title):
        if m.group(1) and int(m.group(1)) >= 4:
            return True
        if m.group(2) and int(m.group(2)) >= 5:
            return True
        if not m.group(1) and not m.group(2):
            return True
    if w:
        return w > 1000
    return None


def hot(card: dict) -> bool:
    from app.services.chat import followup

    return bool((followup.family("매운 것")).search(card.get("title") or ""))


def cap_of(conds: dict) -> int | None:
    from app.services.chat.budget import parse_budget

    b = parse_budget(conds.get("budget") or "") if conds.get("budget") else None
    return b["max"] if b and b.get("max") else None


def verdicts(card: dict, conds: dict, excludes: list[str]) -> list[tuple[str, str, str]]:
    """[(조건, 'ok'|'no'|'unknown', 짧은 근거)]."""
    from app.services.chat import followup

    out: list[tuple[str, str, str]] = []
    if conds.get("ready_eat"):
        from app.services.chat import snack_open

        if snack_open.cook_word(card.get("title") or ""):
            out.append(("바로 먹기", "no", "생지·반죽·데워 먹는 상품"))
        else:
            out.append(("바로 먹기", "ok", "상품명에 조리 재료 표기 없음"))
    if card.get("key") and card.get("key") in (conds.get("drop_keys") or []):
        out.append(("빼기로 한 상품", "no", "고객님이 뺀 상품"))
    cap = cap_of(conds)
    if cap:
        p = card.get("price") or 0
        if conds.get("with_ship"):
            out.append(
                (
                    "예산(배송비 포함)",
                    "no" if p > cap else "unknown",
                    f"상품가 {p:,}원" + ("" if p > cap else " · 배송비 미확인"),
                )
            )
        else:
            out.append(("예산", "ok" if p <= cap else "no", f"{p:,}원"))
    if conds.get("not_hot") or "매운 것" in excludes:
        out.append(
            (
                "맵지 않게",
                "no" if hot(card) else "unknown",
                "상품명에 매운 메뉴" if hot(card) else "상품명에 매운 표기 없음",
            )
        )
    for w in excludes:
        if w != "매운 것":
            from app.services.commerce import made_with

            bad = followup.mentions(w, card.get("title") or "")
            made = None if bad else made_with.find(card.get("title"), w)
            out.append(
                (
                    f"'{w}' 빼기",
                    "no" if bad or made else "unknown",
                    "상품명에 있음" if bad else f"원재료에 있음({made['as']})" if made else "상품명에 없음 (원재료는 미확인)",
                )
            )
    if conds.get("solo") or conds.get("no_big") or conds.get("trial"):
        b = big(card)
        out.append(
            (
                "작은 구성",
                "no" if b else "ok" if b is False else "unknown",
                "큰 묶음 표기" if b else "작은 구성 표기" if b is False else "양 표기 없음",
            )
        )
    return out


def fits(card: dict, conds: dict, excludes: list[str]) -> bool:
    return all(v != "no" for _n, v, _w in verdicts(card, conds, excludes))


_MARK = {"ok": "맞음", "no": "안 맞음", "unknown": "확인 필요"}


def compare_md(cards: list[dict], conds: dict, excludes: list[str], idx: list[int] | None = None) -> str:
    """idx: 처음 보여 준 번호 (빼고 남은 것만 견줄 때 ①③⑤ 번호를 그대로 쓴다)."""
    from app.services.chat import list_talk

    rows = [(idx[n] if idx else n, c, verdicts(c, conds, excludes)) for n, c in enumerate(cards)]
    names = list(dict.fromkeys(n for _i, _c, vs in rows for n, _v, _w in vs))
    if not names:
        return "지금은 견줄 조건이 따로 없어요. 예산이나 빼고 싶은 것, 양을 말씀해 주시면 그 조건으로 후보마다 맞는지 견줘 드릴게요."
    head = "| 상품 | " + " | ".join(names) + " |\n|---|" + "---|" * len(names)
    lines = []
    for i, c, vs in rows:
        got = {n: (v, w) for n, v, w in vs}
        cells = [f"{_MARK[got[n][0]]} ({got[n][1]})" if n in got else "-" for n in names]
        lines.append(f"| {list_talk.mark(i)} {(c.get('title') or '')[:24]} | " + " | ".join(cells) + " |")
    ok = [i for i, c, vs in rows if all(v == "ok" for _n, v, _w in vs)]
    maybe = [i for i, c, vs in rows if all(v != "no" for _n, v, _w in vs) and i not in ok]
    if ok:
        lead = f"말씀하신 조건을 **모두 확인한 후보는 {' · '.join(list_talk.mark(i) for i in ok)}**예요."
    elif maybe:
        lead = (
            f"조건에 어긋나는 표기는 없지만 **확인이 덜 된 후보가 {' · '.join(list_talk.mark(i) for i in maybe)}**예요. "
            "'확인 필요' 칸은 판매처 상세에서 봐 주세요."
        )
    else:
        lead = "**지금 후보 중에는 말씀하신 조건에 모두 맞는 상품이 없어요.** 어느 조건에서 걸리는지 아래에 적었어요."
    return (
        lead
        + "\n\n"
        + head
        + "\n"
        + "\n".join(lines)
        + "\n\n판단 근거는 상품명 표기와 표시 가격뿐이에요. 맛·실제 매운 정도·배송비는 확인하지 못했어요."
    )


def status_lines(query: str | None, conds: dict, excludes: list[str]) -> list[str]:
    from app.services.chat import talk_gate

    out = [f"찾는 것: '{query}'"] if query else []
    out += [f"'{w}' 빼기" for w in excludes if not (w == "매운 것" and conds.get("not_hot"))]
    return out + talk_gate.cond_lines(conds)
