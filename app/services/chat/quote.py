"""가정한 값으로 견적 합계를 셈한다 (2026-12-22 큐레이션·선물 측정 GROUP30 · GROUP50 · B2B).

'세트 18,500원, 개별 포장 1,000원, 일괄 배송 6,000원이라 가정하면?'에 '합계는 아직 못 해요'라고만 했다.

- 손님이 말한 숫자만 셈한다. 말하지 않은 배송비·포장비·세금은 0원으로 치지 않고 '넣지 않았어요'라고 적는다.
- 하나마다 드는 값(세트당·개별)과 한 번 드는 값(일괄·총)을 나누고, 어떻게 곱했는지 줄마다 보인다.
- 구매 조건은 바꾸지 않는다. state['quotes'] = {'by': {이름: 견적}, 'last': 이름, 'box': 상자 계산, 'prefer': 먼저 볼 견적}
문장만 읽는다. 검색·AI 호출 없음. 실제 견적이나 주문이 아니다.
"""

from __future__ import annotations

import math
import re

ONE = "계산"  # 이름 없이 말한 견적
_WON = re.compile(
    r"(?<![\d.,])(?P<n>\d[\d,]*(?:\.\d+)?)\s*(?:(?P<u>백만|십만|만|천)\s*원?|원)(?!\s*(?:명|개|세트|곳|분|박스|상자))"
)
_MUL = {"백만": 1_000_000, "십만": 100_000, "만": 10_000, "천": 1_000}
_TEN = {"오": 5, "십": 10, "이십": 20, "삼십": 30, "오십": 50}
_GOODS = re.compile(r"세트|상품|공급가|단가|제품|물건|(?:개|하나|한\s*분|한\s*명|1인|인|박스|상자)\s*당|식품|본품")
_PACK = re.compile(r"포장|띠지|로고|스티커|쇼핑백|카드|리본|보자기")
_SHIP = re.compile(r"배송|택배|운송|배달|퀵")
_TAX = re.compile(r"세금|부가세|부가가치세|VAT", re.I)
_OFF = re.compile(r"할인|쿠폰|깎|에누리|네고|빼\s*(?:주|준)")
_CAP = re.compile(r"예산|상한|한도|이내|이하|총액은")
_SUM = re.compile(r"(?:총|합계|합쳐서?|전부)\s*(?:은|는|이|가)?\s*$")
_EACH = re.compile(r"개별|각각|각\s*$|당\s*$|하나씩|한\s*개씩|개마다|세트마다|단가")
_LUMP = re.compile(r"일괄|한\s*번|총|모두|통틀어|전체|합쳐")
_SEP = re.compile(
    r"(?:세금|부가세|부가가치세|VAT)\s*(?:은|는|이|가)?\s*(?:(?P<r>\d{1,2}(?:\.\d)?)\s*%\s*)?(?:은|는)?\s*별도", re.I
)
_IN = re.compile(r"(?:세금|부가세|부가가치세|VAT)\s*(?:까지\s*)?(?:다\s*|모두\s*)?포함", re.I)
_SHIP_IN = re.compile(
    r"(?:배송비?|택배비?)\s*(?:까지\s*)?(?:다\s*|모두\s*)?포함|무료\s*배송|(?:배송비?|택배비?)\s*(?:은|는|이|가|도)?\s*(?:무료|공짜|없)"
)
_TOTAL_ASK = re.compile(r"(?:총|다\s*해서|합쳐서?|모두|전부)\s*(?:\S+\s+)?(?:얼마|비용|금액)|합계|총액")
_NAME = re.compile(r"(?<![A-Za-z])(?P<k>[A-Ca-c])\s*(?:안|업체|견적)?\s*(?:는|은|:)(?=\s|\d|$)")
_COUNT = re.compile(r"(?<![\d.,])(?P<n>\d{1,4})\s*(?P<u>세트|개|명|분|인분)(?!\s*당|\s*씩|\s*(?:동안|만에|거리|입))")
_ASK = re.compile(r"얼마|계산|합계|총액|견적|총\s*(?:비용|금액|결제)|비용|들어\s*[?]?$|돼\s*[?]$|될까")
_SAME = re.compile(r"(?:같은|그|이)\s*(?:단가|값|가격|조건|견적)(?:이?면|으로|에|대로)|단가\S{0,2}\s*(?:같|그대로)")
_WHATIF = re.compile(r"(?P<n>\d{1,4})\s*(?:명|분|세트|개)\s*(?:이?면|일\s*때|일\s*경우|으로\s*(?:하|치|계산)|기준)")
_BOX = re.compile(
    r"(?:한\s*|1\s*)?(?P<b>박스|상자|묶음|팩)\s*(?:당|에|마다)\s*(?:각각?\s*)?(?P<n>\d{1,3})\s*(?P<u>세트|개|봉|입)"
)
_KIND = re.compile(
    r"(?<![가-힣])(?P<k>[가-힣]{1,8}?)\s*(?:세트\s*)?(?:은|는|이|가)?\s*(?P<n>\d{1,4})\s*(?:명|분|세트|개)(?![가-힣]*당)"
)
_NOT_KIND = re.compile(
    r"^(?:박스|상자|각|총|모두|전체|직원|인원|확정|추가|연습만?|계산|가정|이제|그럼|아니면|명|분)$|당$"
)
_ALT = re.compile(
    r"(?:바꾸|바꿔|줄이|줄여|낮추|빼)\S*\s*(?:안|방법|쪽|거|것)|대안|(?:초과|넘)\S*\s.*(?:비교|어떻게|방법)"
)


def _t(text: str | None) -> str:
    from app.services.chat import group_say

    t = re.sub(r"(?<=\d)\s+(?=[%])", "", group_say.norm(text))
    t = re.sub(r"(?<![가-힣])(이십|삼십|오십|십|오)만\s*원", lambda m: f"{_TEN[m[1]]}만원", t)
    # '2만 8,500원' · '1만 5백원'은 한 값이다
    t = re.sub(r"(?<![\d.,])(\d+)만\s*(\d)백\s*원", lambda m: f"{int(m[1]) * 10_000 + int(m[2]) * 100}원", t)
    return re.sub(
        r"(?<![\d.,])(\d+)만\s*(\d,\d{3}|\d{3,4})\s*원",
        lambda m: f"{int(m[1]) * 10_000 + int(m[2].replace(',', ''))}원",
        t,
    )


def _won(m: re.Match) -> int:
    return round(float(m["n"].replace(",", "")) * _MUL.get(m["u"] or "", 1))


_COUNT_BOX = re.compile(r"(?<![\d.,])(\d{1,4})\s*(박스|상자|묶음|팩|병)\s*(?:이?면|일\s*때|기준|사|살|주문|구매)")


def counts(text: str) -> list[int]:
    t = _WON.sub(" ", text or "")
    return (list(dict.fromkeys(int(m["n"]) for m in _COUNT.finditer(t))) or [int(n) for n, _ in _COUNT_BOX.findall(t)])[
        :3
    ]


def parse(text: str | None, name: str | None = None, goods: bool = False) -> dict | None:
    """{'name', 'items': [{'what','label','won','each','times'}], 'tax': 비율·None, 'tax_in', 'n', 'unit', 'cap'} — 값이 없으면 None.

    goods=True 는 업체 이름 뒤의 말 — 무엇의 값인지 말하지 않은 첫 금액을 상품값으로 본다."""
    from app.services.chat import quote_pair

    off, t = quote_pair.pct_off(_t(text))
    ms = list(_WON.finditer(t))
    if not ms and not off:
        return None
    items, cap, to = [], None, False
    every_sep = re.search(r"(?:모두|전부|다)\s*(?:세금|부가세|VAT)\s*별도", t, re.I)
    every_in = re.search(r"(?:모두|전부|다)\s*(?:세금|부가세|VAT)\s*(?:까지\s*)?포함", t, re.I)
    for i, m in enumerate(ms):
        prev = t[ms[i - 1].end() if i else 0 : m.start()]
        near = re.split(r"[,.]\s*|(?<=[가-힣])(?:이?고|하고)\s+", prev)[-1]
        tail = re.split(r"[,.]", t[m.end() : ms[i + 1].start() if i + 1 < len(ms) else len(t)])[0]
        label = near if _what(near) else prev if _what(prev) and i == 0 else ""
        if _CAP.search(near) or _CAP.match(tail.strip()):
            cap = _won(m)
            continue
        first = goods and not any("goods" in x["what"] for x in items)
        whole = bool(_SUM.search(near)) and not _what(near)
        cut = bool(quote_pair.OFF_TAIL.match(tail))
        if whole and not first and not cut:
            continue
        lent = first and i + 1 < len(ms)  # '2만 6천원에 배송비 3천원'의 '배송비'는 뒤 금액의 말이다
        what = ["off"] if cut else _what(label) or ([] if lent else _what(tail))
        if quote_pair.TO_TAIL.match(tail):  # '3만원으로 할인되면'은 새 값이다
            to, what = True, _what(near) or ["goods"]
        loose = not what and first
        if loose:
            what = ["goods"]
        if not what:
            continue
        won = _won(m)
        said = near if cut or loose else label or tail
        each: bool | None = True if _EACH.search(said.strip()) or re.match(r"\s*씩|\s*짜리", tail) else None
        if _LUMP.search(said):
            each = False
        if what == ["off"]:
            each = bool(each)
        elif what == ["tax"]:
            each = False
        elif "ship" in what:
            each = bool(each or re.search(r"(?:곳|군데|주소|집)\s*당", said))
        elif first and (whole or re.search(r"(?<!\d)(?:[2-9]|\d{2,4})\s*(?:세트|개|명|분)\s*에\s*$", near)):
            each = loose = False  # '20개에 64만원'은 스무 개 값이다
        elif each is None:
            loose = True
            each = won < 100_000 if "goods" in what else won <= 10_000
        times = re.search(r"(\d{1,4})\s*(?:곳|군데|주소)", said) if "ship" in what and each else None
        sep = _SEP.search(tail) or every_sep and _SEP.search(t)
        items.append(
            {
                "what": what,
                **({"band": True} if "pack" in what and not re.search(r"포장", said) else {}),
                "won": -won if what == ["off"] else won,
                "each": each,
                "times": int(times[1]) if times else None,
                "tax": (float(sep["r"]) if sep["r"] else 0) if sep else None,
                "tax_in": bool(every_in or _IN.search(near) or _IN.search(tail)),
                **({"loose": True} if goods and loose and "goods" in what else {}),
            }
        )
    if off:
        items.append(off)
    if not items:
        return None
    if (sep := _SEP.search(t)) and all(x["tax"] is None for x in items):  # '세트당 2만원, 부가세 별도'
        for x in items:
            if "goods" in x["what"]:
                x["tax"] = float(sep["r"]) if sep["r"] else 0
    goods_at = next((i for i, x in enumerate(items) if "goods" in x["what"]), None)
    who, bare = _NAME.search(t), _WON.sub(" ", t)
    return {
        "name": name or (who["k"].upper() if who else ONE),
        "items": items,
        "goods": goods_at is not None,
        "ns": counts(t),
        "unit": "세트"
        if "세트" in t
        else box[2]
        if not _COUNT.search(bare) and (box := _COUNT_BOX.search(bare))
        else "개",
        "cap": cap,
        **({"to": True} if to else {}),
        "ship_in": bool(_SHIP_IN.search(t)) and not any("ship" in x["what"] for x in items),
    }


def _what(s: str) -> list[str]:
    s = s or ""
    if _OFF.search(s):
        return ["off"]
    s = _SHIP_IN.sub(" ", s)  # '3만원에 무료배송'의 3만원은 배송비가 아니다
    out = [k for k, rx in (("pack", _PACK), ("ship", _SHIP)) if rx.search(s)]
    if out:
        return out
    if _GOODS.search(s):
        return ["goods"]
    return ["tax"] if _TAX.search(re.sub(_IN, " ", s)) else []


_SAY = {"goods": "상품", "pack": "포장", "ship": "배송", "tax": "세금", "off": "할인"}


_OVER = "할인 금액"


def calc(q: dict, n: int | None, places: int | None = None) -> dict:
    """{'rows': 줄, 'total', 'need': 모자란 것} — need 가 있으면 합계를 내지 않는다."""
    rows, total, need, unit, goods = [], 0, [], q.get("unit") or "개", 0
    taxed = any(x.get("tax") for x in q["items"])
    for x in sorted(q["items"], key=lambda x: x["what"] == ["off"]):  # 할인은 맨 뒤에
        label = "·".join("띠지" if w == "pack" and x.get("band") else _SAY[w] for w in x["what"])
        k = 1
        if p := x.get("pct"):
            if need:
                rows.append(f"할인: {'전체' if x.get('all') else '상품값'}에서 {p:g}%")
                continue
            cut = round((total if x.get("all") else goods) * p / 100)
            rows.append(f"할인: {'전체' if x.get('all') else '상품값'}에서 {p:g}% = **-{cut:,}원**")
            total -= cut
            continue
        if x["each"]:
            k = (x.get("times") or places) if "ship" in x["what"] else n
            if not k:
                need.append("받는 곳 수" if "ship" in x["what"] else "수량")
                rows.append(f"{label}: {'한 곳' if 'ship' in x['what'] else '하나'}에 **{x['won']:,}원**")
                continue
        won = x["won"] * k
        by = "곳" if "ship" in x["what"] else unit
        rows.append(f"{label}: " + (f"{x['won']:,}원 × {k}{by} = **{won:,}원**" if x["each"] else f"**{won:,}원**"))
        total += won
        goods += won if "goods" in x["what"] else 0
        if x["what"] == ["off"] and taxed:
            rows[-1] += " (세금을 더한 뒤에 뺐어요)"
        if x.get("tax"):
            tax = round(won * x["tax"] / 100)
            rows.append(f"{label}에 붙는 세금 {x['tax']:g}%: **{tax:,}원**")
            total += tax
            goods += tax if "goods" in x["what"] else 0
        elif x.get("tax") == 0:
            need.append("세금 비율")
    if q.get("ship_in"):
        rows.append("배송: 상품값에 들어 있음")
    if total < 0 and not need:
        need.append(_OVER)
    return {"rows": rows, "total": total, "need": list(dict.fromkeys(need))}


def _left(q: dict) -> list[str]:
    """말하지 않아 넣지 않은 것."""
    if q.get("shelf"):  # 고른 상품의 표시 가격에 배송비만 더한 셈
        return []
    have = {w for x in q["items"] for w in x["what"]}
    out = [
        s
        for k, s in (("goods", "상품값"), ("pack", "포장비"), ("ship", "배송비"))
        if k not in have and not (k == "ship" and q.get("ship_in"))
    ]
    taxed = "tax" in have or all(x.get("tax_in") or x.get("tax") for x in q["items"] if x["what"] != ["off"])
    return out + ([] if taxed else ["세금이 들었는지"])


def cap_of(c: dict) -> int | None:
    from app.services.chat.budget import parse_budget

    return (
        (parse_budget(c.get("budget") or "") or {}).get("max") if c.get("budget_total") or c.get("total_said") else None
    )


def against(total: int, cap: int | None, c: dict) -> str | None:
    if not cap:
        return None
    gap = cap - total
    if gap > 0:
        md = f"전체 예산 {cap:,}원보다 **{gap:,}원 적어요.**"
    elif gap == 0:
        md = f"전체 예산 {cap:,}원에 **딱 맞아요.**"
    else:
        md = f"전체 예산 {cap:,}원을 **{-gap:,}원 넘어요.**"
    return md + ("" if c.get("with_ship") else " 예산에 배송비까지 넣는다고 보고 견줬어요.")


def count_of(c: dict) -> int | None:
    from app.services.chat import group_say

    got = group_say.count(c)
    return got[0] if got else None


def one_md(q: dict, n: int | None, c: dict, title: str | None = None) -> tuple[str, int | None]:
    """견적 하나의 셈 — (글, 합계)."""
    r = calc(q, n, c.get("places"))
    head = title or (title_of(q["name"]) if q["name"] != ONE else f"{n}{q['unit']}" if n else "말씀하신 값")
    md = f"**{head}**" + "".join(f"\n- {x}" for x in r["rows"])
    if _OVER in r["need"]:
        return md + "\n- 합계: 할인이 값보다 커서 내지 않았어요. 할인 금액을 다시 확인해 주세요", None
    if r["need"]:
        return md + f"\n- 합계: **{'·'.join(r['need'])}**{_ul(r['need'][-1])} 알려 주시면 셈해 드려요", None
    md += f"\n- 합계: **{r['total']:,}원**"
    if s := against(r["total"], q.get("cap") or cap_of(c), c):
        md += f"\n\n{s}"
    return md, r["total"]


def title_of(name: str) -> str:
    return f"견적 {name}" if len(name) == 1 else name


def _ul(w: str) -> str:
    from app.services.chat.talk_gate import josa

    return josa(w, "을", "를")


def boxes(b: dict) -> list[dict]:
    out = []
    for k, n in b["rows"]:
        box = math.ceil(n / b["per"])
        out.append({"k": k, "n": n, "box": box, "all": box * b["per"], "left": box * b["per"] - n})
    return out


def box_md(b: dict, title: str) -> str:
    rs, u, w = boxes(b), b["unit"], b["box"]
    md = f"**{title}**\n" + "\n".join(
        f"- {r['k']} {r['n']}명: {r['box']}{w} = {r['all']}{u} ({r['left']}{u} 남음)"
        if r["left"]
        else f"- {r['k']} {r['n']}명: {r['box']}{w} = {r['all']}{u} (남는 것 없음)"
        for r in rs
    )
    return md + f"\n- 모두 **{sum(r['box'] for r in rs)}{w}, {sum(r['all'] for r in rs)}{u}**"


def kinds(t: str) -> list[list]:
    return [[m["k"], int(m["n"])] for m in _KIND.finditer(_BOX.sub(" ", t)) if not _NOT_KIND.search(m["k"])]


def read(
    text: str | None,
    conds: dict,
    quotes: dict | None,
    price: int | None = None,
    fresh: bool = False,
    cards: bool = False,
) -> dict | None:
    """{'kind': quote·again·box·box_add·box_risk·alt} — 견적을 셈할 말이 아니면 None."""
    from app.services.chat import group_say, quote_pair

    if re.search(r"(?:하루|인당|1인당|매일)\S*\s*(?:\S+\s*)?개씩", text or ""):  # '12명이 사흘, 인당 하루 2개씩' — 날수를 곱해야 해서 여기서 셈하면 12개로 틀린다
        return None
    t, qs = _t(text), quotes or {}
    if (two := quote_pair.read(t, qs, fresh, cards, group_say.live(conds))) is not None:
        return two
    if not 2 <= len(t) <= 160:
        return None
    guess = group_say.supposed(text, conds)
    if (b := _BOX.search(t)) and len(ks := kinds(t)) >= 2 and (guess or _ASK.search(t)):
        return {"kind": "box", "box": {"per": int(b["n"]), "unit": b["u"], "box": b["b"], "rows": ks}}
    if box := qs.get("box"):
        add = [x for x in kinds(t) if x[0] in {k for k, _ in box["rows"]}]
        if add and re.search(r"추가|더|늘", t):
            return {"kind": "box_add", "add": add}
        if re.search(r"과잉|남는|남을|남아|여분|위험", t):
            return {"kind": "box_risk"}
    q = parse(text)
    if q and q["goods"] and q["name"] != ONE and re.search(r"견적|업체", t) and not re.search(r"추천|찾아|보여", t):
        return {"kind": "quote", "q": q}  # '견적 A는 세트당 3만 2천원, 배송비 3천원'
    if (
        q
        and q["ns"]
        and re.search(r"당\s*\d", t)
        and re.search(r"얼마|계산", t)
        and not re.search(r"추천|찾아|보여", t)
    ):
        return {"kind": "quote", "q": q}  # '세트당 3만원이면 40세트 얼마야'
    group = guess or group_say.live(conds) or bool(qs.get("by"))
    if q and group:
        if guess and (q["goods"] or len(q["items"]) >= 2):
            return {"kind": "quote", "q": q}
        if q["goods"] and len(q["items"]) >= 2 and _ASK.search(t):
            return {"kind": "quote", "q": q}
        if (
            qs.get("last")
            and not q["goods"]
            and (
                guess
                or _ASK.search(t)
                or re.search(
                    r"원\s*(?:이?라?면|으로\s*(?:바꾸|하|치)|(?:이|을)?\s*(?:더\s*)?(?:추가|붙|들|더하|넣)\S*면)", t
                )
            )
        ):
            return {"kind": "fix", "q": q}
    if q and not group and _TOTAL_ASK.search(t) and re.search(r"가정|원\s*(?:이?라?고?\s*(?:하|치))?\S{0,2}면|얼마", t):
        if q["goods"]:
            return {"kind": "quote", "q": q}
        if price and any("ship" in x["what"] for x in q["items"]):  # 고른 상품 값에 배송비를 더한다
            goods = {"what": ["goods"], "won": price, "each": True, "times": None, "tax": None, "tax_in": False}
            return {
                "kind": "quote",
                "q": dict(q, items=[goods, *q["items"]], goods=True, ns=q["ns"][:1] or [1], shelf=True),
            }
    if not qs.get("last"):
        return None
    last = (qs.get("by") or {}).get(qs["last"]) or {}
    if (m := re.fullmatch(r"(\d{1,4})\s*(?:세트|개|명|분)(?:이?요|이야|예요|으로)?[.!]?", t)) and not (
        last.get("n") or count_of(conds)
    ):
        return {"kind": "again", "ns": [int(m[1])]}
    if _ALT.search(t):
        return {"kind": "alt"}
    if not q:
        more = group_say.read(text, conds).get("maybe")
        if more and (_SAME.search(t) or _ASK.search(t)):
            return {"kind": "again", "more": more}
        ns = [int(m["n"]) for m in _WHATIF.finditer(t)]
        if ns and (_SAME.search(t) or _ASK.search(t) or len(t) <= 14):
            return {"kind": "again", "ns": ns[:3]}
    return None


_END = "말씀하신 값으로만 셈한 것이라 **조건에는 넣지 않았어요.** 실제 값은 판매처 견적을 받아 보셔야 해요."


def answer(got: dict, c: dict, quotes: dict | None) -> tuple[str, dict]:
    """(글, 새 quotes)."""
    qs = {**(quotes or {}), "by": dict((quotes or {}).get("by") or {})}
    kind, n0 = got["kind"], count_of(c)
    qs.pop("ask", None)
    if kind == "pair":
        for q in got["qs"]:
            qs["by"][q["name"]] = dict(q, n=q["ns"][0] if q["ns"] else None)
        for k in [k for k in qs["by"] if k not in {q["name"] for q in got["qs"]}]:
            del qs["by"][k]
        qs["last"], qs["vs"] = got["qs"][-1]["name"], True
        return vs_md(qs, c, got["ns"]), qs
    if kind == "vs":
        for k in qs["by"]:
            if got["ns"]:
                qs["by"][k] = dict(qs["by"][k], n=got["ns"][0])
        qs["vs"] = True
        return vs_md(qs, c, got["ns"]), qs
    if kind == "none":
        return (
            "아직 셈한 견적이 없어요. 상품값과 수량, 배송비를 말씀해 주시면 합계를 내고 할인이나 다른 업체 견적과도 견줘 드릴게요.",
            qs,
        )
    if kind == "rate":
        for k, q in qs["by"].items():
            qs["by"][k] = dict(q, items=[dict(x, tax=got["rate"]) if x.get("tax") == 0 else x for x in q["items"]])
        if len(_named(qs)) >= 2:
            return vs_md(qs, c), qs
        q = qs["by"][qs["last"]]
        return f"{one_md(q, q.get('n') or n0, c)[0]}\n\n{_END}", qs
    if kind == "vs_one":
        k = title_of(got["name"])
        return (
            f"지금은 **{k}** 값만 알고 있어요. 견줄 다른 견적의 상품값과 배송비를 알려 주시면 합계로 견줘 드릴게요.",
            qs,
        )
    if kind == "which":
        qs["ask"] = got["q"]
        return f"어느 견적에 넣어 셈할까요? **{', '.join(got['names'])}** 가운데 하나나 '둘 다'라고 말씀해 주세요.", qs
    if kind == "box":
        qs["box"] = got["box"]
        return box_md(got["box"], "박스로 살 때") + _box_end(c), qs
    if kind == "box_add":
        was = qs["box"]
        plus = dict(map(tuple, got["add"]))
        new = dict(was, rows=[[k, n + plus.get(k, 0)] for k, n in was["rows"]])
        qs["box_more"] = new
        total = sum(n for _, n in new["rows"])
        return (
            box_md(new, f"{total}명이 될 때")
            + "\n\n종류마다 다시 올림한 값이에요. 앞의 박스 수에 추가분만 더한 것과 다를 수 있어요."
            + _box_end(c)
        ), qs
    if kind == "box_risk":
        return risk_md(qs, c), qs
    if kind == "quote":
        q = got["q"]
        qs["by"][q["name"]], qs["last"] = dict(q, n=q["ns"][0] if q["ns"] else None), q["name"]
        if len(q["ns"]) > 1:
            return _many(q, q["ns"], c), qs
        md, total = one_md(q, q["ns"][0] if q["ns"] else n0, c)
        left = _left(q)
        if left and total is not None:
            md += f"\n\n말씀하지 않으신 **{', '.join(left)}**{_ul(left[-1])} 확인하면 합계가 달라질 수 있어요."
        if s := versus(qs, c):
            md += f"\n\n{s}"
        qs["vs"] = q["name"] != ONE and len([k for k in qs["by"] if k != ONE]) >= 2
        return f"{md}\n\n{_END}", qs
    if kind == "fix" and got.get("who"):
        return _fix(got, qs, c), qs
    q = dict(qs["by"][qs["last"]])
    if kind == "fix":
        new = got["q"]["items"]
        kinds_ = {w for x in new for w in x["what"]}
        q["items"] = [x for x in q["items"] if not kinds_ & set(x["what"])] + new
        qs["by"][q["name"]] = q
        md, _ = one_md(q, q.get("n") or n0, c)
        return f"그 값만 바꿔 다시 셈했어요.\n\n{md}\n\n{_END}", qs
    base = q.get("n") or n0
    if kind == "again":
        ns = got.get("ns") or ([base, base + got["more"]] if base else [])
        if not ns:
            return "지금 몇 명인지 먼저 알려 주시면 두 경우를 나눠 셈해 드릴게요.", qs
        if qs.get("vs") and not got.get("more"):
            if len(ns) == 1 and not base:
                qs["by"] = {k: dict(v, n=ns[0]) for k, v in qs["by"].items()}
            return vs_md(qs, c, ns), qs
        if got.get("more"):
            qs["more"] = ns[-1]
            head = f"확정은 **{base}명** 그대로 두고, {got['more']}명이 더 오는 경우를 따로 셈했어요.\n\n"
            return head + _many(q, ns, c), qs
        if not base:  # 수량 없이 말한 견적에 이제 수량을 말했다
            qs["by"][q["name"]] = dict(q, n=ns[0], ns=ns)
        return _many(q, ns, c), qs
    return alt_md(q, qs.get("more") or base, c), qs


def _many(q: dict, ns: list[int], c: dict) -> str:
    md = "\n\n".join(one_md(q, n, c, f"{n}{q['unit']}일 때")[0] for n in ns)
    if any("ship" in x["what"] and not x["each"] for x in q["items"]):
        md += "\n\n배송비는 수가 늘어도 한 번만 낸다고 봤어요."
    return f"{md}\n\n{_END}"


def _box_end(c: dict) -> str:
    from app.services.chat import group_say

    rows = group_say.summary(c)
    return (
        "\n\n연습으로 셈한 것이라 **종류별 수량으로 정하지 않았어요.**"
        + (f" 지금 조건은 그대로예요: {' · '.join(rows)}." if rows else "")
        + " 종류를 섞어 살 수 있는지와 최소 주문 수량은 판매처에 확인하셔야 해요."
    )


def risk_md(qs: dict, c: dict) -> str:
    out = []
    for b in (qs.get("box"), qs.get("box_more")):
        if not b:
            continue
        rs = boxes(b)
        left = ", ".join(f"{r['k']} {r['left']}{b['unit']}" for r in rs if r["left"]) or "없음"
        out.append(
            f"- **{sum(r['n'] for r in rs)}명일 때**: {sum(r['box'] for r in rs)}{b['box']}, {sum(r['all'] for r in rs)}{b['unit']}. 남는 것: {left}"
        )
    return (
        "**앞에서 연습한 수량으로 본 남는 양**\n"
        + "\n".join(out)
        + "\n\n인원이 정해지기 전에 많은 쪽으로 사면 오지 않은 분만큼 더 남아요. 종류별 수가 바뀌면 박스 수도 달라져요."
        "\n\n**먼저 확인할 것**\n- 받는 분들이 고른 종류별 수\n- 종류를 섞어 살 수 있는지\n- 박스 단위와 최소 주문 수량\n"
        "- 나중에 더 살 수 있는지, 남으면 반품되는지\n- 배송비와 받는 날\n\n종류별 수량은 아직 정하지 않은 것으로 두었어요."
    )


def total_of(q: dict, c: dict) -> int | None:
    r = calc(q, q.get("n") or count_of(c), c.get("places"))
    return None if r["need"] else r["total"]


def _basis(q: dict) -> bool:
    return all(x.get("tax_in") or x.get("tax") for x in q["items"] if x["what"] not in (["off"], ["tax"])) or any(
        x["what"] == ["tax"] for x in q["items"]
    )


def _named(qs: dict) -> list[tuple[str, dict]]:
    from app.services.chat import quote_pair

    by = qs.get("by") or {}
    return [(k, by[k]) for k in sorted(by, key=quote_pair.order) if k != ONE]


def versus(qs: dict, c: dict, n: int | None = None) -> str | None:
    """이름 붙인 견적이 둘 이상이면 견준다. n = 이번에 견줄 수량."""
    from app.services.chat.talk_gate import josa

    qs_ = [(k, dict(q, n=n) if n else q) for k, q in _named(qs)]
    rows = [(k, total_of(q, c), q) for k, q in qs_]
    if len(rows) < 2 or any(t is None for _, t, _ in rows):
        return None
    ns = [q.get("n") or count_of(c) for _, _, q in rows]
    if len(set(ns)) > 1:  # 수량이 다르면 합계가 아니라 하나 값으로 견준다
        if not all(ns):
            return "수량을 말씀하지 않은 견적이 있어 합계로 견줄 수 없어요. 견적마다 몇 개 값인지 알려 주세요."
        rows = [(k, round(t / m), q) for (k, t, q), m in zip(rows, ns, strict=True)]
        md = "**견적 비교** (수량이 달라 하나 값으로 견줬어요)\n"
        md += "\n".join(f"- {k}: {m}개, 하나에 약 {t:,}원" for (k, t, _), m in zip(rows, ns, strict=True))
        what = "하나 값"
    else:
        md, what = "**견적 비교**\n" + "\n".join(f"- {k}: {t:,}원" for k, t, _ in rows), "합계"
    lo, hi = min(rows, key=lambda r: r[1]), max(rows, key=lambda r: r[1])
    md += "\n\n" + (
        f"{what}{josa(what, '이', '가')} 같아요."
        if lo[1] == hi[1]
        else f"{what}{josa(what, '은', '는')} **{lo[0]}{josa(lo[0], '이', '가')} {hi[1] - lo[1]:,}원 적어요.**"
        if len(rows) == 2
        else f"{what}{josa(what, '이', '가')} 가장 적은 것은 **{lo[0]}**, 가장 많은 것은 **{hi[0]}**이고 차이는 {hi[1] - lo[1]:,}원이에요."
    )
    return md + _caveat([(k, q) for k, _, q in rows])


def _caveat(rows: list[tuple[str, dict]]) -> str:
    """빠진 배송비·세금 때문에 같은 기준이 아닐 수 있다는 말."""
    from app.services.chat.talk_gate import josa

    short = [k for k, q in rows if "배송비" in _left(q)]
    if len(short) == len(rows):
        more = "배송비" if all(_basis(q) for _, q in rows) else "배송비와 세금"
        return f" 다만 모두 배송비를 말씀하지 않으셔서, {more}에 따라 달라질 수 있어요."
    if short:
        s = "·".join(short)
        return f" 다만 {s}{josa(s, '은', '는')} 배송비를 말씀하지 않으셔서, 같은 기준으로 견준 것이 아니에요."
    no = [k for k, q in rows if not _basis(q)]
    s = "·".join(no)
    return (
        f" 다만 {s}{josa(s, '은', '는')} 세금이 들었는지 알 수 없어 같은 기준으로 견준 것이 아닐 수 있어요."
        if no
        else " 모두 세금까지 넣은 값이에요."
    )


def vs_md(qs: dict, c: dict, ns: list[int] | None = None) -> str:
    """견적마다의 셈과 비교. ns 가 둘 이상이면 수량마다 견준다."""
    from app.services.chat import quote_pair

    rows = _named(qs)
    if ns and len(ns) > 1:
        parts = [f"**{n}개일 때**\n\n{versus(qs, c, n) or ''}".strip() for n in ns]
        return "\n\n".join(parts) + f"\n\n{_END}"
    n = ns[0] if ns else None
    out = [one_md(q, n or q.get("n") or count_of(c), c)[0] for _, q in rows]
    if s := versus(qs, c, n):
        out.append(s)
        if any(x.get("loose") and not x["each"] for _, q in rows for x in q["items"]) and (n or count_of(c)):
            out.append("말씀하신 상품값은 **전체 값**으로 봤어요. 하나 값이면 '개당'이라고 말씀해 주세요.")
    elif not (n or count_of(c)) and (s := quote_pair.no_count_md(rows, c)):
        out = [x.rsplit("\n- 합계", 1)[0] for x in out] + [s + _caveat(rows)]
    return "\n\n".join(out) + f"\n\n{_END}"


def _fix(got: dict, qs: dict, c: dict) -> str:
    """이름을 부른 견적이나 마지막 견적에 할인·새 값을 넣고 다시 셈한다."""
    new, was = got["q"]["items"], {}
    for k in got["who"]:
        q = dict(qs["by"][k])
        was[k] = total_of(q, c)
        gone = {w for x in new for w in x["what"]} | set(got["q"].get("drop") or [])
        gone |= {"off"} if got["q"].get("to") else set()  # '2만원으로 깎아주면'은 할인까지 넣은 새 값이다
        old = next((x for x in q["items"] if "goods" in x["what"]), None)
        put = [
            dict(x, each=old["each"], tax=x["tax"] if x["tax"] is not None else old["tax"], tax_in=old["tax_in"])
            if old and "goods" in x["what"] and x["won"] <= old["won"] * 2 and x["won"] * 2 >= old["won"]
            else x
            for x in new
        ]
        items = [x for x in q["items"] if not gone & set(x["what"])] + put
        q["items"] = sorted(items, key=lambda x: list(_SAY).index(x["what"][0]))
        if ns := got["q"].get("ns"):
            q["n"] = ns[0]
        qs["by"][k], qs["last"] = q, k
    cut = any(x["what"] == ["off"] for x in new)
    head = (
        "할인을 빼고 다시 셈했어요."
        if got["q"].get("drop")
        else "할인을 넣어 다시 셈했어요."
        if cut
        else "그 값만 바꿔 다시 셈했어요."
    )
    if qs.get("vs") and len(_named(qs)) >= 2:
        return f"{head}\n\n{vs_md(qs, c)}"
    k = got["who"][-1]
    md, total = one_md(qs["by"][k], qs["by"][k].get("n") or count_of(c), c)
    if cut and total is not None and was[k] is not None and was[k] > total and not got["q"].get("ns"):
        md += f"\n\n앞에서 셈한 {was[k]:,}원보다 **{was[k] - total:,}원 적어요.**"
    return f"{head}\n\n{md}\n\n{_END}"


def alt_md(q: dict, n: int | None, c: dict) -> str:
    """예산을 올리지 않고 맞추는 길 — 포장을 그대로 두면 상품값이 얼마까지인지, 상품을 그대로 두면 포장비가 얼마까지인지."""
    cap = q.get("cap") or cap_of(c)
    r = calc(q, n, c.get("places"))
    goods = next((x for x in q["items"] if "goods" in x["what"]), None)
    if not cap or not n or r["need"] or not goods or not goods["each"]:
        return "예산은 **올리지 않을게요.** 전체 예산과 한 세트 값, 수량이 모두 있어야 얼마나 낮춰야 하는지 셈할 수 있어요."
    md = f"예산은 **올리지 않을게요.** {n}{q['unit']}일 때 합계는 {r['total']:,}원이에요. {against(r['total'], cap, c)}"
    if r["total"] <= cap:
        left = _left(q)
        return (
            md
            + " 지금 값이면 바꾸지 않아도 돼요."
            + (f" 다만 **{', '.join(left)}**{_ul(left[-1])} 말씀하지 않으셔서 넣지 않았어요." if left else "")
        )
    rate = 1 + (goods.get("tax") or 0) / 100
    room = cap - (r["total"] - round(goods["won"] * n * rate))
    top = int(room / n / rate)
    out = [
        f"**상품을 바꾸는 안**: 포장과 배송을 그대로 두면 상품은 한 {q['unit']}에 **{top:,}원까지**예요."
        if top > 0
        else "**상품을 바꾸는 안**: 포장과 배송만으로 예산을 다 써서 맞출 수 없어요."
    ]
    pack = next((x for x in q["items"] if x["what"] == ["pack"] and x["each"]), None)
    if pack:
        low = int((cap - (r["total"] - pack["won"] * n)) / n)
        out.append(
            f"**포장을 바꾸는 안**: 상품을 그대로 두면 포장은 하나에 **{low:,}원까지**예요. 포장을 아예 빼는 안은 넣지 않았어요."
            if low > 0
            else "**포장을 바꾸는 안**: 상품을 그대로 두면 포장비를 0원으로 해도 예산을 넘어요. 포장만 바꿔서는 맞지 않아요."
        )
    return (
        md + "\n\n" + "\n".join(f"- {x}" for x in out) + "\n\n말씀하신 값으로 셈한 것이고, 견적을 받은 것은 아니에요."
    )
