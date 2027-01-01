"""상품명에 적힌 쓰임(볶음용·국물용·안주용·국거리 …)을 읽어 같은 쓰임끼리만 견준다 (2027-01-02 사용자, 멸치볶음 대화).

무엇이 잘못됐나
- '멸치'에 육수용 1.5kg 과 안주용 100g 을 한 단가로 견주고 '5,187원 비싸요'라고 했다.
- 볶음에 쓸 것을 찾는다고 말해도 육수용이 1번이었다.

규칙 (식품 이름으로 가르는 코드는 없다)
- uses: 상품명에 적힌 쓰임. 적혀 있지 않으면 크기·종류 이름이 뜻하는 쓰임(data/use_kinds.yaml). 그것도 없으면 모른다고 둔다.
- mark: 쓰임을 말한 검색 — 그 쓰임이 적힌 상품을 먼저, 다른 쓰임은 뒤에. 표기 없는 상품도 (고기만 빼고) 뒤에 두고 까닭을 적는다.
- choose: 쓰임을 말하지 않은 검색 — 쓰임마다 100g당 값이 크게 다르면 칸을 나눠 칸 안에서만 견준다.
상품을 없애지 않는다. 상품명만 보고, 새 검색이나 AI 호출은 없다.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from statistics import median

PATH = Path(__file__).resolve().parents[3] / "data" / "use_kinds.yaml"

# 쓰임 → 상품명이나 문장에서 그 쓰임을 가리키는 말. 국·찌개·육수는 상품명에서 서로 바꿔 쓰여 하나로 본다.
USES: dict[str, str] = {
    "볶음": r"볶음(?!탕|밥|면)",
    "국물": r"국물|육수|다시(?!마)|찌개|전골|국탕|볶음탕|매운탕|(?<![한미중영태전외])국|(?<![설사])탕",
    "조림": r"장조림|조림",
    "찜": r"갈비찜|찜",
    "구이": r"구이|로스",
    "튀김": r"튀김",
    "부침": r"부침개|부침|(?:파|해물|감자|김치|호박|부추|육)전",
    "무침": r"무침",
    "안주": r"술안주|안주",
    "쌈": r"쌈",
    "샐러드": r"샐러드",
    "회": r"(?<![\d일다사])회(?!사|원|의)|초밥",
    "김치": r"김장|김치|깍두기",
    "샤브샤브": r"샤브\s*샤브|샤브",
    "불고기": r"불고기",
    "수육": r"수육|보쌈",
    "주스": r"착즙|주스|쥬스",
    "카레": r"카레",
}
_ALL = "|".join(USES.values())
# '볶음 조림용'·'국물/찌개용' — '용' 앞에 나란히 적은 말까지
_LABEL = re.compile(
    rf"(?<![가-힣])((?:[가-힣]{{1,4}}?)??(?:{_ALL})(?:\s*[·/,+&]?\s*(?:{_ALL}))*)\s*(?:겸용|전용|용(?![가-힣]*(?:기|량|품|돈)))"
)
_GEORI = re.compile(r"(국|탕|찌개|구이|횟|김장|안주|볶음|찜)\s*(?:거리|감)(?![가-힣])")
# 식품 바로 앞에 붙은 말('국물멸치'·'쌈배추') — 조리를 끝낸 음식 이름('볶음김치')과 겹치지 않는 쓰임만
_GLUED = {"국물": r"국물|육수|다시", "안주": r"안주", "쌈": r"쌈", "샐러드": r"샐러드"}
# 손님이 말한 쓰임 — 이름과 동사
_SAY: dict[str, str] = {
    "볶음": r"볶을|볶아\s*먹을",
    "국물": r"끓일|끓여\s*먹을|우릴|우려낼",
    "조림": r"조릴|졸일",
    "찜": r"찔|쪄\s*먹을",
    "구이": r"구울|구워\s*먹을",
    "튀김": r"튀길|튀겨\s*먹을",
    "부침": r"부칠|부쳐\s*먹을",
    "무침": r"무칠|무쳐\s*먹을",
}
# 쓰임을 말하는 꼬리 — '볶음에 사용하는'·'볶음용'·'볶음 할 때 쓸'
_FOR = (
    r"(?:용(?:으로|도|은|을|만)?(?:이?요|이?야|예요|이에요|입니다)?(?![가-힣])|(?:에|에다|에다가|으로|로|할\s*때|할\s*때에|하는\s*데|할\s*데)\s*(?:들어갈|들어가는|사용하는|사용할|쓰는|쓸|쓰기\s*좋은|넣는|넣을|넣기\s*좋은|좋은|맞는|적합한|알맞은|어울리는)|"
    r"(?:거리|감)(?![가-힣]))"
)
_ASKED = re.compile(
    rf"(?<![가-힣])(?P<dish>(?!말고|대신|아니|그럼|이번|그리고)[가-힣]{{0,5}}?\s?(?P<use>{_ALL}))\s*{_FOR}"
)
_ASKED_DO = re.compile(rf"(?<![가-힣])(?P<use>{'|'.join(_SAY.values())})(?![가-힣])")
_NOT = re.compile(r"^\S{0,3}\s*(?:말고|빼|제외|아닌|싫|대신)")

GAP = 1.5  # 쓰임마다 가운데 단가가 이만큼 벌어지면 칸을 나눈다
MIN_LABELED = 3  # 쓰임이 적힌 상품이 이보다 적으면 나누지 않는다
BOX_PICKS = 2
NONE = "표기 없음"


def _flat(text: str | None) -> str:
    return re.sub(r"\s+", "", text or "")


def _families(words: str) -> list[str]:
    """'볶음 조림' → ['볶음', '조림']. '볶음탕'은 국물이고 '장조림'의 '장'은 쓰임이 아니다."""
    found, rest = [], words
    while rest and (
        hits := [(m.start(), -len(m.group(0)), k, m) for k, rx in USES.items() if (m := re.search(rx, rest))]
    ):
        _, _, key, m = min(hits, key=lambda h: h[:2])
        found.append(key)
        rest = rest[m.end() :]
    return list(dict.fromkeys(found))


@lru_cache(maxsize=1)
def _kinds() -> list[tuple[str, str, re.Pattern]]:
    import yaml

    rows = yaml.safe_load(PATH.read_text(encoding="utf-8")) or {}
    return [(food, use, re.compile("|".join(names))) for food, by in rows.items() for use, names in by.items()]


@lru_cache(maxsize=4096)
def uses(title: str, food: str = "") -> tuple[str, ...]:
    """상품명에 적힌 쓰임들. 모르면 빈 묶음."""
    got: list[str] = []
    for m in _LABEL.finditer(title or ""):
        got += _families(m[1])
    got += [_families("회" if m[1] == "횟" else m[1])[0] for m in _GEORI.finditer(title or "")]
    if len(food) >= 2:
        for use, rx in _GLUED.items():
            if re.search(rf"(?:{rx})\s?{re.escape(food)}", title or ""):
                got.append(use)
    if not got:
        flat = _flat(title)
        got = [use for name, use, rx in _kinds() if name in flat and rx.search(flat)]
    return tuple(dict.fromkeys(got))


def asked(text: str | None) -> dict | None:
    """문장이 말한 쓰임 — {'use': '볶음', 'dish': '멸치볶음', 'word': '볶음', 'end': 문장에서 끝나는 곳}."""
    t = " ".join((text or "").split())
    hits = []
    for m in _ASKED.finditer(t):
        if not _NOT.match(t[m.end() :]):
            hits.append(
                (
                    m.start(),
                    {"use": _families(m["use"])[0], "dish": _flat(m["dish"]), "word": _flat(m["use"]), "end": m.end()},
                )
            )
    for m in _ASKED_DO.finditer(t):
        use = next(k for k, rx in _SAY.items() if re.fullmatch(rx, m["use"]))
        hits.append((m.start(), {"use": use, "dish": "", "word": use, "end": m.end()}))
    return min(hits, key=lambda h: h[0])[1] if hits else None


def labeled(text: str | None) -> bool:
    """쓰임 꼬리표로 시작하는 말인가 — '튀김용 새우 추천해 줘'."""
    t = (text or "").strip()
    return bool(_LABEL.match(t) or _GEORI.match(t))


_CUT = re.compile(
    r"[앞뒷]다리|목살|목심|사태|양지|우둔|설도|갈비|안심|등심|채끝|부채살|항정|가브리|차돌|닭다리|닭가슴|정육"
)


def meat(name: str | None) -> bool:
    """고기인가 — 부위가 쓰임을 정해 상품명에 쓰임을 안 적는 일이 많다."""
    from app.services.chat import explain

    return bool(explain.MEAT_ASK.search(name or "") or _CUT.search(name or ""))


# 함께 먹을 고기 부위를 상담한 대화(with_food.py)에서 정한 먹는 법 → 어긋나지 않는 쓰임
_WAYS = {"굽기": ("구이",), "볶기": ("볶음", "불고기"), "끓이기": ("국물", "샤브샤브")}


def _want(query: str | None, text: str | None) -> dict | None:
    """찾는 쓰임 — {'say': 답에 쓸 꼴, 'use': 쓰임, 'ok': 맞는 쓰임들}. 말에 없으면 부위 상담에서 정한 것."""
    from app.services.chat import with_food

    if got := asked(text) or asked(query):
        return {"use": got["use"], "say": label(got["use"], got["word"]), "ok": (got["use"],)}
    if (way := with_food.WANT.get()) and way[1] in _WAYS:
        ok = _WAYS[way[1]]
        return {"use": ok[0], "say": label(ok[0]), "ok": ok}
    return None


def plain(query: str | None) -> str:
    """검색어에서 쓰임 꼬리표('볶음용'·'국거리')만 뗀 것. 떼고 남는 것이 없으면 그대로."""
    q = query or ""
    return " ".join(_LABEL.sub(" ", _GEORI.sub(" ", q)).split()) or q


def food_of(query: str | None) -> str:
    """검색어에서 쓰임과 양을 뗀 식품 이름 — '볶음용 멸치 500g' → '멸치'."""
    q = _ASKED.sub(" ", _LABEL.sub(" ", _GEORI.sub(" ", query or "")))
    words = [
        w for w in re.findall(r"[가-힣A-Za-z]+(?![\d])", re.sub(r"\d\S*", " ", q)) if w not in ("추천", "상품", "제품")
    ]
    return words[-1] if words else ""


# 국·찌개·육수는 한 쓰임으로 보지만, 찾는 말과 답에는 손님이 말한 꼴을 쓴다 ('김치찌개에 넣을 돼지고기' → '찌개용 돼지고기')
_SPOKEN = {"찌개": "찌개용", "전골": "전골용", "육수": "육수용", "국": "국거리", "탕": "탕거리"}


def label(use: str, word: str | None = None) -> str:
    """상품명에 흔히 적는 꼴."""
    return _SPOKEN.get(word or "") or {"회": "횟감"}.get(use, f"{use}용")


def choices(food: str, cards: list[dict], most: int = 3) -> list[str]:
    """물을 때 고를 쓰임 — 상품명에 적힌 것과 그 식품의 표에 있는 것."""
    count: dict[str, int] = {}
    for c in cards:
        for u in _with(c) or uses(c.get("title") or "", food):
            count[u] = count.get(u, 0) + 1
    for name, use, _rx in _kinds():
        if name == food:
            count[use] = count.get(use, 0) + 1
    return sorted(count, key=lambda u: (-count[u], list(USES).index(u)))[:most]


def _with(card: dict) -> tuple[str, ...]:
    return tuple(card.get("uses") or ())


def note(cards: list[dict], query: str | None) -> list[dict]:
    """카드마다 상품명에 적힌 쓰임을 적어 둔다."""
    food = food_of(query)
    return [dict(c, uses=list(got)) if (got := uses(c.get("title") or "", food)) else c for c in cards]


def mark(cards: list[dict], query: str | None, text: str | None) -> list[dict]:
    """말한 쓰임과 다른 상품에 off_ask 를 붙인다. 그 쓰임이 적힌 상품이 하나도 없으면 아무것도 바꾸지 않는다 (none_note 가 밝힌다)."""

    want = _want(query, text)
    if not want:
        return cards
    use, say, ok = want["use"], want["say"], set(want["ok"])
    food = food_of(query)
    # '조림감자'·'볶음멸치' — '용'이 없어도 찾은 쓰임이 식품 바로 앞에 적혔으면 맞는 표기다 (찾을 때만. 평소에는 조리한 음식일 수 있어 쓰임으로 적지 않는다)
    glued = re.compile(rf"(?:{'|'.join(USES[u] for u in want['ok'])})\s?{re.escape(food)}") if len(food) >= 2 else None
    fit = [c for c in cards if ok & set(_with(c)) or glued and glued.search(c.get("title") or "")]
    other = [c for c in cards if c not in fit and _with(c)]
    # 고기는 부위가 쓰임을 정해 상품명에 쓰임을 안 적는 일이 많다 — 표기가 없다고 뒤로 보내지 않는다
    strict = bool(fit) and not meat(query)
    out = []
    for c in cards:
        if c in fit:
            c = dict(c, use_fit=use)
        elif c in other and not c.get("off_ask"):
            c = dict(
                c,
                off_ask=f"상품명에 '{'·'.join(label(u) for u in _with(c))}'으로 볼 수 있는 표기가 있어요. 찾으신 {say}과 쓰임이 다를 수 있어요",
                off_use="other",
            )
        elif strict and not _with(c) and not c.get("off_ask"):
            c = dict(
                c,
                off_ask=f"상품명에 {say} 표기가 없어요. {use}에 맞는 크기나 모양인지 판매처에서 확인해 주세요",
                off_use="unknown",
            )
        out.append(c)
    return out


def none_note(cards: list[dict], query: str | None, text: str | None) -> str | None:
    """말한 쓰임이 적힌 상품이 하나도 없을 때의 안내. 쓰임이 갈리는 식품일 때만."""
    want = _want(query, text)
    if not want or not cards or any(c.get("use_fit") or set(want["ok"]) & set(_with(c)) for c in cards) or meat(query):
        return None
    return f"상품명에 **{want['say']}** 표기가 있는 상품은 이번 검색에 없었어요. {want['use']}에 맞는지는 판매처에서 크기와 쓰임을 확인해 주세요"


def differ(a: dict, b: dict) -> bool:
    """두 상품의 쓰임이 상품명 표기로 서로 다른가 — 단가 차이를 말하지 않는다."""
    x, y = set(_with(a)), set(_with(b))
    return bool(x and y and not x & y)


def choose(cards: list[dict], budget: dict | None, query: str, text: str) -> dict | None:
    """쓰임을 말하지 않은 검색에서 쓰임마다 단가가 크게 다르면 칸을 나눈다. 아니면 None (예전 그대로)."""
    from app.services.chat import explain
    from app.services.commerce.as_asked import _OTHER_USE

    said = f"{query or ''} {text or ''}"
    if _want(query, text) or _OTHER_USE.search(said) or explain.looks_like_title(text) or meat(query):
        return None
    pool = [c for c in cards if not c.get("off_ask")]
    by: dict[str, list[dict]] = {}
    for c in pool:
        by.setdefault(_with(c)[0] if _with(c) else NONE, []).append(c)
    named = {k: v for k, v in by.items() if k != NONE}
    if len(named) < 2 or sum(map(len, named.values())) < MIN_LABELED:
        return None
    mids = [median(p) for v in named.values() if (p := [c["per100g"] for c in v if c.get("per100g")])]
    if len(mids) < 2 or max(mids) < min(mids) * GAP:
        return None
    rest = [c for c in cards if c.get("off_ask")]
    order = [*sorted(named, key=lambda k: (-len(named[k]), list(USES).index(k))), *([NONE] if NONE in by else [])]
    boxes, picks, others, parts = [], [], [], []
    for k in order:
        part = explain.choose(by[k] + (rest if k == order[-1] else []), budget=budget, ask=text)
        top, more = part["picks"][:BOX_PICKS], [*part["picks"][BOX_PICKS:], *part["others"]]
        name = "쓰임 표기 없음" if k == NONE else label(k)
        for c in top:
            for w in c.get("why") or []:
                if isinstance(w, dict) and w.get("text") == "조건에 맞는 후보가 이 상품 하나예요":
                    w["text"] = f"이 칸({name})의 후보가 이 상품 하나예요. 다른 칸과는 견주지 않았어요"
        more = [dict(c, role=None, role_label=None) for c in more]
        parts.append(part)
        picks += top
        others += more
        boxes.append({
            "grade": k, "label": name, "picks": [c["key"] for c in top], "others": [c["key"] for c in more],
            "note": "상품명에 쓰임이 적혀 있지 않아요. 크기와 쓰임은 판매처에서 확인해 주세요. " if k == NONE else f"상품명 표기로 {name}에 가까운 상품이에요(판매자 표기). ",
        })  # fmt: skip
    by_key = {c["key"]: c for c in [*picks, *others]}
    ordered = [by_key[k] for b in boxes for k in b["picks"] + b["others"]]
    for rank, c in enumerate(sorted(ordered, key=lambda c: bool(c.get("over_budget"))), 1):
        c["rank"] = rank
    return dict(
        parts[0], picks=picks, others=others, pool=len(cards), total=sum(p.get("total") or 0 for p in parts),
        budget_miss=all(p.get("budget_miss") for p in parts), bulk_held=sum(p.get("bulk_held") or 0 for p in parts),
        amount_miss=None, grade_groups=boxes, use_groups=[k for k in order if k != NONE],
    )  # fmt: skip
