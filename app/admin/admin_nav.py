"""관리자 메뉴 — 전문 영역별 묶음 (2026-11-29 사용자: 'AI추천 운영, 트렌드, B2B 입찰, 폐쇄몰 관리, 셀러 관리로 탭을 묶어서').

페이지마다 손으로 적어 둔 위 탭(nav.tabs-top)을 보낼 때 이 한 곳의 정의로 바꿔 끼운다 (HTML 파일 17개를 고치지 않음).
1단: 영역 6개(2026-12-29 인스타그램 추가) · 2단: 그 영역의 화면들 · 3단: 화면 안 메뉴(각 페이지의 기존 '… 메뉴')는 그대로.
"""
from __future__ import annotations

import hashlib
import html as _html
import re
from pathlib import Path

_WEB = Path(__file__).resolve().parent / "web"

GROUPS: list[tuple[str, str, list[tuple[str, str]]]] = [
    ("ai", "AI추천 운영", [("/admin", "운영 현황"), ("/admin/evidence", "근거"), ("/admin/ai", "AI"), ("/admin/improve", "개선"),
                         ("/admin/measure", "클릭·구매"), ("/admin/cs", "CS"), ("/admin/recipes", "레시피 모으기")]),
    ("trend", "트렌드", [("/admin/trends", "트렌드 분석"), ("/admin/trend-posts", "트렌드 글")]),
    ("b2b", "B2B 입찰", [("/admin/b2b", "프롬프트 콘솔"), ("/admin/b2b/monitor", "선물 입찰 모니터"), ("/admin/b2b/sellers", "판매자 찾기"),
                       ("/admin/b2b/evidence", "공급사 근거"),
                       ("/admin/b2b/market", "시장가 비교"), ("/admin/b2b/suppliers", "공급 거래처"), ("/admin/b2b/inquiries", "기업 구매 문의"),
                       ("/admin/b2b/pack-vendors", "부자재·포장 업체"),
                       ("/admin/b2b/templates", "제안서 템플릿")]),
    ("mall", "폐쇄몰 관리", [("/admin/b2b/mall", "폐쇄몰"), ("/admin/b2b/settle", "정산")]),
    ("seller", "셀러 관리", [("/admin/customers", "이용 고객"), ("/admin/seller", "입점·상품 검수")]),
    ("insta", "인스타그램", [("/admin/instagram", "인스타그램")]),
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

# 2026-12-01 사용자: 브라우저 탭만 보고 영역을 알 수 있게 — 영역별 탭 아이콘(메인 '식품 AI'는 검정 바탕 꺾은선, frontend/public/favicon.svg).
_R = '<rect width="32" height="32" rx="9" fill="{bg}"/>'
_W = 'fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"'
ICONS: dict[str, str] = {
    # AI추천 운영: 회색 바탕 + 톱니
    "ai": _R.format(bg="#475569") + '<circle cx="16" cy="16" r="4" fill="none" stroke="#fff" stroke-width="2.4"/>'
    '<path d="M16 6 V9 M16 23 V26 M6 16 H9 M23 16 H26 M8.9 8.9 L11 11 M21 21 L23.1 23.1 M8.9 23.1 L11 21 M21 11 L23.1 8.9" '
    'fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/>',
    # 트렌드: 파랑 바탕 + 오르는 막대 3개
    "trend": _R.format(bg="#1d5fa8") + '<rect x="7" y="18" width="4" height="7" rx="1" fill="#fff"/>'
    '<rect x="14" y="13" width="4" height="12" rx="1" fill="#fff"/><rect x="21" y="8" width="4" height="17" rx="1" fill="#fff"/>',
    # B2B 입찰: 주황 바탕 + 입찰 망치
    "b2b": _R.format(bg="#c2410c") + f'<g transform="rotate(-45 16 16)"><rect x="10" y="7" width="12" height="7" rx="1.6" fill="#fff"/>'
    f'<path d="M16 14 V25" {_W}/></g><path d="M7 26 H17" {_W}/>',
    # 폐쇄몰 관리: 보라 바탕 + 선물 상자
    "mall": _R.format(bg="#6d28d9") + f'<rect x="7" y="13" width="18" height="12" rx="1.6" {_W}/><path d="M6 13 H26 M16 13 V25" {_W}/>'
    f'<path d="M16 13 C13 7 9 9 11.5 12 M16 13 C19 7 23 9 20.5 12" {_W}/>',
    # 인스타그램: 자주 바탕 + 사진기
    "insta": _R.format(bg="#8c3f5d") + f'<rect x="7" y="7" width="18" height="18" rx="5.5" {_W}/><circle cx="16" cy="16" r="4.2" {_W}/>'
    '<circle cx="21.2" cy="10.8" r="1.4" fill="#fff"/>',
    # 셀러 관리: 청록 바탕 + 가게(차양)
    "seller": _R.format(bg="#0f766e") + f'<path d="M6 13 L8 7 H24 L26 13 Z" {_W}/>'
    f'<path d="M6 13 Q8.5 16 11 13 Q13.5 16 16 13 Q18.5 16 21 13 Q23.5 16 26 13" {_W}/>'
    f'<path d="M8 15.5 V25 H24 V15.5" {_W}/><path d="M13.5 25 V20 H18.5 V25" {_W}/>',
}


def icon_link(gid: str) -> str:
    """그 영역의 탭 아이콘 <link> (SVG data URI — 파일·경로 추가 없이)."""
    from urllib.parse import quote

    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">{ICONS[gid]}</svg>'
    return f'<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,{quote(svg)}">'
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


def with_icon(page: str, path: str) -> str:
    """2026-12-01 영역별 탭 아이콘 — 페이지에 아이콘이 따로 없을 때만 </head> 앞에 넣는다."""
    if 'rel="icon"' in page or "</head>" not in page:
        return page
    gid = group_of(path)[0]
    return page.replace("</head>", icon_link(gid) + "</head>", 1) if gid in ICONS else page


_STATIC = re.compile(r'(["\'])/admin/static/([\w.]+)\1')


def with_versions(page: str) -> str:
    """공용 CSS·JS 주소에 파일 내용 표시(?v=)를 붙인다 — 파일이 바뀌면 주소도 바뀌어 브라우저가 옛 파일을 다시 쓰지 않는다
    (2026-12-24 새 화면에 옛 CSS 가 섞여 급상승 목록의 글자가 겹쳤다)."""

    def one(m: re.Match) -> str:
        file = _WEB / m[2]
        if not file.is_file():
            return m[0]
        return f"{m[1]}/admin/static/{m[2]}?v={hashlib.sha256(file.read_bytes()).hexdigest()[:10]}{m[1]}"

    return _STATIC.sub(one, page)


def apply(page: str, path: str) -> str:
    """페이지 HTML 의 위 탭을 5개 영역 메뉴로 바꾼다. 위 탭이 없는 페이지는 그대로(탭 아이콘만 넣음)."""
    page = with_versions(with_icon(page, path))
    if not _TOP.search(page):
        return page
    page = _TOP.sub(lambda _: render(path), page, count=1)
    page = _B2B.sub("", page, count=1)                     # B2B 화면 목록은 2단 메뉴가 대신한다
    return page.replace("</head>", CSS + "</head>", 1) if "</head>" in page else CSS + page
