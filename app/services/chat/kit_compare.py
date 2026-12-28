"""밀키트끼리 견주기 — 인분 · 몇 팩 · 결제액 · 내가 할 일 (2026-12-22, 세 묶음 측정 KIT01·meal_kit 장면).

전에는 '조리 시간 20분 안쪽, 2인분'·'2인분 두 팩과 4인분 한 팩 둘 다 봐줘'·'한 팩 안과 두 팩 안의 내가 할 일과 결제액'을
못 알아들었다. 원칙: 상품명에 적힌 인분·조리 시간만 쓴다. 적혀 있지 않으면 '확인 필요'. 배송비를 모르면 총액을 확정하지 않는다.
"""

from __future__ import annotations

import math
import re

KIT = re.compile(r"밀키트|키트|전골|나베|찌개\s*세트|샤브")
# 2026-12-22 실제 상품명: '5팩(10인분)'을 0인분으로, '2-3인분'을 3인분으로만 읽었다
_SERV = re.compile(r"(?<!\d)(\d{1,2})\s*(?:인분?)?\s*(?:[~∼\-–]\s*(\d{1,2}))?\s*(?:인분|인용|인\s*세트)")
SERVING = _SERV
_MIN = re.compile(r"(\d{1,3})\s*분\s*(?:완성|조리|컷|요리)")
_NUM = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "둘": 2, "셋": 3, "넷": 4}


# 내가 할 일 — 상품명에 적힌 말로만 (2026-12-22, 'KIT-4 덜 손대는 게 우선'을 값 낮은 순으로 받던 것)
_LESS_WORK = re.compile(r"덜\s*(?:손|번거|귀찮|움직)|손\S{0,2}\s*(?:덜|안)\s*(?:가|대|타)|(?:준비|할\s*일|조리|손질)\S{0,2}\s*(?:적|덜|간단)|(?:편한|간편한|간단한)\s*(?:게|쪽|거|것)")
_HEAT = re.compile(r"전자\s*레인지|데우|데워|즉석|완조리|레토르트|바로\s*먹")
_READY = re.compile(r"손질|원팬|원\s*팬|간편\s*조리|한\s*번에|올인원")
_ONLY_SAUCE = re.compile(r"(?:소스|양념|육수|다시팩)\s*(?:\d|$)")
PARTS = {"고기": r"고기|돼지|소불고기|차돌|닭|햄|육류", "채소": r"채소|야채|버섯", "해물": r"해물|새우|오징어"}


def servings(title: str) -> int | None:
    m = _SERV.search(title or "")
    return int(m[2] or m[1]) if m else None


def serving_range(title: str) -> tuple[int, int] | None:
    m = _SERV.search(title or "")
    return (int(m[1]), int(m[2] or m[1])) if m else None


def serving_text(title: str) -> str | None:
    """상품명에 적힌 인분 그대로 — '2~3인분'."""
    rng = serving_range(title)
    return ("~".join(str(n) for n in dict.fromkeys(rng)) + "인분") if rng else None


_BUNDLE = re.compile(r"(?<![\d.])(?:[2-9]|\d{2,})\s*(?:세트|팩|봉|박스|묶음)(?![가-힣])|[x×X*,]\s*(?:[2-9]|\d{2,})\s*개(?!입)")


def bundled(title: str) -> bool:
    """'떡볶이(2~3인분), 3세트' — 적힌 인분이 하나의 것인지 모두의 것인지 상품명으로는 모른다."""
    return bool(_SERV.search(title or "") and _BUNDLE.search(title or ""))


def packs(title: str, need: int) -> tuple[int, int] | None:
    """need 명이 표기 인분을 채우려면 몇 팩 — (적게, 많게). 인분 표기가 없으면 None."""
    rng = serving_range(title)
    if rng and rng[1] < need and bundled(title):      # 2026-12-28 맥 확인: 3세트짜리를 '2팩이 필요해요'라고 셈했다
        return None
    return (math.ceil(need / rng[1]), math.ceil(need / rng[0])) if rng and rng[0] and rng[1] else None


def packs_cost(card: dict, need: int) -> str | None:
    """'2팩, 상품가 합계 33,800원이에요 (배송비 미확인)' — 배송비를 모르면 총액이라고 하지 않는다."""
    got = packs(card.get("title") or "", need)
    if not got:
        return None
    if got[0] != got[1]:
        return f"{got[0]}~{got[1]}팩이 필요할 수 있어요"
    if not card.get("price"):
        return f"{got[0]}팩이 필요해요"
    fee = _ship(card)
    ship = "무료배송 표시" if fee == 0 else f"배송비 {fee:,}원 표시" if fee else "배송비 미확인"
    return f"{got[0]}팩, 상품가 합계 {got[0] * card['price']:,}원이에요 ({ship})"


def weight_gap(cards: list[dict]) -> str | None:
    """인분은 적은데 더 무거운 상품이 함께 있으면 — 100g당 가격만으로 양을 견주지 않게 한 줄로 알린다."""
    known = [(r, c) for c in cards if (r := serving_range(c.get("title") or "")) and c.get("weight_g")]
    for small, a in known:
        for big, b in known:
            if small[0] < big[0] and small[1] < big[1] and a["weight_g"] > b["weight_g"]:
                said = " · ".join(f"{serving_text(c['title'])} {c['weight_g'] / 1000:g}kg" if c["weight_g"] >= 1000
                                  else f"{serving_text(c['title'])} {c['weight_g']:g}g" for c in (a, b))  # fmt: skip
                soup = KIT.search(a["title"]) or re.search(r"탕|찌개|국물|육수", a["title"])
                return (f"인분은 더 적은데 총중량은 더 무거운 상품이 있어요 ({said}). "
                        + ("총중량에 육수나 소스가 들어 있을 수 있어요. " if soup else "총중량에 무엇까지 들었는지 다를 수 있어요. ")
                        + "100g당 가격만 보지 말고 구성품별 중량을 판매처에서 확인해 주세요.")  # fmt: skip
    return None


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
    if re.search(r"(?:데워|데우기만)\S*\s*(?:\S+\s*)?(?:제품|상품|거|것|완제품|간편식)", t) and re.search(r"비교|견줘|같이|함께", t):
        return {"kind": "with_heat"}
    if _LESS_WORK.search(t) and re.search(r"우선|먼저|중요|낫|좋겠|좋아|보다", t):
        return {"kind": "less_work"}
    if (has := [k for k, rx in PARTS.items() if re.search(rf"(?:{rx})\S{{0,2}}(?:\s*\S+){{0,2}}\s*(?:포함|들어|있어야)", t)]) or re.search(
        r"(?:칼질|손질|도마)\S{0,2}\s*(?:없|안)", t
    ):
        return {"kind": "parts", "has": has}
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


def menu_of(cards: list[dict]) -> str | None:
    """'순두부찌개 밀키트 2인분' → 순두부찌개 — 같은 메뉴의 데워 먹는 제품을 찾을 이름."""
    for c in cards:
        if m := re.search(r"([가-힣]{2,8})\s*밀키트", c.get("title") or ""):
            return m[1]
    return None


def heat_only(cards: list[dict], menu: str) -> list[dict]:
    """그 메뉴 이름이 있고 밀키트·소스가 아닌 것."""
    return [c for c in cards if menu in (c.get("title") or "") and not KIT.search(c["title"]) and not _ONLY_SAUCE.search(c["title"])]


def heat_md(menu: str, kit: dict, ready: list[dict], cap: int | None, ship_in: bool) -> str:
    """밀키트와 데워 먹는 제품 — 할 일과 돈을 나눠 적는다. 무게는 익히기 전후가 달라 같은 값으로 견주지 않는다."""

    def line(c: dict, todo: str) -> str:
        price = f"{c['price']:,}원" if c.get("price") else "가격 미확인"
        s = servings(c.get("title") or "")
        return f"{(c.get('title') or '')[:32]} · {price}{_within(c, cap, ship_in)} · {f'{s}인분 표기' if s else '인분 표기 없음'} · {todo}"

    md = (f"예산은 **{'배송비까지 ' if ship_in else ''}{cap:,}원 이하**로 볼게요. " if cap else "") + f"같은 **{menu}**로 나눠 견줬어요.\n"
    md += f"\n- **밀키트** — {line(kit, '재료를 넣고 끓이거나 볶는 조리가 필요해요')}"
    if ready:
        md += "".join(f"\n- **데워 먹는 제품** — {line(c, work(c.get('title') or '')[1])}" for c in ready[:2])
    else:
        md += f"\n- **데워 먹는 제품** — 지금 찾은 결과에서 {menu} 이름의 데워 먹는 제품을 확인하지 못했어요."
    return md + "\n\n밀키트는 익히기 전 무게, 데워 먹는 제품은 익힌 뒤 무게라 같은 무게라도 양이 달라요. 배송비를 모르는 상품은 총액을 확정하지 않았어요."


def work(title: str) -> tuple[int, str]:
    """(순서, 근거) — 적힌 표기가 없으면 할 일이 적다고 말하지 않는다."""
    if _ONLY_SAUCE.search(title or ""):
        return 3, "소스·양념만 있는 상품이라 재료를 따로 준비해야 해요"
    if m := _HEAT.search(title or ""):
        return 0, f"상품명에 '{m[0]}' 표기 → 데우는 정도"
    if m := _READY.search(title or ""):
        return 1, f"상품명에 '{m[0]}' 표기"
    return 2, "할 일이 얼마나 되는지 표기 없음 → 조리법 확인 필요"


def _within(c: dict, cap: int | None, ship_in: bool) -> str:
    """예산과의 관계 — 배송비를 모르면 예산 안이라고 하지 않는다."""
    if not cap or not c.get("price"):
        return ""
    fee = _ship(c) if ship_in else 0
    total = c["price"] + (fee or 0)
    if total > cap:
        return " · 예산 넘음"
    return " · 예산 안" if fee is not None else " · 배송비를 몰라 예산 안인지 확정 못 함"


def _work_md(got: dict, cards: list[dict], cap: int | None, ship_in: bool) -> str:
    from app.services.chat import list_talk

    rows = []
    for i, c in enumerate(cards[:5]):
        title = c.get("title") or ""
        rank, why = work(title)
        if got["kind"] == "parts" and rank != 3:
            bits = [f"{k} 표기 있음" if re.search(PARTS[k], title) else f"{k} 표기 없음 → 확인 필요" for k in got.get("has") or []]
            miss = sum("없음" in b for b in bits)
            rank, why = miss, " · ".join([*bits, "칼질·도구는 조리법 확인 필요" if not _READY.search(title) else why])
        over = _within(c, cap, ship_in)
        money = f"{c['price']:,}원" if c.get("price") else "가격 미확인"
        rows.append(((rank + (10 if "넘음" in over else 0), i), f"- **{list_talk.mark(i)}** {title[:30]} — {why} · {money}{over}"))
    rows.sort(key=lambda r: r[0])
    kept = f" 예산(**{cap:,}원 이하**{', 배송비 포함' if ship_in else ''})은 그대로 둘게요." if cap else ""
    if got["kind"] == "parts":
        what = "·".join(got.get("has") or [])
        head = (f"**{what}**{'가' if what.endswith('채소') or what.endswith('고기') else '이'} 들어 있는지와 손질이 필요한지를 " if what else "손질이 필요한지를 ") \
            + "보던 후보의 상품명으로 확인했어요." + kept  # fmt: skip
    else:
        head = "네, 값보다 **덜 손대는 쪽**을 먼저 볼게요. 싼 순서로 바꾸지 않았어요." + kept
        if not any(k[0] in (0, 1) for k, _r in rows):
            head += " 다만 상품명만으로 할 일이 적다고 확인된 것은 아직 없어요."
    return head + "\n\n" + "\n".join(r for _k, r in rows) + "\n\n조리법을 확인하지 못한 상품은 간편하다고 말씀드리지 않아요. 판매처 상세의 조리 단계를 확인해 주세요."


def answer(got: dict, cards: list[dict], conds: dict, people: int | None) -> str:
    from app.services.chat import list_talk
    from app.services.chat.budget import parse_budget

    cap = (parse_budget(conds.get("budget") or "") or {}).get("max") if conds.get("budget") else None
    ship_in = bool(conds.get("with_ship"))
    if got["kind"] in ("less_work", "parts"):
        return _work_md(got, cards, cap, ship_in)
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
