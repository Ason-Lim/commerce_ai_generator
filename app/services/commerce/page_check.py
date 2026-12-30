"""웹 검색(AI)이 읽었다고 한 원재료가 그 페이지에 정말 있는지 서버가 직접 열어 대조한다 (2026-12-30).

켜기 전에 실제로 재어 보니 AI가 다른 제품의 페이지를 같은 제품이라고 하거나, 카탈로그의 옆 제품 원재료를 가져왔다. 그래서
- 페이지 제목에 상품의 이름이 있고, 원재료 앞부분이 페이지 글자에 그대로 있을 때만 맞다고 본다. 열지 못하면 버린다.
- 제품이 여럿인 PDF·모음 페이지는 쓰지 않는다. robots.txt 가 막은 곳과 쿠팡은 열지 않는다. 읽은 페이지는 저장하지 않는다.
"""

from __future__ import annotations

import html
import re
import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

AGENT = "trendguide-detail"
TIMEOUT = 5
WITHIN = 8.0  # 옮겨 가기·robots.txt 까지 모두 합친 초
MAX_PAGE = 3 * 1024 * 1024
# 표시 사항 표가 있는 페이지만 — 작은 쇼핑몰이 서너 가지만 적어 둔 글은 빠진 재료가 있었다 (12-30 재기, 초코파이)
_LABEL = re.compile(r"원재료명?\s*(?:및|과|·|/)\s*함량")
MANY = re.compile(r"모음|골라\s*담|택\s*\d|\d+\s*종|옵션|세트|기획전")
# 이름에 더 붙어 있어도 같은 제품인 말 — 포장·보관·판매 문구뿐이다. '초(고추장)'·'우리(쌀)'처럼 여기 없는 말이 남으면 다른 제품으로 본다
_EXTRA = re.compile(
    r"\d+(?:kg|g|ml|l|개입|개|입|봉지|봉|팩|매|장|인분|박스|box)?(?:x\d+)?|"
    r"지퍼백|비닐|봉지|파우치|용기|박스|캔|병|팩|냉동|냉장|상온|실온|택배|대용량|소용량|무료배송|주식회사|식품|유업|제과|상세|상품|제품|구매|쇼핑몰|공식|x"
)
_TITLE = re.compile(
    r"<title[^>]*>(.*?)</title>|<h1[^>]*>(.*?)</h1>|<meta[^>]+og:title[^>]+content=[\"']([^\"']*)|<meta[^>]+content=[\"']([^\"']*)[\"'][^>]+og:title",
    re.I | re.S,
)


def flat(s: str | None) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", html.unescape(s or "").lower())


class _Http:
    """옮겨 간 주소마다 막은 곳인지 보고, 오래 기다리지 않는다."""

    def __init__(self, http, allowed):
        self.http, self.allowed, self.until = http, allowed, time.monotonic() + WITHIN

    def get(self, url, **kw):
        if not self.allowed((urlsplit(url).hostname or "").lower()):
            raise ValueError("blocked host")
        self.in_time()
        r = self.http.get(url, **{**kw, "timeout": TIMEOUT})
        kind = str(r.headers.get("Content-Type") or "text/html").lower()
        if r.status_code == 200 and "html" not in kind and "text/plain" not in kind:
            raise ValueError("not a page")
        return _Timed(r, self)

    def in_time(self) -> None:
        if time.monotonic() > self.until:
            raise TimeoutError


class _Timed:
    """조금씩 오래 오는 페이지도 정한 시간에 그만 받는다."""

    def __init__(self, r, web: _Http):
        self.r, self.web = r, web
        self.status_code, self.headers = r.status_code, r.headers

    def iter_content(self, n: int):
        for chunk in self.r.iter_content(n):
            self.web.in_time()
            yield chunk


def _robots(root: str, web: _Http) -> RobotFileParser:
    from app.services.chat import detail_read

    rules = RobotFileParser()
    try:
        _url, raw = detail_read._fetch(f"{root}/robots.txt", web, 512 * 1024)
        rules.parse(raw.decode("utf-8", "ignore").splitlines())
    except detail_read.ReadError as e:
        rules.parse([] if re.search(r"\(4(?:04|10)\)", str(e)) else ["User-agent: *", "Disallow: /"])
    return rules


def _decode(raw: bytes) -> str:
    m = re.search(rb"charset=[\"']?([\w-]+)", raw[:4000], re.I)
    names = [m[1].decode("ascii", "ignore")] if m else []
    for name in (*names, "utf-8", "cp949"):
        try:
            return raw.decode(name)
        except LookupError, UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")


def read(url: str, allowed, *, http=None) -> tuple[str, str] | None:
    """(제목들, 본문 글자) 또는 None."""
    from app.services.chat import detail_read

    if http is None:
        import requests as http
    web = _Http(http, allowed)
    p = urlsplit(url)
    if p.path.lower().endswith(".pdf"):
        return None
    if not _robots(f"{p.scheme}://{p.netloc}", web).can_fetch(AGENT, url):
        return None
    _url, raw = detail_read._fetch(url, web, MAX_PAGE)
    if raw[:5] == b"%PDF-" or b"<" not in raw[:2000]:
        return None
    page = _decode(raw)
    titles = " / ".join(re.sub(r"<[^>]+>", " ", next(g for g in m if g)) for m in _TITLE.findall(page) if any(m))
    body = re.sub(r"(?is)<(style|noscript)\b.*?</\1>|<!--.*?-->|<[^>]+>", " ", page)  # script 안의 상품 정보는 둔다
    return html.unescape(titles), body


def _same_name(seen: str, words: list[str]) -> bool:
    """페이지에 적힌 이름이 이 상품인가 — 우리 낱말이 모두 있고, 남는 말은 포장·보관 말뿐이어야 한다."""
    left = flat(seen)
    if not all(w in left for w in words[1:] or words):  # 상표는 본문에만 있어도 된다
        return False
    for w in sorted(words, key=len, reverse=True):
        left = left.replace(w, " ")
    return not re.sub(r"\s+", "", _EXTRA.sub(" ", left))


def agrees(url: str, words: list[str], raw: str, allowed, *, http=None) -> str | None:
    """words: 상품 이름의 낱말(맨 앞은 상표). 제목이 그 상품이고 raw 의 앞부분이 본문에 그대로 있나."""
    got = read(url, allowed, http=http)
    if not got or not words:
        return None
    text = html.unescape(got[1])
    cells = [m[1] for m in re.finditer(r"(?:제품명|품명|상품명)\s*[:：]?\s*(\S(?:(?!\s{2})[^\n]){0,60})", text)]
    names = [*re.split(r"\s[/|:ㅣ>-]\s|[|ㅣ]", got[0]), *cells[:6]]
    body = flat(got[0]) + flat(text)
    same = [" ".join(n.split()) for n in names if _same_name(n, words)]
    if MANY.search(got[0]) or not same or not _LABEL.search(text):
        return None
    head = flat(raw)[:25]
    items = [x for x in map(flat, re.split(r"[,(){}\[\]]", raw)) if x]
    there = sum(x in body for x in items) * 10 >= len(items) * 9  # 뒤쪽에 다른 페이지의 재료를 섞지 않았나
    ok = words[0] in body and len(head) >= 2 and head in body and there
    name = re.sub(r"[\[\]*_`<>]", " ", max(same, key=len))
    return " ".join(name.split())[:60] if ok else None
