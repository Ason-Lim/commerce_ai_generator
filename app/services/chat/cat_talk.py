"""홈 카테고리 순위를 대화의 출발점으로 (2026-12-19 GPT 의견 '카테고리·검색어 순위·연결 상품을 대화에 쓰자').

- '선물 카테고리에서 요즘 볼 만한 게 있어?'·'요즘 간식 뭐가 뜨고 있어?' → 홈 카테고리 탭(네이버 식품 검색어 순위)의
  위쪽 키워드를 순위·7일 변화와 함께 보여 주고, 직접 드실지·드릴지를 묻는다.
- '떡국떡이 간식이야?' → 키워드 태그 표(data/keyword_tags.csv)로 어느 쪽인지 답한다.
- '포춘쿠키는 왜 올라왔어?' → 순위와 7일 변화만 말하고, 오른 **원인은 만들지 않는다**.

원칙: 검색 관심 순위는 판매량 순위가 아니다 — 매번 밝힌다. 순위 자료는 홈과 같은 파일(home_rankings.category_part). AI 호출 없음.
"""

from __future__ import annotations

import datetime as dt
import re

KST = dt.timezone(dt.timedelta(hours=9))

# 대화 말 → 홈 카테고리 태그 (data/keyword_tags.csv 의 tag)
_TAG_WORDS = (
    ("gift", r"선물"),
    ("snack", r"간식|디저트|과자|스낵|군것질"),
    ("fruit", r"과일"),
    ("seafood", r"수산|해산물|생선"),
    ("meat", r"정육|고기|계란|달걀"),
    ("cook", r"식재료|요리\s*재료|반찬\s*거리"),
    ("health", r"건강\s*식품|영양제"),
)
_TAG_LABEL = {
    "gift": "선물",
    "snack": "간식/디저트",
    "fruit": "과일",
    "seafood": "수산",
    "meat": "정육/계란",
    "cook": "요리/식재료",
    "health": "건강식품",
}
_LIST_ASK = re.compile(
    r"(?:요즘|지금|이번\s*주|최근)\s*.{0,14}(?:뭐가?\s*(?:뜨|떠|인기|잘\s*나가|핫)|볼\s*만한|뜨는\s*(?:게|거|것)|"
    r"인기\s*있는\s*(?:게|거|것)|관심\s*(?:받는|많은)\s*(?:게|거|것)|뭐\s*있)"
    r"|(?:카테고리|순위)\S*\s*(?:에서|에)?\s*.{0,8}(?:뭐가?\s*(?:뜨|떠|인기)|볼\s*만한|뭐\s*있|보여)"
)
_IS_CAT = re.compile(
    r"^(?P<kw>[가-힣A-Za-z]{2,12}?)(?:이|가|은|는|도)?\s*(?P<cat>간식|디저트|선물|과일|식재료|건강\s*식품)\s*"
    r"(?:이야|야|이에요|예요|인가요|이니|인가|맞아|맞나요|에\s*들어가|으로\s*치)"
)
_WHY_UP = re.compile(
    r"^(?P<kw>[가-힣A-Za-z]{2,12}?)(?:은|는|이|가)?\s*왜\s*(?:이렇게\s*)?(?:올라|떴|뜨|오른|인기|순위가?\s*올)"
)
_POINT = {"이거", "그거", "저거", "이건", "그건", "얘", "이게", "그게"}
_WHY_NOKW = re.compile(
    r"^(?:근데\s*|그런데\s*)?왜\s*(?:갑자기\s*|이렇게\s*|요즘\s*)?(?:뜬|떴|뜨는|올라온|오른|인기)\S*\s*(?:거야|거예요|건데|거지|어|어요|지)?\s*\??$"
)
_CAT_TO_TAG = {
    "간식": "snack",
    "디저트": "snack",
    "선물": "gift",
    "과일": "fruit",
    "식재료": "cook",
    "건강식품": "health",
}


def read(text: str) -> dict | None:
    t = " ".join((text or "").split())
    if not t or len(t) > 50:
        return None
    if m := _WHY_UP.search(t):
        kw = m.group("kw")
        return {"kind": "why_up", "kw": None if kw in _POINT else kw}
    if _WHY_NOKW.search(t):  # '왜 갑자기 뜬 거야?' — 무엇인지는 앞 대화에서 (service 가 채운다)
        return {"kind": "why_up", "kw": None}
    if m := _IS_CAT.search(t):
        return {"kind": "is_cat", "kw": m.group("kw"), "tag": _CAT_TO_TAG[re.sub(r"\s+", "", m.group("cat"))]}
    if _LIST_ASK.search(t):
        tag = next((tg for tg, rx in _TAG_WORDS if re.search(rx, t)), None)
        if tag:
            return {"kind": "list", "tag": tag}
    return None


def _eun(w: str) -> str:
    """받침 있으면 '은', 없으면 '는'."""
    c = w[-1:] if w else ""
    return "은" if c and "가" <= c <= "힣" and (ord(c) - 0xAC00) % 28 else "는"


def _part() -> dict:
    """홈과 같은 카테고리 자료 (시험에서 바꿔 끼운다)."""
    from app.services.trends import home_rankings

    try:
        return home_rankings.category_part("home", dt.datetime.now(KST).date()) or {}
    except Exception:  # noqa: BLE001 — 순위 파일이 없으면 자료 없음으로 답한다
        return {}


def _change(r: dict) -> str:
    if r.get("change_kind") == "entered":
        return "7일 새 상위 500위 안에 새로 들어옴"
    ch = r.get("change_7d")
    if ch:
        return f"7일 전보다 {abs(ch)}계단 {'오름' if ch > 0 else '내림'}"
    if r.get("state") == "steady":
        return "늘 상위권"
    return "7일 비교 자료 없음"


def _find(part: dict, kw: str) -> dict | None:
    k = re.sub(r"\s+", "", kw)
    for tab in part.get("tabs") or []:
        for r in tab.get("items") or []:
            if re.sub(r"\s+", "", r.get("keyword") or "") == k:
                return r
    return None


def answer(got: dict) -> tuple[str, list[str]]:
    from app.services.trends import tags as tagmod

    kind = got["kind"]
    if kind == "is_cat":
        kw, want = got["kw"], got["tag"]
        mine = [t.tag for t in tagmod.load() if t.matches(kw)]
        if want in mine:
            return (
                f"네, **{kw}**{_eun(kw)} 저희 홈에서 **{_TAG_LABEL[want]}** 쪽으로 분류해요.",
                [f"{kw} 추천해 줘"],
            )
        if "cook" in mine:
            return (
                f"바로 먹는 {_TAG_LABEL[want].split('/')[0]}으로 보기는 어려워요. **{kw}**{_eun(kw)} 조리가 필요한 **식재료**(요리/식재료)로 구분해요. "
                "바로 드실 간식을 찾으시면 간식 쪽으로 다시 볼게요.",
                ["요즘 간식 뭐가 뜨고 있어?", f"{kw} 추천해 줘"],
            )
        other = " · ".join(_TAG_LABEL[t] for t in mine if t in _TAG_LABEL)
        return (
            f"**{kw}**{_eun(kw)} {_TAG_LABEL[want]} 쪽으로 분류하지 않아요."
            + (f" 저희 홈에서는 **{other}** 쪽이에요." if other else " 저희 홈의 카테고리에는 들어 있지 않아요."),
            [f"{kw} 추천해 줘"],
        )
    part = _part()
    date = part.get("rank_date")
    basis = f"네이버 식품 검색어 순위({date}, 하루 한 번)" if date else "네이버 식품 검색어 순위"
    if kind == "why_up":
        from app.services.chat import cause_say

        kw = got["kw"]
        if not kw:
            return "어떤 식품이 왜 떴는지 궁금하세요? 식품 이름을 말씀해 주시면 확인된 자료로 답할게요.", []
        r = _find(part, kw)
        # 2026-12-19 사용자 결정: 날짜·출처가 확인된 계기(보도·방송)만 한 줄로 — 원인 단정은 하지 않는다
        src = cause_say.md(kw, cause_say.sources(kw))
        if not r:
            head = f"**{kw}**{_eun(kw)} 지금 저희 홈 카테고리 순위에서 찾지 못했어요."
            return (
                head + ("\n\n" + src if src else " 그래서 올랐는지, 왜 올랐는지 말씀드릴 근거가 없어요."),
                [f"{kw} 추천해 줘"],
            )
        why = (
            src
            if src
            else "다만 **왜 올랐는지**는 지금 자료로 확인하지 못해요 — 행사나 방송 같은 원인을 짐작해서 말하지 않을게요."
        )
        from app.services.trends import coupang_link

        cp = coupang_link.sentence([kw], coupang_link.snapshot())
        return (
            f"{basis}에서 **{kw}**{_eun(kw)} 지금 **{r['rank']}위**예요 ({_change(r)}).\n\n"
            + why
            + "\n\n검색 관심이 높다는 뜻이지, 많이 팔렸다는 뜻은 아니에요."
            + (f"\n\n참고로 {cp}. {coupang_link.NOTE}" if cp else ""),
            [f"{kw} 추천해 줘", f"{kw} 선물로 볼래"],
        )
    tag = got["tag"]
    tab = next((t for t in part.get("tabs") or [] if t.get("tag") == tag), None)
    if not tab or not tab.get("items"):
        return (
            f"지금은 **{_TAG_LABEL[tag]}** 카테고리 순위 자료가 없어요. 찾으시는 식품 이름을 말씀해 주시면 바로 볼게요.",
            [],
        )
    items = tab["items"][:5]
    hl = tab.get("highlight")
    from app.services.trends import coupang_link

    snap = coupang_link.snapshot()
    cps = {r["keyword"]: coupang_link.short([r["keyword"]], snap) for r in items}
    lines = [f"- **{r['keyword']}** — {r['rank']}위 · {_change(r)}" + (f" · {cps[r['keyword']]}" if cps[r["keyword"]] else "")
             for r in items]
    head = f"{basis}의 **{_TAG_LABEL[tag]}** 카테고리에서는 이렇게 보여요."
    if hl and hl.get("keyword") not in {r["keyword"] for r in items}:
        lines.insert(0, f"- **{hl['keyword']}** — 이번 주 주목 · {_change(hl)}")
    tail = "검색 관심 순위라 **판매량 순위와는 달라요.** " + (coupang_link.NOTE + " " if any(cps.values()) else "") + (
        "누구에게, 어떤 자리에서 드릴 선물인가요? 예산도 말씀해 주시면 그 조건으로 볼게요."
        if tag == "gift"
        else "직접 드실 건가요, 누군가에게 드릴 건가요?"
    )
    return head + "\n\n" + "\n".join(lines) + "\n\n" + tail, [f"{r['keyword']} 추천해 줘" for r in items[:3]]
