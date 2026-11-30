"""과일·농산물 도매가격 + 중도매인 상품 (2026-11-30) — 공영홈쇼핑 기념품(①신선식품)처럼 과일·농산물을 넣는 B2B 입찰용.

도매가격
* 한국농수산식품유통공사 '전국 공영도매시장 실시간 경매정보' (공공데이터포털 15141808, katRealTime2/trades2).
  키: .env KAT_REALTIME_API_KEY (화면·로그에 쓰지 않는다).  하루치(정산일자) × 도매시장(기본 서울가락) × 대분류(06 과실류)를
  받아 data/admin/wholesale/ 에 보관한다 (같은 날 다시 받지 않음).  최근 7일 중 거래가 있는 가장 최근 날을 쓴다.
* 경락가는 포장 단위(예: 10kg 상자) 낙찰가다. 등급 칸이 없어 값 폭이 크다 → kg당 가격의 거래량 가중 중간값·상위 25%·상위 10%를 보여 주고,
  선물 기준 원물가는 상위 10%(큰 과·상품 등급 쪽)로 잡는다.
* 경락가는 도매시장 낙찰가 = 중도매인이 사는 값이다. 우리가 중도매인·산지에서 사는 값(매입가)이 아니다.
  매입가는 견적으로 확정한다. 화면의 '선물 기준 원물가'는 참고값이다.

중도매인 상품
* 도매꾹·네이버 쇼핑에서 '<품목> 선물세트'를 찾아, 판매자·상품명에 가락시장·중도매인·청과·공판장 표기가 있으면 '도매시장 유통 표기',
  산지·농장·직송이면 '산지 직송 표기'로 나눈다. 표기는 판매자 주장일 뿐 — 사업자·중도매인 허가는 따로 확인한다.
* 중도매인 연락처 원본: 서울특별시농수산식품공사 '가락몰 시설정보'(공공데이터포털 15156388, 상호·위치·연락처·취급부류 CSV).

회사 기준 (2026-11-29): 구매비용 + 관리비(10%) + 이윤((구매비용+관리비)×5%) = 구매비용 × 1.155 ≤ 공급가액(VAT 별도) 이면 적합.
택배 1건 3,500원(VAT 별도)은 구매비용에 넣는다. 과일·채소 원물은 부가세 면세일 수 있다 → 세무 확인.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

log = logging.getLogger(__name__)

API = "https://apis.data.go.kr/B552845/katRealTime2/trades2"
SOURCE = "aT 전국 공영도매시장 실시간 경매정보 (공공데이터포털 15141808)"
MARKETS = {"110001": "서울가락", "110008": "서울강서", "210001": "부산엄궁", "220001": "대구북부", "250001": "광주각화"}
CLASSES = {"06": "과실류", "08": "과채류", "10": "엽경채류", "11": "근채류", "12": "조미채소류"}
KST = dt.timezone(dt.timedelta(hours=9))
ADMIN, PROFIT = 0.10, 0.05
RULE = (1 + ADMIN) * (1 + PROFIT)                    # 1.155
PARCEL = 3500
MARGIN = 0.10                                         # 중도매 마진 가정 (경락가 대비, 견적 전) — 공개 사례: 사과 경락 97,129원 → 중도매 판매 104,060원 (+7.1%)
GARAK_SHOPS = "https://www.data.go.kr/data/15156388/fileData.do"

# 선물용 품목 — 경매 품목명(중분류) · 품종(소분류) 말 · 흔한 선물 중량(kg).  중량은 시중 선물세트 흔한 규격(참고)이다.
GIFT_ITEMS = [
    {"name": "사과", "mclsf": ["사과"], "kg": 5.0, "words": ["사과", "부사", "시나노", "감홍", "엔비"]},
    {"name": "배", "mclsf": ["배"], "kg": 7.5, "words": ["배", "신고배", "신고"], "rx": r"신고\s*배|나주\s*배|(?<![가-힣])배(?!송|달|터|추|꼽|너|지|합|열|경|우)"},
    {"name": "샤인머스캣", "mclsf": ["포도"], "sclsf": r"샤인", "kg": 2.0, "words": ["샤인머스캣", "샤인머스켓", "샤인"]},
    {"name": "감귤", "mclsf": ["감귤"], "kg": 5.0, "words": ["감귤", "귤", "조생"]},
    {"name": "만감류(한라봉·레드향·천혜향)", "mclsf": ["만감"], "kg": 3.0, "words": ["한라봉", "레드향", "천혜향", "만감"]},
    {"name": "단감", "mclsf": ["단감"], "kg": 5.0, "words": ["단감"]},
    {"name": "키위", "mclsf": ["참다래(키위)", "참다래"], "kg": 3.0, "words": ["키위", "참다래", "골드키위"]},
    {"name": "곶감", "mclsf": ["곶감"], "kg": 1.0, "words": ["곶감"]},
    {"name": "사과·배 혼합", "mix": [("사과", 3.0), ("배", 3.0)], "kg": 6.0, "words": ["사과배", "사과·배", "사과&배", "사과/배", "사과+배"]},
]
WHOLESALE_TAG = re.compile(r"중도매|가락|도매\s*시장|공판장|청과|경매|도매법인")
FARM_TAG = re.compile(r"산지|농장|농원|과수원|직송|영농|농업회사|작목반|농협")
NOT_FRESH = re.compile(r"즙|주스|쥬스|잼|말랭이|칩|분말|젤리|청\b|[가-힣]*차\b|차\s*선물|티백|식초|와인|술|막걸리|사탕|캔디|과자|초콜릿|초코|파이|"
                       r"쿠키|양갱|케이크|빵|떡|모형|조화|비누|향초|캔들|키링|스티커|거울|빗|화장품|크림|마스크|오일|향수|박스만|포장\s*박스|케이스만")
# 원물 선물세트는 중량(kg)이나 과·수 개수를 적는다 — '한라봉 초콜릿 40개입' 같은 가공품을 거른다
FRESH_UNIT = re.compile(r"\d+(?:\.\d+)?\s*(?:kg|KG|Kg|키로|킬로)|\d+\s*(?:-|~)?\s*\d*\s*(?:과|수)(?![가-힣])|\d+\s*(?:-|~)\s*\d+\s*(?:과|수)")


class WholesaleError(RuntimeError):
    pass


def api_key() -> str:
    return (os.getenv("KAT_REALTIME_API_KEY") or "").strip()


def cache_dir() -> Path:
    if os.getenv("WHOLESALE_CACHE_DIR"):
        return Path(os.environ["WHOLESALE_CACHE_DIR"])
    from app.admin.shared.config import data_dir

    return data_dir() / "wholesale"


def _get(url: str, timeout: float = 30.0) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as r:          # noqa: S310 — 고정된 https 주소
        return json.loads(r.read().decode("utf-8", "replace"))


def _page(day: str, market: str, lclsf: str, page: int, rows: int, get) -> tuple[list[dict], int]:
    q = {"serviceKey": api_key(), "pageNo": page, "numOfRows": rows, "returnType": "json",
         "cond[trd_clcln_ymd::EQ]": day, "cond[whsl_mrkt_cd::EQ]": market, "cond[gds_lclsf_cd::EQ]": lclsf}
    data = get(API + "?" + urllib.parse.urlencode(q))
    resp = data.get("response") or {}
    head = resp.get("header") or {}
    if not resp or str(head.get("resultCode")) not in ("0", "00"):
        msg = (data.get("OpenAPI_ServiceResponse") or {}).get("cmmMsgHeader", {}).get("returnAuthMsg") or head.get("resultMsg")
        raise WholesaleError(f"도매시장 API 오류: {msg or '응답 형식이 달라요'}")
    body = resp.get("body") or {}
    items = (body.get("items") or {}).get("item") or []
    if isinstance(items, dict):
        items = [items]
    return items, int(body.get("totalCount") or 0)


def fetch_day(day: str, market: str = "110001", lclsf: str = "06", *, get=None, max_pages: int = 40) -> list[dict]:
    """하루치 경매 결과 (보관본이 있으면 그것). 거래가 없으면 []."""
    path = cache_dir() / f"kat_{day}_{market}_{lclsf}.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            pass
    if get is None and not api_key():
        raise WholesaleError("KAT_REALTIME_API_KEY 가 .env 에 없어요 (공공데이터포털 '전국 공영도매시장 실시간 경매정보' 활용신청 키).")
    get = get or _get
    rows, total, page = [], None, 1
    while page <= max_pages:
        items, total = _page(day, market, lclsf, page, 1000, get)
        rows += items
        if not items or len(rows) >= total:
            break
        page += 1
    keep = ("trd_clcln_ymd", "whsl_mrkt_nm", "corp_nm", "gds_mclsf_nm", "gds_sclsf_nm", "corp_gds_vrty_nm", "unit_qty", "unit_nm",
            "pkg_nm", "qty", "scsbd_prc", "plor_nm", "trd_se")
    rows = [{k: r.get(k) for k in keep} for r in rows]
    today = dt.datetime.now(KST).date().isoformat()
    if rows and day < today:                         # 오늘 것은 경매가 이어지므로 보관하지 않는다
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return rows


def latest(market: str = "110001", lclsf: str = "06", *, today: dt.date | None = None, get=None, days: int = 7) -> tuple[str | None, list[dict]]:
    """최근 days 일 중 거래가 있는 가장 최근 날 (오늘은 거래가 1,000건 넘을 때만 — 아침 경매 중이면 어제 것)."""
    today = today or dt.datetime.now(KST).date()
    for i in range(days + 1):
        d = (today - dt.timedelta(days=i)).isoformat()
        rows = fetch_day(d, market, lclsf, get=get)
        if rows and (i > 0 or len(rows) >= 1000):
            return d, rows
    return None, []


# ── 요약 ────────────────────────────────────────────────────
def _f(v) -> float:
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return 0.0


def _wq(pairs: list[tuple[float, float]], q: float) -> float | None:
    """가중 분위수 — pairs = [(값, 가중)]."""
    pairs = sorted(p for p in pairs if p[1] > 0)
    tot = sum(w for _, w in pairs)
    if not tot:
        return None
    acc = 0.0
    for v, w in pairs:
        acc += w
        if acc >= tot * q:
            return v
    return pairs[-1][0]


def _rows_for(rows: list[dict], spec: dict) -> list[dict]:
    names = set(spec.get("mclsf") or [])
    out = [r for r in rows if r.get("gds_mclsf_nm") in names and _f(r.get("scsbd_prc")) > 0 and _f(r.get("unit_qty")) > 0
           and (r.get("unit_nm") or "kg") == "kg"]
    if spec.get("sclsf"):
        rx = re.compile(spec["sclsf"])
        out = [r for r in out if rx.search(f"{r.get('gds_sclsf_nm') or ''} {r.get('corp_gds_vrty_nm') or ''}")]
    return out


def summarize(rows: list[dict], spec: dict) -> dict | None:
    """품목 하나 — kg당 경락가(거래량 가중 중간·상위 25%), 흔한 포장, 산지, 거래 건수·물량."""
    got = _rows_for(rows, spec)
    if not got:
        return None
    per = [(_f(r["scsbd_prc"]) / _f(r["unit_qty"]), _f(r.get("qty")) or 1.0) for r in got]
    kg_total = sum(_f(r["unit_qty"]) * (_f(r.get("qty")) or 1.0) for r in got)

    def top(key, n=3):
        c: dict = {}
        for r in got:
            k = (r.get(key) or "").strip()
            if k:
                c[k] = c.get(k, 0) + (_f(r.get("qty")) or 1.0)
        return [k for k, _ in sorted(c.items(), key=lambda x: -x[1])[:n]]

    packs: dict = {}
    for r in got:
        k = f"{_f(r['unit_qty']):g}kg {r.get('pkg_nm') or ''}".strip()
        packs.setdefault(k, []).append((_f(r["scsbd_prc"]), _f(r.get("qty")) or 1.0))
    pack = max(packs.items(), key=lambda x: sum(w for _, w in x[1]))
    mid, hi, lo, top_ = _wq(per, 0.5), _wq(per, 0.75), _wq(per, 0.25), _wq(per, 0.9)
    return {"item": spec["name"], "lots": len(got), "kg": round(kg_total), "per_kg_mid": round(mid), "per_kg_hi": round(hi),
            "per_kg_top": round(top_),
            "per_kg_lo": round(lo), "pack": pack[0], "pack_mid": round(_wq(pack[1], 0.5)),
            "origins": [re.sub(r"\s+", " ", o) for o in top("plor_nm")], "varieties": top("corp_gds_vrty_nm"),
            "corps": top("corp_nm")}


def gift_cost(s: dict | None, kg: float, budget_ex_vat: int | None, *, parcel: int = PARCEL, margin: float = MARGIN) -> dict:
    """선물 기준 원물가(상위 10% kg당 × 중량 — 선물용은 큰 과·상품 등급이라 위쪽 값) + 택배 → 회사 기준으로 포장·선별·중도매 마진에 남는 돈."""
    if not s:
        return {}
    raw = round(s["per_kg_top"] * kg)
    buy = round(raw * (1 + margin))                           # 중도매인에게 살 때 예상 (경락가 + 중도매 마진)
    out = {"kg": kg, "raw_mid": round(s["per_kg_mid"] * kg), "raw_hi": raw, "buy": buy, "margin": margin, "parcel": parcel}
    if budget_ex_vat:
        cap = int(budget_ex_vat / RULE)                       # 구매비용 한도 (관리비·이윤을 붙여도 공급가액 안)
        out.update(cap=cap, room=cap - buy - parcel, fit=(cap - buy - parcel) >= 0)
    return out


def mix_summary(rows: list[dict], spec: dict, specs: dict) -> dict | None:
    parts = []
    for name, kg in spec["mix"]:
        s = summarize(rows, specs[name])
        if not s:
            return None
        parts.append((s, kg))
    kg = sum(k for _, k in parts)
    w = lambda key: round(sum(s[key] * k for s, k in parts) / kg)  # noqa: E731
    return {"item": spec["name"], "lots": sum(s["lots"] for s, _ in parts), "kg": sum(s["kg"] for s, _ in parts),
            "per_kg_mid": w("per_kg_mid"), "per_kg_hi": w("per_kg_hi"), "per_kg_lo": w("per_kg_lo"), "per_kg_top": w("per_kg_top"),
            "pack": " + ".join(f"{s['item']} {k:g}kg" for s, k in parts), "pack_mid": None,
            "origins": [o for s, _ in parts for o in s["origins"][:2]], "varieties": [], "corps": [],
            "mix": True}


def pick_items(text: str) -> list[dict]:
    """프롬프트에 품목 이름이 있으면 그 품목만, 없으면 선물용 품목 전부."""
    t = re.sub(r"\s+", "", text or "")
    hit = [s for s in GIFT_ITEMS if any(w.replace(" ", "") in t for w in s["words"] + [s["name"]]) and not s.get("mix")]
    if re.search(r"사과\s*[·,/+와]?\s*배|혼합", text or ""):
        hit = [s for s in GIFT_ITEMS if s.get("mix")] + [s for s in hit if s["name"] not in ("사과", "배")]
    return hit or GIFT_ITEMS


def board(text: str, budget_ex_vat: int | None, *, market: str = "110001", today: dt.date | None = None, get=None,
          margin: float = MARGIN) -> dict:
    """도매가격 표 — 품목마다 kg당 경락가 · 선물 기준 원물가 · 회사 기준 여유."""
    day, rows = latest(market, "06", today=today, get=get)
    specs = {s["name"]: s for s in GIFT_ITEMS}
    out = []
    for spec in pick_items(text):
        s = mix_summary(rows, spec, specs) if spec.get("mix") else summarize(rows, spec)
        out.append({"item": spec["name"], "summary": s, "gift": gift_cost(s, spec["kg"], budget_ex_vat, margin=margin)})
    out.sort(key=lambda x: (x["summary"] is None, -(x["summary"] or {}).get("kg", 0)))
    return {"day": day, "market": MARKETS.get(market, market), "rows": out, "source": SOURCE, "n": len(rows),
            "budget_ex_vat": budget_ex_vat, "cap": int(budget_ex_vat / RULE) if budget_ex_vat else None,
            "margin": margin, "parcel": PARCEL, "rule": RULE}


# ── 중도매인·산지 상품 ─────────────────────────────────────
def channel(name: str, seller: str) -> str:
    t = f"{name} {seller}"
    if WHOLESALE_TAG.search(t):
        return "도매시장 유통 표기"
    if FARM_TAG.search(t):
        return "산지 직송 표기"
    return "일반 판매"


def products(items: list[dict], budget_vat_in: int | None, *, per_item: int = 4, dome=None, markets=None) -> list[dict]:
    """품목마다 '<품목> 선물세트'를 도매꾹(도매가)·네이버 쇼핑(판매가)에서 — 그 품목 말이 상품명에 있고, 가공품이 아니고,
    예산(VAT 포함 1인 단가) 안인 것. 도매시장 유통 표기 → 산지 직송 → 일반 순, 같은 순위면 싼 것부터."""
    from app.admin.b2b import domeggook
    from app.admin.b2b.evidence import upsert_candidate
    from app.admin.b2b.sourcing import _cid, coupang_keep
    from app.admin.b2b.models import Candidate
    from app.admin.shared.markets.registry import MarketRegistry

    dome = dome or domeggook.search
    reg = markets or MarketRegistry()
    order = {"도매시장 유통 표기": 0, "산지 직송 표기": 1, "일반 판매": 2}
    found = []
    for spec in items:
        words = [w.replace(" ", "") for w in spec["words"]]
        queries = [f"{spec['name'].split('(')[0].replace('·', ' ')} 선물세트"]
        if not spec.get("mix"):
            queries.append(f"가락시장 {spec['words'][0]}")
        got = []
        for q in queries:
            try:
                for o in dome(q, size=12):
                    got.append({"name": o["title"], "seller": o["seller"], "mall": "도매꾹", "price": o["price"], "url": o.get("url"),
                                "image": o.get("thumb"), "kind": "wholesale", "moq": o.get("moq"), "ship": o.get("ship"),
                                "pid": o["no"]})
            except Exception as e:  # noqa: BLE001 — 키 없음·실패면 마켓 검색만
                log.info("도매꾹 검색 못 함 (%s): %s", q, e)
            try:
                for o in reg.search(q, limit=8):
                    if getattr(o, "is_sample", False):
                        continue
                    got.append({"name": o.title, "seller": o.mall_label or o.mall, "mall": o.mall_label or o.mall,
                                "price": o.total_price or o.price, "url": o.url, "image": getattr(o, "image_url", None),
                                "kind": "public_retail", "moq": None, "ship": None, "pid": o.mall_product_id or o.title,
                                "src_mall": o.mall})
            except Exception as e:  # noqa: BLE001
                log.info("마켓 검색 못 함 (%s): %s", q, e)
        seen, keep = set(), []
        for g in got:
            flat = re.sub(r"\s+", "", g["name"])
            hit = re.search(spec["rx"], g["name"]) if spec.get("rx") else any(w in flat for w in words)
            if (not hit or NOT_FRESH.search(g["name"]) or not FRESH_UNIT.search(g["name"])
                    or not g["price"]):
                continue
            if budget_vat_in and g["price"] > budget_vat_in:
                continue
            key = (g["mall"], g["pid"])
            if key in seen:
                continue
            seen.add(key)
            g["channel"] = channel(g["name"], g["seller"])
            g["item"] = spec["name"]
            keep.append(g)
        keep.sort(key=lambda g: (order[g["channel"]], g["price"]))
        for g in keep[:per_item]:
            cid = (f"dmg-dome-{g['pid']}" if g["mall"] == "도매꾹" else _cid("mkt", g.get("src_mall") or g["mall"], g["pid"]))
            transient = g.get("src_mall") == "coupang" and not coupang_keep()
            c = Candidate(
                candidate_id=cid, supplier=g["seller"], name=g["name"], category="식품", url=g["url"],
                image_url=g["image"], image_source="wholesale" if g["kind"] == "wholesale" else "retail",
                observed_price=g["price"], price_kind=g["kind"], min_order_qty=g["moq"], observed_date=dt.date.today(),
                notes=[f"{g['channel']} — 판매자 표기, 사업자·중도매인 여부 확인 필요", "공개 가격 — 견적 아님",
                       "과일·채소 원물은 부가세 면세일 수 있음 — 세무 확인"],
                source="market_search_transient" if transient else ("domeggook" if g["mall"] == "도매꾹" else "market_search"))
            if not transient:
                try:
                    upsert_candidate(c)
                except Exception as e:  # noqa: BLE001
                    log.info("후보 저장 못 함: %s", e)
            g["candidate_id"], g["cand"] = cid, c
            found.append(g)
    return found


def fit_product(price: int, budget_ex_vat: int | None, *, parcel: int = PARCEL, shipping_included: bool = False) -> dict:
    """공개가를 매입가로 놓고 회사 기준 산출 단가 (원물 면세 가정 — 판매가 그대로 구매비용)."""
    cost = price + (0 if shipping_included else parcel)
    unit = round(cost * RULE)
    return {"cost": cost, "unit": unit, "fit": (unit <= budget_ex_vat) if budget_ex_vat else None,
            "gap": (budget_ex_vat - unit) if budget_ex_vat else None}
