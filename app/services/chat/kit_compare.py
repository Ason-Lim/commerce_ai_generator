"""밀키트끼리 견주기 — 인분 · 몇 팩 · 결제액 · 내가 할 일 (2026-12-22, 세 묶음 측정 KIT01·meal_kit 장면).

전에는 '조리 시간 20분 안쪽, 2인분'·'2인분 두 팩과 4인분 한 팩 둘 다 봐줘'·'한 팩 안과 두 팩 안의 내가 할 일과 결제액'을
못 알아들었다. 원칙: 상품명에 적힌 인분·조리 시간만 쓴다. 적혀 있지 않으면 '확인 필요'. 배송비를 모르면 총액을 확정하지 않는다.
"""

from __future__ import annotations

import math
import re

KIT = re.compile(r"밀키트|키트|전골|나베|찌개\s*세트|샤브")
_SERV = re.compile(r"(\d)\s*(?:~\s*(\d))?\s*인분")
_MIN = re.compile(r"(\d{1,3})\s*분\s*(?:완성|조리|컷|요리)")
_NUM = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "둘": 2, "셋": 3, "넷": 4}


def servings(title: str) -> int | None:
    m = _SERV.search(title or "")
    return int(m[2] or m[1]) if m else None


def minutes(title: str) -> int | None:
    m = _MIN.search(title or "")
    return int(m[1]) if m else None


def read(text: str, query: str | None) -> dict | None:
    """보던 목록이 밀키트일 때 — {'people','minutes','packs'} 중 알아들은 것과 kind ('fit' · 'packs')."""
    if not KIT.search(query or ""):
        return None
    t = " ".join((text or "").split())
    if len(t) > 60:
        return None
    out: dict = {}
    if m := re.search(r"(\d)\s*인분", t):
        out["people"] = int(m[1])
    if m := re.search(r"(\d{1,3})\s*분\s*(?:안|이내|안쪽|이하)", t):
        out["minutes"] = int(m[1])
    if re.search(r"(?:한|1)\s*팩.{0,16}(?:두|2)\s*팩|(?:두|2)\s*팩.{0,16}(?:한|1)\s*팩", t):
        out["kind"] = "packs"
        if m := re.search(r"(\d)\s*인분\s*(?:두|2)\s*팩.{0,10}(\d)\s*인분\s*(?:한|1)\s*팩", t):
            out["people"] = max(int(m[1]) * 2, int(m[2]))
        return out
    if out and not re.search(r"찾아|추천|보여|다른", t):
        out["kind"] = "fit"
        return out
    return None


def _ship(c: dict) -> int | None:
    if c.get("free_shipping"):
        return 0
    return c.get("shipping_fee")


def answer(got: dict, cards: list[dict], conds: dict, people: int | None) -> str:
    from app.services.chat import list_talk
    from app.services.chat.budget import parse_budget

    cap = (parse_budget(conds.get("budget") or "") or {}).get("max") if conds.get("budget") else None
    ship_in = bool(conds.get("with_ship"))
    need = got.get("people") or people
    rows = []
    for i, c in enumerate(cards[:5]):
        title, price = c.get("title") or "", c.get("price")
        s, mins = servings(title), minutes(title)
        line = f"- **{list_talk.mark(i)}** {title[:30]} — "
        if got["kind"] == "fit":
            bits = [
                f"{s}인분 표기" + (" ✓" if need and s >= need else " (인분 부족)" if need else "")
                if s
                else "인분 표기 없음 → 확인 필요"
            ]
            if got.get("minutes"):
                bits.append(
                    f"조리 {mins}분 표기" + (" ✓" if mins <= got["minutes"] else " (넘음)")
                    if mins
                    else "조리 시간 표기 없음 → 확인 필요"
                )
            line += " · ".join(bits)
        else:
            if not (s and price and need):
                line += "인분 표기가 없어 몇 팩이 필요한지 확인 필요"
            else:
                k = math.ceil(need / s)
                total = k * price
                fee = _ship(c)
                line += f"{s}인분 × **{k}팩** = 상품가 {total:,}원"
                if ship_in and fee is not None:
                    line += f" + 배송비 {fee:,}원 = **{total + fee:,}원**"
                    total += fee
                elif ship_in:
                    line += " (배송비 미확인)"
                if cap:
                    line += (
                        " · 예산 안"
                        if total <= cap and (fee is not None or not ship_in)
                        else " · 예산 넘음"
                        if total > cap
                        else " · 예산 안인지 확정 못 함"
                    )
                line += (
                    f" · 할 일: {'한 번 조리' if k == 1 else f'{k}번 조리하거나 큰 냄비에 함께 (판매처 조리법 확인)'}"
                )
        rows.append(line)
    head = (f"**{need}명** 기준으로 " if need else "") + ("보던 밀키트를 말씀하신 조건으로 견줬어요." if got["kind"] == "fit"
                                                    else "한 팩으로 끝나는 것과 여러 팩을 사야 하는 것을 견줬어요.")  # fmt: skip
    tail = "인분과 조리 시간은 **상품명에 적힌 것만** 봤어요. 실제 구성·조리 시간은 판매처 상세에서 확인해 주세요."
    if got["kind"] == "packs" and not need:
        tail = "몇 명이 드시는지 알려 주시면 몇 팩이 필요한지 계산해 드릴게요. " + tail
    return head + "\n\n" + "\n".join(rows) + "\n\n" + tail
