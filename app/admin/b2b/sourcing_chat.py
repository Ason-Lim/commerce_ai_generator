"""공급사·상품 소싱 대화 (2026-11-29 사용자: '프롬프트에서 공급사, 상품 등을 선정할 수 있게 — AI 와 대화하면서
최적 공급사와 상품을 찾아서 제안서에 넣을 수 있도록').

흐름: 말 → 조건 읽기(검색어·가격대·선호) → 후보 모으기(근거 저장소 · 직접 넣은 상품 · 도매꾹 · 네이버/쿠팡 검색)
→ 규칙 점수 → AI 가 후보 목록 안에서만 3~6개를 골라 이유·확인할 점을 붙임(AI 를 못 쓰면 규칙 점수 순)
→ 번호로 '1번 넣어줘' · '2번 빼줘' · '1번 3번 비교' · '2번 자세히'.

원칙: 공급사·상품·가격은 모은 후보에 있는 것만 쓴다(지어내지 않음). 공개 판매가·도매가는 견적이 아니다.
"""
from __future__ import annotations

import hashlib
import re
from datetime import date

from app.admin.b2b.models import BidRequirement, Candidate

# ── 말 알아듣기 ─────────────────────────────────────────────────
_THING = r"(?:공급\s*(?:사|업체|처)|업체|상품|제품|선물\s*(?:세트)?|기념품|답례품|품목|세트|브랜드)"
INTENT_RE = re.compile(
    _THING + r"[^\n.?!]{0,24}?(?:추천|찾아|찾기|찾을|골라|고르|비교|선정|선택|후보|알아봐|알아\s*봐|검색|소싱)"
    r"|(?:추천|최적|어울리는|맞는|알맞은|좋은|괜찮은|적합한)\S*\s*" + _THING +
    r"|어떤\s*" + _THING + r"\S*\s*(?:이|가)?\s*(?:좋|나을|맞|어울|괜찮|있)"
    r"|소싱\s*(?:해|하자|시작)|(?:넣을|쓸|보낼)\s*" + _THING)
NUM_RE = re.compile(r"(\d{1,2})\s*(?=번|,|·|와|과|및|이랑|랑|하고|\s*번)")
ADD_RE = re.compile(r"넣|추가|담|포함|선택|고를|골라|쓸게|쓰자|사용|채택|확정")
REMOVE_RE = re.compile(r"빼|제외|삭제|지워|취소")
DETAIL_RE = re.compile(r"자세히|상세|설명|어떤\s*상품|뭐야|알려")
COMPARE_RE = re.compile(r"비교|차이|어느\s*게|뭐가\s*나")
CHOSEN_RE = re.compile(r"(?:넣은|고른|담은|선택한|선정한)\s*(?:상품|공급사|것|거)\S*\s*(?:보여|보기|봐|목록|확인|뭐)")
REFINE_RE = re.compile(
    r"더\s*(?:싼|저렴|비싼|고급|좋은|많이)|다른\s*(?:거|것|걸|상품|공급사|후보|브랜드)|(?:\d+(?:\.\d+)?\s*만\s*원|\d{4,}\s*원)\s*(?:대|이하|이상|미만|안팎|정도|내외|선)"
    r"|국산|국내산|친환경|지역\s*(?:상생|특산)|빠른\s*배송|대량|최소\s*구매|사업자|중소기업|사회적\s*기업|여성\s*기업|장애인\s*기업|다시\s*찾")
ALL_RE = re.compile(r"(?:전부|모두|다)\s*(?:넣|추가|담|빼|제외)")


def numbers(p: str) -> list[int]:
    """'1번, 3번 넣어줘' · '1,3번' · '2번이랑 4번' → [1, 3] …"""
    if not re.search(r"\d\s*번", p or ""):
        return []
    seg = re.findall(r"\d{1,2}(?:\s*(?:,|·|와|과|및|이랑|랑|하고|그리고|&|/)\s*\d{1,2})*\s*번", p)
    out: list[int] = []
    for s in seg:
        out += [int(x) for x in re.findall(r"\d{1,2}", s)]
    return list(dict.fromkeys(out))


def command(p: str) -> str | None:
    """후보 목록에 대한 명령 — add · remove · detail · compare · chosen (없으면 None)."""
    t = p or ""
    if CHOSEN_RE.search(t):
        return "chosen"
    nums = numbers(t)
    if ALL_RE.search(t):
        return "remove" if REMOVE_RE.search(t) else "add"
    if not nums:
        return None
    if COMPARE_RE.search(t) and len(nums) >= 2:
        return "compare"
    if REMOVE_RE.search(t):
        return "remove"
    if ADD_RE.search(t):
        return "add"
    if DETAIL_RE.search(t) or len(nums) == 1:
        return "detail"
    return None


def is_sourcing(p: str, has_shortlist: bool) -> bool:
    """소싱 대화로 볼 말인가 — 공급사·상품을 찾거나 고르는 말, 또는 후보 목록 번호·조건 바꾸기."""
    t = (p or "").strip()
    if not t or re.search(r"^\s*(?:상품|제품)\s*(?:추가|넣어|등록|삭제|빼|제외)\s*[:：]", t):
        return False                                  # '상품 추가: …' 직접 입력 문법은 기존 도구로
    if re.search(r"도매꾹|도매매", t) and not re.search(r"추천|최적|골라|비교", t):
        return False                                  # '도매꾹에서 홍삼 찾아줘' 는 도매몰 검색 도구
    if re.search(r"목록에서|자동\s*선택|^\s*(?:공급사\s*[·,및와]?\s*)?상품\s*(?:고르기|선택)\s*$", t):
        return False                                  # '목록에서 상품 고르기'는 체크 목록(검토 화면)으로
    if re.search(r"상품\s*구성\s*(?:은|이)?\s*(?:어떻|뭐)|구성안", t):
        return False                                  # 상품 구성 방향 논의는 공고 논의(bid_talk)로
    if INTENT_RE.search(t):
        return True
    if has_shortlist and (command(t) or REFINE_RE.search(t)):
        return True
    return False


# ── 조건 읽기 ─────────────────────────────────────────────────
_STOP = re.compile(
    r"^(?:추천|추천해|추천해줘|추천해주세요|찾아|찾아줘|찾아주세요|찾아봐|찾기|골라|골라줘|고르기|골라주세요|비교|비교해줘|선정|선택|후보|알아봐|"
    r"알아봐줘|검색|검색해줘|소싱|해줘|해주세요|주세요|줘|좀|더|다른|최적|최적의|어울리는|맞는|알맞은|좋은|괜찮은|적합한|어떤|무슨|"
    r"공급사|공급업체|공급처|업체|상품|제품|선물|기념품|답례품|품목|브랜드|이|가|을|를|은|는|에|로|으로|으로요|요|있어|있나|있을까|"
    r"좋을까|나을까|좋아|할까|해볼까|제안서|제안서에|넣을|넣을만한|쓸|보낼|위한|용|공고|이번|우리|같이|함께|대화|하면서|"
    r"국산|국내산|친환경|빠른|배송|대량|사업자|중소기업|사회적기업|여성기업|정도|이하|이상|미만|안팎|내외|대|선|원|만원|1인당|1인|개당|"
    r"싼|저렴한|비싼|고급|고급스러운|저렴|가성비|중심|위주|로만|만|것|거|걸|다시|그럼|그러면|그리고|또|그|저|이걸로|이걸)$")
_PARTICLE = re.compile(r"(?:에서|으로|에게|이랑|랑|하고|로|을|를|은|는|이|가|의|도|만|요)$")


def price_range(p: str, budget: int | None = None) -> tuple[int | None, int | None, str]:
    """'3만원대' → (30000, 39999) · '2~3만원' · '5만원 이하' · '1만원 이상' · '3만원 정도' (±15%).
    말이 없으면 1인 예산의 60~100% (예산이 있을 때)."""
    t = (p or "").replace(",", "")
    def amt(n: str, man: str | None) -> int:
        return int(float(n) * (10000 if man else 1))
    if m := re.search(r"(\d+(?:\.\d+)?)\s*(만)?\s*원?\s*[~\-–]\s*(\d+(?:\.\d+)?)\s*(만)?\s*원", t):
        lo, hi = amt(m.group(1), m.group(2) or m.group(4)), amt(m.group(3), m.group(4))
        return lo, hi, f"{lo:,}~{hi:,}원"
    if m := re.search(r"(\d+(?:\.\d+)?)\s*(만)?\s*원\s*(대|이하|이상|미만|안팎|정도|내외|선)?", t):
        v = amt(m.group(1), m.group(2))
        if v >= 1000:
            k = m.group(3) or "정도"
            if k == "대":
                step = 10000 if v >= 10000 else 1000
                return v, v + step - 1, f"{v:,}원대"
            if k in ("이하", "미만"):
                return None, v, f"{v:,}원 {k}"
            if k == "이상":
                return v, None, f"{v:,}원 이상"
            return int(v * 0.85), int(v * 1.15), f"{v:,}원 안팎"
    if budget:
        return int(budget * 0.6), budget, f"1인 예산 {budget:,}원 안"
    return None, None, ""


def keywords(p: str) -> list[str]:
    t = re.sub(r"\d+(?:\.\d+)?\s*(?:만\s*)?원\s*(?:대|이하|이상|미만|안팎|정도|내외|선)?|\d+\s*[~\-–]\s*\d+\s*만?\s*원|\d{1,2}\s*번|\d+\s*명", " ", p or "")
    t = re.sub(r"(?:G2B|legacy|bid)-[\w-]+|[A-Za-z가-힣]+-\d{6,8}", " ", t)
    t = re.sub(r"[^\w가-힣\s]", " ", t)
    out = []
    for tok in t.split():
        w = _PARTICLE.sub("", tok) if len(tok) > 2 else tok
        for x in (tok, w):
            if _STOP.fullmatch(x):
                break
        else:
            if len(w) >= 2 and not w.isdigit():
                out.append(w)
    return list(dict.fromkeys(out))[:4]


def prefs(p: str) -> list[str]:
    t = p or ""
    out = []
    for rx, label in ((r"국산|국내산", "국산"), (r"친환경", "친환경"), (r"지역\s*(?:상생|특산)", "지역 상생"),
                      (r"빠른\s*배송", "빠른 배송"), (r"대량", "대량 공급"), (r"중소기업|여성\s*기업|장애인\s*기업|사회적\s*기업", "중소·사회적 기업"),
                      (r"고급|프리미엄", "고급"), (r"가성비|저렴|더\s*싼", "가성비")):
        if re.search(rx, t):
            out.append(label)
    return out


# ── 후보 모으기 ───────────────────────────────────────────────
SOURCE_LABEL = {"giftshop": "기념품몰", "evidence_bundle": "근거 저장소", "manual": "직접 입력", "market_search": "온라인 판매처",
                "market_search_transient": "쿠팡(이번 작업만)", "core_observation": "관측 이력", "wholesale": "도매몰"}
KIND_LABEL = {"supplier_quote": "공급사 견적", "public_retail": "온라인 판매가", "wholesale": "도매가", "consign": "위탁 공급가",
              "supply_table": "공급표", "public_option_unconfirmed": "온라인가(옵션 미확인)"}


def source_of(c: Candidate) -> str:
    if c.source == "domeggook" or c.price_kind in ("wholesale", "consign"):
        return "도매몰"
    return SOURCE_LABEL.get(c.source, c.source)


GENERIC = frozenset({"선물세트", "세트", "선물", "기념품", "답례품", "상품", "제품", "선물용", "명절"})


def _hit(c: Candidate, kws: list[str]) -> float:
    """낱말 맞음 — '선물세트'처럼 흔한 낱말은 0.3, 품목 낱말(홍삼·수건…)은 1. 품목 낱말이 있으면 그중 하나는 맞아야 한다."""
    hay = " ".join(x for x in (c.name, c.supplier, c.category, c.option, " ".join(c.notes or [])) if x)
    spec = [k for k in kws if k and k not in GENERIC]
    hit_spec = sum(1 for k in spec if k in hay)
    if spec and not hit_spec:
        return 0
    return hit_spec + 0.3 * sum(1 for k in kws if k in GENERIC and k in hay)


# 2026-11-30 (사용자: '기념품 구매인데 박문각 필기시험, 캠핑용 장작은 맞지 않아요') — 선물·기념품이 아닌 상품
NOT_GIFT = re.compile(r"문제집|교재|수험서|필기\s*(?:시험|문제)|자격증|기출|도서|만화책|장작|땔감|번개탄|숯\b|연료|호환|교체용|리필용?|"
                      r"부품|트렁크|러기지|타이어|와이퍼|사료|비료|농약|시약|의약품|처방|중고|렌탈|대여|업소용\s*대용량|벌크")


def not_gift(c: Candidate) -> bool:
    from app.admin.b2b import gift_keywords as K

    return bool(NOT_GIFT.search(c.name or "")) or K.excluded(c.name) or K.not_gift_cached(c.name)


def group_queries(req: BidRequirement | None) -> list[str]:
    """통합구매 공고(상품군 8개)에서 말한 품목이 없으면 상품군마다 선물용 검색어 — 공고 제목('기념품 통합구매')으로 찾지 않는다."""
    from app.admin.b2b import sourcing
    from app.admin.b2b.evidence import GROUP_ONLY

    if not req or not any(c.name in GROUP_ONLY for c in req.categories):
        return []
    from app.admin.b2b import gift_keywords as K          # 2026-11-30 ⑥ 수요·채택 점수 상위 키워드로

    groups = [c.name for c in req.categories]
    qs = K.queries(groups, K.occasion_from(req, req.title or ""))
    have = {K.group_by_words(q) for q in qs}
    return qs + [q for g in groups if g not in have for q in sourcing.CATEGORY_QUERIES.get(g, [])[:1]]


def gather(kws: list[str], category: str | None, *, stored: list[Candidate], extra: list[Candidate] | None = None,
           search: bool = True, today: date | None = None, req: BidRequirement | None = None,
           market_search=None, wholesale_search=None, giftshop_search=None) -> tuple[list[Candidate], list[str]]:
    """후보 모으기 — 저장된 후보에서 낱말·품목이 맞는 것 + (search) 도매꾹·기념품몰·온라인 판매처 검색. 반환: (후보, 알림)."""
    from app.admin.b2b.evidence import GROUP_ONLY, group_of

    today = today or date.today()
    notes: list[str] = []
    pool: dict[str, Candidate] = {}
    groups = {c.name for c in req.categories} if req and any(c.name in GROUP_ONLY for c in req.categories) else set()
    for c in list(extra or []) + list(stored):
        if c.is_sample:
            continue
        if (kws and _hit(c, kws)) or (not kws and category and c.category == category) or c.source == "manual" and _hit(c, kws or [category or ""]):
            pool.setdefault(c.candidate_id, c)
        elif not kws and groups and c.source == "giftshop" and (group_of(c.name, c.category) or "기타") in groups:
            pool.setdefault(c.candidate_id, c)            # 2026-11-30 모아 둔 기념품몰 상품 — 상품군이 맞으면
    q = " ".join(kws[:2]) if kws else None
    queries = [q] if q else group_queries(req)
    if not queries and req is not None:
        from app.admin.b2b import sourcing

        queries = [x for x in [sourcing.title_query(req)] if x]
    if not queries and category:
        queries = [f"{category} 선물세트"]
    failed: set[str] = set()
    for q in (queries if search else []):
        try:
            for c in (wholesale_search or _wholesale)(q, today):
                pool.setdefault(c.candidate_id, c)
        except Exception as e:  # noqa: BLE001 — 한 곳이 실패해도 나머지로
            failed.add(f"도매꾹 검색을 못 했어요 ({str(e)[:80]})")
        try:
            for c in (giftshop_search or _giftshop)(q, req, today):
                pool.setdefault(c.candidate_id, c)
        except Exception as e:  # noqa: BLE001
            failed.add(f"기념품몰 검색을 못 했어요 ({str(e)[:80]})")
        try:
            for c in (market_search or _market)(q, req):
                pool.setdefault(c.candidate_id, c)
        except Exception as e:  # noqa: BLE001
            failed.add(f"온라인 판매처 검색을 못 했어요 ({str(e)[:80]})")
    notes += sorted(failed)
    if groups and search:                                  # 2026-11-30 ④ 규칙으로 못 나눈 이름만 AI 분류 (저장해 다시 묻지 않음)
        from app.admin.b2b import gift_keywords as K

        unknown = [c.name for c in pool.values() if not group_of(c.name, c.category) and not NOT_GIFT.search(c.name or "")
                   and not K.resolve(c.name)["check"]]       # 예외 규칙이 '확인 필요'로 둔 상품은 AI 에 묻지 않는다
        if unknown:
            K.classify(unknown)
    out = [c for c in pool.values() if not not_gift(c)]
    if len(out) < len(pool):
        notes.append(f"선물·기념품이 아닌 상품 {len(pool) - len(out)}개(문제집·장작·부품 등)는 뺐어요.")
    return out[:80 if len(queries) > 1 else 60], notes


def _wholesale(q: str, today: date) -> list[Candidate]:
    from app.admin.b2b import domeggook, evidence

    if not domeggook.api_key():
        return []
    out = []
    for o in domeggook.search(q, "dome", size=12):
        c = domeggook.to_candidate(o, today)
        evidence.upsert_candidate(c)
        out.append(c)
    return out


def _giftshop(q: str, req: BidRequirement | None, today: date) -> list[Candidate]:
    """2026-11-30 기업 기념품·판촉물 몰(시너지기프트·기프트한국) 검색 — 1인 예산 안 가격대로."""
    from app.admin.b2b import giftshops

    if not giftshops.enabled():
        return []
    b = req.budget_per_person if req else None
    got, _ = giftshops.search(q, int(b * 0.2) if b else None, b, today=today)
    return got


def _market(q: str, req: BidRequirement | None) -> list[Candidate]:
    from app.admin.b2b import sourcing
    from app.admin.b2b.evidence import infer_category, upsert_candidate
    from app.admin.shared.markets.registry import MarketRegistry

    keep = sourcing.coupang_keep()
    out = []
    for o in MarketRegistry().search(q, limit=8):
        if o.is_sample:
            continue
        price = o.total_price or o.price
        cid = "mkt-" + hashlib.sha1("|".join(map(str, (o.mall, o.mall_product_id or o.title))).encode()).hexdigest()[:12]
        transient = o.mall in sourcing.NOT_STORED and not keep
        c = Candidate(candidate_id=cid, supplier=o.mall_label or o.mall, name=o.title, category=infer_category(o.title),
                      url=o.url, image_url=getattr(o, "image_url", None), image_source="retail", observed_price=price,
                      price_kind="public_retail", observed_date=o.observed_at.date(),
                      notes=["마켓 검색 관측가 — 견적 아님"], source="market_search_transient" if transient else "market_search")
        if not transient:
            upsert_candidate(c)
        out.append(c)
    return out


# ── 점수 ─────────────────────────────────────────────────────
def unit_price(c: Candidate) -> int | None:
    return c.unit_price_quote or c.observed_price


def score(c: Candidate, kws: list[str], lo: int | None, hi: int | None, *, headcount: int | None = None,
          decision: str | None = None, want: list[str] | None = None) -> tuple[float, list[str]]:
    """규칙 점수와 붙일 표시 — 낱말 · 가격대 · 근거 종류(견적>근거>도매>온라인가) · 배송·원산지 · 최소구매 · 판정."""
    s, tags = 0.0, []
    s += 3 * _hit(c, kws)
    p = unit_price(c)
    if p and (lo or hi):
        if (lo is None or p >= lo) and (hi is None or p <= hi):
            s += 3
            tags.append("가격대 맞음")
        elif hi and p > hi * 1.2 or lo and p < lo * 0.6:
            s -= 3
            tags.append("가격대 벗어남")
        else:
            s += 1
            tags.append("가격대 근처")
    elif not p:
        s -= 1
        tags.append("가격 미확인")
    s += {"supplier_quote": 3, "supply_table": 2, "wholesale": 1, "consign": 1}.get(c.price_kind, 0)
    if c.source in ("manual", "evidence_bundle"):
        s += 2
    if c.delivery_days:
        s += 0.5
    if c.origin:
        s += 0.5
        if "국산" in (want or []) and re.search(r"국내|국산|한국|대한민국", c.origin):
            s += 2
            tags.append("국산")
    if c.min_order_qty and headcount and c.min_order_qty > headcount:
        s -= 2
        tags.append(f"최소구매 {c.min_order_qty:,}개")
    if decision == "ELIGIBLE":
        s += 3
        tags.append("공고 조건 통과")
    elif decision == "EXCLUDED":
        s -= 6
        tags.append("공고 조건 탈락")
    try:                                            # 2026-11-30 ④ 오분류 예외 — '홍삼 패드'·'재생토너'처럼 사람이 확인할 상품
        from app.admin.b2b import gift_keywords as K

        chk = K.resolve(c.name)["check"]
        if chk and "건강기능식품" not in chk:
            tags.append("확인: " + chk.split(" — ")[0])
    except Exception:  # noqa: BLE001
        pass
    return s, tags


# ── AI 고르기 ─────────────────────────────────────────────────
SYSTEM = """너는 공공기관 임직원 선물·기념품 입찰을 준비하는 B2B 공급사의 소싱 담당이다. 사용자(제안 담당자)와 대화하며
제안서에 넣을 최적의 공급사·상품을 [후보 목록] 안에서 고른다. 한국어로 답한다.
- 반드시 [후보 목록]의 id(P1, P2…)만 고른다. 목록에 없는 공급사·상품·가격을 지어내지 않는다.
- 3~6개를 추천 순서대로. 같은 상품의 판매처만 다른 것은 하나만 (가장 근거가 좋은 것).
- 기준: 공고 품목·성격과 맞는가, 1인 예산·사용자가 말한 가격대에 맞는가, 가격 근거(공급사 견적 > 근거 저장소 > 도매가 > 온라인 판매가),
  최소구매·배송·원산지, 사용자가 말한 선호(국산·친환경·고급 등).
- why: 왜 이 상품인지 1~2문장 (숫자는 후보 목록에 있는 것만). check: 제안서에 넣기 전 공급사에 확인할 것 1문장.
- summary: 고른 방향 2~3문장. 후보가 마땅치 않으면 그렇다고 말하고 어떤 말로 다시 찾으면 좋을지 제안.
- next: 사용자가 이어서 할 만한 짧은 말 2~3개 (예: '1번 넣어줘', '더 저렴한 것도 찾아줘', '1번 3번 비교해줘').
JSON 하나만 출력: {"summary": "...", "picks": [{"id": "P1", "why": "...", "check": "..."}], "next": ["...", "..."]}"""

LAST_ERROR = ""


def _row(i: int, c: Candidate, tags: list[str], decision: str | None) -> str:
    p = unit_price(c)
    bits = [f"P{i}", c.name[:60], f"공급 {c.supplier}", f"출처 {source_of(c)}",
            f"{KIND_LABEL.get(c.price_kind, '가격')} {p:,}원" if p else "가격 미확인"]
    if c.category:
        bits.append(f"품목 {c.category}")
    if c.min_order_qty and c.min_order_qty > 1:
        bits.append(f"최소구매 {c.min_order_qty:,}개")
    if c.delivery_days:
        bits.append(f"배송 {c.delivery_days}일")
    if c.origin:
        bits.append(f"원산지 {c.origin}")
    if decision:
        bits.append({"ELIGIBLE": "공고 조건 통과", "HOLD": "확인 필요", "EXCLUDED": "공고 조건 탈락"}.get(decision, decision))
    if tags:
        bits.append("/".join(tags))
    return " · ".join(bits)


def ai_pick(request: str, context: str, ranked: list[tuple[Candidate, float, list[str], str | None]],
            history: str = "", *, call=None) -> dict | None:
    """AI 가 후보 목록 안에서 고른다. 실패·설정 없음이면 None (이유는 LAST_ERROR)."""
    global LAST_ERROR
    if not ranked:
        return None
    rows = "\n".join(_row(i + 1, c, t, d) for i, (c, _, t, d) in enumerate(ranked[:25]))
    user = f"{context}\n\n[후보 목록]\n{rows}\n\n{history}\n\n[사용자 요청]\n{request[:800]}"
    try:
        if call is None:
            from app.admin.b2b import bid_qa

            data = bid_qa._talk_model(SYSTEM, user)
        else:
            data = call(SYSTEM, user)
    except Exception as e:  # noqa: BLE001
        from app.admin.b2b import bid_qa

        LAST_ERROR = bid_qa._why(e) if hasattr(bid_qa, "_why") else type(e).__name__
        return None
    if not data:
        LAST_ERROR = "AI 설정 없음"
        return None
    n = min(25, len(ranked))
    picks, seen = [], set()
    for x in data.get("picks") or []:
        m = re.fullmatch(r"\s*P?(\d+)\s*", str((x or {}).get("id", "")))
        if not m or not (1 <= int(m.group(1)) <= n) or int(m.group(1)) in seen:
            continue                                  # 목록에 없는 id 는 버린다 (지어낸 후보 방지)
        seen.add(int(m.group(1)))
        picks.append({"i": int(m.group(1)) - 1, "why": str(x.get("why") or "")[:300], "check": str(x.get("check") or "")[:200]})
    if not picks:
        LAST_ERROR = "AI 가 후보 목록에서 고르지 않음"
        return None
    LAST_ERROR = ""
    return {"summary": str(data.get("summary") or "")[:800], "picks": picks[:6],
            "next": [str(s)[:40] for s in (data.get("next") or []) if isinstance(s, str)][:3]}


def rule_pick(ranked) -> dict:
    picks, names = [], set()
    for i, (c, s, tags, d) in enumerate(ranked):
        key = re.sub(r"\s+", "", c.name)[:18]
        if key in names or d == "EXCLUDED":
            continue
        names.add(key)
        why = (", ".join(tags) or "검색어와 맞음") + f" · 가격 근거: {KIND_LABEL.get(c.price_kind, '미확인')}"
        picks.append({"i": i, "why": why, "check": "공급 가능 수량·견적 단가·배송 기한을 공급사에 확인"})
        if len(picks) >= 5:
            break
    return {"summary": "", "picks": picks, "next": []}


def card(n: int, c: Candidate, why: str, check: str, tags: list[str], decision: str | None, chosen: bool) -> dict:
    p = unit_price(c)
    return {"n": n, "id": c.candidate_id, "name": c.name, "supplier": c.supplier, "category": c.category or "",
            "price": p, "price_label": KIND_LABEL.get(c.price_kind, "가격"), "source": source_of(c),
            "moq": c.min_order_qty, "delivery_days": c.delivery_days, "origin": c.origin, "url": c.url,
            "thumb": c.image_url, "why": why, "check": check, "tags": tags, "decision": decision or "", "chosen": chosen}
