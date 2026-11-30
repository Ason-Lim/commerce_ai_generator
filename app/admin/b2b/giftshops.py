"""기업 기념품·판촉물·굿즈 몰 (2026-11-30 사용자 지정) — 상품 모으기(DB 저장) + 견적 요청 연락처.

사용자가 준 곳 (2026-11-30, 11곳):
  시너지기프트 synergygift.co.kr  — 판촉물·기념품 몰. robots: /adm/ 만 막음 → 검색 결과 페이지로 모음
  기프트한국(올가코리아) olga.kr   — 기프트·기념품·굿즈 몰. robots: 관리·주문·회원 페이지만 막음 → 검색 결과로 모음 (EUC-KR)
  신시어리 app.sincerely.one       — 브랜드 굿즈 제작. robots: /page/ 허용 → 카테고리 목록(단가·제작일·최소 수량)으로 모음
  위펀 wefuncorp.com               — 웰컴키트·굿즈 제작 (화면이 스크립트로 그려져 상품 목록을 못 읽음) → 견적 요청만
  네오기프트 neogift.kr            — robots 가 모든 수집기를 막음 → 모으지 않음, 견적 요청만
  타월스토리·타월종가 (카페24)      — 수건 전문 · 검색 결과 (수건·답례품 검색어일 때만, robots Crawl-delay 10초)
  기프투데이 b2b.giftoday.co.kr     — 품목 페이지(/p/검색어)의 구조화 데이터: 수량별 단가·최소 수량·제작 기간
  오즈의제작소 · 플로피              — 카테고리·첫 화면 목록 (카탈로그)
  마플 marpple.com                  — 맞춤 제작 화면이라 목록 가격을 모으지 않음, 견적 요청만

원칙
* robots.txt 를 지킨다. 한 곳에 1초 이상 간격, 한 번에 몇 쪽만 (검색어마다 1쪽). 수집기 이름을 밝힌다.
* 모은 값은 그 몰의 **공개 판매가** — 수량 할인·인쇄(로고)비·배송비가 빠졌을 수 있다. 견적이 아니다 (후보는 보류에서 시작).
* 상품을 고르면 판매처(몰)별 견적 요청서를 만든다 — 연락처는 몰 화면 아래에 공개된 사업자 정보 (2026-11-30 확인).
"""
from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
import urllib.parse
import urllib.request
from datetime import date
from html import unescape

log = logging.getLogger(__name__)
UA = "Mozilla/5.0 (compatible; commerce-ai-b2b/1.0; B2B quote comparison)"
DELAY = 1.0
_last: dict[str, float] = {}
_lock = threading.Lock()

SHOPS = [
    {"id": "synergy", "name": "시너지기프트", "company": "(주)시너지기프트", "url": "https://www.synergygift.co.kr",
     "kind": "판촉물·기념품 몰", "phone": "02-713-8555", "email": "master@synergygift.co.kr", "biz_no": "205-86-02363",
     "address": "경기 고양시 덕양구 청초로 66 덕은리버워크 B동 1201~3호", "hours": "평일 09:00~19:00", "collect": "search"},
    {"id": "olga", "name": "기프트한국", "company": "(주)올가코리아", "url": "https://olga.kr",
     "kind": "기프트·기념품·굿즈 몰", "phone": "1688-6980", "email": "gift@olgakorea.com", "biz_no": "456-88-01777",
     "address": "대구광역시 서구 와룡로 307", "hours": "평일 09:00~18:00", "collect": "search"},
    {"id": "sincerely", "name": "신시어리", "company": "신시어리웨일즈 주식회사", "url": "https://app.sincerely.one",
     "kind": "브랜드 굿즈 제작", "phone": "070-7169-1306", "email": "ask@sincerely.one", "biz_no": "202-81-67571",
     "address": "서울특별시 성동구 상원12길 34", "hours": None, "collect": "catalog"},
    {"id": "wefun", "name": "위펀", "company": "(주)위펀", "url": "https://wefuncorp.com/goods",
     "kind": "웰컴키트·굿즈 제작", "phone": "1644-4624", "email": "sales@wefun.io", "biz_no": "881-87-01258",
     "address": "서울시 강남구 강남대로 374, 15층", "hours": None, "collect": None,
     "quote_url": "https://wefuncorp.com/consulting/goods-act",
     "why_not": "상품 목록이 스크립트로 그려져 읽을 수 없어요 — 견적 요청으로 받아요"},
    # 2026-11-30 사용자 추가 — 수건·자수·굿즈 제작
    {"id": "towelstory", "name": "타월스토리", "company": None, "url": "https://towelstory.com",
     "kind": "수건·답례품 (송월타월)", "phone": "070-7770-1899", "email": "towel79@naver.com", "biz_no": "528-81-00171",
     "address": None, "hours": None, "collect": "search", "only": ["수건", "타월", "타올", "답례품", "손수건"], "delay": 10},
    {"id": "toweljongga", "name": "타월종가", "company": None, "url": "https://toweljongga.com",
     "kind": "수건·자수 답례품", "phone": "010-8113-8108", "email": "twjg_official@naver.com", "biz_no": None,
     "address": "경북 경주시 원화로 246 1층", "hours": None, "collect": "search", "only": ["수건", "타월", "타올", "답례품", "손수건"],
     "delay": 10},
    {"id": "giftoday", "name": "기프투데이", "company": "주식회사 더블유본", "url": "https://b2b.giftoday.co.kr",
     "kind": "판촉물·기념품 B2B (수량별 단가·최소 수량·제작 기간)", "phone": "070-8057-6565", "email": "giftoday_official@naver.com",
     "biz_no": None, "address": "인천광역시 연수구 송도과학로 80, 23층", "hours": None, "collect": "search"},
    {"id": "ozjejakso", "name": "오즈의제작소", "company": "(주)콘콘", "url": "https://ozjejakso.com",
     "kind": "커스텀 굿즈 제작 (로고 인쇄·자수)", "phone": None, "email": None, "biz_no": "772-87-02399",
     "address": "서울특별시 마포구 성미산로 80, 4~5층", "hours": "평일 10:00~17:00", "collect": "catalog"},
    {"id": "flopy", "name": "플로피", "company": None, "url": "https://flopy.kr",
     "kind": "자수 타월 선물세트", "phone": None, "email": "fds@flopy.work", "biz_no": "565-34-01082",
     "address": "서울특별시 중구 퇴계로 264 이테크타워 402호", "hours": None, "collect": "catalog"},
    {"id": "marpple", "name": "마플", "company": None, "url": "https://www.marpple.com/kr",
     "kind": "커스텀 상품 제작 플랫폼", "phone": "1566-9437", "email": "help@marpple.com", "biz_no": "105-88-13322",
     "address": None, "hours": None, "collect": None,
     "why_not": "디자인·수량에 따라 값이 정해지는 맞춤 제작 화면이라 목록 가격을 모으지 않아요 — 견적 요청·사이트에서 확인"},
    {"id": "neogift", "name": "네오기프트", "company": None, "url": "https://neogift.kr",
     "kind": "기념품·판촉물 몰", "phone": None, "email": None, "biz_no": None, "address": None, "hours": None, "collect": None,
     "why_not": "robots.txt 가 검색엔진 말고 모든 수집기를 막아요 — 모으지 않고 견적 요청만 (연락처는 사이트에서 직접 확인)"},
]
BY_ID = {s["id"]: s for s in SHOPS}
SINCERELY_CATS = ["new", "tech", "stationery", "lifestyle", "frangrance", "drinkware", "fabric", "apparel", "bag-pouch",
                  "awards", "kit-package"]


def enabled() -> bool:
    """B2B_GIFTSHOP=0 이면 기념품몰 검색을 끈다 (테스트·네트워크 없는 곳)."""
    import os

    return (os.getenv("B2B_GIFTSHOP") or "1").strip() != "0"


def shop_of(supplier: str | None) -> dict | None:
    t = supplier or ""
    return next((s for s in SHOPS if s["name"] in t or (s.get("company") and s["company"] in t)), None)


def _delay(host: str) -> float:
    for s in SHOPS:
        if s.get("delay") and urllib.parse.urlparse(s["url"]).netloc == host:
            return float(s["delay"])                    # robots.txt 의 Crawl-delay
    return DELAY


def _get(url: str, *, encoding: str = "utf-8", timeout: float = 20.0) -> str:
    host = urllib.parse.urlparse(url).netloc
    with _lock:
        wait = _delay(host) - (time.monotonic() - _last.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        _last[host] = time.monotonic()
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity", "Accept-Language": "ko"})
    with urllib.request.urlopen(req, timeout=timeout) as r:          # noqa: S310 — 정해진 https 주소
        return r.read().decode(encoding, "replace")


def _won(s: str | None) -> int | None:
    m = re.search(r"(\d[\d,]*)\s*원", s or "")
    return int(m.group(1).replace(",", "")) if m else None


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>|<!--.*?-->", " ", s or ""))).strip()


# ── 몰별 읽기 ───────────────────────────────────────────────
def parse_synergy(html: str) -> list[dict]:
    out = []
    for li in re.findall(r'<li class="itm">(.*?)</li>', html, re.S):
        m = re.search(r'data-gdno="(\d+)"', li)
        name = re.search(r'<p class="tit">(.*?)</p>', li, re.S)
        price = re.search(r'<span class="fl">\s*([\d,]+)\s*<i>원', li)
        img = re.search(r'<img src="([^"]+)"', li)
        if m and name and price:
            out.append({"shop": "synergy", "pid": m.group(1), "name": _text(name.group(1)), "price": int(price.group(1).replace(",", "")),
                        "url": f"https://www.synergygift.co.kr/src/goods_detail.php?gdno={m.group(1)}",
                        "image": img.group(1).replace(":443", "") if img else None, "moq": None, "lead_days": None})
    return out


def parse_olga(html: str) -> list[dict]:
    out = []
    for m in re.finditer(r'<a href="/shop/prd_view\.php\?prdcode=(\d+)[^"]*" class="hot-card">(.*?)</a>', html, re.S):
        body = m.group(2)
        name = re.search(r'<p class="prd-name">(.*?)</p>', body, re.S)
        price = _won(re.search(r'<p class="prd-price">(.*?)</p>', body, re.S).group(1)) if "prd-price" in body else None
        img = re.search(r'<img src="([^"]+)"', body)
        if name and price:                                    # '가격문의'는 가격이 없어 뺀다
            src = img.group(1) if img else None
            out.append({"shop": "olga", "pid": m.group(1), "name": _text(name.group(1)), "price": price,
                        "url": f"https://olga.kr/shop/prd_view.php?prdcode={m.group(1)}",
                        "image": ("https://olga.kr" + src) if src and src.startswith("/") else src, "moq": None, "lead_days": None})
    return out


def parse_sincerely(html: str) -> list[dict]:
    out = []
    for m in re.finditer(r'<a class="group block" data-page-viewed-item-type="goods"(.*?)</a>', html, re.S):
        body = m.group(1)
        g = lambda k: (re.search(rf'data-page-viewed-{k}="([^"]*)"', body) or [None, None])[1]  # noqa: E731
        text = _text(body)
        price = _won(text)
        lead = re.search(r"(\d+)\s*일\s*제작", text)
        moq = re.search(r"최소\s*([\d,]+)\s*개", text)
        if g("goods-name") and price:
            out.append({"shop": "sincerely", "pid": g("goods-id") or g("goods-code"), "name": unescape(g("goods-name")), "price": price,
                        "url": "https://app.sincerely.one" + (g("goods-url") or ""), "image": g("thumbnail-url"),
                        "moq": int(moq.group(1).replace(",", "")) if moq else None, "lead_days": int(lead.group(1)) if lead else None})
    return out


def parse_cafe24(html: str, shop: str, base: str) -> list[dict]:
    """카페24 쇼핑몰 검색 결과 (타월스토리·타월종가)."""
    out = []
    for m in re.finditer(r'<li id="anchorBoxId_(\d+)"(.*?)(?=<li id="anchorBoxId_|\Z)', html, re.S):
        pid, b = m.group(1), m.group(2)
        href = re.search(r'href="(/product/[^"]+)"', b)
        img = re.search(r'<img src="([^"]+)"[^>]*alt="([^"]*)"', b)
        nm = re.search(r'<div class="name">.*?</span>\s*:</span>\s*<span[^>]*>(.*?)</span>', b, re.S)
        name = _text(nm.group(1)) if nm else (img.group(2).replace(" 이미지", "") if img else "")
        price = re.search(r'ec-data-price="([\d,]+)"', b)
        price = int(price.group(1).replace(",", "")) if price else _won(_text(b.split("판매가", 1)[1])[:40] if "판매가" in b else "")
        if name and price:
            src = img.group(1) if img else None
            out.append({"shop": shop, "pid": pid, "name": name, "price": price,
                        "url": base + urllib.parse.quote(href.group(1), safe="/%") if href else f"{base}/product/detail.html?product_no={pid}",
                        "image": ("https:" + src) if src and src.startswith("//") else src, "moq": None, "lead_days": None})
    return out


def parse_giftoday(html: str) -> list[dict]:
    """기프투데이 품목 페이지(/p/검색어) 의 구조화 데이터 — 수량별 단가·최소 수량·제작 기간."""
    import json

    out = []
    for x in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S):
        try:
            d = json.loads(x)
        except ValueError:
            continue
        if d.get("@type") != "CollectionPage":
            continue
        for el in ((d.get("mainEntity") or {}).get("itemListElement") or []):
            it = el.get("item") or {}
            offers = it.get("offers") or []
            offers = offers if isinstance(offers, list) else [offers]
            if not it.get("name") or not offers or not offers[0].get("price"):
                continue
            props = {p.get("name"): p.get("value") for p in it.get("additionalProperty") or []}
            moq = re.search(r"(\d[\d,]*)", str(props.get("최소 주문 수량") or ""))
            lead = re.findall(r"(\d+)\s*일", str(props.get("제작기간") or ""))
            pid = re.search(r"p_idx=(\d+)", it.get("url") or "")
            out.append({"shop": "giftoday", "pid": pid.group(1) if pid else it["name"][:40], "name": it["name"], "price": int(offers[0]["price"]),
                        "url": it.get("url"), "image": it.get("image"), "moq": int(moq.group(1).replace(",", "")) if moq else None,
                        "lead_days": int(lead[-1]) if lead else None,
                        "tiers": [(o.get("eligibleQuantity") or {}).get("value") for o in offers if o.get("price")]})
    return out


def parse_ozjejakso(html: str) -> list[dict]:
    out = []
    for pid, b in re.findall(r'<a class="XrUsKW_card" href="/product/(\d+)">(.*?)</a>', html, re.S):
        alt = re.search(r'alt="([^"]*)"', b)
        t = _text(b)
        moq = re.search(r"최소\s*([\d,]+)\s*개", t)
        price = _won(t)
        img = re.search(r'src="([^"]+)"', b)
        if alt and price:
            out.append({"shop": "ozjejakso", "pid": pid, "name": unescape(alt.group(1)), "price": price,
                        "url": f"https://ozjejakso.com/product/{pid}", "image": unescape(img.group(1)) if img else None,
                        "moq": int(moq.group(1).replace(",", "")) if moq else None, "lead_days": None, "from_price": True})
    return out


def parse_flopy(html: str) -> list[dict]:
    out = []
    for b in re.split(r'(?=<[^<]*class="iw-shop-card")', html):
        if 'class="iw-shop-card"' not in b[:300]:
            continue
        pid = re.search(r'data-system-product-id="(\d+)"', b)
        nm = re.search(r'<span class="iw-shop-product-name">(.*?)</span>', b, re.S)
        sale = re.search(r'<span class="iw-shop-sale-price">.*?<span class="iw-shop-amount">([\d,]+)</span>', b, re.S)
        href = re.search(r'href="(/[^"]*idx=\d+[^"]*)"', unescape(b)) or re.search(r'href="(/[^"]+)"', b)
        img = re.search(r'<img[^>]+src="([^"]+)"', b)
        if pid and nm and sale:
            out.append({"shop": "flopy", "pid": pid.group(1), "name": _text(nm.group(1)), "price": int(sale.group(1).replace(",", "")),
                        "url": "https://flopy.kr" + unescape(href.group(1)) if href else "https://flopy.kr/shop",
                        "image": unescape(img.group(1)) if img else None, "moq": None, "lead_days": None})
    return out


def search_cafe24(shop: str, q: str, *, get=None) -> list[dict]:
    base = BY_ID[shop]["url"]
    return parse_cafe24((get or _get)(f"{base}/product/search.html?keyword=" + urllib.parse.quote(q)), shop, base)


def search_giftoday(q: str, *, get=None) -> list[dict]:
    return parse_giftoday((get or _get)("https://b2b.giftoday.co.kr/p/" + urllib.parse.quote(q.replace(" ", ""))))


def catalog_ozjejakso(*, get=None, limit: int = 20) -> list[dict]:
    g = get or _get
    try:
        cats = re.findall(r"<loc>([^<]+)</loc>", g("https://ozjejakso.com/sitemap-product-category.xml"))[:limit]
    except Exception as e:  # noqa: BLE001
        log.info("오즈의제작소 카테고리 못 읽음: %s", e)
        return []
    out, seen = [], set()
    for u in cats:
        try:
            for o in parse_ozjejakso(g(unescape(u))):
                if o["pid"] not in seen:
                    seen.add(o["pid"])
                    out.append(o)
        except Exception as e:  # noqa: BLE001
            log.info("오즈의제작소 %s 못 읽음: %s", u, e)
    return out


def catalog_flopy(*, get=None) -> list[dict]:
    return parse_flopy((get or _get)("https://flopy.kr/"))


def search_synergy(q: str, lo: int | None = None, hi: int | None = None, *, get=None) -> list[dict]:
    u = "https://www.synergygift.co.kr/src/goods_list.php?" + urllib.parse.urlencode(
        {"stx": q, "minprc": lo or "", "maxprc": hi or ""})
    return parse_synergy((get or _get)(u))


def search_olga(q: str, *, get=None) -> list[dict]:
    u = "https://olga.kr/sub/prd_search.php?searchkey=" + urllib.parse.quote(q.encode("cp949", "ignore"))
    return parse_olga((get or (lambda x: _get(x, encoding="cp949")))(u))


def catalog_sincerely(cats: list[str] | None = None, *, get=None) -> list[dict]:
    out, seen = [], set()
    for c in cats or SINCERELY_CATS:
        try:
            for o in parse_sincerely((get or _get)(f"https://app.sincerely.one/page/brandgoods/{c}")):
                if o["pid"] not in seen:
                    seen.add(o["pid"])
                    out.append(o)
        except Exception as e:  # noqa: BLE001
            log.info("신시어리 %s 못 읽음: %s", c, e)
    return out


# ── 후보로 저장 ─────────────────────────────────────────────
def to_candidate(o: dict, today: date | None = None):
    from app.admin.b2b.evidence import infer_category
    from app.admin.b2b.models import Candidate

    s = BY_ID[o["shop"]]
    notes = [f"{s['name']} 공개 판매가 — 견적 아님 (수량 할인·로고 인쇄·배송비 별도일 수 있음)"]
    if o.get("moq"):
        notes.append(f"최소 {o['moq']:,}개")
    if o.get("lead_days"):
        notes.append(f"제작 {o['lead_days']}일")
    if o.get("from_price"):
        notes.append("표시가는 최저가(~부터) — 수량·옵션별 단가는 견적")
    if o.get("tiers") and len(o["tiers"]) > 1:
        notes.append("수량별 단가 " + "·".join(f"{t:,}개" for t in o["tiers"] if t))
    cid = "gift-" + o["shop"] + "-" + hashlib.sha1(str(o["pid"]).encode()).hexdigest()[:10]
    return Candidate(candidate_id=cid, supplier=s["name"], name=o["name"], category=infer_category(o["name"]), url=o.get("url"),
                     image_url=o.get("image"), image_source="retail", observed_price=o["price"], price_kind="public_retail",
                     min_order_qty=o.get("moq"), delivery_days=None, observed_date=today or date.today(), notes=notes,
                     source="giftshop")


def search(q: str, lo: int | None = None, hi: int | None = None, *, today: date | None = None, store: bool = True,
           get=None) -> tuple[list, list[str]]:
    """검색어 하나로 시너지기프트·기프트한국을 찾아 후보로 (저장). 반환: (후보, 알림)."""
    from app.admin.b2b.evidence import upsert_candidate

    out, notes = [], []
    fns = [("시너지기프트", lambda: search_synergy(q, lo, hi, get=get)), ("기프트한국", lambda: search_olga(q, get=get)),
           ("기프투데이", lambda: search_giftoday(q, get=get))]
    for sid in ("towelstory", "toweljongga"):                  # 수건 전문몰은 수건·답례품 검색어일 때만 (Crawl-delay 10초)
        if any(w in q for w in BY_ID[sid]["only"]):
            fns.append((BY_ID[sid]["name"], lambda sid=sid: search_cafe24(sid, q, get=get)))
    for name, fn in fns:
        try:
            got = fn()
        except Exception as e:  # noqa: BLE001 — 한 곳이 실패해도 나머지로
            notes.append(f"{name} 검색을 못 했어요 ({type(e).__name__})")
            continue
        for o in got[:15]:
            if (lo and o["price"] < lo * 0.5) or (hi and o["price"] > hi * 1.2):
                continue
            c = to_candidate(o, today)
            if store:
                upsert_candidate(c)
            out.append(c)
    return out, notes


def collect(queries: list[str], lo: int | None = None, hi: int | None = None, *, catalog: bool = True,
            today: date | None = None, get=None) -> dict:
    """여러 검색어 + 신시어리 카탈로그를 모아 DB 에 저장 (콘솔 '기념품몰 상품 모아줘')."""
    from app.admin.b2b.evidence import upsert_candidate

    by_shop: dict[str, int] = {}
    notes: list[str] = []
    cands = {}
    for q in queries[:12]:
        got, n = search(q, lo, hi, today=today, get=get)
        notes += n
        for c in got:
            cands[c.candidate_id] = c
    if catalog:
        for o in catalog_sincerely(get=get) + catalog_ozjejakso(get=get) + catalog_flopy(get=get):
            c = to_candidate(o, today)
            upsert_candidate(c)
            cands[c.candidate_id] = c
    for c in cands.values():
        by_shop[c.supplier] = by_shop.get(c.supplier, 0) + 1
    return {"count": len(cands), "by_shop": by_shop, "notes": sorted(set(notes)), "candidates": list(cands.values())}


def contact_lines(supplier: str | None) -> list[str]:
    s = shop_of(supplier)
    if not s:
        return []
    bits = [f"{s.get('company') or s['name']}", s.get("phone") and f"전화 {s['phone']}", s.get("email") and f"이메일 {s['email']}",
            s.get("quote_url") and f"견적 신청 {s['quote_url']}", s.get("address")]
    return [" · ".join(b for b in bits if b)]


def quote_text(supplier: str, items: list[dict], *, bid_title: str | None = None, headcount: int | None = None,
               occasions: list[str] | None = None, company: dict | None = None, today: date | None = None) -> str:
    """몰(공급사)에 보낼 견적 요청서 — 고른 상품마다 수량 구간별 단가·로고 인쇄·개별 포장·개별 배송·납기."""
    today = today or date.today()
    s = shop_of(supplier) or {"name": supplier}
    company = company or {}
    me = company.get("name") or "[확인 필요: 우리 회사명]"
    who = " · ".join(x for x in (company.get("contact_name"), company.get("phone"), company.get("email")) if x) or "[확인 필요: 담당자·연락처]"
    lines = ["견 적 요 청 서", "", f"수신: {s.get('company') or s['name']} 담당자님"
             + (f" ({s['phone']} · {s['email']})" if s.get("phone") and s.get("email") else ""),
             f"발신: {me} · {who}", f"일자: {today.isoformat()}", f"건명: {bid_title or '임직원 기념품'} — 상품 공급 견적 요청", "",
             "1. 요청 개요",
             "   - 당사는 임직원 기념품 통합구매(전용 폐쇄몰 운영) 제안을 준비하고 있으며, 아래 상품의 공급 견적을 요청드립니다.",
             f"   - 지급 시기: {', '.join(occasions or []) or '[확인 필요]'}",
             ("   - 규모: 기념일마다 약 {:,}명이 여러 상품 가운데 고르는 방식이라 상품별 수량은 정해지지 않았습니다 (확정 주문 아님).".format(headcount)
              if headcount else "   - 상품별 수량은 정해지지 않았습니다 (확정 주문 아님)."), "", "2. 요청 상품"]
    for i, it in enumerate(items, 1):
        lines.append(f"   {i}) {it['name']}" + (f" — 귀사 판매가 {it['price']:,}원" if it.get("price") else "")
                     + (f" · 최소 {it['moq']:,}개" if it.get("moq") else "") + (f" · {it['url']}" if it.get("url") else ""))
    lines += ["", "3. 견적에 꼭 적어 주실 내용",
              "   1) 수량 구간별 단가 (예: 50·100·300·500개) — 부가세 포함 여부",
              "   2) 로고·문구 인쇄 가능 여부와 인쇄비, 시안 일정",
              "   3) 개별 포장(선물 박스·쇼핑백) 가능 여부와 비용",
              "   4) 직원 주소지로 1개씩 개별 택배 발송 가능 여부와 1건당 택배비",
              "   5) 주문 후 납기(제작·출고 일수), 하루 출고 가능 수량",
              "   6) 계약 기간(2027.1~2028.12) 중 가격 유지 기간, 단종 시 동등 이상 대체 방법",
              "   7) 하자 교환·반품 기간과 비용 부담, 품질보증(A/S) 기간",
              "   8) 결제 조건(월 정산 가능 여부), 견적 유효기간, 사업자등록증 사본", "",
              "본 요청서는 견적 확인용이며 발주가 아닙니다. 수량·단가는 낙찰 및 계약 후 별도로 확정합니다.", "감사합니다."]
    return "\n".join(lines)
