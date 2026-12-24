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
# 2026-12-21: 범주어만 — 앞에 글자가 붙은 구체 품명(화과자·양과자·수제과자)의 '과자'는 간식 범주가 아니다
_SNACK = re.compile(r"간식|디저트|(?<![가-힣])과자|스낵|군것질|주전부리|달달한\s*거|단\s*거")
_NOT = re.compile(
    r"레시피|만드는\s*법|만들어|어디서|매장|가게|후기|어디\s*쯤|지났|유행\s*(?:끝|지)"
    # 다른 흐름이 받는 목적·조건(선물·집들이·건강·예산·조리 도구·지역 …)이 함께 있으면 여기서 받지 않는다
    r"|선물|집들이|가져갈|손님|알레르기|당뇨|저당|당\s*적|다이어트|예산|\d|만\s*원|에어프라이어|전자레인지|별미|지역|편의점"
    r"|카페|빵집|애들|아이들?|10대|학생|브랜드|비건|무설탕"
    # 2026-12-21: 먹는 법·보관·해동·이유를 묻는 말은 트렌드 목록이 아니라 그 질문으로 ('요즘 뜨는'은 배경일 뿐)
    r"|먹는\s*(?:법|방법)|맛있게\s*먹|어떻게\s*먹|보관|해동|이유|왜\s|고르는\s*(?:법|방법)"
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
        "sweet": bool(re.search(r"달콤|달달|단\s*(?:거|것|쪽)(?!\s*(?:은|는|을|도)?\s*(?:빼|뺀|싫|말고|별로|제외))|단맛|스위트", t))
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
    # 2026-12-21 시험 ⑥ '택배비까지 마넌 컷' — 말투만 바꿔 읽는다 (예산 읽기 자체는 budget.py)
    b = budget.parse_budget(re.sub(r"(?<![가-힣])마넌", "만 원", t))
    if b and b.get("max") and not b.get("none") and not b.get("min"):
        # 2026-12-21 시험 1-5: '만이천 원으로'(정도) → 13,200/1.1 이 11,999 로 잘렸다 — 반올림
        out["cap"] = round(b["max"] / 1.1) if b.get("soft") else b["max"]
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
        elif "too_sweet" in (tp.get("avoid") or []):
            out.pop("sweet", None)  # '달달구리한 것도 패스'는 달콤한 간식을 찾는 말이 아니다
        if tp.get("strict"):
            out["none_ok"] = True
    # 2026-12-21 시험 ②·기본 연속 대화: 종류 빼기·식감 풀기·크림 조금 허용·완제품만·트렌드 풀기 (snack_talk)
    from app.services.chat import snack_talk

    for k, v in snack_talk.follow(t).items():
        out.setdefault(k, v)
    if out.get("loose") and out.get("taste"):  # '바삭한 것도 괜찮아'의 바삭은 꼭 원하는 맛이 아니다
        tp = dict(out["taste"], want=[w for w in out["taste"].get("want") or [] if w not in out["loose"]])
        if not tp["want"]:
            tp.pop("want")
        out["taste"] = tp
        if "sweet" not in (tp.get("want") or []) and "sweet" in out["loose"]:
            out.pop("sweet", None)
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


# 2026-12-20 시험 PDF 'A 기본 연속 대화': '누피 피스타치오 스프레드 300g 두쫀쿠 두바이쫀득쿠키'를 쫀득쿠키 후보로 보였다 —
#   인기 이름을 붙인 재료·바르는 것은 그 식품 자체가 그런 것(예: 트렌드 식품이 '피스타치오스프레드')일 때만 남긴다
FORM = re.compile(r"스프레드|홈베이킹|베이킹용|제과용|제빵용|토핑용?|시럽|분말|소스|원재료")


def ready_title(title: str, food: str = "") -> bool:
    t = title or ""
    if COOK.search(t):
        return False
    return not (FORM.search(t) and not FORM.search(food or ""))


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


def eligible(foods: list[dict], conds: dict, seen: set | None = None) -> tuple[list[dict], list[str]]:
    """음식 이름 단계에서 고객 조건으로 거른다 → (남은 식품, 뺀 이유 문장들).

    seen 을 주면 '뺀 것'은 손님이 이미 본 식품만 말한다 (2026-12-20 시험: 보여 준 적 없는 형부떡볶이를 뺐다고 했다)."""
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
    if seen is not None:
        dropped_warm = [n for n in dropped_warm if n in seen]
        dropped_salty = [n for n in dropped_salty if n in seen]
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
    parts = [conds.get("item") or "간식" if conds.get("open") else "요즘 검색 관심이 높거나 늘어난 간식"]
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
    if conds.get("allow"):
        parts.append("·".join(conds["allow"]) + " 조금은 괜찮음")
    if conds.get("no"):
        parts.append("·".join(conds["no"]) + " 제외")
    if conds.get("trend_off") and not conds.get("open"):
        parts[0] = "간식 (요즘 뜨는 것이 아니어도 됨)"
    if conds.get("taste_first") and not conds.get("open"):
        parts[0] = "인기보다 입맛 우선 (트렌드는 참고)"
    if conds.get("trend_first"):
        parts[0] = "요즘 검색 관심이 높거나 늘어난 간식 우선"
    if conds.get("limit"):
        parts.append(f"{conds['limit']}개까지만")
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


# ── 2026-12-20 시험 PDF 'A 기본 연속 대화' A6·A9·A10: 조건 정리 · 아까와 비교 · 확인 안 된 부분 ──
# 화면의 트렌드 간식 조건(tsnack.conds)과 보인 목록(tsnack.shown — 화면 번호 순서)을 한 곳에서 읽는다.
_DIFF = re.compile(
    r"(?:아까|전|이전|처음|방금|앞)\S{0,3}\s*(?:추천|거|것|목록|후보|상품)?\S{0,3}\s*(?:이랑|하고|과|와|랑|보다)?\s*"
    r"(?:(?:지금|이번|새)\s*(?:거|것|목록|후보|추천)?\S{0,2}\s*)?(?:뭐|무엇|뭔|어떻게|어디)\S{0,2}\s*(?:가\s*)?(?:달라|다르|바뀌|변했)"
    r"|(?:아까|전|이전|처음)\S{0,4}\s*.{0,10}차이"
    r"|(?:아까|이전|처음)\s*(?:후보|목록|추천|상품)\S{0,2}\s*(?:지금|이번|새)\s*(?:후보|목록|추천|상품).{0,12}차이"
)
_UNSURE = re.compile(
    r"(?:(?:확인|검증)\s*(?:이\s*)?(?:안|못)\s*(?:된|한|되는|하는)|모르는|미확인|불확실한)\s*(?:부분|것|거|점|조건|항목|게)"
)


# 2026-12-20 사용자 시험 3단계: '내 조건만 정리해 줘'
_SUM = re.compile(
    r"조건\S{0,3}\s*(?:좀|다시|한\s*번)?\s*(?:더\s*)?(?:짧게\s*)?(?:정리|요약|알려)|조건\S{0,2}\s*(?:뭐였|뭐라고|뭐야|뭐지)"
    r"|(?:내|제)\s*(?:취향|조건|입맛)\S{0,2}\s*(?:기억|알아|아직|뭐)"  # 2026-12-21 시험 6-5 '내 취향 기억해?'
)


def talk(text: str) -> str | None:
    """트렌드 간식 목록 뒤의 메타 질문 — 'summary'(조건 정리) · 'diff'(아까와 비교) · 'unsure'(확인 안 된 부분)."""
    from app.services.chat import cond_say

    t = " ".join((text or "").split())
    if not t or len(t) > 60:
        return None
    if _UNSURE.search(t):
        return "unsure"
    if _DIFF.search(t):
        return "diff"
    if _SUM.search(t) or ((c := cond_say.read(t)) and c["kind"] == "one_line"):
        return "summary"
    return None


_ADJ = {"sweet": "달콤", "chewy": "쫀득", "crispy": "바삭", "savory": "고소", "spicy": "매콤", "mild": "담백"}
_AVOID_SAY = {"greasy": "너무 느끼한 것", "too_sweet": "너무 단 것", "spicy": "매운 것", "sticky": "이에 너무 달라붙는 것", "powder": "콩고물 많이 묻은 것"}


def summary_md(conds: dict) -> str:
    """'달콤하고 쫀득한 간식을 찾고 계세요. 너무 느끼한 것은 피하고, 배송비까지 1만 원 이하예요. 인기는 참고만 하고 입맛을 우선할게요.'"""
    want = [_ADJ[k] for k in conds.get("want") or [] if k in _ADJ]
    if conds.get("sweet") and "달콤" not in want and "too_sweet" not in (conds.get("avoid") or []):
        want.insert(0, "달콤")
    what = ("하고 ".join(want) + "한 간식" if want else "간식")
    if conds.get("item"):
        what = (("하고 ".join(want) + "한 ") if want else "") + conds["item"]
    if conds.get("ready"):
        what = "조리 없이 바로 먹는 " + what
    head = "" if conds.get("taste_first") or conds.get("open") or conds.get("trend_off") else "요즘 검색 관심이 높거나 늘어난 간식 중에서 "
    out = [f"{head}**{what}**을 찾고 계세요."]
    if conds.get("loose"):
        out.append("식감은 " + "·".join(_ADJ[k] for k in conds["loose"] if k in _ADJ) + " 모두 괜찮아요.")
    if conds.get("no"):
        out.append("·".join(conds["no"]) + "은 빼요.")
    if conds.get("allow"):
        out.append("·".join(conds["allow"]) + "은 조금 들어가도 괜찮아요.")
    if conds.get("trend_off") and not conds.get("open"):
        out.append("요즘 뜨는 것이 아니어도 괜찮아요.")
    strong = conds.get("strong") or []
    if strong:
        out.append("·".join(_AVOID_SAY[k].replace("너무 ", "") for k in strong if k in _AVOID_SAY) + "은 상품명에 그 표기가 있으면 빼요.")
    avoid = [_AVOID_SAY[k] for k in conds.get("avoid") or [] if k in _AVOID_SAY and k not in strong]
    cap = f"배송비까지 **{cap_label(conds['cap'])} 이하**" if conds.get("cap") else ""
    if avoid and cap:
        out.append(f"{'·'.join(avoid)}은 피하고, {cap}예요.")
    elif avoid:
        out.append(f"{'·'.join(avoid)}은 피해요.")
    elif cap:
        out.append(f"{cap}예요.")
    if conds.get("trial"):
        out.append("처음 맛보실 거라 작은 구성을 먼저 봐요.")
    if conds.get("taste_first"):
        out.append("인기는 참고만 하고 입맛을 우선할게요.")
    if conds.get("limit"):
        out.append(f"후보는 {conds['limit']}개까지만 보여 드려요.")
    if conds.get("strict"):
        out.append("조건이 다 확인되지 않은 후보는 맞는 것처럼 고르지 않을게요.")
    return " ".join(out)


def _short(title: str, n: int = 22) -> str:
    t = re.sub(r"\[[^\]]*\]\s*", "", title or "").strip()
    return t if len(t) <= n else t[:n].rstrip() + "…"


def _foods(cards: list[dict]) -> str:
    return "·".join(dict.fromkeys(c.get("food") or _short(c.get("title") or "", 8) for c in cards))


def diff_md(ts: dict) -> str:
    """'아까 추천과 뭐가 달라?' — 바로 앞 목록과 그 전 목록(또는 방금 보인 종류 이름)을 나눠 말한다."""
    cur = ts.get("shown") or []
    keep = cond_line(ts.get("conds") or {})
    if ts.get("last") == "other" and ts.get("other_names"):
        return (
            f"방금 보여 드린 건 **상품이 아니라 다른 종류의 이름**이에요 ({' · '.join(ts['other_names'])}) — 가격·구성은 아직 확인하지 않았어요. "
            f"그 전 추천은 **상품 {len(cur)}개**({_foods(cur)})였어요. 조건({keep})은 둘 다 같아요. "
            "이름 중 하나를 고르시면 그 조건으로 상품을 찾을게요."
        )
    prev = ts.get("prev") or {}
    old = prev.get("shown") or []
    if not old:
        return "지금 후보가 이번 대화에서 처음 보여 드린 목록이라 비교할 이전 추천이 없어요."
    new_t = {c.get("title") for c in cur}
    old_t = {c.get("title") for c in old}
    added = [c for c in cur if c.get("title") not in old_t]
    gone = [c for c in old if c.get("title") not in new_t]
    lines = [
        f"- **아까**: 상품 {len(old)}개 ({_foods(old)}) — 조건: {cond_line(prev.get('conds') or {})}",
        f"- **지금**: 상품 {len(cur)}개 ({_foods(cur)}) — 조건: {keep}",
    ]
    if added:
        lines.append("- 새로 들어온 것: " + " · ".join(_short(c["title"]) for c in added))
    if gone:
        lines.append("- 빠진 것: " + " · ".join(_short(c["title"]) for c in gone))
    if not added and not gone:
        lines.append("- 상품은 같고 조건 판정만 달라졌어요.")
    return "아까 목록과 지금 목록을 나란히 보면 이래요.\n" + "\n".join(lines)


def unsure_md(ts: dict) -> str:
    """'지금 후보 중 내 조건이 확인 안 된 부분' — 화면 번호 순서대로 후보마다 모르는 것만. 맛을 짐작하지 않는다."""
    from app.services.chat import ref_intent, taste_pref

    conds = ts.get("conds") or {}
    cur = ts.get("shown") or []
    if not cur:
        return "지금 보고 계신 트렌드 간식 후보가 없어요."
    rows = []
    for i, c in enumerate(cur, 1):
        bits = []
        if conds.get("want"):
            _v, hits, _b = taste_pref.verdict(c.get("title") or "", conds)
            miss = [taste_pref.ATTRS[k]["label"] for k in conds["want"] if taste_pref.ATTRS[k]["label"] not in hits]
            if miss:
                bits.append(f"{'·'.join(miss)} 표기 없음")
        if conds.get("cap"):
            j = judge(c, conds["cap"])
            bits.append(
                {
                    "ship": "배송비 미확인이라 총액 모름",
                    "label": "총액은 판매처 배송비 표시 기준 (결제 화면에서 최종 확인)",
                    "over": "총액 조건을 넘음",
                }.get(j, "")
            )
        bits = [b for b in bits if b]
        rows.append(f"- {ref_intent.circled(i)} {_short(c.get('title') or '')} — " + (" · ".join(bits) if bits else "원하신 조건이 상품명·표시로 확인됨"))
    tail = []
    if conds.get("avoid"):
        from app.services.chat import snack_find

        hard = snack_find.hard_avoid(conds)["avoid"]
        soft = [k for k in conds["avoid"] if k not in hard]
        if soft:  # 2026-12-21: 두 흐름 모두 뒤에 둔다 ('느끼한 건 싫어'를 크림·버터 전면 금지로 키우지 않음)
            av = " · ".join(_AVOID_SAY.get(k, k) for k in soft)
            tail.append(f"{av}: 피하고 싶다고 하신 표기(버터·크림 등)가 있는 상품은 뒤에 뒀고, 실제로 어느 정도인지는 상품명으로 알 수 없어요")
        if hard:
            av = " · ".join(_AVOID_SAY.get(k, k) for k in hard)
            tail.append(f"{av}: 빼 달라고 하신 표기가 있는 상품은 뺐어요")
    tail.append("실제 맛·식감과 용량은 판매처의 원재료·상세 설명에서 확인해 주세요")
    return "지금 후보에서 **상품명·판매처 표시로 확인되지 않은 부분**이에요.\n" + "\n".join(rows) + "\n\n" + "\n".join(f"- {x}" for x in tail) + "."
