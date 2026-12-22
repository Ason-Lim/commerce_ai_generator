"""두 업체 견적을 한 번에 견주고, 할인을 넣어 다시 셈할 말을 읽는다 (2026-12-23 사이트 확인에서 나온 빈틈).

'A업체는 개당 3만 2천원, B업체는 3만원인데 20개 사면 어디가 싸?'에 개당 3만 2천원만 조건으로 적었고,
견적 뒤의 '10만원 할인되면?'은 '할인되면'을 상품으로 찾았다.

문장만 읽는다. 검색·AI 호출 없음. 셈은 quote.py 가 한다.
"""

from __future__ import annotations

import math
import re

_TAIL = r"\s*(?:에서는|에서|에는|은|는|이요|요|이|가|에|도|쪽|:)?(?=[\s,.!?]|\d|$)"
_LETTER = r"(?<![A-Za-z0-9])(?:(?:견적|업체)\s*)?(?P<k>[A-Da-d])\s*(?:안|업체|견적|회사|사|판매처|가게|쇼핑몰|몰|농장)?"
_WORD = (
    r"(?<![가-힣A-Za-z0-9])(?P<w>첫\s*번째|두\s*번째|세\s*번째|한\s*곳|1곳|한쪽|다른\s*(?:곳|업체|쪽|견적|데)|"
    r"[가나다](?=\s*(?:업체|견적|안)(?:은|는|이|가))|쿠팡|네이버|(?:마켓)?컬리|이마트|홈플러스|롯데마트|코스트코|옥션|[Gg지]마켓|11번가|"
    r"(?!(?:두|이|그|각|몇|모든|어느|어떤)\s*업체)[가-힣A-Za-z0-9]{1,8}(?:업체|농장|상회|유통|상사))"
    r"\s*(?:업체|견적|곳|안)?"
)
_WHO = re.compile(rf"(?:{_LETTER}|{_WORD}){_TAIL}")
_BOTH = re.compile(r"둘\s*(?:다|모두)|두\s*(?:곳|업체|견적|군데)\s*(?:다|모두)|2곳\s*(?:다|모두)|양쪽\s*(?:다|모두)?")
_SHOPPING = re.compile(r"추천|찾아|보여|검색")
_OFF_WORD = r"(?:할인|쿠폰|깎|에누리|네고|싸게|빼\s*(?:주|준)|[Dd][Cc]|디씨)"
_PCT = r"(?P<{}>\d{{1,2}}(?:\.\d)?)\s*(?:%|퍼센트|프로)"
PCT_OFF = re.compile(
    rf"(?P<on>(?:전체|총액|합계|총)\S*\s*(?:에서\s*)?)?(?:{_PCT.format('a')}\s*(?:를|을|만|만큼|정도)?\s*(?:더\s*)?{_OFF_WORD}"
    rf"|할인율?\s*(?:은|이|을)?\s*{_PCT.format('b')})"
)
OFF_TAIL = re.compile(
    r"\s*(?:씩|정도|만)?\s*(?:을|를)?\s*(?:더\s*)?(?:(?:할인|쿠폰|에누리|네고|싸게)(?=[가-힣?.!]|\s*$|\s+(?:받|해|되|돼|들|적))|깎|빼\s*(?:주|준))"
)
TO_TAIL = re.compile(r"\s*(?:으로|로|까지)\s*(?:더\s*)?(?:할인|깎|내려|낮|해\s*주|맞춰)")
_NO_OFF = re.compile(r"할인\S*\s*(?:없|빼|취소|안\s*(?:되|돼|받|해)|못)")
_IF_OFF = re.compile(r"면|때|경우|얼마|[?]|[준된]대|[준된]다|받|적용|계산|빼|하자|해\s*줘$")
_SUM_ASK = re.compile(r"견적|업체|계산|합계|총|얼마")
_WHICH = re.compile(
    r"둘|두\s*(?:업체|곳|견적|군데)|2곳|어디|어느|뭐가|뭘|누가|(?<![A-Za-z])[A-Da-d](?![A-Za-z]).*(?<![A-Za-z])[A-Da-d](?![A-Za-z])|견적|업체"
)
_CHEAP = re.compile(r"싸|싼|쌀까|저렴|적(?:어|은|게)|유리|이득|나아|나은|낫|비교|견줘|견주|차이|예산")


_RATE = re.compile(
    r"(?:(?:부가세|세금|부가가치세|VAT)\s*(?:은|는|이|가)?\s*)?(\d{1,2}(?:\.\d)?)\s*(?:%|퍼센트|프로)\S{0,6}[.?!]?",
    re.I,
)
_ONLY_OFF = re.compile(
    rf"(?:거기서\s*|여기서\s*|만약\s*(?:에\s*)?)?\S{{1,12}}\s*(?:원|%|퍼센트|프로)?\s*(?:을\s*)?(?:더\s*)?{_OFF_WORD}\s*\S{{0,3}}\s*\S{{0,4}}면[?.]?"
)
_ONLY_VS = re.compile(
    r"(?:둘|두\s*(?:업체|곳|견적|군데)|2곳)\s*(?:중\s*(?:에\s*(?:서\s*)?)?)?(?:어디|어느\s*\S{1,3}|뭐|누)(?:가|이)?\s*(?:더\s*)?\S{1,6}[?.]?"
)


_TOPIC = re.compile(r"(?:^|[\s,.])(배송비|택배비|포장비)\s*(?:은|는)?$")


_DEAL = re.compile(
    r"견적|업체|(?<![A-Za-z])[A-Da-d]\s*(?:사|회사|판매처|가게|쇼핑몰|몰|농장)|당\s*\d|단가|공급가|부가세|세금"
)


def key(m: re.Match) -> str:
    if m["k"]:
        return m["k"].upper()
    w = re.sub(r"\s+", "", m["w"])
    if w in ("1곳", "한곳", "한쪽"):
        return "한 곳"
    if w.startswith("다른"):
        return "다른 곳"
    return re.sub(r"번째$", " 번째", w)


def order(k: str) -> tuple:
    """화면 차례 — A·B·C, 첫 번째·두 번째, 한 곳·다른 곳."""
    return k == "다른 곳", not k.startswith("첫"), k


def names(t: str) -> list[str]:
    return list(dict.fromkeys(key(m) for m in _WHO.finditer(t)))


def pct_off(t: str) -> tuple[dict | None, str]:
    """('10% 할인'을 읽은 줄, 그 말을 뗀 글)."""
    m = PCT_OFF.search(t)
    if not m:
        return None, t
    p = float(m["a"] or m["b"])
    row = {"what": ["off"], "won": 0, "pct": p, "all": bool(m["on"]), "each": False, "times": None}
    return dict(row, tax=None, tax_in=False), f"{t[: m.start()]} {t[m.end() :]}"


def pair(t: str) -> dict | None:
    """한 말에 든 견적 둘 이상 — {'qs': [견적], 'ns': 견줄 수량}. 이름마다 값이 있어야 한다."""
    from app.services.chat import quote

    marks = sorted(
        [(m.start(), m.end(), key(m)) for m in _WHO.finditer(t)]
        + [(m.start(), m.end(), "*") for m in _BOTH.finditer(t)]
    )
    if len({k for *_, k in marks if k != "*"}) < 2 or _SHOPPING.search(t) and not _CHEAP.search(t):
        return None
    segs: dict[str, str] = {}
    topic = ""  # '배송비는 A가 만원이고 B는 무료야'의 '배송비'
    for i, (_, end, k) in enumerate(marks):
        body = topic + t[end : marks[i + 1][0] if i + 1 < len(marks) else len(t)].strip(" ,")
        if m := _TOPIC.search(body):
            topic, body = f"{m[1]} ", body[: m.start()]
        segs[k] = f"{segs[k]}, {body}" if k in segs else body
    both = segs.pop("*", "")
    head = t[: marks[0][0]]
    segs = {k: s for k, s in segs.items() if quote._WON.search(s)}
    if len(segs) < 2:
        return None
    out, cap = [], (quote.parse(t) or {}).get("cap")
    for k, s in segs.items():
        q = quote.parse(f"{s}, {both}" if both else s, name=k, goods=True)
        if not q or not q["goods"]:
            return None
        out.append(dict(q, cap=cap))
    # 한쪽은 하나 값, 한쪽은 전체 값으로 갈라 읽지 않는다
    loose = [x for q in out for x in q["items"] if x.get("loose")]
    if loose and any(x["each"] for x in loose):
        for x in loose:
            x["each"] = True
    own = [q["ns"] for q in out]
    shared = quote.counts(head) or quote.counts(both)
    if not shared and own[-1] and not any(own[:-1]):
        shared = own[-1]
    if not shared:
        shared = next((n for n in own if n), [])[:1]
        for q in out:
            q["ns"] = q["ns"][:1] or shared
        same = len({tuple(q["ns"]) for q in out}) == 1
        return {"qs": out, "ns": shared if same else []}
    for q, n in zip(out, own, strict=True):
        q["ns"] = n[:1] if n and n != shared else shared[:1]
    return {"qs": out, "ns": shared if all(q["ns"] == shared[:1] for q in out) else []}


def read(t: str, qs: dict, fresh: bool, cards: bool = False, live: bool = False) -> dict | None:
    """{'kind': pair·vs·vs_one·fix·which} — 견주거나 할인을 넣는 말이 아니면 None. fresh = 바로 앞 답이 견적이었나."""
    from app.services.chat import quote

    # 'A는 6천 원, B는 8천 원이네. A가 낫지?'는 보던 상품의 값 이야기다 — price_talk 가 답한다
    deal = live or fresh or _DEAL.search(t) or any(m["w"] for m in _WHO.finditer(t)) or quote.counts(t)
    if len(t) <= 300 and deal and (got := pair(t)):
        return dict(got, kind="pair")
    by = qs.get("by") or {}
    if not qs.get("last"):  # 견적이 없는데 '할인되면'·'어디'를 상품으로 찾지 않는다
        if re.search(r"\d", t) and _ONLY_OFF.fullmatch(t):
            return {"kind": "none"}
        return {"kind": "none"} if not cards and _ONLY_VS.fullmatch(t) and _CHEAP.search(t) else None
    if len(t) > 160 or _SHOPPING.search(t):
        return None
    if (m := _RATE.fullmatch(t)) and any(x.get("tax") == 0 for v in by.values() for x in v["items"]):
        return {"kind": "rate", "rate": float(m[1])}
    named = [k for k in by if k != quote.ONE]
    who = [k for k in names(t) if k in by]
    many = bool(qs.get("vs")) and len(named) >= 2
    if _BOTH.search(t) and many:
        who = named
    if (ask := qs.get("ask")) and fresh and who and not re.search(r"\d", t):
        return {"kind": "fix", "q": ask, "who": who}
    q = quote.parse(t, goods=bool(who))
    near = fresh or who or _SUM_ASK.search(t)
    if near and _NO_OFF.search(t) and any(x["what"] == ["off"] for v in by.values() for x in v["items"]):
        return {"kind": "fix", "q": {"items": [], "drop": ["off"]}, "who": who or (named if many else [qs["last"]])}
    off = q and (q.get("to") or any(x["what"] == ["off"] for x in q["items"]))
    if q and near and not (q["goods"] and not (q.get("to") or who)):
        if (off and _IF_OFF.search(t)) or (who and (fresh or re.search(r"면|때|경우|얼마|[?]", t))):
            if who or not many:
                return {"kind": "fix", "q": q, "who": who or [qs["last"]]}
            return {"kind": "which", "q": q, "names": named}
    if q or len(t) > 60 or not (_WHICH.search(t) and _CHEAP.search(t)):
        return None
    if not (fresh or re.search(r"견적|업체", t)):
        return None
    if len(named) >= 2:
        ns = quote.counts(t)
        return {"kind": "vs", "ns": ns}
    return {"kind": "vs_one", "name": named[0]} if named else None


def _line(q: dict, c: dict) -> tuple[float, float] | None:
    """합계 = 하나마다 드는 값 × 수량 + 한 번 드는 값."""
    from app.services.chat import quote

    a, b = (quote.calc(q, n, c.get("places")) for n in (1000, 2000))
    if a["need"] or b["need"]:
        return None
    each = (b["total"] - a["total"]) / 1000
    return each, a["total"] - each * 1000


def no_count_md(rows: list[tuple[str, dict]], c: dict) -> str | None:
    """수량을 모를 때 — 하나 값과, 몇 개부터 어느 쪽이 적은지."""
    from app.services.chat.talk_gate import josa

    got = [(k, _line(q, c)) for k, q in rows]
    if len(got) < 2 or any(v is None for _, v in got):
        return None
    ask = "**수량**을 알려 주시면 합계로 견줘 드려요."
    if len(got) > 2:
        return ask
    (k1, (a1, b1)), (k2, (a2, b2)) = sorted(got, key=lambda r: (r[1][0], r[1][1]))  # k1 = 하나 값이 적은 쪽
    n1, n2 = f"{k1}{josa(k1, '이', '가')}", f"{k2}{josa(k2, '이', '가')}"
    if a1 == a2:
        md = "하나 값도 한 번 드는 값도 같아요." if b1 == b2 else f"몇 개를 사도 **{n1} {b2 - b1:,.0f}원 적어요.**"
        return f"{md} {ask}" if b1 != b2 else md
    k = 1 if b1 <= b2 else math.floor((b1 - b2) / (a2 - a1)) + 1
    each = f"하나마다 드는 값은 **{n1} {a2 - a1:,.0f}원 적어요.**"
    if k <= 1:
        return f"{each} 몇 개를 사도 {n1} 적어요. {ask}"
    return f"{each} 한 번 드는 값까지 더하면 **{k:,}개부터 {n1} 적고**, 그보다 적게 사면 {n2} 적거나 같아요. {ask}"
