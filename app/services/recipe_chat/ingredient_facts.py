"""열린 레시피에서 한 문장에 여러 재료를 말했을 때 — 절마다 재료·수량·있음/없음을 묶는다 (2026-12-21 사용자 PDF '스테이크').

무엇이 잘못됐나: '부채살 400g 있고 두 조각이야. 버터는 없어'를 문장 통째로 읽어 **버터 400g**으로 저장했다 (레시피에 있는 이름이
버터뿐이고 수량도 하나뿐이라). '버터 사러 갈 생각은 없어. 지금 있는 식용유로'는 **식용유 없음**으로 저장했다.

- 절(…있고 / …는데 / 마침표)마다 이름을 찾고, 그 절의 수량·부정만 그 이름에 붙인다. 이름 없는 절('두 조각이야')은 앞 이름을 잇는다.
- '사러 갈 생각은 없어'는 보유가 아니라 구매 계획이다 (no_buy). '지금 있는 식용유'는 있음 · 양 미확인이다.
- 레시피에 없는 고기 부위(부채살)는 레시피의 같은 고기 자리(소고기 등심)에 쓴다 — 다른 고기면 잇지 않는다.
- 말하지 않은 것은 만들지 않는다. 읽은 것이 한 재료의 단순한 말이면 예전 길(_stock·_judgement)이 그대로 받는다.
AI 호출 없음.
"""

from __future__ import annotations

import re

from app.services.recipe_chat import parsing

CUTS = {
    "beef": "꽃등심 부채살 부챗살 살치살 채끝살 채끝 토시살 치마살 안창살 갈비살 우둔살 홍두깨살 업진살 차돌박이 제비추리 등심 안심 양지 사태",
    "pork": "앞다리살 뒷다리살 항정살 가브리살 갈매기살 삼겹살 목살 등심 안심",
    "chicken": "닭가슴살 닭다리살 닭안심",
}
_KIND = {"beef": r"소고기|쇠고기|한우|스테이크", "pork": r"돼지|돈육|삼겹|목살", "chicken": r"닭"}
_PRED = re.compile(
    r"(?:있|없|이|샀|남았|했|됐|싫|많|적|뀌었|바뀌었)(?:고|는데|은데|지만|으며|으니까)$|(?:인데|이고|아니고)$"
)
_NO_BUY = re.compile(
    r"(?:사러|살|구매\S*|구입\S*|장\s*보\S*)\s*(?:\S+\s+){0,1}?\S*(?:생각|계획|마음|필요)\S{0,2}\s*(?:도\s*)?(?:없|아니|안)"
    r"|(?:더\s*)?안\s*(?:살|사)(?![가-힣]*\s*(?:돼|되))|(?:더\s*)?사지\s*(?:않|말|마)|안\s*늘리|(?:더\s*)?사기\s*싫"
)
_ABSENT = re.compile(r"없어|없고|없음|없다|없네|없는데|없지만|다\s*떨어|다\s*썼")
_HAVE = re.compile(r"(?<![맛멋수])(?<!재미)(?<!상관)(?<!수\s)있(?:어|고|음|는데|지만|네|다|습)|남았|남아")
_HAVING = re.compile(r"(?:지금|집에|냉장고에|이미)?\s*(?<!수\s)(?<!수)(?:있는|남은|가진)\s*$")
_N = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5}
_PIECE = re.compile(r"(\d+|한|두|세|네|다섯)\s*(조각|덩이|덩어리|토막)")
_TOTAL = re.compile(r"합쳐|합해|합친|전체|총|모두|다\s*해서")
_EACH = re.compile(r"각각|각자|조각\s*당|한\s*(?:조각|덩이|토막)\S{0,2}\s*(?:에\s*)?\d|씩")
_NOT_EACH = re.compile(
    r"(?:한\s*(?:조각|덩이|토막)\S{0,2}|조각\s*당|각각)\s*(?:\d+\s*(?:g|그램)\S{0,2})?\s*(?:이|가)?\s*아니"
)
_ASKS = re.compile(r"\?|어떻게|대신\s*(?:뭐|무엇|쓸)|없으면|돼\s*$|될까|되나|알려\s*줘|찾아|추천|보여")


def cut_in(text: str, kind: str | None) -> str | None:
    """문장 속 고기 부위 이름 (긴 이름 먼저). kind 가 있으면 그 고기의 부위만."""
    names = [w for k, v in CUTS.items() if kind in (None, k) for w in v.split()]
    return next((w for w in sorted(set(names), key=len, reverse=True) if w in (text or "")), None)


def main_meat(materials: list[dict]) -> tuple[dict, str] | None:
    """레시피의 고기 재료 하나와 그 종류 — 고기가 둘 이상이면 None (짐작해서 고르지 않는다)."""
    hits = []
    for m in materials:
        kind = next((k for k, rx in _KIND.items() if re.search(rx, m["name"])), None)
        if not kind and (c := cut_in(m["name"], None)):
            kind = "beef" if c in CUTS["beef"].split() else "pork" if c in CUTS["pork"].split() else "chicken"
        if kind and not re.search(r"육수|다시|소스|기름", m["name"]):
            hits.append((m, kind))
    return hits[0] if len(hits) == 1 else None


def clauses(text: str) -> list[str]:
    """'부채살 400g 있고 두 조각이야. 버터는 없어' → ['부채살 400g 있고', '두 조각이야', '버터는 없어']."""
    out: list[str] = []
    for sent in re.split(r"(?<!\d)[.!?\n,]+|[.!?\n,]+(?!\d)", text or ""):
        cur: list[str] = []
        for w in sent.split():
            cur.append(w)
            if _PRED.search(w):
                out.append(" ".join(cur))
                cur = []
        if cur:
            out.append(" ".join(cur))
    return [c for c in out if c.strip()]


def _names(clause: str, materials: list[dict], meat) -> list[dict]:
    """절에 나온 재료들 — [{'name': 레시피 이름, 'use': 손님이 말한 부위|None, 'at': 자리}]."""
    out, rest = [], clause
    if meat:
        m, kind = meat
        cut = cut_in(clause, kind)
        if cut:
            same = cut in m["name"]
            out.append({"name": m["name"], "use": None if same else cut, "at": clause.find(cut), "said": cut})
            rest = rest.replace(cut, " " * len(cut))
        elif hit := re.search(r"(?<![가-힣])(?:소고기|쇠고기|돼지고기|닭고기|고기)", clause):
            if hit[0] == "고기" or re.search(_KIND[kind], hit[0]):
                out.append({"name": m["name"], "use": None, "at": hit.start(), "said": hit[0]})
                rest = rest.replace(hit[0], " " * len(hit[0]))
    for m in materials:
        word = re.sub(r"\s*\([^)]*\)\s*", "", m["name"]).strip()
        at = rest.find(word)
        if len(word) >= 2 and at >= 0 and not any(o["name"] == m["name"] for o in out):
            if at and re.match(r"[가-힣]", rest[at - 1]):  # '무염버터'의 '버터'처럼 다른 낱말의 뒷부분
                continue
            out.append({"name": m["name"], "use": None, "at": at, "said": word})
    return sorted(out, key=lambda o: o["at"])


def read(text: str, materials: list[dict]) -> list[dict]:
    """[{'name','use','status': have|absent|None,'amount': (값,단위,말)|None,'pieces','basis': total|each|None,'no_buy','source'}]"""
    meat = main_meat(materials)
    facts: dict[str, dict] = {}
    last: str | None = None
    for cl in clauses(text):
        named = _names(cl, materials, meat)
        amounts = parsing.drop_negated(cl, parsing.stock_amounts(cl))
        piece = _PIECE.search(cl)
        if not named:
            if last and (amounts or piece):  # '두 조각이야' — 앞에서 말한 재료
                f = facts[last]
                if amounts and not f["amount"]:
                    f["amount"] = amounts[0]
                if piece:
                    f["pieces"] = int(_N.get(piece[1]) or piece[1])
                f["basis"] = f["basis"] or _basis(cl)
                f["source"] += " · " + cl
            continue
        no_buy = bool(_NO_BUY.search(cl))
        absent = not no_buy and bool(_ABSENT.search(cl))
        have = not no_buy and not absent and bool(_HAVE.search(cl))
        for n in named:
            f = facts.setdefault(
                n["name"],
                {k: None for k in ("status", "amount", "pieces", "basis")}
                | {"name": n["name"], "use": n["use"], "said": n["said"], "no_buy": False, "source": ""},
            )
            f["use"] = f["use"] or n["use"]
            having = bool(_HAVING.search(cl[: n["at"]]))  # '지금 있는 식용유로'
            if no_buy and not having:
                f["no_buy"] = True
            elif absent and not having:
                f["status"] = "absent"
            elif have or having:
                f["status"] = "have"
            f["source"] = (f["source"] + " · " if f["source"] else "") + cl
            last = n["name"]
        if amounts and not absent:
            # 수량은 바로 앞에 나온 이름에 붙인다 ('마늘 3개랑 버터 50g 있어')
            for a in amounts:
                at = cl.find(a[2])
                owner = [n for n in named if n["at"] < at]
                f = facts[(owner[-1] if owner else named[0])["name"]]
                f["amount"], f["status"] = f["amount"] or a, f["status"] or "have"
        if piece:
            f = facts[named[-1]["name"]]
            f["pieces"], f["basis"] = int(_N.get(piece[1]) or piece[1]), _basis(cl)
    return [f for f in facts.values() if f["status"] or f["amount"] or f["no_buy"] or f["pieces"]]


def _basis(clause: str) -> str | None:
    if _TOTAL.search(clause):
        return "total"
    return "each" if _EACH.search(clause) and not _NOT_EACH.search(clause) else None


def handles(text: str, facts: list[dict]) -> bool:
    """예전 길이 잘못 읽는 말만 받는다 — 레시피에 없는 부위 · 재료 둘 이상 · 사지 않겠다는 말."""
    if not facts or _ASKS.search(text or ""):
        return False
    return len(facts) > 1 or any(f["use"] or f["no_buy"] or f["pieces"] for f in facts)


def piece_fix(text: str) -> dict | None:
    """'아, 한 조각 400g 아니고 두 조각 합쳐서.' → {'pieces': 2, 'basis': 'total', 'amount': 400g|None}."""
    t = " ".join((text or "").split())
    if len(t) > 50 or _ASKS.search(t) or not (_NOT_EACH.search(t) or _TOTAL.search(t) or _EACH.search(t)):
        return None
    rest = _NOT_EACH.sub(" ", t)
    rest = re.sub(r"(?:합쳐|합친|전체|총|모두)\S*\s*(?:이|가)?\s*아니\S*", " ", rest)
    basis = _basis(rest)
    piece = _PIECE.search(rest)
    amounts = parsing.amounts(rest) or parsing.amounts(t)
    if not basis or not (piece or amounts):
        return None
    pieces = int(_N.get(piece[1]) or piece[1]) if piece else None
    if basis == "each" and pieces == 1:  # '한 조각에 200g' — 개수가 아니라 단위다
        pieces = None
    return {"basis": basis, "pieces": pieces, "amount": amounts[0] if amounts else None}


# ── 레시피 맞추기 ─────────────────────────────────────────────────────────────────────────────────────────────────
def adapt_steps(steps: list[str], swap: dict[str, str], gone: list[str]) -> list[str]:
    """순서 글에서 바꾼 재료 이름을 바꾸고, 없는 재료를 나열에서 뺀다 (양·시간·온도는 그대로)."""
    out = []
    for s in steps:
        for old, new in swap.items():
            s = re.sub(re.escape(old), new, s)
        for g in gone:
            w = re.escape(re.sub(r"\s*\([^)]*\)", "", g).strip())
            s = re.sub(rf"(?<![가-힣]){w}(?:\([^)]*\))?\s*(?:,|와|과)\s*", "", s)
            s = re.sub(rf"\s*,\s*{w}(?:\([^)]*\))?(?=[을를이가은는과와\s])", "", s)
        out.append(s)
    return out


def steps_with(steps: list[str], name: str) -> list[int]:
    w = re.sub(r"\s*\([^)]*\)", "", name).strip()
    return [i for i, s in enumerate(steps, 1) if w in s]
