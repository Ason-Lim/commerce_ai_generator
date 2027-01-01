"""상품의 원재료를 웹 검색으로 찾기 (2026-12-30 사용자: '쿠팡 상세페이지가 안된다면 구글이나 검색 엔진으로 읽고 답변할 수 있게 해주세요').

- 순서: 상품명 → 식품안전나라·푸드QR 자료 → 그래도 모를 때만 여기. OpenAI 웹 검색(유료)이라 **기본은 꺼 둔다**: `INGREDIENT_SEARCH=on`.
- 손님 문장은 보내지 않는다. 중량·개수를 뗀 상품 이름만 보낸다.
- 쿠팡 페이지는 검색에서 뺀다(승인 없는 AI 접속 금지). 블로그·동영상·위키도 뺀다.
- AI에게는 페이지 주소만 받는다. 서버가 그 페이지들을 열어 이름을 대조하고 원재료명 칸을 그대로 읽는다(page_check.py). 출처 주소를 늘 함께 보여 준다.
- 자주 찾는 상품은 미리 찾아 확인해 DB에 둔다(ingredient_saved.py). 여기서 찾은 것은 이 서버의 메모리에만 잠시 두어 같은 상품에 돈을 두 번 쓰지 않는다.
- 하루 한도(`INGREDIENT_SEARCH_DAILY`, 기본 30)를 넘으면 찾지 않는다.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from urllib.parse import urlsplit

log = logging.getLogger(__name__)

API = "openai_ingredient_search"
URL = "https://api.openai.com/v1/responses"
TIMEOUT = 25.0
AT_ONCE = 3
BLOCKED = (
    "coupang.com",
    "coupangcdn.com",
    "blog.naver.com",
    "cafe.naver.com",
    "tistory.com",
    "youtube.com",
    "namu.wiki",
    "instagram.com",
    "facebook.com",
    # robots.txt 가 우리 확인을 막아 대조할 수 없는 곳 (12-30 재기)
    "gsshop.com",
    "ssg.com",
    # 쿠팡 상품 정보를 옮겨 적는 가격 추적 사이트 (12-30 재기에서 출처로 나옴)
    "fallcent.com",
    "falldeal.com",
    "timing.im",
    "alltimeprice.com",
    "badakga.com",
    "20percent.co.kr",
    "sisebox.com",
    "noti.gg",
)
PROMPT = (
    "한국에서 파는 식품 하나의 포장 '원재료명 및 함량' 표시가 글자로 적힌 페이지를 웹에서 찾아 그 주소만 답한다. "
    "제조사 공식 페이지나 직영몰, 원재료명이 적힌 판매 페이지(이마트 에브리데이, 롯데마트 제타, 홈플러스 등)를 본다. "
    "첫 검색 결과에 원재료명이 보이지 않으면 '제품명 원재료명 및 함량'으로 한 번 더 찾는다. "
    "제품 이름과 제조사가 같은 페이지만 고른다. 용량이나 묶음 수는 달라도 되지만, 이름이 비슷한 다른 제품이나 맛·종류가 다른 제품은 고르지 않는다. "
    "제품이 여럿 실린 카탈로그·PDF·모음 페이지도 고르지 않는다. 알맞은 순서로 다섯 개까지, 없으면 빈 목록."
)
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["urls"],
    "properties": {"urls": {"type": "array", "items": {"type": "string"}}},
}
_SIZE = re.compile(r"\d+(?:\.\d+)?\s*(?:kg|g|ml|l|리터|개입|개월|개|팩|봉지|봉|입|박스|세트|인분|%)(?![a-z])", re.I)
_PROMO = re.compile(
    r"로켓\S*?(?=[\]\s)]|$)|무료배송|당일(?:발송|생산|작업)|특가|(?<![가-힣])(?:국내산|국산)(?![가-힣])|선물세트|선물용|대용량|가정용"
)
_KEEPING = ("냉동", "냉장", "상온", "실온")
PAGES = 5  # 한 번에 열어 볼 페이지
KEEP = 6 * 3600.0  # 같은 상품을 다시 묻지 않는 초
_CORP = re.compile(r"(?:식품|농산|푸드|떡집|떡|제과)$")
_lock = Lock()
_kept: dict[str, tuple[float, dict | None]] = {}


def on() -> bool:
    return (os.getenv("INGREDIENT_SEARCH") or "off").strip().lower() in ("1", "on", "true", "yes")


def daily() -> int:
    try:
        return max(0, int(os.getenv("INGREDIENT_SEARCH_DAILY") or 30))
    except ValueError:
        return 30


def clean(title: str | None) -> str:
    """보낼 상품 이름 — 중량·개수·판매 문구를 뗀다."""
    t = re.sub(r"\(\s*약[^)]*\)|_", " ", title or "")
    t = _PROMO.sub(" ", _SIZE.sub(" ", t))
    return " ".join(re.sub(r"[^\w가-힣]+|(?<!\w)[xX×]\s*\d+(?!\w)", " ", t).split())[:80]


def _flat(s: str | None) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", (s or "").lower())


def _words(name: str) -> list[str]:
    """견줄 낱말. '부드럽고 쫄깃한' 같은 꾸미는 말과 보관 방법은 뺀다."""
    from app.services.chat import texture_fit

    words = [_flat(w) for w in texture_fit.bare(name).split() if w not in _KEEPING]
    return list(dict.fromkeys(w for w in words if w))  # '쌀'·'우리쌀'은 다른 떡이라 한 글자도 견준다


def _brand(word: str) -> str:
    """'창억떡' → '창억' (제조사는 '(주)창억')."""
    short = _CORP.sub("", word)
    return short if len(short) >= 2 else word


def _host(url: str) -> str:
    p = urlsplit(url)
    return (p.hostname or "").lower() if p.scheme == "https" else ""


def _ok_host(host: str) -> bool:
    return bool(host) and not any(host == b or host.endswith("." + b) for b in BLOCKED)


def _page(url: str) -> str:
    """주소를 견줄 때 쓰는 꼴 — 뒤에 붙는 utm 표시와 '/'는 보지 않는다."""
    p = urlsplit(url)
    query = "&".join(q for q in p.query.split("&") if q and not q.startswith("utm_"))
    return f"{(p.hostname or '').lower().removeprefix('www.')}{p.path.rstrip('/')}?{query}"


def _take() -> bool:
    """오늘 한도가 남았으면 한 번 쓴 것으로 적는다."""
    from app.services import public_usage

    with _lock:
        if public_usage.calls_today(API) >= daily():
            return False
        public_usage.record(API)
        return True


def _urls(body: dict) -> list[str]:
    """AI가 고른 주소 먼저, 그다음 검색이 본 주소. 쿠팡 등 막은 곳과 같은 페이지는 뺀다."""
    out = body.get("output") or []
    parts = [c for o in out if o.get("type") == "message" for c in o.get("content") or []]
    try:
        urls = list(json.loads("".join(c.get("text") or "" for c in parts) or "{}").get("urls") or [])
    except ValueError:
        urls = []
    for o in out:
        if o.get("type") == "web_search_call":
            urls += [s.get("url") for s in (o.get("action") or {}).get("sources") or []]
    good = {}
    for u in urls:
        if isinstance(u, str) and _ok_host(_host(u)) and not urlsplit(u).path.lower().endswith(".pdf"):
            good.setdefault(_page(u), u)
    return list(good.values())


def from_pages(urls: list[str], name: str, *, http=None) -> dict | None:
    """앞에서부터 열어 이 상품의 원재료명이 적힌 첫 페이지."""
    from app.services.commerce import page_check

    first, *rest = _words(name)
    words = [_brand(first), *rest]

    def one(url: str) -> dict | None:
        try:
            return page_check.extract(url, words, _ok_host, http=http)
        except Exception as e:  # noqa: BLE001 — 열지 못한 페이지는 넘어간다
            log.info("ingredient page skipped: %s", type(e).__name__)
            return None

    if not urls:
        return None
    with ThreadPoolExecutor(max_workers=PAGES) as pool:
        for url, got in zip(urls, pool.map(one, urls), strict=True):
            if got:
                return dict(got, url=url, host=_host(url).removeprefix("www."))
    return None


def ask(name: str, *, post=None) -> dict:
    """OpenAI 웹 검색 한 번 (유료)."""
    from app.services.ai import usage

    model = (os.getenv("INGREDIENT_SEARCH_MODEL") or "gpt-5.4-mini").strip()
    if post is None:
        import httpx

        post = httpx.post
    r = post(
        URL,
        timeout=TIMEOUT,
        headers={"Authorization": f"Bearer {(os.getenv('OPENAI_API_KEY') or '').strip()}"},
        json={
            "model": model,
            "instructions": PROMPT,
            "input": name,
            "store": False,
            "max_tool_calls": 3,
            "max_output_tokens": 1500,
            "tools": [
                {
                    "type": "web_search",
                    "search_context_size": "low",
                    "filters": {"blocked_domains": list(BLOCKED)},
                    "user_location": {"type": "approximate", "country": "KR", "timezone": "Asia/Seoul"},
                }
            ],
            "include": ["web_search_call.action.sources"],
            "text": {"format": {"type": "json_schema", "name": "pages", "strict": True, "schema": SCHEMA}},
        },
    )
    r.raise_for_status()
    body = r.json()
    u = body.get("usage") or {}
    usage.record("ingredient_search", f"openai:{model}", u.get("input_tokens"), u.get("output_tokens"))
    return body


def look(title: str | None, *, post=None, http=None) -> dict | None:
    """{'raw', 'url', 'host', 'product'} 또는 None (꺼짐·한도·못 찾음·같은 제품인지 모름)."""
    name = clean(title)
    if not on() or not (os.getenv("OPENAI_API_KEY") or "").strip() or len(_flat(name)) < 4:
        return None
    if (old := _kept.get(name)) and time.monotonic() - old[0] < KEEP:
        return old[1]
    if not _take():
        return None
    try:
        got = from_pages(_urls(ask(name, post=post))[:PAGES], name, http=http)
    except Exception as e:  # noqa: BLE001 — 찾지 못한 것으로 답한다. 본문은 기록하지 않는다
        log.warning("ingredient search failed: %s", type(e).__name__)
        return None
    if len(_kept) > 500:
        _kept.clear()
    _kept[name] = (time.monotonic(), got)
    return got


def look_many(titles: list[str]) -> list[dict | None]:
    if not on() or not titles:
        return [None] * len(titles)
    with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
        return list(pool.map(look, titles[:AT_ONCE])) + [None] * len(titles[AT_ONCE:])


def link(got: dict) -> str:
    return f"[{got['host']}]({got['url'].replace('(', '%28').replace(')', '%29')})"


def short(raw: str, limit: int = 1000) -> str:
    """길면 쉼표에서 자르고, 잘랐다고 말한다 — 빠진 재료를 '없다'로 읽지 않게."""
    return (
        raw
        if len(raw) <= limit
        else raw[:limit].rsplit(",", 1)[0] + " … (길어서 앞부분만 적었어요. 전체는 출처에서 볼 수 있어요)"
    )


def line(title: str | None) -> str | None:
    """'원재료 뭐야?'의 답 — 저장해 둔 것, 없으면 웹 검색. 다른 자료에서 찾지 못했을 때만 부른다."""
    from app.services.commerce import ingredient_saved

    if not (got := ingredient_saved.find(title) or look(title)):
        return None
    when = f", {got['checked']} 확인" if got.get("checked") else ""
    note = f" · 알레르기 표시: {got['allergy'].removesuffix('함유').strip()} 함유" if got.get("allergy") else ""
    return (
        f"웹에서 찾은 '{got['product']}'의 원재료: {short(got['raw'])}{note} (출처: {link(got)}{when}) · "
        "용량이나 만든 때에 따라 다를 수 있어요. 알레르기 표시는 포장에서 꼭 확인해 주세요"
    )
