"""관리자 메뉴 — 전문 영역별 5개 묶음 (2026-11-29 사용자: 'AI추천 운영, 트렌드, B2B 입찰, 폐쇄몰 관리, 셀러 관리로 탭을 묶어서').

페이지마다 손으로 적어 둔 위 탭(nav.tabs-top)을 보낼 때 이 한 곳의 정의로 바꿔 끼운다 (HTML 파일 17개를 고치지 않음).
1단: 영역 5개 · 2단: 그 영역의 화면들 · 3단: 화면 안 메뉴(각 페이지의 기존 '… 메뉴')는 그대로.
"""
from __future__ import annotations

import html as _html
import re

GROUPS: list[tuple[str, str, list[tuple[str, str]]]] = [
    ("ai", "AI추천 운영", [("/admin", "운영 현황"), ("/admin/evidence", "근거"), ("/admin/ai", "AI"), ("/admin/improve", "개선"),
                         ("/admin/measure", "클릭·구매"), ("/admin/cs", "CS")]),
    ("trend", "트렌드", [("/admin/trends", "트렌드 분석"), ("/admin/trend-posts", "트렌드 글")]),
    ("b2b", "B2B 입찰", [("/admin/b2b", "프롬프트 콘솔"), ("/admin/b2b/monitor", "선물 입찰 모니터"), ("/admin/b2b/evidence", "공급사 근거"),
                       ("/admin/b2b/market", "시장가 비교"), ("/admin/b2b/suppliers", "공급 거래처"), ("/admin/b2b/inquiries", "기업 구매 문의"),
                       ("/admin/b2b/pack-vendors", "부자재·포장 업체"),
                       ("/admin/b2b/templates", "제안서 템플릿")]),
    ("mall", "폐쇄몰 관리", [("/admin/b2b/mall", "폐쇄몰"), ("/admin/b2b/settle", "정산")]),
    ("seller", "셀러 관리", [("/admin/seller", "셀러")]),
]

CSS = """<style id="admin-nav">
aside nav.tabs-top{display:grid!important;grid-template-columns:1fr 1fr;gap:6px;margin:0 0 10px}
aside nav.tabs-top a{display:block;text-align:center;padding:8px 6px;margin:0;white-space:nowrap;border-radius:10px;border:1px solid #23364a;color:#c3d1de;text-decoration:none;font-size:13px}
aside nav.tabs-top a:last-child:nth-child(odd){grid-column:1/-1}
aside nav.tabs-top a[aria-current=page]{background:#e8edf2;color:#0f1a24;font-weight:700;border-color:#e8edf2}
aside nav.tabs-sub{margin:0 0 12px;padding:0 0 10px;border-bottom:1px solid #23364a}
aside nav.tabs-sub a{display:block;color:#c3d1de;text-decoration:none;padding:7px 11px;border-radius:10px;margin:2px 0;font-size:14px}
aside nav.tabs-sub a:hover{background:#15283a}
aside nav.tabs-sub a[aria-current=page]{background:#1c3349;color:#fff;font-weight:700}
</style>"""

CUR = ' aria-current="page"'
_TOP = re.compile(r'<nav class="tabs-top"[^>]*>.*?</nav>', re.S)
_B2B = re.compile(r'<nav aria-label="B2B 메뉴">.*?</nav>', re.S)


def group_of(path: str) -> tuple[str, str, list[tuple[str, str]]]:
    path = (path or "/admin").rstrip("/") or "/admin"
    for g in GROUPS:
        if any(path == href for href, _ in g[2]):
            return g
    best = max(((len(href), g) for g in GROUPS for href, _ in g[2] if path.startswith(href + "/")), default=None,
               key=lambda x: x[0])
    return best[1] if best else GROUPS[0]


def render(path: str) -> str:
    path = (path or "/admin").rstrip("/") or "/admin"
    gid, gname, pages = group_of(path)
    top = "".join(f'<a href="{_html.escape(p[0][0])}"{CUR if g == gid else ""}>{_html.escape(name)}</a>'
                  for g, name, p in GROUPS)
    out = f'<nav class="tabs-top" aria-label="관리 영역">{top}</nav>'
    if len(pages) > 1:
        cur = path if any(path == h for h, _ in pages) else max((h for h, _ in pages if path.startswith(h)), key=len, default="")
        sub = "".join(f'<a href="{_html.escape(h)}"{CUR if h == cur else ""}>{_html.escape(n)}</a>' for h, n in pages)
        out += f'<nav class="tabs-sub" aria-label="{_html.escape(gname)} 화면">{sub}</nav>'
    return out


def apply(page: str, path: str) -> str:
    """페이지 HTML 의 위 탭을 5개 영역 메뉴로 바꾼다. 위 탭이 없는 페이지는 그대로."""
    if not _TOP.search(page):
        return page
    page = _TOP.sub(lambda _: render(path), page, count=1)
    page = _B2B.sub("", page, count=1)                     # B2B 화면 목록은 2단 메뉴가 대신한다
    return page.replace("</head>", CSS + "</head>", 1) if "</head>" in page else CSS + page
