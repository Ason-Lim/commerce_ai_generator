"""종류를 고른 뒤 상품으로 · 한과와 유과 · 여러 명이 먹을 밀키트 비교 (2026-12-23 특정 시나리오 세트).

무엇이 잘못됐나: '한과로 볼래'가 '한과로 볼래'를 통째로 찾았고 유과 틀·식혜 만드는 가루가 섞였다. '이 중에 뭐가 나아? 4명이 먹을 거야'에는
모르겠다고만 했다. '한과는 다 튀기는 거야?'는 상품 검색으로 갔다.

원칙: 밀키트는 상품명에 적힌 인분·조리 시간과 받은 가격·배송비만 쓴다. 없으면 '확인 필요'. 무게로 인분을 짐작하지 않는다.
표시 인분이 맞아도 실제로 넉넉한지는 말하지 않는다. 만드는 법은 흔한 방식이고 제품마다 다를 수 있다고 적는다. AI 호출 없음.
"""

from __future__ import annotations

import math
import re

from app.services.chat import broad_ask, kit_compare

CHECK = "확인 필요"
_N = {"둘": 2, "두": 2, "셋": 3, "세": 3, "넷": 4, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8}
_PEOPLE = re.compile(
    r"(?<![\d가-힣])(?P<n>\d{1,2}|두|세|네|다섯|여섯|일곱|여덟)\s*(?:명|식구|사람)(?!\s*씩)|(?<![가-힣])(?P<k>둘|셋|넷|다섯|여섯)이(?:서)?(?=\s)"
)
_WHICH = re.compile(
    r"(?:뭐가|뭐|뭘|무엇이|어떤\s*(?:게|거|것|걸)|어느\s*(?:게|것|쪽))\S{0,2}\s*(?:더\s*)?(?:나아|낫|좋|괜찮|먹|사)|비교|견줘|(?:하나|골라)\s*(?:만\s*)?(?:골라|추천|정해|줘)"
)
_THESE = re.compile(r"이\s*중|그\s*중|이\s*거|보던|위에|방금|셋\s*중|세\s*개|후보")


# ── 종류 고르기 ─────────────────────────────────────────────
_FOODS = list(dict.fromkeys([n for _g, n, _w in broad_ask.TRAD] + ["한과", "찹쌀떡"] + [r[0] for r in broad_ask.DAILY]))
_PICK = re.compile(
    rf"^(?:설명은\s*(?:됐고|그만하고|충분하고)[\s,]*)?(?:(?:그럼|그러면|이제|그\s*중(?:에서?|에)?|나는|난|저는|전)[\s,]*)*(?P<x>{'|'.join(sorted(_FOODS, key=len, reverse=True))})"
    r"\s*(?:쪽)?(?:(?:으로|로)\s*(?:볼|보여|할|찾아|골라|추천|갈)\S*|\s*(?:상품|제품)\S{0,2}\s*(?:만\s*)?(?:보여|찾아|추천|골라)\S*)(?:\s*(?:줘|주세요|요|줄래))?[\s.!~]*$"
)


def pick(text: str | None, last: str) -> str | None:
    """'한과로 볼래'·'그중 유과로 볼게'·'이제 유과 상품만 보여줘' → 그 이름. 종류를 보여 준 바로 뒤에만."""
    if not last.startswith("broad_"):
        return None
    m = _PICK.match(" ".join((text or "").split()))
    return m["x"] if m else None


_EATEN = ("약과", "유과", "강정", "양갱", "인절미", "절편", "찹쌀떡", "한과", "식혜", "수정과", "김부각")
_TOOL = re.compile(
    r"(?<![가-힣])(?:틀|몰드)(?![가-힣])|제조\s*(?:도구|기구|기계)|만들기|만드는|체험|반대기|(?:유과|한과)\s*바탕|엿기름\s*(?:가루|\d)|(?<![가-힣])(?:재료|믹스)(?![가-힣])"
)
_WANT_TOOL = re.compile(r"틀|몰드|도구|만들|체험|바탕|반대기|엿기름|재료|믹스|키트|가루")


def eaten_only(query: str, items: list[dict]) -> list[dict]:
    """완제품 이름으로 찾았으면 만드는 틀·재료·체험 키트는 뺀다."""
    if not any(n in (query or "") for n in _EATEN) or _WANT_TOOL.search(query):
        return items
    return [i for i in items if not _TOOL.search(str(i.get("product_name") or i.get("title") or i.get("name") or ""))]


_OTHERS = re.compile(r"안에서\s*(?:만\s*)?(?:다른|새)|(?:같은\s*종류|그\s*종류)\S{0,3}\s*.{0,4}다른|다른\s*종류\s*말고")


def others(text: str | None, query: str | None) -> str | None:
    """'다른 종류 말고 유과 안에서 다른 후보만' → 유과. 보던 종류일 때만."""
    t = " ".join((text or "").split())
    if not _OTHERS.search(t) or not re.search(r"후보|상품|제품|것|거", t):
        return None
    return next((n for n in _FOODS if n in t and n in (query or "")), None) or (
        query if query and not any(n in t for n in _FOODS) else None
    )


def others_md(name: str, new: list[dict], unsure: list[dict], cap: int | None, ship: bool) -> str:
    money = f", {'배송비까지 ' if ship else ''}{cap:,}원 이하" if cap else ""
    cond = f"**{name}**{money}"
    if not new and not unsure:
        return f"{cond} 조건은 그대로 두고 다시 찾았는데, **앞에서 보여 드린 것 말고 새로 보여 드릴 상품이 없어요.** 다른 종류로 바꿔 채우지 않았어요.\n\n예산을 올리거나 용량을 바꾸면 다시 찾아 드릴게요."
    md = f"{cond} 조건은 그대로 두고, 앞에서 보여 드린 것을 뺀 **다른 상품 {len(new) + len(unsure)}개**예요."
    if unsure:
        md += f" 이 가운데 {len(unsure)}개는 **배송비를 몰라** 예산 안이라고 정하지 못했어요."
    return md


# ── 한과와 유과 ─────────────────────────────────────────────
MAKE = {
    "유과": "찹쌀을 삭혀 찐 뒤 치대어 만든 반죽을 말렸다가, 기름에 튀겨 부풀리고 조청과 고물을 묻혀요",
    "약과": "밀가루에 기름과 꿀을 넣은 반죽을 빚어, 기름에 지지듯 튀긴 뒤 꿀이나 조청에 재워요",
    "강정": "볶거나 튀긴 곡식·견과를 조청에 버무려 굳혀요",
    "정과": "과일이나 뿌리를 꿀·조청에 조려요. 튀기지 않아요",
    "다식": "곡물 가루를 꿀로 반죽해 틀에 찍어요. 튀기지 않아요",
}
FEEL = {"유과": "속이 비어 가볍고 바삭한 편", "약과": "촉촉하고 묵직하며 부드러운 편", "강정": "단단하고 바삭한 편"}
_VARIES = "흔한 방식이라 제품마다 다를 수 있어요."


def hangwa(text: str | None, last: str) -> str | None:
    """한과·유과의 관계와 만드는 법 — 상품은 찾지 않는다."""
    t = " ".join((text or "").split())
    if re.search(r"찾아|추천|상품|보여", t):
        return None
    names = [n for n in MAKE if n in t]
    if (
        "한과" in t
        and re.search(r"(?:다|모두|전부|전체)\s*(?:\S+\s*)?튀기|튀기는\s*(?:거|것)", t)
        and re.search(r"\?|거야|건가|인가|맞아", t)
    ):
        return (
            "아니에요. **한과가 모두 튀겨 만드는 것은 아니고, 유과도 한과의 한 종류예요.** 한과는 여러 전통 과자를 묶어 부르는 이름이라 만드는 법이 종류마다 달라요.\n\n"
            + "\n".join(f"- **{n}** — {MAKE[n]}" for n in ("유과", "약과", "정과", "다식"))
            + f"\n\n{_VARIES}"
        )
    asks = re.search(r"차이|다른\s*점|뭐가\s*달라|어떻게\s*달라|비교|견줘", t)
    if asks and "한과" in t and "유과" in t and len(names) == 1:
        return (
            "**유과는 한과의 한 종류예요.** 한과는 우리 전통 과자를 묶어 부르는 이름이고, 유과·약과·강정·정과·다식이 그 안에 들어가요.\n\n"
            "**만드는 법으로 보면**\n"
            + "\n".join(f"- **{n}** — {MAKE[n]}" for n in ("유과", "약과", "정과", "다식"))
            + f"\n\n유과의 특징은 **말린 찹쌀 반죽을 튀겨 부풀리는 것**이에요. {_VARIES}"
        )
    if asks and len(names) >= 2 and re.search(r"만드|만들|방식|제조|식감", t):
        md = "**만드는 법**\n" + "\n".join(f"- **{n}** — {MAKE[n]}" for n in names)
        if "식감" in t:
            md += "\n\n**식감**\n" + "\n".join(f"- **{n}** — {FEEL.get(n, '제품마다 달라요')}" for n in names)
        return md + f"\n\n{_VARIES} 실제 식감과 단맛은 상품 설명과 영양정보에서 확인해 주세요."
    return None


# ── 여러 명이 먹을 밀키트 ─────────────────────────────────────
def people(text: str | None) -> int | None:
    m = _PEOPLE.search(" ".join((text or "").split()))
    if not m:
        return None
    n = m["n"] or m["k"]
    return _N.get(n) or (int(n) if n.isdigit() and 0 < int(n) <= 30 else None)


def kit(text: str | None, query: str | None, last: str, now: dict | None, known: int | None = None,
        asked: bool = False) -> dict | None:
    """보던 밀키트를 인원으로 견주는 말 → {'kind': 'compare'|'fast'|'decide', 'people', 'cap'}. 아니면 None."""
    from app.services.chat.budget import parse_budget

    t = " ".join((text or "").split())
    if not (kit_compare.KIT.search(query or "") or asked) or not 2 <= len(t) <= 90:
        return None
    n = people(t)
    if asked and last.startswith("shopping") and n and len(t) <= 20 and not re.search(r"찾아|추천|다른|레시피|만들", t):
        return {"kind": "compare", "people": n}       # 2026-12-26: '몇 분이 드시나요' 뒤의 '네 명이야'
    if len(t) < 4:
        return None
    if (
        _WHICH.search(t)
        and (n or _THESE.search(t) and known)
        and not re.search(r"찾아|다른\s*(?:거|것|상품|밀키트)|팩|데워|데우|칼질|손질", t)
    ):
        return {"kind": "compare", "people": n or known}
    if not now or not last.startswith("list_kit_people"):
        return None
    cap = (parse_budget(t) or {}).get("max")
    if re.search(r"빨리|빠른|시간|금방", t) and re.search(r"중요|우선|먼저|보다", t):
        return {"kind": "fast", "people": now["people"], "cap": cap or now.get("cap")}
    if cap and re.search(r"넘|이하|안으로|안쪽|까지|이내", t):
        return {"kind": "compare", "people": now["people"], "cap": cap}
    if n and len(t) <= 24:
        return {"kind": "compare", "people": n, "cap": now.get("cap")}
    if re.search(r"이유|근거", t) and re.search(r"질문|남은|확인|모르", t):
        return {"kind": "decide", "people": now["people"], "cap": now.get("cap"), "fast": now.get("fast")}
    return None


def row(c: dict, need: int) -> dict:
    """한 상품을 인원에 맞춰 — 모르는 값은 None."""
    title, price = c.get("title") or "", c.get("price")
    rng = kit_compare.serving_range(title)
    fee = kit_compare._ship(c)
    packs = (math.ceil(need / rng[1]), math.ceil(need / rng[0])) if rng and rng[0] else None
    sure = packs and packs[0] == packs[1]
    goods = packs[0] * price if sure and price else None
    weight = re.search(r"\d+(?:\.\d+)?\s*k?g(?![a-z])", title, re.I)
    return {
        "title": title, "price": price, "serv": rng, "packs": packs, "sure": bool(sure), "fee": fee, "goods": goods,
        "total": goods + fee if goods is not None and fee is not None else None, "min": kit_compare.minutes(title),
        "weight": weight[0] if weight else None,
    }  # fmt: skip


def _rows_md(rows: list[dict], cap: int | None) -> str:
    from app.services.chat import list_talk

    out = []
    for i, r in enumerate(rows):
        serv = "~".join(str(x) for x in dict.fromkeys(r["serv"])) + "인분" if r["serv"] else None
        packs = "~".join(str(x) for x in dict.fromkeys(r["packs"])) + "팩" if r["packs"] else None
        md = f"**{list_talk.mark(i)} {r['title']}**\n- 인분: {serv or CHECK}"
        if not serv and r["weight"]:
            md += f" ({r['weight']}이라는 무게만으로 몇 인분인지 정하지 않았어요)"
        md += f"\n- 조리 시간: {str(r['min']) + '분 (상품명 표기)' if r['min'] else CHECK}\n- 필요한 팩 수: {packs or CHECK}"
        if packs and not r["sure"]:
            md += " (드시는 양에 따라 달라요)"
        fee = "배송비 " + (CHECK if r["fee"] is None else "무료 표시" if r["fee"] == 0 else f"{r['fee']:,}원")
        if r["total"] is not None:
            md += f"\n- 배송비 포함 금액: **{r['total']:,}원** ({r['price']:,}원 × {r['packs'][0]}팩 + {fee})"
        elif r["price"]:
            md += f"\n- 배송비 포함 금액: {CHECK} (한 팩 {r['price']:,}원, {fee})"
        else:
            md += f"\n- 배송비 포함 금액: {CHECK}"
        if cap:
            md += f"\n- {cap:,}원 이하인지: {_fits(r, cap)}"
        out.append(md)
    return "\n\n".join(out)


def _fits(r: dict, cap: int) -> str:
    low = r["goods"] if r["goods"] is not None else (r["price"] or 0) * (r["packs"][0] if r["packs"] else 1)
    if r["total"] is not None:
        return "예산 안" if r["total"] <= cap else f"{r['total'] - cap:,}원 넘어요"
    return "넘어요" if low + (r["fee"] or 0) > cap else CHECK


def _first(rows: list[dict], cap: int | None) -> int | None:
    """인분과 총액이 모두 확인되고 예산 안인 것 가운데 총액이 낮은 것."""
    ok = [i for i, r in enumerate(rows) if r["total"] is not None and (not cap or r["total"] <= cap)]
    return min(ok, key=lambda i: rows[i]["total"]) if ok else None


def kit_md(got: dict, cards: list[dict]) -> str:
    from app.services.chat import list_talk

    need, cap = got["people"], got.get("cap")
    rows = [row(c, need) for c in cards[:5]]
    best = _first(rows, cap)
    unknown_time = [i for i, r in enumerate(rows) if not r["min"]]
    if got["kind"] == "decide":
        return _decide(rows, best, need, cap)
    head = f"**{need}명**이 드시는 것으로 견줬어요."
    if got["kind"] == "fast":
        head = (
            "**빨리 준비되는 것을 먼저** 보고, "
            + (f"예산은 **배송비까지 {cap:,}원 이하**로 지킬게요. " if cap else "")
            + f"인원은 {need}명 그대로예요."
        )
        timed = sorted(
            (r["min"], i)
            for i, r in enumerate(rows)
            if r["min"] and (not cap or r["total"] is not None and r["total"] <= cap)
        )
        if timed and not unknown_time:
            best = timed[0][1]
        if unknown_time:
            head += f"\n\n다만 {'·'.join(list_talk.mark(i) for i in unknown_time)}은 **조리 시간이 적혀 있지 않아** 어느 것이 가장 빠른지 정할 수 없어요."
    elif cap:
        head += f" 예산은 **배송비까지 {cap:,}원 이하**예요."
    md = head + "\n\n" + _rows_md(rows, cap)
    if best is not None:
        r = rows[best]
        why = f"표시 인분으로 {need}명 분량이 되고 총액이 **{r['total']:,}원**으로 확인"
        many = sum(x["total"] is not None for x in rows) > 1
        md += f"\n\n**먼저 볼 만한 것은 {list_talk.mark(best)}번**이에요. {why}돼요." + (
            " 총액을 확인한 것 가운데 가장 낮아요." if many and (got["kind"] != "fast" or unknown_time) else ""
        )
        md += " 조리가 편한지, 실제로 넉넉한지까지 더 낫다는 뜻은 아니에요."
    else:
        md += (
            "\n\n인분과 총액이 함께 확인된 것이 없어 **하나를 앞세우지 않았어요.**"
            if not cap
            else "\n\n예산 안이라고 확인된 것이 없어 **하나를 앞세우지 않았어요.**"
        )
    if any(r["fee"] and r["packs"] and r["packs"][1] > 1 for r in rows):
        md += "\n\n여러 팩을 사도 배송비는 한 번만 낸다고 보고 셈했어요. 판매처의 묶음 배송 조건을 확인해 주세요."
    return md


def _decide(rows: list[dict], best: int | None, need: int, cap: int | None) -> str:
    from app.services.chat import list_talk

    if best is None:
        md = (
            "**지금 고를 수 있는 이유**\n- 아직 없어요. 인분과 총액이 함께 확인된 것 가운데"
            + (f" {cap:,}원 이하인" if cap else "")
            + " 상품이 없어요.\n"
        )
    else:
        r = rows[best]
        md = (
            f"**지금 고를 수 있는 이유** ({list_talk.mark(best)} {r['title']})\n- 표시 인분으로 {need}명 분량이 {r['packs'][0]}팩\n- 배송비 포함 {r['total']:,}원"
            + (f"으로 {cap:,}원 이하" if cap else "")
            + "\n"
        )
    ask = []
    if no := [list_talk.mark(i) for i, r in enumerate(rows) if not r["min"]]:
        ask.append(f"{'·'.join(no)} 조리와 손질에 걸리는 시간")
    if no := [list_talk.mark(i) for i, r in enumerate(rows) if not r["serv"]]:
        ask.append(f"{'·'.join(no)} 몇 인분인지")
    if no := [list_talk.mark(i) for i, r in enumerate(rows) if r["fee"] is None]:
        ask.append(f"{'·'.join(no)} 배송비")
    ask += ["자세한 구성", f"{need}명이 드시기에 실제로 넉넉한지"]
    return (
        md
        + "\n**남은 질문** (판매처에서 확인 필요)\n"
        + "\n".join(f"- {x}" for x in ask)
        + "\n\n새로 찾지 않았고, 상품을 골라 두거나 주문하지도 않았어요."
    )
