"""'추천해 주신 떡 중 찹쌀 비율이 가장 높은 것을 골라 주세요' — 보여 준 상품 가운데서 고르는 말 (2026-12-30 사용자 대화).

무엇이 잘못됐나: '추천해 주신 떡'을 '주신 떡'이라는 상품으로 새로 찾았다. '그중 단백질이 제일 많은 거'·'그중 제일 큰 거 골라줘'에는
묻지도 않은 값을 견줘 가장 싼 것을 골라 주었다.

- point: '추천해 주신·보여준 ○○ 중'을 '그중'으로 바꾼다. 이미 있는 길(싼 순서, 비교, 빼기 …)이 그대로 받는다.
  ○○ 를 찾은 묶음이 따로 있으면(떡을 본 뒤 만두를 봤을 때) 그 묶음을 맨 뒤로 옮긴다.
- read·answer: 재료(찹쌀 비율·단백질·지방), 크기, 식감으로 고르는 말에 상품명에 적힌 것만 보고 답한다.
  적혀 있지 않으면 고르지 않고 그렇다고 말한다. 비율을 짐작하지 않는다. 새로 찾지 않고 AI 도 부르지 않는다.
"""

from __future__ import annotations

import re

from app.services.chat import texture_fit

STAGE = "list_among"

_GAVE = r"(?:(?:추천|소개|안내)\s*(?:해\s*)?(?:주신|주셨던|준|줬던|줫던|하신|하셨던|한|했던|된)|(?:보여|알려|골라|찾아)\s*(?:주신|주셨던|준|줬던))"
_POINT = re.compile(
    rf"^(?P<pre>(?:그럼|그러면|혹시|아까|방금|앞서|앞에서|위에서|위에|처음에|지금)?\s*(?:저(?:한테|에게)\s*)?){_GAVE}\s*"
    r"(?P<noun>[가-힣A-Za-z]+(?:\s[가-힣A-Za-z]+)?)\s*(?:(?:\d+|[두세네]|다섯)\s*(?:개|가지)\s*)?(?:들)?\s*(?:중(?:에서|에|엔)?|가운데(?:에서|서|에)?)(?=[\s,])"
)
# 상품이 아니라 이야기나 목록을 가리키는 말 — 그 길이 따로 있다
_NOT_GOODS = re.compile(r"메뉴|요리|레시피|음식|반찬|종류|방법|식당|가게|영상|블로그|사진|조합|안주")
_ANY = re.compile(r"^(?:거|것|꺼|상품|제품|애|후보|식품|물건)(?:들)?$")
_AMONG = re.compile(
    r"^(?:그럼\s*|그러면\s*|혹시\s*)?(?:그|이|저)\s*(?:거|것)?(?:들)?\s*(?:중(?:에서|에|엔)?|가운데(?:서|에서)?)[\s,]+"
)

_MOST = r"(?:가장|제일|젤|더|좀\s*더)"
_X = r"(?P<x>(?:(?:국산|국내산|수입)\s*)?[가-힣]{1,8}?)"
_RATIO = re.compile(rf"^{_X}(?:의)?\s*(?:비율|함량|함유량|함유율|비중)\S*\s*{_MOST}?\s*(?P<d>높|많|낮|적)")
_MUCH = re.compile(rf"^{_X}(?:이|가|을|를)?\s*{_MOST}\s*(?P<d>많|적|높|낮)(?:이|게|은|고)?")
_MUCH2 = re.compile(rf"^{_X}(?:이|가|을|를)?\s*(?P<d>많이|적게)\s*(?:들어|든|넣|함유)")
_IN = re.compile(
    rf"^{_X}(?:(?:이|가)?\s*(?:들어간|들어\s*있는|들은|든|함유된|함유한|포함된)|(?:으로|로)\s*만든)\s*(?:거|것|건|게|걸|상품|제품|떡)"
)
# 재료가 아니라 값·평판·맛 — 다른 길이 받는다
_NOT_STUFF = re.compile(
    r"^(?:양|용량|중량|무게|개수|수량|가격|값|배송비?|리뷰|후기|평점|별점|할인율?|가성비|인기|판매량?|평가|구성|크기|점수|맛|단맛|매운맛|짠맛|양념|고기|원육|칭찬|혜택|순위|마블링|등급|인분)$"
)
_BIG = re.compile(
    rf"^{_MOST}\s*(?:큰|무거운|양\S?\s*많은|대용량)|^(?:양|용량|중량|무게)\S?\s*{_MOST}\s*(?:많|크|큰|무거)"
)
_SMALL = re.compile(
    rf"^{_MOST}\s*(?:작은|가벼운|양\S?\s*적은|소용량)|^(?:양|용량|중량|무게)\S?\s*{_MOST}\s*(?:적|작|가벼)"
)
_FEEL = re.compile(rf"^{_MOST}\s*(?P<f>.+)$")


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def _flat(s: str | None) -> str:
    return re.sub(r"\s+", "", s or "")


def point(text: str | None, state: dict) -> tuple[dict, str]:
    """(가리킨 묶음을 맨 뒤에 둔 대화 상태, '그중 …'으로 바꾼 말). 가리키는 말이 아니면 받은 그대로."""
    t = _t(text)
    if not (m := _POINT.match(t)) or _NOT_GOODS.search(m["noun"]):
        return state, text or ""
    seen = [s for s in (state or {}).get("seen") or [] if s.get("cards")]
    if (state or {}).get("mode") != "shopping" or not seen:
        return state, text or ""
    noun, rest = _flat(m["noun"]), t[m.end() :].strip(" ,")
    if not rest:
        return state, text or ""

    def about(s: dict) -> bool:
        return noun in _flat(s.get("query")) or any(noun in _flat(c.get("title")) for c in s["cards"])

    if not _ANY.match(noun) and not about(seen[-1]) and (hit := next((s for s in reversed(seen) if about(s)), None)):
        state = dict(state, seen=[*[s for s in state["seen"] if s is not hit], hit], last_items=None, picked=None)
    return state, f"그중 {rest}"


def read(text: str | None) -> dict | None:
    """{'kind': 'stuff'|'size'|'feel', …} 또는 None. '그중 …'으로 시작하는 말만."""
    t = _t(text)
    if not (m := _AMONG.match(t)) or len(t) > 70 or re.search(r"말고|빼고|빼\s*줘|\d\s*원|만\s*원", t):
        return None
    body = t[m.end() :]
    if _BIG.match(body) or _SMALL.match(body):
        return {"kind": "size", "big": bool(_BIG.match(body))}
    if (f := _FEEL.match(body)) and (feel := texture_fit.heard(f["f"])):
        return {"kind": "feel", "feel": feel[0], "word": feel[1]}
    for rx in (_RATIO, _MUCH, _MUCH2, _IN):
        if (x := rx.match(body)) and not _NOT_STUFF.match(x["x"]) and not re.match(rf"{_MOST}$", x["x"]):
            d = x.groupdict().get("d") or ""
            return {"kind": "stuff", "x": x["x"], "less": d[:1] in ("낮", "적"), "rank": bool(d)}
    return None


# ── 답 ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
_HOME = r"(?:국산|국내산|우리\s?)"


def _mark(x: str) -> re.Pattern:
    """상품명에서 그 재료를 찾을 표기 — '국산 쌀'은 '우리쌀'·'국내산 쌀'도."""
    if m := re.match(r"(?:국산|국내산)\s*(.+)$", x):
        return re.compile(_HOME + r"\s*(?:\S*\s*)?" + re.escape(m[1]))
    return re.compile(rf"(?<![가-힣]){re.escape(x)}" if len(x) == 1 else re.escape(x))


def _amount(title: str, x: re.Pattern) -> tuple[float, str] | None:
    """그 재료 바로 옆에 적힌 양 — '국산 쌀 99%', '단백질 20g'."""
    unit = "%|g|mg" if x.pattern in _NUT else "%"  # '찹쌀떡 500g'은 찹쌀 500g 이 아니다
    m = re.search(
        rf"(?:{x.pattern})\S{{0,3}}\s*(\d+(?:\.\d+)?)\s*({unit})|(\d+(?:\.\d+)?)\s*%\s*(?:{x.pattern})", title, re.I
    )
    if not m:
        return None
    return (float(m[1]), m[2]) if m[1] else (float(m[3]), "%")


def _no(cards: list[dict], c: dict) -> str:
    from app.services.chat.ref_intent import circled

    return circled(int(c.get("rank") or cards.index(c) + 1))


def _row(cards: list[dict], c: dict, tail: str = "") -> str:
    return f"- {_no(cards, c)} {c.get('title') or ''}{tail}"


def _josa(word: str, a: str, b: str) -> str:
    return a if "가" <= word[-1:] <= "힣" and (ord(word[-1]) - 0xAC00) % 28 else b


def answer(got: dict, cards: list[dict], label: str) -> tuple[str, list[dict], list[str]]:
    """(답, 보여 줄 상품, 이어서 누를 말)."""
    cards = [c for c in cards if c.get("title")]
    chips, n = ["가격 낮은 순으로"], len(cards)
    if got["kind"] == "size":
        return *_size(got, cards), chips
    if got["kind"] == "feel":
        rule = texture_fit.rule(label, got["feel"]) or {}
        hit = [c for c in cards if rule and texture_fit.fits(c["title"], rule)]
        why, find = rule.get("why"), rule.get("find")
        if hit:
            md = f"보여 드린 {n}개 중에서는 {'·'.join(_no(cards, c) for c in hit)}번이 **{got['word']}** 쪽이에요. " + (
                why or "상품명에 그 식감이 적혀 있어요. 판매자가 적은 말이라 실제 식감은 후기에서 확인해 주세요."
            )
            return md, hit[:3], chips
        md = f"보여 드린 {n}개의 상품명에는 **{got['word']}** 쪽이라고 볼 표기가 없어서, 이 안에서는 고르지 않을게요."
        md += f"\n\n{why} 찾아서 보여 드릴까요?" if why else " 판매처의 설명과 후기에서 확인해 주세요."
        return md, [], [f"{find} 찾아줘", *chips] if find else chips
    x = got["x"]
    if got["rank"] and (fact := _facts(got, cards)):
        return *fact, chips
    rx = _mark(x)
    hit = [c for c in cards if rx.search(c["title"])]
    known = sorted(
        ((a, c) for c in hit if (a := _amount(c["title"], rx))), key=lambda r: r[0][0], reverse=not got["less"]
    )
    fact = texture_fit.stuff(label, x)
    look = f"정확한 {'양은' if got['rank'] else '원재료는'} 판매처 상세의 원재료명과 영양 정보에서 확인해 주세요."
    if got["rank"] and known and len({a[1] for a, _c in known}) == 1:
        md = f"상품명에 **{x}** 양이 적힌 것 가운데서는 {_no(cards, known[0][1])}번이 가장 {'적어요' if got['less'] else '많아요'}.\n"
        md += "\n".join(_row(cards, c, f" ({a[0]:g}{a[1]})") for a, c in known)
        if len(known) < n:
            md += f"\n\n나머지 {n - len(known)}개는 상품명에 양이 적혀 있지 않아 견주지 못했어요. {look}"
        return md, [known[0][1]], chips
    said = _reported(x, cards)
    extra = f"\n\n{said}" if said else ""
    if hit:
        md = f"상품명에 **{x}** 표기가 있는 것은 {len(hit)}개예요.\n" + "\n".join(_row(cards, c) for c in hit) + extra
        md += (
            f"\n\n{x}{_josa(x, '이', '가')} 얼마나 들었는지는 적혀 있지 않아 순위는 매기지 않았어요. {look}"
            if got["rank"]
            else f"\n\n{look}"
        )
        return md, hit[:3], chips
    web, found = _searched(x, cards)
    if found:
        extra = f"\n\n{web}" + extra
        nos = "·".join(_no(cards, c) for c in found)
        md = f"상품명에는 **{x}** 표기가 없지만, 찾아본 원재료에는 {nos}번에 {x}{_josa(x, '이', '가')} 적혀 있어요.{extra}\n\n{look}"
        return md, found, chips
    extra = (f"\n\n{web}" if web else "") + extra
    md = f"보여 드린 {n}개의 상품명에는 **{x}** 표기가 없어서 어느 것이 그런지 **모르겠어요.** 그래서 하나를 고르지 않을게요.{extra}\n\n{look}"
    find = None
    if fact:
        find = (texture_fit.rule(label, "쫄깃한") or {}).get("find")
        md += f"\n\n{fact}" + (" 쫄깃한 떡을 찾으신다면 도톰한 **조랭이떡**이 맞아요." if find else "")
    return md, [], [f"{find} 찾아줘", *chips] if find else chips


def _reported(x: str, cards: list[dict]) -> str | None:
    """제조사가 신고한 원재료로 아는 것 (raw_facts.py). 양은 이 자료에 없다."""
    from app.services.commerce import raw_facts

    rows = [(c, r) for c in cards if (r := raw_facts.has(c["title"], x))]
    if not rows:
        return None
    md = "제조사가 식품안전나라에 신고한 원재료에서 확인한 것이에요.\n"
    md += "\n".join(
        f"- {_no(cards, c)} {r['maker']}의 {r['kind']}: {x}{_josa(x, '이', '가')} {'적혀 있어요' if r['has'] else '적혀 있지 않아요'} ({', '.join(r['raw'][:5]) if r['same'] and r['raw'] else f"신고 {r['n']}건"})"
        for c, r in rows
    )
    return md + "\n같은 회사, 같은 종류의 신고를 본 것이라 이 상품의 표시는 포장에서 확인해 주세요."


def _searched(x: str, cards: list[dict]) -> tuple[str | None, list[dict]]:
    """저장해 둔 원재료(ingredient_saved.py)와, 모르는 앞쪽 상품 셋까지의 웹 검색(ingredient_search.py, 켰을 때만)."""
    from app.services.commerce import ingredient_saved, ingredient_search as web, raw_facts

    if x in _NUT:
        return None, []
    left = [c for c in cards if raw_facts.has(c["title"], x) is None]
    rows = [(c, r) for c in left if (r := ingredient_saved.find(c["title"]))]
    known = [c for c, _r in rows]
    if web.on():
        ask = [c for c in left if c not in known][: web.AT_ONCE]
        rows += [(c, r) for c, r in zip(ask, web.look_many([c["title"] for c in ask]), strict=True) if r]
    if not rows:
        return None, []
    md = "웹에서 찾은 원재료예요.\n" + "\n".join(
        f"- {_no(cards, c)} {r['product']}: {web.short(r['raw'], 150)} (출처: {web.link(r)})" for c, r in rows
    )
    md += "\n용량이나 만든 때에 따라 다를 수 있으니 이 상품의 표시는 포장에서 확인해 주세요."
    return md, [c for c, r in rows if _mark(x).search(r["raw"])]


_NUT = {
    "단백질": "단백질",
    "당": "당",
    "당류": "당",
    "설탕": "당",
    "칼로리": "칼로리",
    "열량": "칼로리",
    "나트륨": "나트륨",
    "소금": "나트륨",
}


def _facts(got: dict, cards: list[dict]) -> tuple[str, list[dict]] | None:
    """식약처 영양 자료가 같은 제품으로 확인된 상품끼리 (nutrition.py). 둘 이상 알 때만 견준다."""
    from app.services.commerce import nutrition

    nut = _NUT.get(got["x"])
    rows = [(v, c) for c in cards if nut and (v := nutrition.value(c["title"], nut)) is not None]
    if len(rows) < 2:
        return None
    rows.sort(key=lambda r: r[0], reverse=not got["less"])
    md = f"식약처 영양 자료와 같은 제품으로 확인된 {len(rows)}개 중에서는 {_no(cards, rows[0][1])}번이 100g당 {got['x']}{_josa(got['x'], '이', '가')} 가장 {'적어요' if got['less'] else '많아요'}.\n"
    md += "\n".join(_row(cards, c, f" ({nutrition.line(c['title'], [nut])})") for _v, c in rows)
    if left := len(cards) - len(rows):
        md += f"\n\n나머지 {left}개는 자료를 확인하지 못해 견주지 못했어요."
    return md, [rows[0][1]]


def _size(got: dict, cards: list[dict]) -> tuple[str, list[dict]]:
    from app.services.chat import explain

    rows = [(w, c) for c in cards if (w := (explain.parse_weight(c["title"]) or {}).get("weight"))]
    if not rows:
        return (
            "보여 드린 상품은 상품명에 중량이 분명하게 적혀 있지 않아 크기로 견주지 못했어요. 판매처에서 용량을 확인해 주세요.",
            [],
        )
    w, best = (max if got["big"] else min)(rows, key=lambda r: r[0])
    same = [c for v, c in rows if v == w]
    size = f"{w / 1000:g}kg" if w >= 1000 else f"{w:g}g"
    price = f" 표시 가격은 **{best['price']:,}원**이에요." if best.get("price") else ""
    md = f"보여 드린 상품 중 **양이 가장 {'많은' if got['big'] else '적은'} 것**은 {_no(cards, best)} **{best['title']}** ({size})이에요.{price}"
    if len(same) > 1:
        md += f" 같은 양이 {len(same)}개 있어요."
    if left := len(cards) - len(rows):
        md += f" 중량을 알 수 없는 {left}개는 견주지 못했어요."
    return md, same[:3]
