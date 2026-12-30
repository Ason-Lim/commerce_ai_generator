"""상품의 원재료를 웹 검색으로 찾기 (2026-12-30 사용자: '쿠팡 상세페이지가 안된다면 구글이나 검색 엔진으로 읽고 답변할 수 있게 해주세요').

- 순서: 상품명 → 식품안전나라·푸드QR 자료 → 그래도 모를 때만 여기. OpenAI 웹 검색(유료)이라 **기본은 꺼 둔다**: `INGREDIENT_SEARCH=on`.
- 손님 문장은 보내지 않는다. 중량·개수를 뗀 상품 이름만 보낸다.
- 쿠팡 페이지는 검색에서 뺀다(승인 없는 AI 접속 금지). 블로그·동영상·위키도 뺀다.
- 찾은 것은 그 답에만 쓰고 저장하지 않는다. 출처 주소를 늘 함께 보여 준다.
- 검색이 실제로 본 주소가 아니거나 상품 이름이 맞지 않으면 버린다. 그 페이지를 서버가 열어 이름과 원재료를 대조하고(page_check.py) 맞을 때만 쓴다.
- 하루 한도(`INGREDIENT_SEARCH_DAILY`, 기본 30)를 넘으면 찾지 않는다.
"""

from __future__ import annotations

import json
import logging
import os
import re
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
    "한국에서 파는 식품 하나의 포장 '원재료명 및 함량' 표시를 웹에서 찾는다. 제조사 공식 페이지를 먼저, 없으면 원재료명이 글자로 적힌 판매 페이지(이마트 에브리데이, 롯데마트 제타, 홈플러스, 제조사 직영몰 등)를 본다. "
    "여러 페이지의 내용을 섞지 않고 url 한 곳에 적힌 그대로만 쓴다. "
    ""
    "첫 검색 결과에 원재료명이 보이지 않으면 제품 페이지를 열어 보거나 '제품명 원재료명'으로 한 번 더 찾는다. "
    "제품 이름과 제조사가 같으면 same_product 를 true 로 한다. 용량이나 묶음 수만 다른 것도 true. "
    "이름이 비슷한 다른 제품, 맛·종류·보관 방법(냉동과 상온)이 다른 제품이면 false. "
    "제품이 여럿 실린 카탈로그·PDF·모음 페이지는 쓰지 않는다. '상세페이지 참조'처럼 원재료가 아닌 말은 옮기지 않는다. "
    "ingredients 에는 페이지에 적힌 원재료명을 그대로 옮긴다. 짐작해서 채우지 않고, 못 찾으면 빈 문자열로 둔다. "
    "product 와 maker 는 그 페이지에 적힌 제품명과 제조사, url 은 원재료명을 읽은 페이지 주소."
)
_TEXT = {"type": "string"}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["same_product", "product", "maker", "ingredients", "url"],
    "properties": {
        "same_product": {"type": "boolean"},
        "product": _TEXT,
        "maker": _TEXT,
        "ingredients": _TEXT,
        "url": _TEXT,
    },
}
_SIZE = re.compile(r"\d+(?:\.\d+)?\s*(?:kg|g|ml|l|리터|개입|개월|개|팩|봉지|봉|입|박스|세트|인분|%)(?![a-z])", re.I)
_PROMO = re.compile(
    r"로켓\S*?(?=[\]\s)]|$)|무료배송|당일(?:발송|생산|작업)|특가|국내산|국산|선물세트|선물용|대용량|가정용"
)
_NOT_RAW = re.compile(r"해당\s*없음|참조|참고|상세\s*(?:설명|페이지|정보)|표시\s*사항|이미지")
_KEEPING = ("냉동", "냉장", "상온", "실온")
_CORP = re.compile(r"(?:식품|농산|푸드|떡집|떡|제과)$")
_lock = Lock()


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
    return " ".join(re.sub(r"[^\w가-힣]+|(?<!\w)[xX×]\s*\d*(?!\w)", " ", t).split())[:80]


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


def _same(name: str, got: dict) -> bool:
    """상품 이름의 낱말이 찾은 제품 이름·제조사에 대부분 있나. 상표(맨 앞 낱말)는 page_check 가 페이지에서 본다."""
    there = _flat(f"{got.get('product')} {got.get('maker')}")
    if "냉동" in name and re.search("상온|실온", there) or re.search("상온|실온", name) and "냉동" in there:
        return False
    words = _words(name)
    rest = words[1:] or words
    return bool(words) and sum(w in there for w in rest) * 3 >= len(rest) * 2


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


def _read(body: dict, name: str) -> dict | None:
    out = body.get("output") or []
    parts = [c for o in out if o.get("type") == "message" for c in o.get("content") or []]
    seen = {a.get("url") for c in parts for a in c.get("annotations") or []}
    seen |= {
        s.get("url")
        for o in out
        if o.get("type") == "web_search_call"
        for s in (o.get("action") or {}).get("sources") or []
    }
    got = json.loads("".join(c.get("text") or "" for c in parts) or "{}")
    url, raw = str(got.get("url") or ""), " ".join(str(got.get("ingredients") or "").split())
    raw = re.sub(r"[*_`<>|]", " ", raw.replace("[", "(").replace("]", ")")).strip()
    if got.get("same_product") is not True or not _same(name, got) or not _ok_host(_host(url)):
        return None
    if (
        _page(url) not in {_page(u) for u in seen if u}
        or not re.search(r"[가-힣]", raw)
        or re.search(r"https?:", raw)
        or _NOT_RAW.search(raw)
    ):
        return None
    return {"raw": raw[:400], "url": url, "host": _host(url).removeprefix("www."), "product": str(got["product"])[:80]}


def _checked(got: dict | None, name: str, http) -> dict | None:
    from app.services.commerce import page_check

    first, *rest = _words(name)
    seen = got and page_check.agrees(got["url"], [_brand(first), *rest], got["raw"], _ok_host, http=http)
    return dict(got, product=seen) if seen else None  # 용량이 다를 수 있어 페이지에 적힌 이름을 함께 보여 준다


def look(title: str | None, *, post=None, http=None) -> dict | None:
    """{'raw', 'url', 'host', 'product'} 또는 None (꺼짐·한도·못 찾음·같은 제품인지 모름)."""
    key, name = (os.getenv("OPENAI_API_KEY") or "").strip(), clean(title)
    if not on() or not key or len(_flat(name)) < 4 or not _take():
        return None
    from app.services.ai import usage

    model = (os.getenv("INGREDIENT_SEARCH_MODEL") or "gpt-5.4-mini").strip()
    try:
        if post is None:
            import httpx

            post = httpx.post
        r = post(
            URL,
            timeout=TIMEOUT,
            headers={"Authorization": f"Bearer {key}"},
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
                "text": {"format": {"type": "json_schema", "name": "ingredients", "strict": True, "schema": SCHEMA}},
            },
        )
        r.raise_for_status()
        body = r.json()
        u = body.get("usage") or {}
        usage.record("ingredient_search", f"openai:{model}", u.get("input_tokens"), u.get("output_tokens"))
        return _checked(_read(body, name), name, http)
    except Exception as e:  # noqa: BLE001 — 찾지 못한 것으로 답한다. 본문은 기록하지 않는다
        log.warning("ingredient search failed: %s", type(e).__name__)
        return None


def look_many(titles: list[str]) -> list[dict | None]:
    if not on() or not titles:
        return [None] * len(titles)
    with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
        return list(pool.map(look, titles[:AT_ONCE])) + [None] * len(titles[AT_ONCE:])


def link(got: dict) -> str:
    return f"[{got['host']}]({got['url'].replace('(', '%28').replace(')', '%29')})"


def line(title: str | None) -> str | None:
    """'원재료 뭐야?'의 답 — 다른 자료에서 찾지 못했을 때만 부른다."""
    if not (got := look(title)):
        return None
    return (
        f"웹에서 찾은 '{got['product']}'의 원재료: {got['raw']} (출처: {link(got)}) · "
        "AI가 검색해 읽은 것이라 용량이나 만든 때에 따라 다를 수 있어요. 알레르기 표시는 포장에서 꼭 확인해 주세요"
    )
