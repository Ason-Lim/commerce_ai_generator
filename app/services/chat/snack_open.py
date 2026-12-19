"""'디저트·간식'처럼 넓은 말로 사고 싶다고 할 때 — 지금 뜨는 간식과 꾸준히 찾는 간식을 나눠 고르게 한다.

계기: 2026-12-19 시험 PDF '참고 후보' (바로 먹을 수 있는 디저트를 소량으로 사고 싶어).
- '디저트'로 찾아 관련 상품을 얻지 못했고, '사고 싶어'의 '사고'를 배 품종 '신고'의 오타로 물었다(variety_names 고침).
- '비슷한 것도 따로 보여줘'·'참고 후보밖에 없어도 하나 추천해 줘'를 검색어·요리 재료 질문으로 보냈다.
- '생지는 조리가 필요하니까 빼 줘'에 **생지 상품 8개를 추천**했다 — 빼 달라는 말을 찾으라는 말로 읽었다.
- '그러면 지금은 살 만한 후보가 없는 거네?'에 '걸어 둔 조건은 없어요. 8개 보여 드렸어요'로 답했다.

원칙
- 넓은 말은 종류를 먼저 고르게 한다: **지금 뜨는 간식**(급상승·장보기 순위 — trend_snack.gather)과
  **꾸준히 찾는 간식**(홈 간식 카테고리에서 늘 상위권인 검색어 — cat_talk._part)을 나눠 보여 준다. 둘 다 검색 관심 자료이지
  판매량이 아니라고 밝힌다. 자료가 없으면 지어내지 않고 종류 이름을 물어본다.
- 바로 먹기 조건이면 생지·반죽·믹스·만들기 키트, 데워 먹는 것은 고르지 않는다.
- '○○는 빼 줘'는 찾지 않고 뺄 말로 기억한다. AI 호출 없음.
"""

from __future__ import annotations

import re

_SNACK = re.compile(r"디저트|간식|과자|후식|군것질|주전부리|스낵")
# 넓은 말 판단 — 이 말들과 간식 말만으로 된 문장이면 '종류가 정해지지 않은' 요청이다
_GENERIC = {
    *"바로 그냥 쉽게 먹을 먹는 먹기 먹고 먹으려고 수 있는 있게 소량 조금 작게 작은 소포장 낱개 한두 개 사고 살 사려고 싶어 싶은데 싶다 "
    "추천 추천해 추천해줘 줘 좀 뭐 뭐가 맛있는 달달한 달콤한 가벼운 가볍게 간단한 간단히 오늘 오늘밤 밤 밤에 저녁 저녁에 주말 "
    "조리 없이 없는 필요 필요없는 데우거나 데우지 굽지 않는 않고 하지 거 것 걸 게 하나 몇 개 정도 찾고 찾아 찾아줘 있어 있을까 "
    "사서 혼자 같이 집에서 집 사무실에서 할 만한 괜찮은 좋은 무난한 맛 맛만 보고 보려고 처음 한번 한 번 용 양 양만 "
    "맛볼 맛보기 맛보고 맛볼게 맛보려고 먹어볼 먹어보고 부담 부담없이 없이".split(),
}
_JOSA = re.compile(r"(?:을|를|이|가|은|는|으로|로|도|만|이나|나|랑|이랑|에|에서|용으로|용)$")


def _words(t: str) -> list[str]:
    return [w for w in re.findall(r"[가-힣]+", t)]


_BROAD = re.compile(r"디저트|간식|후식|군것질|주전부리")  # '과자'·'스낵'은 그 말로 찾을 수 있어 여기서 받지 않는다


def broad(text: str) -> bool:
    """'바로 먹을 수 있는 디저트를 소량으로 사고 싶어' → True (간식 말 + 일반 말뿐). '약과 디저트 추천' → False."""
    t = " ".join((text or "").split())
    if not t or len(t) > 60 or not _BROAD.search(t):
        return False
    if re.search(r"레시피|만드는|만들|요즘|뜨는|유행|트렌드|인기|선물|어디|매장|편의점|카페", t):
        return False  # 트렌드 질문·선물·장소는 다른 흐름이 받는다
    for w in _words(t):
        base = _JOSA.sub("", w)
        if _SNACK.fullmatch(base) or base in _GENERIC or w in _GENERIC:
            continue
        if re.fullmatch(r"(?:먹|사|찾|보|하|싶|있|없|않|살|굽|데우)[가-힣]{0,3}", w):
            continue  # 동사 활용 (먹을래·사려는·찾는데 …)
        return False
    # 그냥 '간식 추천해 줘'는 지금처럼 그 말로 찾는다 — 디저트·후식이거나 바로 먹기·작은 구성 조건이 붙었을 때만 종류부터 묻는다
    c = conds_of(t)
    return bool(re.search(r"디저트|후식", t) or c.get("ready_eat") or c.get("trial"))


def conds_of(text: str) -> dict:
    t = " ".join((text or "").split())
    c: dict = {}
    if re.search(r"바로\s*먹|그냥\s*먹|조리\s*(?:없이|필요\s*없|안\s*하)|데우(?:거나|지)\s*.{0,6}않|굽지\s*않", t):
        c["ready_eat"] = True
    if re.search(r"소량|조금|작게|작은|소포장|(?<![가-힣])맛만|한\s*번\s*맛|처음", t):
        c["trial"] = True
        c["no_big"] = True
    if re.search(r"디저트|후식|달달|달콤", t):
        c["sweet"] = True
    return c


# 바로 먹기에서 뺄 상품 말 (trend_snack 과 같은 기준)
def cook_word(word: str) -> bool:
    from app.services.chat import trend_snack

    return bool(trend_snack.COOK.search(word or "") or trend_snack.WARM.search(word or ""))


_NUTTY = re.compile(
    r"견과|아몬드|호두|땅콩|캐슈|피스타치오|쌀과자|누룽지|크래커|곡물|군밤|맛밤|밤|고구마|옥수수|뻥튀기|강냉이"
)


def _sweet(n: str) -> bool:
    from app.services.chat import trend_snack

    return bool(trend_snack.SWEET_TITLE.search(n)) and not trend_snack.SAVORY.search(n)


def _salty(n: str) -> bool:
    from app.services.chat import trend_snack

    return bool(trend_snack.SAVORY.search(n))


# 2026-12-19 구글 답 벤치마킹(장점만): 소량 간식을 '취향별'로 — 달콤 · 고소 · 짭짤
TASTE_OK = {"sweet": _sweet, "nutty": lambda n: bool(_NUTTY.search(n)), "salty": _salty}
TASTE_NAME = {"sweet": "달콤한", "nutty": "고소한", "salty": "짭짤한"}


def groups(conds: dict, limit: int = 4) -> tuple[list[dict], list[dict], str | None]:
    """(지금 뜨는, 꾸준히 찾는, 순위 날짜). 각 항목 {'name','why'}."""
    from app.services.chat import cat_talk, trend_snack
    from app.services.trends import tags as tagmod

    avoid = conds.get("avoid") or []
    taste = conds.get("taste")
    ok = lambda n: (  # noqa: E731
        (not taste or TASTE_OK[taste](n))
        and not (conds.get("ready_eat") and cook_word(n))
        and not any(a and a in n for a in avoid)
        and not any(t.tag == "cook" for t in tagmod.load() if t.matches(n) and not t.matches("과자"))
    )
    hot: list[dict] = []
    try:
        foods = trend_snack.gather().get("foods") or []
    except Exception:  # noqa: BLE001 — 자료가 없으면 그 칸을 비운다
        foods = []
    foods, _ = trend_snack.eligible(foods, {"ready": conds.get("ready_eat"), "sweet": conds.get("sweet")})
    for f in foods:
        if ok(f["name"]) and len(hot) < limit:
            hot.append({"name": f["name"], "why": f["reason"]})
    part = cat_talk._part()
    tab = next((t for t in part.get("tabs") or [] if t.get("tag") == "snack"), None) or {}
    steady: list[dict] = []
    names = {h["name"] for h in hot}
    for r in tab.get("items") or []:
        n = r.get("keyword") or ""
        if r.get("state") != "steady" or n in names or not ok(n):
            continue
        if conds.get("sweet") and not trend_snack.sweet_food(n):
            continue
        if len(steady) < limit:
            steady.append({"name": n, "why": f"간식 검색어 순위 {r['rank']}위 · 늘 상위권"})
    return hot, steady, part.get("rank_date")


def cond_bits(conds: dict) -> list[str]:
    out = []
    if conds.get("ready_eat"):
        out.append("바로 먹을 수 있는 것 (생지·반죽·데워 먹는 것 빼기)")
    if conds.get("trial") or conds.get("no_big"):
        out.append("작은 구성")
    for a in conds.get("avoid") or []:
        out.append(f"{a} 빼기")
    return out


def open_md(conds: dict) -> tuple[str, list[str]]:
    hot, steady, date = groups(conds)
    want = "바로 드실 " if conds.get("ready_eat") else ""
    size = "작은 구성으로 " if conds.get("trial") else ""
    head = (
        f"{want}{'디저트를' if conds.get('sweet') else '간식을'} {size}찾으시는군요. "
        "'디저트·간식'은 범위가 넓어서 종류를 먼저 고르면 조건에 더 잘 맞출 수 있어요."
        + (" 생지·반죽처럼 굽는 제품과 데워 먹는 것은 빼고 볼게요." if conds.get("ready_eat") else "")
    )
    parts = [head]
    if hot:
        parts.append(
            "**지금 뜨는 간식** (최근 검색 자료)\n" + "\n".join(f"- **{h['name']}** — {h['why']}" for h in hot)
        )
    if steady:
        parts.append(
            f"**꾸준히 찾는 간식** (네이버 식품 검색어 순위{f' {date}' if date else ''} 기준)\n"
            + "\n".join(f"- **{s['name']}** — {s['why']}" for s in steady)
        )
    if hot or steady:
        parts.append(
            "검색 관심 자료라 판매량 순위와는 달라요. 어느 쪽으로 볼까요? 생각해 두신 종류(예: 푸딩·약과)를 말씀하셔도 돼요."
        )
    else:
        parts.append(
            "지금은 고를 만한 간식 순위 자료가 없어요. 생각해 두신 종류(예: 푸딩·약과·카스테라)를 말씀해 주시면 그 이름으로 찾을게요."
        )
    chips = [f"{x['name']} 추천해 줘" for x in (hot[:2] + steady[:2])]
    if not conds.get("taste"):  # 취향으로 좁히기 (구글 답처럼 — 그러나 목록은 우리 자료에서만)
        chips += [
            f"{TASTE_NAME[k]} 쪽으로" for k in ("sweet", "nutty", "salty") if not (k == "salty" and conds.get("sweet"))
        ]
    return "\n\n".join(parts), chips


# ── 뒤따르는 말 ──
_FOLLOW = (
    (
        "taste",
        re.compile(
            r"^(?P<t>달콤|달달|단|고소|담백|짭짤|짠|짭조름)한?\s*(?:쪽|거|것|맛|간식|걸|편)\S*\s*(?:으로|로)?\s*\S{0,6}$"
        ),
    ),
    (
        "similar",
        re.compile(
            r"비슷한\s*(?:것|거|걸|상품|종류)\S*\s*(?:도|이라도|라도)?\s*(?:따로\s*)?(?:보여|찾아|추천|골라|알려)"
        ),
    ),
    (
        "ref_pick",
        re.compile(
            r"참고\s*(?:후보|용|로)\S*.{0,14}(?:하나|추천|골라|보여)|그냥\s*하나(?:만)?\s*(?:추천|골라|정해)"
            r"|(?:딱\s*)?맞는\s*(?:게|것|거)\s*없으면\s*(?:참고로|비슷한)"
        ),
    ),
    (
        "none_left",
        re.compile(
            r"(?:살\s*만한|추천할\s*만한|추천할|고를\s*만한|맞는)\s*(?:후보|게|것|거|상품)\S*\s*(?:가|이|는|은)?\s*(?:지금은?\s*)?"
            r"(?:없는\s*(?:거|건)|없다는\s*(?:거|말))"
        ),
    ),
    (
        "exclude",
        re.compile(
            r"^(?P<w>[가-힣]{1,8}(?:\s[가-힣]{1,6}(?=은|는|도|류))?[가-힣]?)\s*(?:.{0,18}?(?:니까|라서|해서|이라서|잖아)\s*,?\s*)?"
            r"(?:빼\s*(?:줘|주세요|줄래|고)|제외(?:해\s*줘|해\s*주세요|하고)?|말고)\s*[.!]?$"
        ),
    ),
)


def follow(text: str) -> dict | None:
    t = " ".join((text or "").split())
    if not t or len(t) > 60:
        return None
    for kind, rx in _FOLLOW:
        if m := rx.search(t):
            out = {"kind": kind}
            if kind == "taste":
                t0 = m.group("t")
                out["taste"] = (
                    "sweet" if t0 in ("달콤", "달달", "단") else "nutty" if t0 in ("고소", "담백") else "salty"
                )
                return out
            if kind == "exclude":
                w = re.sub(r"(?:류|종류)?(?:은|는|이|가|도)$", "", m.group("w")) or m.group("w")
                if w in _GENERIC or _SNACK.fullmatch(w) or w in ("그건", "그거", "그것", "이건", "이거"):
                    return None  # '그건 빼고'는 번호로 짚는 말 (arrive_talk)
                out["word"] = w
            return out
    return None
