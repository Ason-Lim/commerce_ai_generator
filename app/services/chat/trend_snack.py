"""'요즘 관심받는 간식' — 일반 '간식' 검색이 아니라 트렌드 자료에서 간식을 추려 그 식품의 상품을 찾는다 (2026-12-18 사용자 요청).

시험에서 '요즘 관심받는 간식 중 하나만 맛보고 싶어'에 '간식'을 검색해 천하장사 소시지를 골랐다 — 트렌드 근거가 없는 상품.
공통 순서:

    트렌드 요청 인식
    → 트렌드 식품 모으기: ① 최근 7일 급상승 리포트의 간식  ② 지켜보는 유행 간식 표(trend_foods.csv) 중
                          네이버 식품 장보기 검색 순위가 최근 2주 50위 안이거나 오르는 것 (interest.shop_signal)
    → 간식·섭취 형태 분류: 바로 먹는 것 / 데워 먹는 것(호빵·호떡…) / 조리 재료(생지·반죽·믹스·만들기 세트)
    → 고객 조건: 맛보기 · 달콤한 쪽 · 조리 없이 · 배송비 포함 총액 상한
    → 그 식품의 상품 검색 → 조건 판정(확인됨 / 배송비 미확인 / 넘음) → 하나 고르기 또는 '확인된 후보 없음'

설명은 두 단계를 나눈다: '이 식품'의 검색 관심이 늘었다(근거·기준일) ≠ '이 판매자 상품'이 인기다(확인 안 함).
트렌드 자료에 간식이 없으면 일반 간식으로 넓힐지 묻는다 — 저절로 넓히지 않는다. AI 호출 없음.
"""

from __future__ import annotations

import datetime as dt
import re

_HOT = re.compile(
    r"요즘\s*(?:관심\s*받는|관심받는|뜨는|핫한|유행(?:하는|인)?|인기(?:\s*있는|인)?|화제인|난리인|많이\s*찾는)"
    r"|지금\s*뜨는|유행하는|트렌드인|트렌드\s*간식"
)
_SNACK = re.compile(r"간식|디저트|과자|스낵|군것질|주전부리|달달한\s*거|단\s*거")
_NOT = re.compile(
    r"레시피|만드는\s*법|만들어|어디서|매장|가게|후기|어디\s*쯤|지났|유행\s*(?:끝|지)"
    # 다른 흐름이 받는 목적·조건(선물·집들이·건강·예산·조리 도구·지역 …)이 함께 있으면 여기서 받지 않는다
    r"|선물|집들이|가져갈|손님|알레르기|당뇨|저당|당\s*적|다이어트|예산|\d|만\s*원|에어프라이어|전자레인지|별미|지역|편의점"
    r"|카페|빵집|애들|아이들?|10대|학생|브랜드|비건|무설탕"
)

# 조리 재료 — 간식 상품으로 보지 않는다 (파라타생지 · 쿠키 반죽 · 케이크 시트 · 만들기 세트)
COOK = re.compile(r"생지|반죽|믹스|만들기|DIY|diy|키트|베이킹\s*재료|케이크\s*시트|케이크시트|파라타|원료|가루")
# 데워 먹는 간식 — '조리할 필요 없는 거'에서 뺀다 (이름으로만 본다)
WARM = re.compile(r"호빵|찐빵|호떡|붕어빵|떡볶이|만두|핫도그|피자|어묵|순대")
SAVORY = re.compile(
    r"소시지|육포|어포|오징어|쥐포|김부각|나초|감자칩|팝콘|떡볶이|순대|어묵|치즈볼|소금빵|베이글|김밥|만두"
)
SWEET_TITLE = re.compile(
    r"초콜릿|초코|과자|쿠키|케이크|머랭|슈톨렌|마카롱|휘낭시에|타르트|파이|젤리|사탕|캔디|모찌|찹쌀떡|약과|양갱|"
    r"달고나|단팥|크림|티라미수|브라우니|도넛|와플|푸딩|카스테라|강정|캐러멜|카라멜|꿀|허니|달콤|스위트|주악|떡"
)
_SET = re.compile(r"세트|선물|대용량|박스")


def asked(text: str) -> dict | None:
    """'요즘 관심받는 간식 중 하나만 맛보고 싶어' → {'trial': True}. 위치·유행 질문('어디쯤')은 받지 않는다."""
    t = " ".join((text or "").split())
    if not t or len(t) > 60 or not _HOT.search(t) or not _SNACK.search(t) or _NOT.search(t):
        return None
    out = {"new": True, "trial": bool(re.search(r"(?<![가-힣])맛(?:보|만|볼)|처음|조금|하나만|한\s*번", t))}
    out.update({k: v for k, v in follow_words(t).items() if v})
    return out


def follow_words(text: str) -> dict:
    t = " ".join((text or "").split())
    return {
        "sweet": bool(re.search(r"달콤|달달|단\s*(?:거|것|쪽)|단맛|스위트", t))
        and not re.search(r"안\s*단|달지\s*않|단\s*건\s*싫", t),
        "ready": bool(
            re.search(r"조리(?:할)?\s*(?:필요\s*)?(?:없는|없이|안\s*하는)|바로\s*먹|그냥\s*먹|데우지\s*않|굽지\s*않", t)
        ),
    }


def follow(text: str) -> dict | None:
    """트렌드 간식 목록 뒤의 말 — {'sweet','ready','cap','one','none_ok'} 중 알아들은 것. 못 알아들으면 None."""
    from app.services.chat import budget

    t = " ".join((text or "").split())
    out = {k: v for k, v in follow_words(t).items() if v}
    b = budget.parse_budget(t)
    if b and b.get("max") and not b.get("none") and not b.get("min"):
        out["cap"] = int(b["max"] / 1.1) if b.get("soft") else b["max"]
    if re.search(r"(?:하나|한\s*개|1개)(?:만)?\s*(?:만\s*)?(?:골라|추천|정해|찍어)|하나만\s*줘|뭐\s*(?:살까|사야)", t):
        out["one"] = True
    if re.search(r"(?:없다면|없으면)\s*(?:굳이\s*)?(?:고르지|추천하지|사지|없다고)|굳이\s*(?:고르지|안\s*골라)", t):
        out["none_ok"] = True
    # 2026-12-20 시험 PDF '1번 새로운 발견': 맛·식감 취향·'인기보다 입맛'·'다른 느낌으로'·'없으면 없다고' (taste_pref)
    from app.services.chat import taste_pref

    if tp := taste_pref.read(t):
        out["taste"] = tp
        if "sweet" in (tp.get("want") or []):
            out["sweet"] = True
        if tp.get("strict"):
            out["none_ok"] = True
    return out or None


def is_snack(name: str) -> bool:
    from app.services.chat import hot

    return (
        "간식" in hot.food_category(name) or bool(SWEET_TITLE.search(name) or SAVORY.search(name))
    ) and not COOK.search(name)


def sweet_food(name: str) -> bool:
    return not SAVORY.search(name or "")


def ready_food(name: str) -> bool:
    return not WARM.search(name or "") and not COOK.search(name or "")


_BULK = re.compile(r"대용량|업소용|벌크|\d+\s*(?:kg|KG|킬로)")


def ready_title(title: str) -> bool:
    return not COOK.search(title or "")


def trial_title(title: str) -> bool:
    """맛보기면 대용량·업소용 상품은 뺀다 (상품명 표기 기준)."""
    return not _BULK.search(title or "")


def _same(a: str, b: str) -> bool:
    x, y = (re.sub(r"\s|선물", "", s) for s in (a, b))
    return x in y or y in x


def _md(day: str | None) -> str:
    try:
        d = dt.date.fromisoformat(day or "")
    except ValueError:
        return day or ""
    return f"{d.month}월 {d.day}일"


_SHOP_CACHE: dict = {}


def gather(today: dt.date | None = None, days: int = 7, rank_dir=None) -> dict:
    """트렌드 간식 후보 — [{'name','search','reason','kind','what'}] (급상승과 장보기 순위를 번갈아). 자료가 없으면 빈 목록."""
    from app.services.chat import trend_judge
    from app.services.trends import interest, surge

    today = today or surge.now_kst().date()
    first = (today - dt.timedelta(days=days)).isoformat()
    hot: list[dict] = []
    for d in sorted(surge.history_dates(), reverse=True):
        if d < first or d > today.isoformat():
            continue
        report = surge.load(d)
        if not report or surge.failed(report):
            continue
        view = surge.public_view(report, limit=20)
        for it in view["items"]:
            kw = it["keyword"]
            if not is_snack(kw) or any(_same(kw, f["name"]) for f in hot):
                continue
            until = _md(view.get("data_until"))
            reason = (
                f"{until}까지 네이버 검색량이 평소의 약 {it['times']}배예요"
                if it.get("times")
                else f"{until}까지 최근 새로 검색되기 시작했어요"
            )
            hot.append({"name": kw, "search": kw, "reason": reason, "kind": "surge", "what": None})
    key = (today.isoformat(), str(rank_dir))
    if key not in _SHOP_CACHE:
        shop: list[dict] = []
        for row in trend_judge.foods():
            if row.get("cand") != "1":
                continue
            best = None
            for k in dict.fromkeys([row["name"], *row["aliases"]]):
                s = interest.shop_signal(k, rank_dir=rank_dir) if k else None
                if s and s.get("rank") and (best is None or s["rank"] < best[1]["rank"]):
                    best = (k, s)
            if not best:
                continue
            k, s = best
            if s["rank"] <= 50:
                reason = f"네이버 식품 장보기 검색 순위 최근 2주 {s['rank']}위예요 ({_md(s.get('until'))}까지)"
            elif s.get("direction") == "up" and s["rank"] <= 300:
                reason = f"네이버 식품 장보기 검색 순위가 오르는 중이에요 (최근 2주 {s['rank']}위, {_md(s.get('until'))}까지)"
            else:
                continue
            shop.append(
                {
                    "name": row["name"],
                    "search": k,
                    "reason": reason,
                    "kind": "shop",
                    "what": row.get("what") or None,
                    "rank": s["rank"],
                }
            )
        _SHOP_CACHE.clear()
        _SHOP_CACHE[key] = sorted(shop, key=lambda f: f["rank"])
    shop = [f for f in _SHOP_CACHE[key] if not any(_same(f["name"], h["name"]) for h in hot)]
    out: list[dict] = []
    for i in range(max(len(hot), len(shop))):
        out += [x[i] for x in (hot, shop) if i < len(x)]
    return {"foods": out, "until": today.isoformat()}


def eligible(foods: list[dict], conds: dict) -> tuple[list[dict], list[str]]:
    """음식 이름 단계에서 고객 조건으로 거른다 → (남은 식품, 뺀 이유 문장들)."""
    keep, dropped_warm, dropped_salty = [], [], []
    for f in foods:
        if conds.get("ready") and not ready_food(f["name"]):
            dropped_warm.append(f["name"])
            continue
        if conds.get("sweet") and not sweet_food(f["name"]):
            dropped_salty.append(f["name"])
            continue
        keep.append(f)
    if conds.get("trial"):
        keep.sort(key=lambda f: bool(_SET.search(f["name"])))  # 맛보기면 세트·선물 이름은 뒤로
    notes = []
    if dropped_warm:
        notes.append(f"데워 먹는 {', '.join(dropped_warm)}")
    if dropped_salty:
        notes.append(f"짭짤한 쪽 {', '.join(dropped_salty)}")
    return keep, notes


def pay(card: dict) -> int | None:
    """배송비까지 더한 금액 — 확인된 총액, 아니면 판매처 배송비 표시(무료·금액) 기준. 배송비를 모르면 None."""
    st = card.get("shipping_status")
    if st == "confirmed" and card.get("total") is not None:
        return int(card["total"])
    if st == "free_label" or (st is None and card.get("free_shipping")):
        return int(card.get("price") or 0) or None
    if st == "fee_label" and card.get("shipping_fee"):
        return int(card.get("price") or 0) + int(card["shipping_fee"])
    return None


def judge(card: dict, cap: int | None) -> str:
    """'ok'(총액 확인) · 'label'(판매처 배송비 표시 기준으로 맞음) · 'ship'(상품가는 맞지만 배송비 미확인) · 'over'(넘음)."""
    if cap is None:
        return "ok"
    p = pay(card)
    if p is not None:
        if p > cap:
            return "over"
        return "ok" if card.get("shipping_status") == "confirmed" else "label"
    return "ship" if (card.get("price") or 0) <= cap else "over"


def iga(word: str) -> str:
    c = ord((word or " ").rstrip()[-1]) - 0xAC00
    return "이" if 0 <= c < 11172 and c % 28 else "가"


def won(n: int) -> str:
    return f"{n:,}원"


def cap_label(cap: int) -> str:
    return f"{cap // 10_000}만 원" if cap % 10_000 == 0 else won(cap)


def cond_line(conds: dict) -> str:
    parts = ["요즘 검색 관심이 높거나 늘어난 간식"]
    if conds.get("trial"):
        parts.append("맛보기")
    if conds.get("sweet") and "sweet" not in (conds.get("want") or []):
        parts.append("달콤한 쪽(이름 기준)")
    if conds.get("ready"):
        parts.append("조리 없이 바로 먹는 것")
    if conds.get("cap"):
        parts.append(f"배송비 포함 {cap_label(conds['cap'])} 이하")
    from app.services.chat import taste_pref

    if lab := taste_pref.label(conds):
        parts.append(lab)
    if conds.get("taste_first"):
        parts[0] = "인기보다 입맛 우선 (트렌드는 참고)"
    if conds.get("strict"):
        parts.append("조건이 다 확인된 것만")
    return " · ".join(parts)


def lead_md(foods: list[dict], conds: dict) -> str:
    names = ", ".join(f"**{f['name']}**" for f in foods)
    out = (
        f"요즘 **검색 관심이 높거나 늘어난 식품** 가운데 간식으로 먹을 수 있는 것만 추렸어요: {names}. "
        "관심은 그 **식품**에 대한 검색이지, 아래 판매자 상품의 판매량이 아니에요."
    )
    if conds.get("trial"):
        out += (
            " 처음 맛보실 거라 식품마다 **값이 가장 낮은 상품**을 하나씩 골랐어요 (양·구성은 판매처에서 확인해 주세요)."
        )
    return out


def food_lines(foods: list[dict], snap: dict | None = None) -> str:
    """2026-12-19: 답하는 순간의 쿠팡 식품 랭킹에 그 이름이 있으면 한 줄 끝에 붙인다 (저장 없음 · 없으면 말하지 않음 — coupang_link)."""
    from app.services.trends import coupang_link

    snap = snap if snap is not None else coupang_link.snapshot()
    rows, any_cp = [], False
    for f in foods:
        cp = coupang_link.short([f["name"], f.get("search") or ""], snap)
        any_cp = any_cp or bool(cp)
        rows.append(f"- **{f['name']}** — {f['reason']}" + (f" · {cp}" if cp else "") + (f" · {f['what']}" if f.get("what") else ""))
    return "\n".join(rows) + (f"\n\n{coupang_link.NOTE}" if any_cp else "")


NONE_MD = (
    "지금 트렌드 자료에는 **간식으로 볼 식품이 없어요.** 검색이 는 식품은 있지만 소스·오일·수산물 같은 것들이에요. "
    "일반 간식으로 넓혀서 찾아볼까요? 넓히면 '요즘 관심받는' 근거는 없는 상품이에요."
)
NONE_LEFT_MD = "말씀하신 조건까지 맞는 트렌드 간식이 지금 자료에는 없어요. 일반 간식으로 대신 찾지는 않았어요."
WIDEN_CHIP = "일반 간식으로 넓혀 줘"


def pick_one(shown: list[dict], conds: dict) -> tuple[dict | None, list[str]]:
    """보여 준 후보 중 조건이 모두 확인된 것에서 결제 금액이 가장 낮은 것. 없으면 (None, 이유들)."""
    cap = conds.get("cap")
    ok = [c for c in shown if judge(c, cap) == "ok"] or [c for c in shown if judge(c, cap) == "label"]
    if ok:
        return min(ok, key=lambda c: pay(c) or c.get("price") or 0), []
    why = []
    for c in shown:
        j = judge(c, cap)
        name = c.get("food") or c["title"][:14]
        if j == "ship":
            why.append(
                f"{name}: 상품가 {won(c.get('price') or 0)}이지만 배송비가 확인되지 않아 총액 {cap_label(cap)} 이하인지 몰라요"
            )
        elif j == "over":
            p = pay(c)
            why.append(
                f"{name}: "
                + (f"배송비 포함 {won(p)}" if p else f"상품가 {won(c.get('price') or 0)}")
                + f"라 {cap_label(cap)}을 넘어요"
            )
    return None, why
