"""단체·선물 준비의 숫자를 바르게 읽는다 (2026-12-22 큐레이션·선물 측정 140차례).

측정에서 '1인당 7천~1만 원'에 40명이 1명으로, '세트당 5만 원 · 총 250만 원'이 총 5만 원으로, '세트 18,500원이라 가정하면'에
총 60만 원이 18,500원으로 바뀌었다. 숫자가 무엇의 숫자인지부터 나눈다.

- 몇 명·몇 곳·몇 세트: '서른 분' · '쉰 곳' · '50세트' (단위를 섞지 않는다 — 주소 47곳과 50세트는 다른 숫자)
- 한 몫의 값: '한 분당' · '세트당' · '개당' — 전체 예산이 아니다
- 전체 예산: '총 · 전체 · 합쳐'와 함께 말한 금액만. 손님이 직접 말한 총액은 한 몫 × 인원으로 덮어쓰지 않는다
- 아직 정하지 않은 수: '열 명 추가될 수 있어' — 확정 인원은 그대로 두고 따로 적는다
- 가정·견적·계산 연습의 숫자: 조건에 넣지 않는다

문장만 읽는다. 검색·AI 호출 없음. 견적 합계는 quote.py, 확인표는 check_sheet.py 가 맡는다.
"""

from __future__ import annotations

import re

_AMT = r"\d[\d,.]*\s*(?:만|천)?\s*(?:\d\s*천\s*)?원?"
_SET_UNIT = re.compile(
    r"(?:한\s*|1\s*)?(?P<u>세트|개|곳|군데|업체|상자|박스)\s*당\s*(?P<rest>\S.*)|(?:한|1)\s*(?P<u2>세트|상자|박스|곳)에\s*(?P<rest2>\d.*)"
)
_WHO_RANGE = re.compile(r"(?:1인당|인당|한\s*(?:사람|명|분)당|1명당|사람당)\s*(?P<rest>\S.*)")
_TOTAL = re.compile(rf"(?:총|전체|통틀어|모두|다\s*합쳐|합쳐서?|합계)[^.?!\d]{{0,20}}(?P<a>{_AMT}.*)")
_GIFT = re.compile(r"거래처|고객사|협력사|기업|임직원|직원|회사|팀|단체|행사|동호회|모임|답례|선물|수강생|학원|강사")
_ROOM = re.compile(
    r"상하지\s*않|보관\S{0,2}\s*(?:쉬운|쉽|편한|간편)|(?:상온|실온)\s*(?:보관|제품|에서|으로|에\s*두)|냉장\s*(?:보관|고)\S{0,2}\s*(?:안\s*(?:돼|되)|어려|못|없)|냉장고도\s*(?:\S+\s*)?없|(?:냉동|냉장)\s*배송\S*\s*(?:안\s*(?:돼|되)|말고|빼|싫)"
)
_FIRM = re.compile(r"거래처|고객사|협력사|기업|임직원|직원|회사|단체|답례품?")
_PLACE = re.compile(r"(?P<n>\d{1,4})\s*(?:곳|군데|개\s*사(?![가-힣])|개\s*업체)")
_SETS = re.compile(r"(?P<n>\d{1,4})\s*세트(?!\s*(?:당|짜리|씩|일\s*때|이면|면))")
_PART_PLACE = re.compile(
    r"\d{1,3}\s*(?:곳|군데|명|분)(?:은|는|만|에는)\s*(?:각각\s*)?\S{1,3}\s*(?:세트|개|상자|박스)\s*씩\S*"
)
_MAYBE = re.compile(
    r"(?:추가\s*)?(?P<n>\d{1,3})\s*(?:명|분)\S{0,2}\s*(?:정도\s*)?(?:더|추가|늘)\S*\s*(?:\S+\s+)?(?:수\s*(?:도|가)?\s*있|지도|미정|모르|몰라)\S*"
    r"|추가\s*(?P<n2>\d{1,3})\s*(?:명|분)\S{0,2}\s*(?:\S+\s+){0,2}(?:미정|모르|몰라|확실)\S*"
)
_FIXED = re.compile(r"확정\S{0,3}\s*(?P<n>\d{1,4})\s*(?:명|분)|(?P<n2>\d{1,4})\s*(?:명|분)\S{0,2}\s*확정")
_IF = re.compile(
    r"(?:라|다)(?:고|는)?\s*가정|가정(?:으로|하에)(?=\s)|가정(?:하면|하자|해\s*보|하에|값|이야|이면)|가상\s*(?:의\s*)?(?:견적|계산|으로)|계산\s*(?:연습|예시)|단순\s*계산|(?:예시|연습)(?:로|삼아)\s"
    r"|(?:라고|다고)\s*치면|견적\s*[A-Ca-c가나다]\s*(?:안)?(?:는|은)|^(?:그리고\s*|또\s*)?[A-Ca-c]\s*(?:안|업체|견적)?\s*(?:는|은)\s.*\d"
    r"|\d+\s*명\s*(?:과|이랑|하고|이나)\s*\d+\s*명\s*(?:일\s*때|이면|기준|안)"
)
_TIER = re.compile(
    rf"(?P<who>[가-힣]{{2,6}}(?:\s[가-힣]{{2,6}})?)?\s*(?P<n>\d{{1,4}})\s*명(?:은|에게는?|한테는?)?\s*(?P<a>{_AMT}\s*대?)"
)
_NO_DOC = re.compile(r"\S{0,3}\s*(?:필요\s*없|안\s*(?:필요|해도|돼도|넣)|없어도|말고|빼)")
DOCS = (
    ("세금계산서", re.compile(r"세금\s*계산서")),
    ("거래명세서", re.compile(r"거래\s*명세서")),
    ("법인카드 영수증", re.compile(r"(?:법인\s*카드\s*)?영수증|법인\s*카드")),
    ("대량 주문 수량", re.compile(r"대량\s*(?:주문|구매|발주)|재고\s*수량")),
    (
        "여러 주소로 나눠 보내기",
        re.compile(
            r"개별\s*(?:주소|배송|발송)|(?:여러|각)\s*(?:주소|곳|군데)\S*\s*(?:배송|발송|보내)|주소\S*\s*\d+\s*곳"
        ),
    ),
    ("띠지·로고", re.compile(r"띠지|로고")),
    ("받는 날", re.compile(r"납기|도착\s*보장")),
)
_FULL = {
    "스무": 20,
    "스물": 20,
    "열": 10,
    "서른": 30,
    "마흔": 40,
    "쉰": 50,
    "예순": 60,
    "일흔": 70,
    "여든": 80,
    "아흔": 90,
    "백": 100,
}
_ONE = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9}
_KO = re.compile(
    rf"(?<![가-힣])(?P<t>{'|'.join(_FULL)})?\s?(?P<o>{'|'.join(_ONE)})?\s*(?P<u>명|분(?!\s*(?:동안|만에|정도\s*(?:끓|굽|볶|조리)))|곳|군데|세트|상자|박스)(?P<d>\s*당|에)?"
)


def norm(text: str | None) -> str:
    """'서른 분' → '30분', '쉰 곳' → '50곳', '마흔 명' → '40명'. '한 분당'·'한 세트에'는 그대로 둔다."""

    def sub(m: re.Match) -> str:
        n = _FULL.get(m["t"] or "", 0) + _ONE.get(m["o"] or "", 0)
        if not n or (m["d"] and n == 1):
            return m[0]
        return f"{n}{m['u']}{m['d'] or ''}"

    from app.services.chat.budget import plain

    return re.sub(r"\s+", " ", plain(_KO.sub(sub, " ".join((text or "").split())))).strip()


def live(conds: dict | None) -> bool:
    """단체·선물 준비 이야기 중인가 — 열 명 이상이거나 세트·받는 곳을 적어 둔 대화."""
    c = conds or {}
    return bool(
        int(c.get("people") or 0) >= 10
        or c.get("sets")
        or int(c.get("places") or 0) >= 2
        or c.get("set_cap")
        or c.get("tiers")
    )


def supposed(text: str | None, conds: dict | None = None) -> bool:
    """가정·견적·계산 연습으로 말한 숫자인가 (조건에 넣지 않는다). '가정용'·'가정집'은 아니다."""
    t = norm(text)
    return bool(
        re.search(r"\d", t) and _IF.search(t) and (live(conds) or _GIFT.search(t) or re.search(r"가상|계산\s*연습", t))
    )


def _cap(rest: str, near: int = 6) -> dict | None:
    """한 몫의 금액 — {'won': 위, 'min': 아래, 'label'}."""
    from app.services.chat.budget import _man, parse_budget

    b = parse_budget(rest[:28])
    if not b or b.get("none") or not b.get("max") or b["span"][0] > near:
        return None
    won = round(b["max"] / 1.1) if b.get("soft") else b["max"]
    label = f"{_man(won)} {'정도' if b.get('soft') else '이하'}" if not b.get("min") else b["label"]
    return {"won": won, "label": label, "span": b["span"], **({"min": b["min"]} if b.get("min") else {})}


def read(text: str | None, conds: dict | None = None) -> dict:
    """이번 말의 단체 숫자 — {'people','places','sets','maybe','who_cap','set_cap','total','tiers','docs'} 가운데 있는 것만."""
    t = norm(text)
    out: dict = {}
    if not t:
        return out
    docs = [name for name, rx in DOCS if (m := rx.search(t)) and not _NO_DOC.match(t[m.end() :])]
    if docs and (live(conds) or _FIRM.search(t)):
        out["docs"] = docs
    tiers = [m for m in _TIER.finditer(t)]
    if len(tiers) >= 2:
        from app.services.chat.budget import parse_budget

        rows = [
            {"who": (m["who"] or "").strip(), "n": int(m["n"]), "label": (parse_budget(m["a"]) or {}).get("label")}
            for m in tiers
        ]
        if all(r["label"] for r in rows):
            return dict(out, tiers=rows, people=sum(r["n"] for r in rows))
    left = t
    if m := _SET_UNIT.search(t):
        rest, u = (m["rest"], m["u"]) if m["rest"] else (m["rest2"], m["u2"])
        if cap := _cap(rest):
            s, e = cap.pop("span")
            out["set_cap"] = dict(cap, per=f"{u}당")
            at = m.end() - len(rest)
            left = t[: m.start()] + " " + t[at + e :]
    if (m := _WHO_RANGE.search(left)) and (cap := _cap(m["rest"])):
        s, e = cap.pop("span")
        out["who_cap"] = cap
        left = left[: m.start()] + " " + left[m.end() - len(m["rest"]) + e :]
    if (m := _TOTAL.search(left)) and (cap := _cap(m["a"], 1)):
        s, e = cap.pop("span")
        out["total"] = cap["label"].replace(" 정도", " 이하")
        left = left[: m.start()] + " " + left[m.end() - len(m["a"]) + e :]
    left = _PART_PLACE.sub(" ", left)
    if m := _MAYBE.search(left):
        out["maybe"] = int(m["n"] or m["n2"])
        left = left[: m.start()] + " " + left[m.end() :]
    if m := _FIXED.search(left):
        out["people"] = int(m["n"] or m["n2"])
    grouped = live(conds) or bool(_GIFT.search(t))
    if grouped and _ROOM.search(t):
        out["room"] = True
    if grouped and (m := _PLACE.search(left)) and int(m["n"]) >= 2:
        out["places"] = int(m["n"])
    if grouped and (m := _SETS.search(left)) and int(m["n"]) >= 5:
        out["sets"] = int(m["n"])
    if (
        "people" not in out
        and grouped
        and (
            m := re.search(
                r"(?<!\d)(\d{2,4})\s*분(?=\s|께|에게|$)(?!\s*(?:동안|만에|안에|이내|거리|정도\s*(?:걸|끓|굽)))", left
            )
        )
    ):
        # '서른 분'은 사람이지만 손님이 숫자로 쓴 '30분'은 시간일 수 있다
        if not re.search(rf"{m[1]}\s*분", text or ""):
            out["people"] = int(m[1])
    return out


def remember(text: str, old: dict, new: dict) -> dict:
    """talk_gate.remember 가 읽은 조건을 단체 숫자로 바로잡는다 — old 는 이번 말 앞의 조건."""
    if supposed(text, old):
        return dict(old)
    got = read(text, old)
    nums = {k: v for k, v in got.items() if k != "docs"}
    if not nums:
        return new
    c = dict(new)
    if "maybe" in got:
        c["maybe"] = got["maybe"]
        for k in ("people", "people_prev"):  # '열 명 추가될 수 있어' — 확정 인원은 바꾸지 않는다
            if k in old:
                c[k] = old[k]
            else:
                c.pop(k, None)
        if c.get("_changed") in ("people", "people_unknown", "new"):
            c.pop("_changed")
        if (
            "people" not in got
            and not old.get("people")
            and (m := re.search(r"(\d{1,4})\s*명", _MAYBE.sub(" ", norm(text))))
        ):
            got["people"] = int(m[1])
    if n := got.get("people"):
        if c.get("people") != n or old.get("people") != n:
            if old.get("people") and old["people"] != n:
                c.update(people_prev=old["people"], _changed="people")
            elif not old.get("people"):
                c["_changed"] = "new"
        c["people"] = n
    if "room" in got:
        c["room_temp"] = True
    for k in ("places", "sets", "tiers", "set_cap"):
        if k in got:
            c[k] = got[k]
    if "tiers" in got:
        c.pop("set_cap", None)  # 받는 분마다 값이 달라졌다
    unit = got.get("who_cap") or got.get("set_cap") or got.get("tiers")
    if unit and "total" not in got:  # 한 몫의 값만 말했다 — 전체 예산은 앞의 것 그대로
        for k in ("budget", "budget_prev", "budget_total"):
            if k in old:
                c[k] = old[k]
            else:
                c.pop(k, None)
    if w := got.get("who_cap"):
        c["unit_cap"] = dict(w, who=True, per="1인당")
    if "total" in got:
        label = got["total"]
        if old.get("budget") and old["budget"] != label:
            c["budget_prev"] = old["budget"]
        c.update(budget=label, budget_total=True, total_said=True)
        if re.search(r"배송비?\S*\s*(?:\S+\s+)?포함|배송비\s*(?:까지|합쳐|더해)", text or ""):
            c["with_ship"] = True
    if (u := c.get("unit_cap")) and u.get("who") and c.get("people") and not c.get("total_said"):
        c.update(budget=f"{u['won'] * c['people']:,}원 이하", budget_total=True)
    return c


def count(c: dict) -> tuple[int, str] | None:
    """한 몫의 값을 곱할 수 — 세트 수가 먼저, 없으면 인원, 없으면 받는 곳."""
    if c.get("sets"):
        return c["sets"], "세트"
    if c.get("people"):
        return c["people"], "명"
    if int(c.get("places") or 0) >= 2:
        return c["places"], "곳"
    return None


def lines(c: dict) -> list[str]:
    """조건 요약에 더할 줄 (talk_gate.cond_lines)."""
    out = []
    if c.get("sets"):
        out.append(f"모두 {c['sets']}세트")
    if int(c.get("places") or 0) >= 2:
        out.append(f"받는 곳 {c['places']}곳")
    if c.get("maybe"):
        out.append(f"{c['maybe']}명은 더 올 수도 있음 (미정)")
    if u := c.get("set_cap"):
        out.append(f"{u['per']} {u['label']}")
    if c.get("room_temp"):
        out.append("상온 보관되는 것 (상품명 표기로만 확인)")
    for x in c.get("tiers") or []:
        out.append(f"{x['who'] + ' ' if x['who'] else ''}{x['n']}명 {x['label']}")
    return out


def sums(c: dict) -> str | None:
    """한 몫의 값 × 수 — 상품값만. 총예산을 따로 말했으면 넘는지도."""
    from app.services.chat.budget import _man, parse_budget

    if c.get("tiers"):
        low = [(x["n"], (parse_budget(x["label"]) or {}).get("min")) for x in c["tiers"]]
        return (
            f"모두 {sum(n for n, _ in low)}명이고, 상품값은 적어도 **{_man(sum(n * w for n, w in low))}**이에요."
            if all(w for _, w in low)
            else None
        )
    u, n = c.get("set_cap"), count(c)
    if not u and (c.get("unit_cap") or {}).get("who"):
        u = c["unit_cap"]
    if not u or not n:
        return None
    hi = u["won"] * n[0]
    lo = u["min"] * n[0] if u.get("min") else None
    md = f"{n[0]}{n[1]}{'이면' if n[1] in ('명', '곳') else '면'} 상품값은 " + (
        f"**{_man(lo)}~{_man(hi)}**이에요."
        if lo
        else f"{'약' if u['label'].endswith('정도') else '많아야'} **{_man(hi)}**이에요."
    )
    if n[1] == "곳":
        md = "한 곳에 하나씩 보낸다고 보면 " + md
    cap = (parse_budget(c.get("budget") or "") or {}).get("max") if c.get("total_said") else None
    if cap and hi > cap:
        md += f" 말씀하신 전체 {c['budget']}를 지키려면 {u.get('per') or '1인당'} {_man(cap // n[0])}까지예요."
    return md


def part_md(text: str, c: dict) -> str | None:
    """'주소는 47곳, 세 곳은 두 세트씩' — 나머지는 하나씩으로 보고 모두 몇 세트인지 맞춰 본다."""
    m = re.search(
        r"(\d{1,3})\s*(?:곳|군데)(?:은|는|만|에는)\s*(?:각각\s*)?(\d{1,2})\s*(?:세트|개|상자|박스)\s*씩", norm(text)
    )
    places = int(c.get("places") or 0)
    if not m or int(m[1]) >= places:
        return None
    n, k = int(m[1]), int(m[2])
    total = places - n + n * k
    md = f"{n}곳은 {k}세트씩, 나머지 {places - n}곳은 1세트씩이면 모두 **{total}세트**예요."
    if c.get("sets") and c["sets"] != total:
        md += f" 말씀하신 {c['sets']}세트와 달라요. 어느 쪽이 맞는지 알려 주세요."
    return md


def docs_md(names: list[str]) -> str:
    from app.services.chat.talk_gate import josa

    return (
        f"**{'·'.join(names)}**{josa(names[-1], '은', '는')} 저희가 확인하지 못해요. 상품을 직접 팔지 않아서, "
        "주문 전에 판매처에 **수량을 말하고 가능한지** 물어보셔야 해요."
    )


def summary(c: dict) -> list[str]:
    from app.services.chat import talk_gate

    keep = (
        "people",
        "per",
        "budget",
        "budget_total",
        "with_ship",
        "unit_cap",
        "places",
        "sets",
        "maybe",
        "set_cap",
        "tiers",
        "indiv",
        "gift_wrap",
        "deadline",
        "no_microwave",
        "room_temp",
    )
    return [re.sub(r"\*", "", x) for x in talk_gate.cond_lines({k: c[k] for k in keep if c.get(k)})]


def answer(text: str, before: dict, c: dict, query: str | None = None) -> str | None:
    """상품 이름이 없는 단체 말의 답. 받을 것이 없으면 None."""
    if supposed(text, before):
        rows = summary(before)
        md = "네, **가정으로 말씀하신 숫자**라 조건에는 넣지 않았어요."
        if rows:
            md += " 지금 조건은 그대로예요.\n\n" + "\n".join(f"- {x}" for x in rows)
        return (
            md
            + "\n\n합계를 셈하려면 **한 세트 값, 수량, 포장비, 배송비**를 알려 주세요. 말씀하신 값으로만 셈해 드려요."
        )
    got = read(text, before)
    if not got:
        return None
    if set(got) == {"docs"}:
        rows = summary(c)
        wait = "\n\n**샘플을 확인해 승인하시기 전에는 대량 주문을 하지 않는 것**으로 볼게요. 제가 주문을 넣지는 않아요." if re.search(r"샘플|시제품", text) and re.search(r"전에?|금지|승인", text) else ""
        return docs_md(got["docs"]) + wait + ("\n\n지금 조건은 그대로 둘게요: " + " · ".join(rows) + "." if rows else "")
    md = "이렇게 적어 둘게요.\n\n" + "\n".join(f"- {x}" for x in summary(c))
    if s := sums(c):
        md += "\n\n" + s
    if c.get("total_said") and not c.get("with_ship"):
        md += (" " if s else "\n\n") + "전체 예산에 배송비도 넣을지 알려 주세요."
    if s := part_md(text, c):
        md += "\n\n" + s
    if got.get("docs"):
        md += "\n\n" + docs_md(got["docs"])
    if not query:
        md += "\n\n어떤 식품으로 준비하실지 말씀해 주세요. 예: 한과·약과, 쿠키, 커피·차."
    return md


# 단체 준비에서 상품을 찾아 달라는 말의 식품 이름
_FOODS = re.compile(
    r"한과|약과|유과|쿠키|휘낭시에|마들렌|구움\s?과자|에너지\s?바|드립백|커피|티백|양갱|떡|견과|홍삼|건강식품|과일|참기름|올리브\s?오일|참치|젤리|초콜릿|"
    r"(?:설|추석|명절)?\s?선물\s?세트|간식|디저트|과자|빵|꿀|곶감|육포|주스|음료|(?<![가-힣])차(?=\s?(?:세트|\(|나|와|랑|하고|를|로))|(?<![가-힣])김(?=\s?(?:세트|선물))"
)


def names_food(text: str | None) -> bool:
    return bool(_FOODS.search(" ".join((text or "").split())))


_ASK = re.compile(r"찾아|추천|골라|보여|비교|찾고|사려|살래|살게|주문할")


def mine(text: str | None, before: dict | None, conds: dict | None) -> bool:
    """이 말에 숫자·조건으로 답할 차례인가 — 식품 이름을 대며 찾아 달라는 말은 상품 찾기가 받는다 (숫자는 이미 적었다)."""
    t = " ".join((text or "").split())
    if supposed(t, before):
        return True
    if not (live(conds) or live(before) or _GIFT.search(t)) or not (got := read(t, before)):
        return False
    if (foods(t) or re.search(r"선물\s?세트", t)) and _ASK.search(t):
        return False
    if (
        "total" in got
        and set(got) <= {"total", "places"}
        and not _GIFT.search(t)
        and not any((conds or {}).get(k) for k in ("unit_cap", "set_cap", "tiers", "sets", "maybe"))
    ):
        return False  # '한 곳으로 받고, 예산은 전체 오만 원' — 한 몫의 값이 없으면 총예산 답이 받는다
    return not (set(got) == {"people"} or foods(t) and set(got) != {"docs"} and "tiers" not in got)


# ── 숫자를 정해 둔 뒤 식품 이름을 대며 찾아 달라고 한 말 ──────────────────────────────────────────────────────────
_WIDE = re.compile(r"간식|디저트|과자|빵|음료|주스")
_OUT = re.compile(r"[^,.!?]*?(?:말고|빼고|제외하고|제외)\S*")
_GOODS = re.compile(
    r"수건|접시|포장지|포장\s*상자|쇼핑백|찻잔|티포트|머그|텀블러|디스펜서|오일병|믹스|생지|반죽|(?:상자|박스|봉투)\s*\d+\s*(?:매|장|개)"
)
_COLD = re.compile(r"냉장|냉동|생크림|아이스|신선|한우|생물")
_LIKE = re.compile(
    r"(?:쪽으로|처럼|같은\s*(?:거|걸|것|구성)|구성(?:으로|이면)?\s*[.!]?$|(?:으로|로)\s*(?:할게|할래|하자|해\s*줘))"
)
_FEW = re.compile(r"(?<![\d가-힣])(?P<n>[1-5]|한|하나|두|둘|세|셋)\s*(?:개|가지)?\s*만(?![가-힣]*\s*원)")
_AGAIN = re.compile(
    r"(?:방금|아까|앞에서?|지금)\s*(?:보여\s*준?|본|추천한?)?\S*\s*(?:\S+\s*){0,2}(?:다\s*)?(?:빼|제외|말고)"
)


def foods(text: str | None) -> list[str]:
    """찾아 달라는 식품 이름 두 개까지 — 빼 달라는 절의 이름과 '간식'처럼 넓은 말은 아니다."""
    t = _OUT.sub(" ", " ".join((text or "").split()))
    out: list[str] = []
    for m in _FOODS.finditer(t):
        w = re.sub(r"\s+", " ", m[0]).strip()
        w = {"차": "차 세트", "김": "김 선물세트"}.get(w, w)
        if not _WIDE.fullmatch(w) and w not in out:
            out.append(w)
    if len(out) > 1:  # '한과 선물세트'는 한 가지
        out = [w for w in out if "세트" not in w or w == "차 세트"] or out[:1]
    if re.search(r"선물\s?세트", t):
        out = [w if "세트" in w else f"{w} 선물세트" for w in out]
    return [f"{w} 세트" if "세트" not in w and re.search(rf"{w}\s?세트", t) else w for w in out][:2]


# 식품을 정하지 않고 '후보 3개만 비교해서 보여줘' — 하나씩 나눠 주기 쉬운 세 종류에서 하나씩 (2026-12-22)
SHARE = ("약과", "쿠키", "드립백 커피")
_CANDS = re.compile(r"후보|조건\S{0,2}\s*(?:에\s*)?맞는\s*(?:거|것|걸|상품)|(?:거|것)\s*(?:만\s*)?(?:추려|골라)")
_DRINK = re.compile(r"음료\S{0,2}\s*(?:는\s*)?(?:별도|따로|이미|준비)")
_STRICT = re.compile(r"(?:안\s*맞|맞지\s*않)\S*\s*.{0,8}(?:넣지|채우지|보여\s*주지|추천하지)|억지로\s*(?:넣|채우|고르)")
_WASTE = re.compile(r"폐기물|쓰레기|분리\s*수거")


_CHOOSE = re.compile(r"(?:중에?서?|가운데)\s*(?:에\s*)?(?:고르게|선택하게|고를\s*수\s*있게)")
_NOT_YET = re.compile(
    r"확정\S{0,2}\s*(?:아니|아냐)|(?:전에는?|전엔|까지는?)\s*(?:\S+\s+)?주문\S{0,3}\s*(?:마|말)|주문\S{0,3}\s*(?:마|말)"
)
_NO_RAISE = re.compile(r"예산\S{0,2}\s*.{0,10}(?:올리|늘리)지\S{0,2}\s*(?:마|말)")
_WRAP_EACH = re.compile(r"(?:각각|한\s*분씩|따로따로|나눠\s*드리기)\S{0,2}\s*.{0,10}포장")


def extra(text: str | None, before: dict | None, conds: dict | None) -> str | None:
    """단체 준비 중의 숫자 아닌 조건 — 개별 포장, 음료는 따로, 억지로 넣지 말기, 포장 쓰레기, 아직 확정 아님. 받을 것이 없으면 None."""
    t, c = " ".join((text or "").split()), conds or {}
    if not (live(before) or live(c)) or _FEW.search(t) or re.search(r"찾아|추천", t):
        return None
    out = []
    if gone := [name for name, rx in DOCS if (m := rx.search(t)) and _NO_DOC.match(t[m.end() :])]:
        out.append(f"네, **{'·'.join(gone)}** 이야기는 확인할 것에서 뺄게요.")
    if _CHOOSE.search(t):
        out.append(
            "받는 분이 **직접 고르시게** 하는 것으로 볼게요. 무엇을 몇 분이 고르실지 정해지기 전에는 종류별 수량을 나누지 않을게요."
        )
    if _WRAP_EACH.search(t):
        out.append(
            "한 분께 하나씩 **따로 포장된 것**을 먼저 볼게요. 선물 포장이 되는지는 상품명 표기로만 확인할 수 있어요."
        )
    if re.search(r"낱개\S*\s*.{0,12}(?:안\s*(?:돼|되)|싫|빼|말고)", t):
        out.append("**낱개만 담긴 구성**은 넣지 않을게요.")
    if _NO_RAISE.search(t):
        out.append(
            "예산은 **올리지 않을게요.** 넘으면 포장이 간단한 구성이나 값이 낮은 상품으로 바꾸는 쪽을 볼게요. 식품을 정해 주시면 상품값으로 견줘 드려요."
        )
    if re.search(r"품절\S*\s*.{0,24}(?:돌리|바꾸|대체하|보내)지\S{0,2}\s*(?:마|말)", t):
        out.append(
            "품절되면 다른 종류로 **바꾸지 않고, 고르신 분께 다시 여쭤보는 것**으로 적어 둘게요. 아직 고르신 분은 없어요. 제가 그분들께 연락하지는 않아요."
        )
    if _NOT_YET.search(t) and "정리" not in t:  # '주문하지 말고 구성만 정리해 줘'는 정리하는 길이 받는다
        out.append(
            "네, **확정으로 적지 않을게요.** 저는 주문을 대신 넣지 않아요. 정하신 뒤 판매처에서 직접 주문하시면 돼요."
        )
    if not out:
        rest = _DRINK.sub(" ", t)
        if foods(rest) or _WIDE.search(rest):
            return None
    if not _WRAP_EACH.search(t) and re.search(r"개별\s*포장|낱개\s*포장|따로\s*집어", t):
        out.append("**개별 포장** 표기가 있는 상품을 먼저 볼게요.")
    if _DRINK.search(t):
        out.append("**음료는 따로 준비**하시니 찾을 것과 예산에 넣지 않을게요.")
    if _STRICT.search(t):
        out.append("조건에 맞지 않는 상품은 **억지로 넣지 않을게요.** 맞는 것이 없으면 없다고 말씀드릴게요.")
    if _WASTE.search(t):
        out.append(
            "**포장 쓰레기가 얼마나 나오는지**는 상품 정보에 없어 모르겠어요. 개별 포장이면 낱봉지가 늘어나요. "
            "**남는 수량**은 식품을 정해 주시면 상품명에 적힌 개수로 상품마다 계산해 드려요."
        )
    if not out:
        return None
    rows = summary(c)
    return " ".join(out) + ("\n\n지금 조건\n" + "\n".join(f"- {x}" for x in rows) if rows else "")


def shop(text: str | None, conds: dict | None, seen: str | None = None, last: list | None = None) -> dict | None:
    """한 몫의 값을 정해 둔 단체 준비에서 상품을 찾아 달라는 말 — {'names', 'few', 'again'}. 아니면 None."""
    c, t = conds or {}, " ".join((text or "").split())
    if (
        not (_ASK.search(t) or _LIKE.search(t) or "추려" in t or _CANDS.search(t) and _FEW.search(t))
        or not count(c)
        or not (c.get("set_cap") or c.get("tiers") or (c.get("unit_cap") or {}).get("who"))
    ):
        return None
    names = foods(t)
    if not names and c.get("tiers") and "tiers" in read(t) and seen:
        names = [seen]
    m = _FEW.search(t)
    if not names and _CANDS.search(t) and (_ASK.search(t.replace("추려", "골라")) or _FEW.search(t)) and not _WIDE.search(t):
        names = list(last or SHARE)
    if not names:
        return None
    n = {"한": 1, "하나": 1, "두": 2, "둘": 2, "세": 3, "셋": 3}.get(m["n"], 0) or int(m["n"]) if m else 0
    return {"names": names, "few": n, "again": bool(_AGAIN.search(t))}


def groups(got: dict, c: dict) -> list[dict]:
    """찾을 칸 — 받는 분마다 값이 다르면 값마다 한 칸, 아니면 식품마다 한 칸."""
    from app.services.chat.budget import parse_budget

    if c.get("tiers"):
        out = []
        for x in c["tiers"]:
            b = parse_budget(x["label"]) or {}
            out.append(
                {
                    "name": f"{x['who'] + ' ' if x['who'] else ''}{x['n']}명 · {x['label']}",
                    "query": got["names"][0],
                    "n": x["n"],
                    "lo": b.get("min"),
                    "hi": b.get("max"),
                    "one": True,
                }
            )
        return out
    u = c.get("set_cap") or c["unit_cap"]
    hi = round(u["won"] * 1.1) if u["label"].endswith("정도") else u["won"]
    return [
        {
            "name": w,
            "query": w,
            "n": count(c)[0] * (c.get("per") or 1 if not c.get("set_cap") else 1),
            "lo": u.get("min"),
            "hi": hi,
            "one": bool(c.get("set_cap")),
        }
        for w in got["names"]
    ]


def fit(card: dict, g: dict, c: dict) -> dict | None:
    """이 상품으로 모두에게 하나씩 드리면 — {'k': 묶음 수, 'left': 남는 개수, 'sum': 상품값}. 값·보관 조건에 안 맞으면 None."""
    import math

    from app.services.chat.talk_gate import pack_count

    title, price = card.get("title") or "", int(card.get("price") or 0)
    if not price or _GOODS.search(title) or c.get("room_temp") and _COLD.search(title):
        return None
    whole = g["one"] or re.search(r"선물\s*세트|1\s*세트", title)
    n = 1 if whole else pack_count(title) or 1
    k = math.ceil(g["n"] / n)
    each = k * price / g["n"]
    if n == 1 and c.get("indiv") and re.search(r"대용량|벌크|업소용|식자재", title) and not re.search(r"개별\s*포장|낱개", title):
        return None  # 한 분에 큰 봉지 하나씩은 '개별 포장'이 아니다 (2026-12-23)
    if g.get("hi") and each > g["hi"] or g.get("lo") and each < g["lo"]:
        return None
    return {"k": k, "left": k * n - g["n"], "sum": k * price, "n": n}


def order(card: dict, c: dict) -> tuple:
    """보여 줄 차례 — 말한 포장 표기가 있는 것 먼저, 그다음 합계가 낮은 것."""
    t = card.get("title") or ""
    miss = bool(c.get("indiv") and not re.search(r"개별|낱개", t)) + bool(c.get("set_cap") and "세트" not in t)
    return miss, card["_fit"]["sum"]


def fit_md(cards: list[dict], c: dict) -> str:
    """고른 상품마다 몇 묶음·상품값 합계. cards 의 '_fit' 은 fit() 의 값."""
    from app.services.chat import list_talk

    rows = []
    for i, x in enumerate(cards):
        f = x["_fit"]
        many = f"{f['n']}개입 {f['k']}묶음" if f["n"] > 1 else f"{f['k']}개"
        rows.append(
            f"- {list_talk.mark(i)} {many} — **{f['sum']:,}원**" + (f" ({f['left']}개 남음)" if f["left"] else "")
        )
    md = "**모두에게 하나씩 드릴 때 상품값**\n" + "\n".join(rows)
    md += "\n\n개수는 상품명에 적힌 것이고 배송비는 넣지 않았어요. 이만큼 살 수 있는지는 판매처에 확인해 주세요."
    if c.get("room_temp"):
        md += " 냉장·냉동이라고 적힌 상품은 뺐지만, 상온 보관인지는 판매처 표시에서 확인해 주세요."
    return md
