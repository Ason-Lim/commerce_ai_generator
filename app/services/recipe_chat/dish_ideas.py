"""메뉴 탐색 단계 (2026-12-10 사용자 PDF '블루베리 활용한 샐러드를 소개해 주세요' + GPT 검토).

'○○ 활용한 샐러드 소개해 줘'는 특정 레시피 요청이 아니라 메뉴 탐색 — 레시피 생성기를 바로 부르지 않고 조합 2~3개를 먼저.
* 기준 재료(고객이 말한 ○○)를 응답의 기준으로 고정 · 앞서 보던 형태(냉동)는 '앞서 보신 …라면'으로만 이어받는다.
* 예산·보유는 이어받지 않는다 (2만원은 블루베리 상품 예산 · 상품 추천 ≠ 구매·보유).
* 보여 준 메뉴 목록(shown_menu)은 상품 목록(seen)과 따로 — '두 번째가 좋아'는 메뉴의 두 번째.
* 조합의 다른 재료(치즈·닭가슴살)는 선택 가능한 제안으로만 표시한다.
데이터: data/dish_ideas.yaml
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).resolve().parents[3] / "data" / "dish_ideas.yaml"
KINDS = r"샐러드|스무디|요거트볼"
# 재료 + (활용·이용·넣은·로 만든) + 종류 + (소개·추천·뭐·종류·아이디어) — '레시피·만드는 법'은 특정 레시피 요청
_EXPLORE = re.compile(rf"^(?:냉동\s*)?(?P<a>[가-힣]{{1,8}}?)\s*(?:을|를|로|으로|이랑|랑)?\s*(?:활용한|활용해서|이용한|이용해서|넣은|넣어서|넣어|사용한|"
                      rf"써서|로\s*만든|으로\s*만든|(?:로|으로)?\s*만들\s*수\s*있는|(?:로|으로)?\s*만들\s*만한|(?:로|으로)?\s*해\s*먹을\s*수\s*있는|"
                      rf"가\s*들어간|이\s*들어간|들어간)?\s*"
                      rf"(?P<k>{KINDS})\s*(?:을|를|은|는|이|가|에는|에)?\s*"
                      rf"(?P<v>(?:종류|메뉴|아이디어|조합)|(?:종류|메뉴|아이디어|조합)?\s*(?:를|을|도|는)?\s*(?:소개|추천|알려|뭐|무엇|어떤|있을까|있나요|있어|"
                      rf"만들\s*수\s*있|만들\s*만한|해\s*먹을|어때))")
_SPECIFIC = re.compile(r"레시피|만드는\s*(?:법|방법)|만들기|만드는지|순서|분량|상품|사고|살래|구매|가격|원\s*(?:이하|안쪽|대)")
_ACTION = re.compile(r"활용|이용|넣은|넣어|사용|써서|로\s*만|으로\s*만|들어간|소개|종류|메뉴|아이디어|조합|뭐|무엇|어떤|만들\s*수|만들\s*만한|해\s*먹을")
_ORD = {"첫": 0, "1": 0, "하나": 0, "두": 1, "둘": 1, "2": 1, "세": 2, "셋": 2, "3": 2}
_PICK = re.compile(r"^(?:그럼\s*|음\s*|저는\s*|난\s*)?(?:(?P<o>첫|두|세)\s*번째|(?P<n>[123])\s*번(?:째)?|(?P<w>[가-힣 ]{1,12}?))\s*"
                   r"(?:거|것|조합|메뉴|샐러드|스무디)?\s*(?:가|이|로|으로|를|을|는)?\s*"
                   r"(?:좋아|좋아요|좋겠어|좋겠어요|할게|할게요|할래|할래요|해\s*줘|해\s*주세요|만들어\s*줘|만들어\s*주세요|갈게|선택)\s*[.!~]*$")


@lru_cache(maxsize=1)
def data() -> dict:
    import yaml

    try:
        return yaml.safe_load(PATH.read_text(encoding="utf-8")) or {}
    except OSError:
        return {}


def group_of(anchor: str) -> str | None:
    return next((g for g, names in (data().get("groups") or {}).items() if anchor in names), None)


def detect(text: str | None) -> dict | None:
    """{'anchor', 'kind'} — 메뉴 탐색 요청이면."""
    t = " ".join((text or "").split())
    if not t or len(t) > 40 or _SPECIFIC.search(t):
        return None
    m = _EXPLORE.match(t)
    if not m or not _ACTION.search(t):
        return None
    a = m["a"].removesuffix("을").removesuffix("를") if m["a"] not in (data().get("groups") or {}).get("과일", []) else m["a"]
    a = re.sub(r"^냉동\s*", "", a)
    if not group_of(a) or not ((data().get("ideas") or {}).get(m["k"]) or {}).get(group_of(a)):
        return None
    return {"anchor": a, "kind": m["k"]}


# 2026-12-11 사용자 '오렌지 셀러드 안주용'·'안주용 해산물 샐러드' — 쓰임 + 재료 + 종류 (말 순서·오타는 query_norm이 먼저 맞춘다)
_OCC = re.compile(rf"^(?P<o>술안주용|안주용|안주로|술안주)\s+(?P<a>[가-힣]{{1,8}})\s+(?P<k>{KINDS})"
                  rf"(?:\s*(?:추천(?:해\s*(?:줘|주세요))?|알려\s*(?:줘|주세요)|소개(?:해\s*(?:줘|주세요))?|뭐가\s*좋아|어때|좀))?\s*[?.!~]*$")


def detect_occasion(text: str | None) -> dict | None:
    """{'anchor', 'kind', 'occasion'} — 쓰임별 조합이 있는 재료·종류일 때만."""
    from app.services.chat.query_norm import normalize

    m = _OCC.match(" ".join((normalize(text) or "").split()))
    if not m:
        return None
    a, k = m["a"], m["k"]
    rows = ((((data().get("occasions") or {}).get("안주용") or {}).get(k) or {}).get(group_of(a) or "")) or []
    return {"anchor": a, "kind": k, "occasion": "안주용"} if rows else None


def form_from(state: dict, anchor: str, text: str = "") -> tuple[str | None, str | None]:
    """(형태, 출처) — 이번 말에 있으면 ('냉동블루베리 활용한' → 냉동, 'said'), 아니면 앞서 보던 상품 검색어
    ('냉동블루베리' 검색 → 냉동, 'seen') — 최근 상품 검색어 3개 안에서, 같은 재료일 때만."""
    for f in data().get("forms") or {}:
        if f in (text or ""):
            return f, "said"
    for s in reversed((state.get("seen") or [])[-3:]):
        q = re.sub(r"\s+", "", (s or {}).get("query") or "")
        if anchor in q:
            f = next((f for f in (data().get("forms") or {}) if f in q), None)
            return (f, "seen") if f else (None, None)
    return None, None


def build(anchor: str, kind: str, form: str | None = None, form_src: str | None = None, occasion: str | None = None) -> dict:
    g = group_of(anchor) or ""
    occ = ((data().get("occasions") or {}).get(occasion) or {}) if occasion else {}
    rows = ((occ.get(kind) or {}).get(g) if occ else None) or ((data().get("ideas") or {}).get(kind) or {}).get(g) or []
    items = []
    for r in rows:
        if r["name"].format(a=anchor).count(anchor) > 1:
            continue                    # '새우 새우 샐러드'처럼 기준 재료와 겹치는 조합은 뺀다
        items.append({"name": r["name"].format(a=anchor), "label": r["label"],
                      "items": [x.format(a=anchor) for x in r["items"]], "sauce": r.get("sauce"), "key": r.get("key") or [],
                      **({"pair": r["pair"]} if r.get("pair") else {})})
    tip = ((occ.get("_tips") or {}).get(g)) if occ else None
    return {"anchor": anchor, "kind": kind, "form": form, "form_src": form_src, "items": items,
            **({"occasion": occasion, "tip": tip} if occasion else {})}


def render(menu: dict) -> str:
    a, kind, form = menu["anchor"], menu["kind"], menu.get("form")
    if menu.get("occasion"):
        occ = menu["occasion"].removesuffix("용")
        lines = [f"**{occ}**로 낼 **{a} {kind}**를 찾으시는군요. 이런 조합으로 만들 수 있어요.", "",
                 "| | 조합 | 기본 재료 | 어울리는 소스 | 곁들이기 좋은 술 |", "|---|---|---|---|---|"]
        for n, i in enumerate(menu["items"], 1):
            lines.append(f"| {n} | {i['label']} | {'·'.join(i['items'])} | {i.get('sauce') or '—'} | {i.get('pair') or '—'} |")
        lines.append("")
        if menu.get("tip"):
            lines.append(menu["tip"])
        lines.append(f"{a} 말고 다른 재료는 고를 수 있는 **AI 제안**이에요 (일반 조리 조합 — 특정 레시피를 옮긴 것이 아니고, "
                     "말씀하신 재료로 저장하지 않았어요). 조합을 고르시면 분량과 순서를 이어서 알려 드리고, "
                     "완제품을 원하시면 아래 버튼으로 찾아 드려요.")
        return "\n".join(lines)
    head = (f"앞서 보신 **{form}{a}**를 활용한다면, 이런 {kind}를 만들 수 있어요." if form and menu.get("form_src") == "seen"
            else f"**{form or ''}{a}**를 활용한 {kind}는 이런 조합이 있어요.")
    has_sauce = any(i.get("sauce") for i in menu["items"])
    lines = [head, "", "| | 종류 | 기본 조합 |" + (" 어울리는 소스 |" if has_sauce else ""),
             "|---|---|---|" + ("---|" if has_sauce else "")]
    for n, i in enumerate(menu["items"], 1):
        lines.append(f"| {n} | {i['label']} | {'·'.join(i['items'])} |" + (f" {i.get('sauce') or '—'} |" if has_sauce else ""))
    lines.append("")
    if form and (note := (data().get("forms") or {}).get(form)):
        lines.append(note)
    lines.append(f"{a} 말고 다른 재료는 고를 수 있는 **제안**이에요 (일반 조리 조합 — 특정 레시피를 옮긴 것이 아니에요). "
                 "마음에 드는 조합을 고르시면 분량과 만드는 순서를 이어서 알려 드릴게요.")
    return "\n".join(lines)


def chips(menu: dict) -> list[str]:
    out = [f"{i['name']} 만드는 법" for i in menu["items"]]
    if menu.get("occasion"):
        out = out[:3] + [f"{menu['anchor']} {menu['kind']} 완제품 추천해 줘"]
    return out


def pick(text: str | None, menu: dict | None) -> dict | None:
    """'두 번째가 좋아' · '2번으로 할게' · '치즈 들어간 걸로 할게' → 보여 준 메뉴 중 하나."""
    if not menu or not menu.get("items"):
        return None
    t = " ".join((text or "").split())
    m = _PICK.match(t)
    if not m:
        return None
    idx = None
    if m["o"] or m["n"]:
        idx = _ORD.get(m["o"] or m["n"])
    elif m["w"]:
        w = m["w"].replace(" ", "")
        hits = [n for n, i in enumerate(menu["items"]) if any(k in w for k in i.get("key") or [])
                or re.sub(r"\s+", "", i["name"]) in w]
        idx = hits[0] if len(hits) == 1 else None
    if idx is None or idx >= len(menu["items"]):
        return None
    return dict(menu["items"][idx], index=idx + 1)


def detail_for(item: dict, menu: dict) -> str:
    """레시피 생성에 넘길 고객 쪽 설명 — 조합 그대로 (다른 재료를 덧붙이지 않게)."""
    form = menu.get("form")
    base = f"{'·'.join(item['items'])}" + (f"에 {item['sauce']}를 곁들인" if item.get("sauce") else "로 만드는") + f" {menu['kind']}"
    return base + (f". {menu['anchor']}는 {form} 제품을 쓰고, 해동·세척은 포장 안내를 따르라고 적어 주세요." if form else "")


# ── 레시피 쪽 안전장치 ─────────────────────────────────────────────────────────
_BARE = {"샐러드", "스무디", "주스", "에이드", "요거트볼", "화채", "디저트", "샌드위치"}
_ANCHOR = re.compile(rf"(?P<a>[가-힣]{{1,8}}?)\s*(?:을|를|로|으로)?\s*(?:활용한|활용해서|이용한|이용해서|넣은|넣어서|사용한|로\s*만든|으로\s*만든|"
                     rf"가\s*들어간|이\s*들어간|들어간)?\s*(?P<k>{'|'.join(sorted(_BARE, key=len, reverse=True))})")


def is_bare(dish: str | None) -> bool:
    return re.sub(r"\s+", "", dish or "") in _BARE


def with_anchor(dish: str | None, text: str | None) -> str | None:
    """요리 이름이 종류만 남았으면('샐러드') 고객이 말한 기준 재료를 붙인다 ('블루베리 활용한 샐러드' → '블루베리 샐러드')."""
    if not is_bare(dish):
        return dish
    for m in _ANCHOR.finditer(text or ""):
        a = re.sub(r"^냉동", "", m["a"])
        if m["k"] == re.sub(r"\s+", "", dish) and a not in _BARE and len(a) >= 2 and not re.fullmatch(r"요즘|이번|오늘|간단한|맛있는|건강한", a):
            return f"{a} {m['k']}"
    return dish
