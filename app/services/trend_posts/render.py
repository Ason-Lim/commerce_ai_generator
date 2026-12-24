"""서버가 그리는 공개 페이지 — 승인된 글만 받는다 (호출하는 쪽이 service.public/published 로 거른다).

* 모든 글 칸은 이스케이프한다.  스크립트·자동 이동·팝업·숨김 링크를 만들지 않는다 — 상품 링크는 고객이 누르는
  /go/t/{글}/{번호} 하나뿐이고 rel="sponsored nofollow" 를 단다.
* 제휴 상품이 있으면 고지(광고 · 쿠팡 파트너스 대가성 문구 · 사이트 운영 문구)를 본문 맨 위, 상품보다 먼저 둔다.
* 가격: 확인 시각이 있고 30일(STALE_DAYS) 안이면 '○월 ○일 확인 가격 · 지금은 다를 수 있어요'와 함께,
  아니면 숫자 없이 '가격은 판매처에서 확인해 주세요' — 그릴 때마다 지금 시각으로 다시 판단한다.
"""
from __future__ import annotations

from datetime import datetime, timezone
from html import escape
import json
import os
import re
from urllib.parse import quote

from app.services.trend_posts import frame, policy
from app.services.trend_posts.model import KST, VALID_IMAGE, Post, PostProduct, kind_products, main_products, parse_time

FONT = "https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable.min.css"   # 앱 index.html 과 같게
CHECK_AT_MALL = "가격은 판매처에서 확인해 주세요"
SITE = "AI 식품 추천"

NAV_ITEMS = (("chat", "대화", "/#"), ("hot", "지금 뜨는 식품", "/#/hot"), ("posts", "트렌드 글", "/trends"))
# 2026-11-22 창 3-B: 모바일 아래 탭 4번째 '내 보관함', PC 는 머리줄 오른쪽 사람 아이콘 (앱 SiteNav 와 같게)
ME_ITEM = ("me", "내 보관함", "/#/me")
_PERSON_SVG = ('<svg width=17 height=17 viewBox="0 0 24 24" fill=none stroke=currentColor stroke-width=2 aria-hidden=true>'
               '<circle cx=12 cy=8 r=5></circle><path d="M20 21a8 8 0 0 0-16 0"></path></svg>')

# 2026-12-23: 색은 앱(frontend/src/index.css)과 같은 값 — 어두운 화면도 같이
# 앱 Brand.tsx 와 같은 로고 · SiteNav 와 같은 아래 탭 아이콘(lucide)
_MARK = ('<svg width=32 height=32 viewBox="0 0 32 32" aria-hidden=true style="flex:none"><rect width=32 height=32 rx=9 fill="var(--ink)"/>'
         '<path d="M7 21.5L13 15.5L17 18.5L24.5 10.5M19.8 10.2H24.8V15.2" fill=none stroke="var(--paper)" stroke-width=2.6 '
         'stroke-linecap=round stroke-linejoin=round /><circle cx=13 cy=15.5 r=2.1 fill="var(--accent)" stroke="var(--paper)" stroke-width=1.2 /></svg>')
_TAB_PATHS = {
    "chat": '<path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z"/>',
    "hot": '<path d="M22 7l-8.5 8.5-5-5L2 17"/><path d="M16 7h6v6"/>',
    "posts": '<path d="M4 22h16a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2H8a2 2 0 0 0-2 2v16a2 2 0 0 1-4 0V11h4"/><path d="M18 14h-8M15 18h-5M10 6h8v4h-8z"/>',
    "me": '<circle cx=12 cy=8 r=5 /><path d="M20 21a8 8 0 0 0-16 0"/>',
}


def _tab_icon(key: str) -> str:
    return ('<svg width=20 height=20 viewBox="0 0 24 24" fill=none stroke=currentColor stroke-width=2 stroke-linecap=round '
            f'stroke-linejoin=round aria-hidden=true>{_TAB_PATHS[key]}</svg>')


CSS = """:root{--paper:#f7f6f2;--bar:rgba(247,246,242,.95);--surface:#fff;--chip:#f0efea;--line:#e6e4dd;--ink:#17181c;--ink2:#4a4d55;--ink3:#8a8d95;--accent:#0f766e;--accent-soft:#dff3ef;--on-accent:#fff;--warn-soft:#fff4dc;--warn-line:#e8c766;color-scheme:light}
@media (prefers-color-scheme:dark){:root{--paper:#121316;--bar:rgba(18,19,22,.95);--surface:#1b1d21;--chip:#24272c;--line:#2b2e34;--ink:#f2f2f0;--ink2:#c3c5cb;--ink3:#8b8f98;--accent:#2dd4bf;--accent-soft:#133430;--on-accent:#08211e;--warn-soft:#2e2611;--warn-line:#5a4a1e;color-scheme:dark}}
body{margin:0;font-family:'Pretendard Variable',Pretendard,system-ui,-apple-system,'Apple SD Gothic Neo',sans-serif;background:var(--paper);color:var(--ink);line-height:1.65;word-break:keep-all;overflow-wrap:anywhere;-webkit-font-smoothing:antialiased}
main{max-width:720px;margin:0 auto;padding:28px 18px 60px}a{color:var(--accent)}nav{font-size:14px;margin-bottom:14px}
h1{font-size:26px;line-height:1.35;letter-spacing:-.02em;margin:6px 0 8px}h2{font-size:20px;letter-spacing:-.01em;margin:36px 0 10px}
.ad{background:var(--warn-soft);border:1px solid var(--warn-line);border-radius:10px;padding:10px 12px;font-size:15px;font-weight:600;margin:0 0 14px}
.meta{color:var(--ink2);font-size:13px}.card{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:8px 0}
.price{font-size:14px;color:var(--ink2)}.muted{color:var(--ink2);font-size:13px}ul{padding-left:20px}
.pcard{display:flex;gap:14px;align-items:flex-start}.thumb{width:84px;height:84px;flex:0 0 84px;border-radius:10px;object-fit:cover;background:var(--chip);border:1px solid var(--line)}
.pcard .info{min-width:0;flex:1}
.hero{margin:10px 0 16px}.hero img{display:block;width:100%;max-height:380px;object-fit:contain;border-radius:12px;background:var(--surface);border:1px solid var(--line)}
.hero figcaption{font-size:12px;color:var(--ink2);margin-top:4px}
.wide main,.wide .top .in{max-width:836px}
.list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin-top:22px}
.list .card{position:relative;display:flex;flex-direction:column;margin:0;padding:0;overflow:hidden;border-radius:18px;transition:border-color .15s}
.list .card:hover,.list .card:focus-within{border-color:var(--ink3)}
.list .lthumb{display:block;width:100%;aspect-ratio:16/10;object-fit:cover;background:var(--chip);border-bottom:1px solid var(--line)}
.list .lproduct{object-fit:contain;background:#fff}
.list .lnone{display:flex;align-items:center;justify-content:center;padding:0 20px;box-sizing:border-box;font-size:26px;font-weight:700;letter-spacing:-.02em;text-align:center;color:var(--accent);background:var(--accent-soft)}
.list .ltext{min-width:0;flex:1;display:flex;flex-direction:column;padding:16px}
.list .lmeta{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px}
.list .times{font-size:13px;font-weight:600;color:var(--accent);background:var(--accent-soft);border-radius:999px;padding:3px 10px}
.list a.t::after{content:"";position:absolute;inset:0}
.list .lsum{margin:6px 0 12px;font-size:15px;color:var(--ink2);line-height:1.6;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.list .lfoot{margin-top:auto;padding-top:12px;border-top:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;gap:10px}
.list .lfoot .tags{margin:0;position:relative;z-index:1}.list .read{margin-left:auto;font-size:14px;font-weight:600;white-space:nowrap}
.back{display:inline-block;border:1px solid var(--line);background:var(--surface);border-radius:999px;padding:6px 14px;font-size:14px;color:var(--ink2);text-decoration:none}
.sumh{margin:18px 0 0;padding:14px 18px 0;background:var(--chip);border-radius:16px 16px 0 0;font-weight:700}
.sum{background:var(--chip);border-radius:0 0 16px 16px;padding:6px 18px 14px 36px;margin:0 0 18px}
.intro{line-height:1.75;margin:10px 0}
.tags{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0 10px}.tags a{font-size:13px;color:var(--accent);background:var(--accent-soft);border-radius:999px;padding:3px 10px;text-decoration:none}
.ask{margin-top:28px;border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:var(--surface)}.ask h3{margin:0 0 8px}
.askchips{display:flex;flex-wrap:wrap;gap:8px}.askchip{border:1px solid var(--line);border-radius:999px;padding:6px 12px;font-size:14px;text-decoration:none;color:var(--ink);background:var(--chip)}
.hotcta{display:flex;align-items:center;gap:10px;margin-top:12px;padding:14px 16px;border-radius:16px;background:var(--accent-soft);
 color:var(--accent);text-decoration:none}.hotcta b{flex:1;font-size:15.5px}.hotk{font-size:13px;font-weight:600}
.hotcta .hotgo{font-size:20px;font-weight:700}.hotcta:hover{filter:brightness(.97)}
.askform{display:flex;gap:8px;margin-top:10px;align-items:flex-end}
.askform textarea{flex:1;min-width:0;min-height:44px;max-height:160px;box-sizing:border-box;border:1px solid var(--line);border-radius:12px;padding:11px 12px;font:inherit;line-height:1.4;resize:vertical;background:var(--surface)}
.askform .go{margin-top:0;height:44px;padding:0 16px;flex-shrink:0;display:inline-flex;align-items:center;border:0;cursor:pointer}
.fig{margin:12px 0}.fig img{width:100%;max-width:640px;height:auto;border-radius:12px;display:block}
.fig figcaption{font-size:12.5px;margin-top:4px}
h3{font-size:15px;margin:16px 0 4px;color:var(--ink2)}.tbl{overflow-x:auto}
table.pt{border-collapse:collapse;width:100%;font-size:14px;background:var(--surface)}
table.pt th,table.pt td{border-bottom:1px solid var(--line);padding:8px 6px;text-align:left;vertical-align:top}
table.pt .tthumb{flex:0 0 48px;width:48px;height:48px;border-radius:8px;object-fit:cover;border:1px solid var(--line)}
table.pt .tc{display:flex;gap:10px;align-items:flex-start}table.pt .tx{min-width:0;flex:1;line-height:1.45}
table.pt th{font-size:13px;color:var(--ink2);font-weight:600}table.pt .go{margin-top:0;padding:5px 10px;font-size:13px;white-space:nowrap}
table.pt td.price{min-width:110px}table.pt td.price .unit{white-space:nowrap}table.pt td[data-k="중량·수량"]{min-width:72px}
table.pt td.t{min-width:200px}table.pt td[data-k="배송 표시"]{min-width:140px;max-width:230px}
table.pt td[data-k="배송 표시"] .unit{display:block;white-space:normal;line-height:1.4;margin-top:2px}
table.pt .pos{font-weight:400;color:var(--accent);font-size:12.5px}
.spark{margin:6px 0 10px}.spark svg{max-width:100%;height:auto;background:var(--chip);border-radius:8px}.spark figcaption{font-size:12.5px;color:var(--ink2)}
details.notes{margin:18px 0;border-top:1px solid var(--line);padding-top:8px}details.notes summary{cursor:pointer;color:var(--ink2);font-weight:600}
@media (max-width:639px){table.pt{background:none}table.pt thead{display:none}table.pt,table.pt tbody,table.pt tr,table.pt td{display:block;width:auto}
 table.pt tr{background:var(--surface);border:1px solid var(--line);border-radius:12px;margin:8px 0;padding:8px 10px;overflow:hidden}
 table.pt td{border:0;padding:2px 0}table.pt td.n{display:none}table.pt td.t{font-weight:600;margin-bottom:4px}
 table.pt td[data-k]::before{content:attr(data-k) " · ";color:var(--ink2);font-size:13px}table.pt td.g{margin-top:6px}}
.go{display:inline-block;margin-top:6px;padding:8px 14px;border-radius:999px;font-weight:600;background:var(--accent);color:var(--on-accent);text-decoration:none;font-size:14px}
.fb{margin-top:28px;padding:14px 16px;border:1px solid var(--line);border-radius:12px;background:var(--surface)}.fb h2{margin:0 0 8px;font-size:17px}
.fbrow{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:6px 0}.fb [hidden]{display:none}.fbrow .muted{width:100%;font-size:13px}
.fb button{font:inherit;font-size:14px;padding:6px 12px;border-radius:999px;border:1px solid var(--line);background:var(--surface);color:var(--ink);cursor:pointer}
.fb button[aria-pressed=true]{background:var(--accent-soft);color:var(--accent);border-color:var(--accent)}.fbnote{font-size:12px;margin:8px 0 0}.fbmsg{margin:6px 0 0;font-size:13px}
small.unit{color:var(--ink2);font-size:12px}
.list a.t{font-size:17px;font-weight:700;text-decoration:none;color:var(--ink)}
.top{position:sticky;top:0;z-index:5;background:var(--bar);border-bottom:1px solid var(--line)}
.top .in{max-width:720px;margin:0 auto;display:flex;align-items:center;justify-content:space-between;gap:12px;height:64px;padding:0 18px}
.logo{display:flex;align-items:center;gap:10px;font-weight:800;font-size:22px;line-height:1;letter-spacing:-.045em;color:var(--ink);text-decoration:none}.logo i{font-style:normal;color:var(--accent)}
.menu{display:flex;align-self:stretch;gap:4px;margin:0}.menu a{display:flex;align-items:center;padding:0 12px;border:solid transparent;border-width:2px 0;color:var(--ink2);text-decoration:none;font-size:14px}
.menu a[aria-current=page]{color:var(--accent);border-bottom-color:var(--accent);font-weight:600}
.foot{margin-top:40px;padding-top:12px;border-top:1px solid var(--line);font-size:12px}.foot a{color:var(--ink2)}
.tabbar{display:none}.right{display:flex;align-items:center;gap:6px}.me{display:flex;padding:7px;border-radius:8px;color:var(--ink2)}
@media (max-width:639px){.list{grid-template-columns:minmax(0,1fr)}.menu{display:none}.me{display:none}main{padding-bottom:96px}
 .tabbar{display:flex;margin:0;position:fixed;left:0;right:0;bottom:0;height:60px;padding-bottom:env(safe-area-inset-bottom);background:var(--bar);border-top:1px solid var(--line);z-index:5}
 .tabbar a{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;font-size:11px;color:var(--ink2);text-decoration:none}
 .tabbar a[aria-current=page]{color:var(--accent);font-weight:700}}"""


def _kst(v, with_time: bool = False) -> str:
    t = parse_time(v)
    if t is None:
        return ""
    t = t.astimezone(KST)
    return f"{t.year}년 {t.month}월 {t.day}일" + (f" {t.hour}시" if with_time else "")


def _md_hm(v) -> str | None:
    """'12/3 17시' — 배송비 확인 시각 (표 칸용)."""
    t = parse_time(v)
    if t is None:
        return None
    t = t.astimezone(KST)
    return f"{t.month}/{t.day} {t.hour}시"


def price_line(p: PostProduct, now: datetime | None = None) -> str:
    if p.price_krw is None or policy.is_stale(p.price_checked_at, now):
        return CHECK_AT_MALL
    return f"{p.price_krw:,}원 · {_kst(p.price_checked_at, True)} 확인 가격 · 지금은 다를 수 있어요"


def price_short(p: PostProduct, now: datetime | None = None) -> str:
    """보고서형 상품 표의 가격 칸 — '지금은 다를 수 있어요'는 표 아래 가격 참고 한 줄에 한 번만."""
    if p.price_krw is None or policy.is_stale(p.price_checked_at, now):
        return CHECK_AT_MALL
    t = parse_time(p.price_checked_at).astimezone(KST)
    return f"{p.price_krw:,}원 ({t.month}/{t.day} {t.hour}시 확인)"


def per_100g_of(p: PostProduct, now: datetime | None = None) -> str | None:
    """100g당 값 — 가격 칸에 가격을 그릴 때만 (오래된 가격이면 계산도 안 함)."""
    if p.price_krw is None or policy.is_stale(p.price_checked_at, now):
        return None
    return frame.per_100g(p.title, p.price_krw)


def post_url(post: Post) -> str:
    return "/trends/" + quote(post.id)


def _menu(current: str, cls: str) -> str:
    items = NAV_ITEMS + ((ME_ITEM,) if cls == "tabbar" else ())
    return (f'<nav class={cls} aria-label="주요 메뉴">'
            + "".join(f'<a href="{href}"' + (' aria-current=page' if key == current else "") + f">{_tab_icon(key) if cls == 'tabbar' else ''}{label}</a>"
                      for key, label, href in items) + "</nav>")


def site_url() -> str:
    """검색엔진에 알려 줄 사이트 주소 (canonical·sitemap·구조화 데이터). .env SITE_URL 로 바꾼다."""
    return (os.environ.get("SITE_URL") or "https://app.trendguide.kr").rstrip("/")


# 2026-11-23: 개인정보처리방침은 앱 한 곳(/#/privacy)으로 — 서버가 그리는 글 화면도 같은 링크
_FOOT = '<footer class=foot><a href="/#/privacy">개인정보처리방침</a></footer>'


def _page(title: str, body: str, description: str = "", current: str = "posts", head: str = "", wide: bool = False) -> str:
    """앱(대화·지금 뜨는 식품)과 같은 공통 머리줄 — 로고는 본문 왼쪽 끝, 메뉴는 오른쪽 (2026-11-18 헤더 B안),
    모바일은 아래 탭. head: canonical·구조화 데이터 같은 <head> 추가분."""
    top = (f'<header class=top><div class=in><a class=logo href="/#" aria-label="trendguide — {SITE} 처음 화면">{_MARK}<span>trend<i>guide</i></span></a>'
           f'<span class=right>{_menu(current, "menu")}<a class=me href="/#/me" aria-label="내 보관함">{_PERSON_SVG}</a></span>'
           '</div></header>')
    return (f"<!doctype html><html lang=ko><head><meta charset=utf-8>"
            f"<meta name=viewport content=\"width=device-width,initial-scale=1\">"
            f"<title>{escape(title)} | {SITE}</title>"
            + (f"<meta name=description content=\"{escape(description)}\">" if description else "")
            + head
            + f'<link rel=stylesheet href="{FONT}">'
            + f"<style>{CSS}</style></head><body{' class=wide' if wide else ''}>{top}<main>{body}{_FOOT}</main>{_menu(current, 'tabbar')}</body></html>")


def _canonical(path: str) -> str:
    return f'<link rel=canonical href="{escape(site_url() + path)}">'


def article_ld(post: Post) -> dict:
    """schema.org Article (2026-11-18) — 검색엔진용. 상품 이미지는 판매처 것이라 넣지 않는다."""
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": post.title[:110],
          "inLanguage": "ko-KR", "mainEntityOfPage": site_url() + post_url(post),
          "author": {"@type": "Organization", "name": SITE, "url": site_url() + "/"},
          "publisher": {"@type": "Organization", "name": SITE, "url": site_url() + "/"},
          "about": post.topic}
    if post.summary:
        ld["description"] = post.summary
    if post.approved_at:
        ld["datePublished"] = post.approved_at
    if post.updated_at:
        ld["dateModified"] = post.updated_at
    if post.tags:
        ld["keywords"] = ", ".join(post.tags)
    return ld


def _ld_script(data: dict) -> str:
    # </script> 가 글 안에 있어도 태그가 끊기지 않게 '<' 를 이스케이프
    return ('<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
            + "</script>")


def sitemap_xml(posts: list[Post]) -> str:
    """/sitemap.xml — 첫 화면·트렌드 글 목록·게시된 글. 앱의 # 주소(지금 뜨는 식품)는 검색엔진이 따로 읽지 않아 뺀다."""
    base = site_url()
    rows = [("/", None), ("/trends", posts[0].approved_at if posts else None)]
    rows += [(post_url(p), p.updated_at or p.approved_at) for p in posts]
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path, mod in rows:
        when = parse_time(mod)
        out.append(f"<url><loc>{escape(base + path)}</loc>"
                   + (f"<lastmod>{when.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}</lastmod>" if when else "")
                   + "</url>")
    out.append("</urlset>")
    return "\n".join(out)


def robots_txt() -> str:
    return ("User-agent: *\nDisallow: /admin\nDisallow: /b2b\nDisallow: /api/\nDisallow: /corp/\nDisallow: /biz/\nDisallow: /seller\nDisallow: /trends/*/go/\n"
            f"Sitemap: {site_url()}/sitemap.xml\n")


def card(post: Post) -> dict:
    """앱 화면(첫 화면 '오늘의 트렌드', 지금 뜨는 식품)이 쓰는 글 요약."""
    return {"id": post.id, "title": post.title, "summary": post.summary, "topic": post.topic,
            "approved_at": post.approved_at, "url": post_url(post)}


def image_url(file: str) -> str:
    return "/trends/img/" + quote(file)


def cover(post: Post) -> dict | None:
    """대표 그림 (2026-11-20) — 보류 글: 저장된 AI 그림만 (상품 사진은 구매를 이끌어 쓰지 않음).
    구매 글: 상품 비교의 첫 사진(쿠팡 https 주소만). {'src', 'caption', 'kind'} 또는 None."""
    if post.conclusion == "hold":
        if post.cover:
            return {"src": image_url(post.cover.file), "caption": post.cover.caption, "kind": "ai"}
        return None
    from app.services.commerce import recalls
    from app.services.cs import blocked as cs_blocked

    for n, p in enumerate(post.products, start=1):
        if p.pairing:      # 2026-12-08: 대표 사진은 본 상품만 (다른 종류·함께 볼 재료 사진으로 대신하지 않음)
            continue
        if p.image_url and policy.coupang_image(p.image_url) and not cs_blocked.is_blocked({"url": p.url}) and not recalls.find(p.title):
            return {"src": p.image_url, "kind": "product",
                    "caption": f"쿠팡 상품 사진 · 아래 상품 목록 {n}번 (판매처 이미지)"}
    return None


def post_page(post: Post, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    e = escape
    parts = ['<nav><a class=back href="/trends">← 트렌드 글 목록</a></nav><article>']
    hold = post.conclusion == "hold"              # 2026-11-20 구매 보류 결론 — 상품 링크·고지·가격 문구 없음
    if post.disclosure and post.products and not hold:
        parts.append(f'<p class=ad role=note>{e(post.disclosure)}</p>')
    parts.append(f"<h1>{e(post.title)}</h1>")
    parts.append(f'<p class=meta>게시 {e(_kst(post.approved_at))}'
                 + (f" · 데이터 {e(_kst(post.data_until))} 기준" if post.data_until else "")   # 12-03 '…까지'가 어색하다는 의견
                 # 2026-11-26 AI 기본법 — 긴 문구 대신 고지 화면 링크(운영정책처럼)
                 + ' · <a href="/#/ai-notice">AI 기본법에 따른 고지</a></p>')
    if post.tags:                                # 2026-12-04 해시태그 — 누르면 같은 태그 글 목록
        parts.append(tags_html(post.tags))
    hero = None if post.figures else cover(post)   # 2026-12-03 본문 사진이 있는 글은 상품 사진을 맨 위에 두지 않는다
    if hero:
        ref = " referrerpolicy=no-referrer" if hero["kind"] == "product" else ""
        parts.append(f'<figure class=hero><img src="{e(hero["src"])}" alt="{e(post.topic)} 관련 그림" loading=lazy{ref}>'
                     f'<figcaption>{e(hero["caption"])}</figcaption></figure>')
    if post.format == "report":                  # 2026-11-21 보고서형 report v1.0
        parts += _report_body(post, now)
        parts.append("</article>")
        return _page(post.title, "".join(parts), post.summary,
                     head=_canonical(post_url(post)) + _ld_script(article_ld(post)))
    if post.summary:
        parts.append(f"<p>{e(post.summary)}</p>")
    framed = bool(post.question or post.answer)      # 2026-11-20 프레임 0.4 글 (예전 글은 아래 예전 순서)
    if framed:
        parts.append("<h2>먼저 답부터</h2>")
        if post.question:
            parts.append(f"<p><b>{e(post.question)}</b></p>")
        if post.answer:
            parts.append("<p>" + " ".join(e(a) for a in post.answer) + "</p>")
        if post.experience == "data":
            parts.append(f"<p class=muted>{e(frame.experience_line(post.topic, 'site', hold))}</p>")
    if post.why:
        parts.append("<h2>왜 뜨고 있을까</h2><ul>" + "".join(f"<li>{e(w)}</li>" for w in post.why) + "</ul>")
    for sec in post.sections if framed else []:
        if sec.items:
            parts.append(f"<h2>{e(sec.heading)}</h2><ul>" + "".join(f"<li>{e(x)}</li>" for x in sec.items) + "</ul>")
    if framed and post.criteria:
        parts.append(("<h2>필요해지면 볼 기준</h2><ol>" if hold else "<h2>고르기 전에 볼 것</h2><ol>") + "".join(f"<li>{e(c)}</li>" for c in post.criteria) + "</ol>")
    if framed and post.products and post.constraints and not hold:
        parts.append("<h2>구매 전에 알아 둘 것</h2><ul>" + "".join(f"<li>{e(c)}</li>" for c in post.constraints)
                     + "</ul>")

    def recipe_html():
        if not post.recipe:
            return
        r = post.recipe
        src = (f'<a href="{e(r.source_url)}" rel="nofollow noopener" target=_blank>{e(r.source_label)}</a>'
               if r.source_url else e(r.source_label))
        parts.append(f"<h2>레시피 요약 — {e(r.name)}</h2>")
        if r.ingredients:
            parts.append("<p>재료: " + e(", ".join(r.ingredients)) + "</p>")
        if r.step_count:
            parts.append(f"<p class=muted>조리 {r.step_count}단계 — 자세한 순서는 원문에서 확인해 주세요.</p>")
        parts.append(f"<p class=muted>출처: {src} · {e(r.note)}</p>")

    if not framed:
        recipe_html()
    if hold:
        from app.services.trend_posts import templates
        parts.append(f"<h2>결론</h2><p>{e(templates.HOLD_LINE['site'])}</p>")
    if post.products and not hold:
        parts.append("<h2>상품 비교</h2>" if framed else "<h2>재료·상품</h2>")
        if framed and post.checklist:
            parts.append(f"<p class=muted>{e(post.checklist)}</p>")
        from app.services.commerce import recalls
        from app.services.cs import blocked as cs_blocked

        for n, p in enumerate(post.products, start=1):
            # 2026-11-23 ③-2 식품 안전 신고 · 2026-12-23 회수·판매중지 제품과 같은 이름 — 표시에서만 뺌(번호는 그대로)
            if cs_blocked.is_blocked({"url": p.url}) or recalls.find(p.title):
                parts.append(f'<div class="card pcard"><div class=info><div class=muted>{n}번 상품은 {e(cs_blocked.HIDDEN_NOTE)}'
                             '</div></div></div>')
                continue
            badge = " · " + frame.delivery_label(p.title, p.rocket)[0] if frame.delivery_kind(p.title, p.rocket) else ""
            img = (f'<img class=thumb src="{e(p.image_url)}" alt="" loading=lazy referrerpolicy=no-referrer '
                   f'width=84 height=84>' if p.image_url and policy.coupang_image(p.image_url) else "")
            facts = ("<ul class=muted style=\"margin:4px 0\">" + "".join(f"<li>{e(f)}</li>" for f in p.facts) + "</ul>"
                     if framed and p.facts else "")
            parts.append(f'<div class="card pcard">{img}<div class=info><div>{e(p.title)}</div>'
                         f'<div class=price>{e(p.platform)}{badge} · {e(price_line(p, now))}</div>{facts}'
                         f'<a class=go href="{post_url(post)}/go/{n}" rel="sponsored nofollow noopener" '
                         f'target=_blank>판매처에서 보기</a></div></div>')
    if framed:
        recipe_html()
    if post.products and not hold:
        parts.append(f"<h2>가격 참고</h2><p class=muted>{e(post.price_note)}</p>")
    if post.sources:
        parts.append(f"<h2>확인한 곳</h2>{sources_html(post)}")
    parts.append(feedback_block(post))
    parts.append(ask_block(post))
    parts.append("</article>")
    return _page(post.title, "".join(parts), post.summary,
                 head=_canonical(post_url(post)) + _ld_script(article_ld(post)))


def feedback_block(post: Post) -> str:
    """글 끝 피드백 (2026-11-21, 설계 §3) — 게시 글에만. 공개 집계는 보여 주지 않는다. 이름 있는 버튼만."""
    from app.services.trend_posts import feedback as fb

    if post.status != "approved":
        return ""
    e = escape
    # 2026-11-22 사용자 결정: 왼쪽 나쁨 → 오른쪽 좋음 (저장 값·집계 순서는 그대로)
    icons = {"bad": "🙁", "ok": "😐", "good": "🙂"}
    rate = "".join(f'<button type=button class=fbr data-r="{k}" aria-pressed=false>{icons[k]} {e(fb.RATINGS[k])}</button>'
                   for k in ("bad", "ok", "good"))
    neg = "".join(f'<button type=button class=fbc data-c="{k}" aria-pressed=false>{e(v)}</button>' for k, v in fb.NEG_REASONS.items())
    pos = "".join(f'<button type=button class=fbc data-c="{k}" aria-pressed=false>{e(v)}</button>' for k, v in fb.POS_REASONS.items())
    url = "/api/trends/posts/" + quote(post.id) + "/feedback"
    return (f'<section class=fb id=fb data-url="{e(url)}" aria-label="이 글에 대한 의견">'
            f'<h2>이 글이 도움이 됐나요?</h2><div class=fbrow role=group aria-label="평가">{rate}</div>'
            f'<div class="fbrow fbchips" data-for=neg hidden><span class=muted>어떤 점이 아쉬웠나요? (여러 개 골라도 돼요)</span>{neg}</div>'
            f'<div class="fbrow fbchips" data-for=pos hidden><span class=muted>좋았던 점을 골라 주세요 (선택)</span>{pos}</div>'
            '<p class=fbmsg role=status aria-live=polite></p>'
            '<p class="muted fbnote">이름이나 연락처는 입력받지 않습니다. 중복 평가 방지를 위한 무작위 식별자와 평가 내용을 저장합니다.</p>'
            "</section>" + FEEDBACK_JS)


FEEDBACK_JS = """<script>(function(){var b=document.getElementById('fb');if(!b)return;var url=b.dataset.url,r=null,c=[];
function sync(){b.querySelectorAll('.fbr').forEach(function(x){x.setAttribute('aria-pressed',x.dataset.r===r)});
b.querySelectorAll('.fbchips').forEach(function(x){x.hidden=!r||(x.dataset.for==='pos')!==(r==='good')});
b.querySelectorAll('.fbc').forEach(function(x){x.setAttribute('aria-pressed',c.indexOf(x.dataset.c)>=0)})}
function send(){var m=b.querySelector('.fbmsg');fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},credentials:'same-origin',
body:JSON.stringify({rating:r,reasons:c})}).then(function(x){m.textContent=x.ok?'의견 고마워요. 다시 눌러 바꿀 수 있어요.':(x.status===429?'잠시 뒤에 다시 눌러 주세요.':'저장하지 못했어요.')})
.catch(function(){m.textContent='저장하지 못했어요.'})}
b.addEventListener('click',function(e){var t=e.target.closest('button');if(!t)return;
if(t.dataset.r){if(t.dataset.r!==r)c=[];r=t.dataset.r}else if(t.dataset.c){var i=c.indexOf(t.dataset.c);if(i>=0)c.splice(i,1);else c.push(t.dataset.c)}
sync();send()})})();</script>"""


_URL = re.compile(r"\(출처:\s*(https?://[^\s)]+)\)")


def _ul(lines: list[str], tag: str = "ul", cls: str = "") -> str:
    return (f"<{tag}{(' class=' + cls) if cls else ''}>" + "".join(f"<li>{escape(x)}</li>" for x in lines)
            + f"</{tag}>")


def _event_li(line: str) -> str:
    m = _URL.search(line)
    if not m:
        return f"<li>{escape(line)}</li>"
    text = line[:m.start()].rstrip()
    return f'<li>{escape(text)} (<a href="{escape(m.group(1))}" rel="nofollow noopener" target=_blank>출처</a>)</li>'


_MDLINK = re.compile(r"\[([^\]\n]{1,60})\]\((https://[^\s()<>\"']{1,300})\)")


def linkify(text: str) -> str:
    """2026-12-03 도입·만드는 법 문장의 '[레이디경향 보도](https://…)' 만 링크로 (https 만, 나머지는 그대로 escape)."""
    out, last = [], 0
    for m in _MDLINK.finditer(text or ""):
        out.append(escape(text[last:m.start()]))
        out.append(f'<a href="{escape(m.group(2))}" rel="nofollow noopener" target=_blank>{escape(m.group(1))}</a>')
        last = m.end()
    out.append(escape((text or "")[last:]))
    return "".join(out)


# 2026-12-03 사용자: 검색·순위·블로그·유튜브 자료 목록은 우리 핵심 데이터라 하나하나 밝히지 않는다 — 한 줄로 묶고,
# 글 내용의 근거가 된 외부 자료(위키백과·보도 등)와 검색량 그래프 출처(네이버 데이터랩)만 남긴다.
_DATA_LABELS = ("네이버 데이터랩", "네이버 식품 검색어 순위", "네이버 블로그 검색", "유튜브 영상", "구글 트렌드", "네이버 쇼핑")
DATA_LINE = "네이버 데이터랩"   # 12-03 사용자: 분석 방식은 밝히지 않고 이름만


def sources_html(post: Post) -> str:
    refs = [x for x in post.sources if not x.label.startswith(_DATA_LABELS)]
    lis = [f"<li>{escape(DATA_LINE)}</li>"] if len(refs) < len(post.sources) else []   # 12-03 사용자: 링크 없이 이름만
    for x in refs:
        lis.append(f'<li><a href="{escape(x.url)}" rel="nofollow noopener" target=_blank>{escape(x.label)}</a></li>'
                   if x.url and x.url.startswith(("https://", "http://")) else f"<li>{escape(x.label)}</li>")
    return "<ul class=muted>" + "".join(lis) + "</ul>" if lis else ""


def default_asks(topic: str) -> list[str]:
    return [f"요즘 {topic} 왜 유행해?", f"{topic} 어떻게 먹으면 맛있어?", f"{topic} 고를 때 뭘 봐야 해?"]


def ask_block(post: Post) -> str:
    """2026-12-03 '이 주제 더 물어보기' — 질문 칩(누르면 대화 화면에서 바로 물어봄) + 직접 묻기 칸."""
    e = escape
    asks = [a for a in (post.asks or default_asks(post.topic)) if a.strip()][:4]
    chips = "".join(f'<a class=askchip href="/?ask={quote(a[:80])}&amp;send=1">{e(a)}</a>' for a in asks)
    return ('<section class=ask><h3>이 주제 더 물어보기</h3>'
            f'<div class=askchips>{chips}</div>'
            '<form class=askform method=get action="/"><input type=hidden name=send value=1>'
            f'<textarea name=ask rows=1 maxlength=80 required aria-label="AI 식품 추천에 물어볼 질문" '
            f'placeholder="{e(post.topic)}에 대해 궁금한 것을 적어 주세요"></textarea>'
            '<button class=go type=submit>물어보기</button></form>'
            '</section><a class=hotcta href="/#/hot"><span class=hotk>🔥 지금 뜨는 식품</span>'
            '<b>오늘 검색이 늘어난 식품 전체 보기</b><span class=hotgo aria-hidden=true>→</span></a>')


def figure_html(f) -> str:
    """본문 사진 — 저작자·라이선스·원본 링크를 사진 바로 아래에 (CC BY·BY-SA 표시 조건)."""
    e = escape
    if not VALID_IMAGE.match(f.file or ""):
        return ""
    lic = (f'<a href="{e(f.license_url)}" rel="license noopener nofollow" target=_blank>{e(f.license)}</a>'
           if f.license_url.startswith("https://") else e(f.license))
    src = (f' · <a href="{e(f.source_url)}" rel="noopener nofollow" target=_blank>원본</a>'
           if f.source_url.startswith("https://") else "")
    cap = (e(f.caption) + " · ") if f.caption else ""
    return (f'<figure class=fig><img src="{e(image_url(f.file))}" alt="{e(f.alt)}" loading=lazy>'
            f"<figcaption class=muted>{cap}사진: {e(f.author)} ({lic}){src}</figcaption></figure>")


def product_notes(products: list[PostProduct], now: datetime | None = None) -> list[list[str]]:
    """2026-12-01 상품마다 '이 상품은' — 계산되는 사실만, 평가어 없음([가성비 1위] 같은 말 쓰지 않음).
    100g당 가장 낮음(살아 있는 가격 2개 이상일 때) · 가장 작은/큰 구성(총중량 2개 이상 다를 때) · N개 묶음."""
    totals = [frame.grams_total(p.title) for p in products]
    per = [(p.price_krw * 100 / g) if g and p.price_krw and not policy.is_stale(p.price_checked_at, now) else None
           for p, g in zip(products, totals)]
    out: list[list[str]] = [[] for _ in products]
    known = [x for x in per if x]
    if len(known) >= 2:
        out[per.index(min(known))].append("100g당 가장 낮음 (가격 확인 시각 기준)")
    sizes = [t for t in totals if t]
    if len(set(sizes)) >= 2:
        out[totals.index(min(sizes))].append(f"가장 작은 구성 (총 {frame._fmt_g(min(sizes))})")
        out[totals.index(max(sizes))].append(f"가장 큰 구성 (총 {frame._fmt_g(max(sizes))})")
    for i, p in enumerate(products):
        wc = frame.weight_count(p.title)
        if wc["basis"] in ("option", "times") and (wc["count"] or 1) > 1:
            out[i].append(f"{wc['count']}개 묶음 구성")
    return out


def without_other_kind(post: Post) -> Post:
    """2026-12-24: 이미 저장된 글의 '두 상품의 차이'·'상품명에 적힌 양'이 다른 종류(머랭롤 글의 머랭쿠키) 것이면 화면에서 뺀다.
    저장 자료는 그대로 두고, 양은 본 상품에 적힌 것이 있을 때만 다시 적는다."""
    from app.services.trend_posts import report

    alts = report._alts(post.products)
    if not alts:
        return post
    heads = [p.title[:12] for p in alts]
    wrong = ("상품명에 적힌 양", "이번에 찾은 상품")
    criteria = [c for c in post.criteria if not c.startswith(wrong)]
    if len(criteria) < len(post.criteria) and (fact := report.amount_fact(kind_products(post.products))):
        criteria.append(fact)
    return post.model_copy(update={
        "criteria": criteria,
        "sections": [s for s in post.sections if not any(h in x for x in s.items for h in heads)]})


def _template_sections(post: Post) -> list[tuple[str, list[str]]]:
    """저장된 글 틀 절. 12-01 전에 만든 보고서형 글은 절이 저장돼 있지 않아 지금 상품으로 그때그때 만든다."""
    if post.sections:
        return [(s.heading, list(s.items)) for s in post.sections if s.items]
    if not post.template or post.template == "01":
        return []
    from app.services.trend_posts import templates
    try:
        return [(h, ls) for h, ls in templates.sections(post.template, post.topic, post.topic_kind or "general",
                                                        [{"title": p.title, "rocket": p.rocket}
                                                         for p in kind_products(post.products)],
                                                        post.recipe, "site") if ls]
    except Exception:  # noqa: BLE001 — 절을 못 만들면 본문은 그대로
        return []


# 2026-12-01 글 유형별 본문 순서 (claude/trend_post_types_design_2026-12-01.md 4단계). 번호(①②③…)는 나온 순서대로.
_ORDER = {
    "compare": ("sections", "products", "criteria", "data", "recipe"),     # 비교표·차이가 먼저, 변화는 뒤에 짧게
    "choose": ("brief", "criteria", "products", "data", "recipe"),         # 2026-12-08: 핵심 변화 → 선택지 구분 → 상품 → 데이터(접힘)
    "scope": ("data", "products", "criteria", "recipe"),                   # 확인된 것/안 된 것이 중심 — 짧게
    # 2026-12-03 구매 상황 유형 — 구매 질문에 답하는 절이 먼저, 트렌드(변화)는 뒤에 짧게
    "size": ("purpose", "products", "criteria", "data", "recipe"),
    "gift": ("purpose", "products", "criteria", "data", "recipe"),
    "scene": ("purpose", "recipe", "products", "criteria", "data"),
}
# 2026-12-08 사용자 결정(기본 순서): 어떤 음식인가(도입) → 무엇이 달라졌나(핵심 1~2줄) → 어떻게 고르나 → 살 만한 후보,
#   자세한 데이터는 뒤에 접어 둔다. 신호 대조형·확인 범위형은 데이터가 글의 중심이라 데이터부터(펼친 채).
_DEFAULT_ORDER = ("brief", "criteria", "products", "data", "recipe")
_ORDER["contrast"] = ("data", "criteria", "products", "recipe")
# 2026-12-03 관심 변화형인데 제목이 '고르는 법'(글 틀 01·03·05·14·26·32 제목: "처음 고를 때 정할 세 가지" 등)이면
# 제목이 약속한 기준을 먼저 — 데이터(변화)는 요약 3줄로 이미 나왔으니 뒤에 (파라타 12-03 글: 제목은 기준, 본문은 데이터부터)
_CHOOSE_TITLE_TEMPLATES = {"01", "03", "05", "14", "26", "32"}
_CRITERIA_FIRST = ("brief", "criteria", "products", "data", "recipe")
# 기준 목록 끝의 상품명 사실 줄(report.look_for) — 기준이 아니라 번호를 매기지 않는다 ('세 가지'인데 4번까지 보였음)
_FACT_PREFIX = ("이번에 확인한 상품", "이번 상품의 상품명에 적힌 것", "이번에 찾은 상품", "상품명에 적힌 양")   # 12-07 문구 추가


# 2026-12-03 도입 문단이 있는 글(사람·Claude 가 다듬은 글): 이 음식 소개 → 고를 기준(상품별 답) → 고르는 법 → 상품 → 변화
_GUIDE_ORDER = ("brief", "howto", "criteria", "purpose", "products", "data", "recipe")


def body_order(post: Post) -> tuple[str, ...]:
    if post.intro:
        return _GUIDE_ORDER
    if post.post_type in _ORDER:
        return _ORDER[post.post_type]
    if post.post_type == "change" and post.template in _CHOOSE_TITLE_TEMPLATES:
        return _CRITERIA_FIRST
    return _DEFAULT_ORDER
_NUMS = "①②③④⑤⑥"


def _unknown_split(post: Post) -> tuple[list[str], list[str]]:
    """(본문, 아래 안내로) — 2026-12-01: 주의 문장이 한 글에 6~8번 나와 흐름이 끊겼다(외부 검토). 추정 문장의 한계 1줄만
    해석 바로 옆에 남기고, 판매·품질 아님·배수 설명·행사 미확인 같은 공통 설명은 아래 '데이터 기준 및 안내'로.
    확인 범위형은 '확인되지 않은 부분'이 글의 중심이라 본문에 둔다."""
    from app.services.trend_posts import report

    if post.post_type == "scope" or not post.post_type:
        return list(post.data_unknown), []
    near = [x for x in post.data_unknown if x == report.UNKNOWN_GUESS]
    return near, [x for x in post.data_unknown if x not in near]


def spark(series: list[list], onset: str | None = None) -> str:
    """검색량 흐름 미니 그래프 (급상승 리포트 60일 지수, 상대값 — 세로축 숫자 없음). 시작일은 점선."""
    pts = [(d, float(v)) for d, v in series if d and isinstance(v, (int, float))]
    if len(pts) < 5:
        return ""
    w, h, p = 320, 60, 4
    lo, hi = min(v for _, v in pts), max(v for _, v in pts)
    x = lambda i: p + i * (w - 2 * p) / (len(pts) - 1)  # noqa: E731
    y = lambda v: h - p - (v - lo) * (h - 2 * p) / ((hi - lo) or 1)  # noqa: E731
    line = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, (_, v) in enumerate(pts))
    mark = ""
    days = [d for d, _ in pts]
    if onset in days:
        xi = x(days.index(onset))
        mark = f'<line x1="{xi:.1f}" x2="{xi:.1f}" y1="{p}" y2="{h - p}" stroke="#b42318" stroke-dasharray="3 3"/>'
    return (f'<figure class=spark><svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
            f'aria-label="최근 검색량 흐름">{mark}<polyline points="{line}" fill="none" stroke="var(--accent)" stroke-width="2"/></svg>'
            f"<figcaption>검색량 흐름 {escape(_md_short(days[0]))}~{escape(_md_short(days[-1]))} (상대값, 네이버 데이터랩)"
            + (f" · 점선 = 늘기 시작한 날 {escape(_md_short(onset))}" if mark else "") + "</figcaption></figure>")


def _md_short(day: str | None) -> str:
    return f"{int(day[5:7])}/{int(day[8:10])}" if day and len(day) >= 10 else ""


def _report_body(post: Post, now: datetime) -> list[str]:
    """보고서형 본문. 고지·제목·날짜·대표 그림은 post_page 가 먼저 그린다.
    2026-12-01: 글 유형(post_type)에 따라 순서·길이가 다르고, 공통 주의 문장은 맨 아래 '데이터 기준 및 안내'(접힘)로."""
    from app.services.trend_posts import report, templates
    e = escape
    post = without_other_kind(post)
    hold = post.conclusion == "hold"
    out = []
    num = iter(_NUMS)
    for para in post.intro:                       # 2026-12-03 도입 문단 · 본문 사진 (요약보다 먼저)
        out.append(f"<p class=intro>{linkify(para)}</p>")
    for f in post.figures:
        out.append(figure_html(f))
    # 2026-12-07 AI 사람 글: 규칙의 숫자 요약은 맨 위에 두지 않고, AI 가 쓴 안내 줄(lead — 파라타 본보기처럼)만 보여 준다
    ai_plain = bool(post.writer) and not post.writer.get("lead")
    summary_shown = bool(post.summary_lines and not ai_plain)
    if summary_shown:
        out.append("<p class=sumh>핵심 요약</p>" + _ul(post.summary_lines, cls="sum"))
    elif post.summary and not post.writer:
        out.append(f"<p>{e(post.summary)}</p>")
    body_unknown, note_unknown = _unknown_split(post) if not hold else (list(post.data_unknown), [])

    order = body_order(post) if not hold else ()
    folded = "brief" in order and bool(post.data_change)

    def brief() -> None:
        """2026-12-08 '무엇이 달라졌나' — 핵심 변화 1~2줄만 (자세한 숫자·추이·해석은 아래 접힌 데이터 절)."""
        if not post.data_change or summary_shown:   # 맨 위 요약 줄이 이미 변화를 말했으면 되풀이하지 않는다
            return
        lines = list(post.data_change[:2])
        if post.data_events:
            lines.append(re.sub(r"\s*\(출처: [^)]*\)\s*$", "", post.data_events[0]) + " (출처는 아래 데이터 절)")
        out.append(f"<h2>{next(num)} 무엇이 달라졌나</h2>" + _ul(lines))

    def data() -> None:
        if folded:
            out.append(f"<details class=data><summary><b>{next(num)} 데이터로 본 변화 — 검색 추이와 기준 펼치기</b></summary>")
            _data_body()
            out.append("</details>")
            return
        out.append(f"<h2>{next(num)} 데이터로 본 변화</h2>")
        _data_body()

    def _data_body() -> None:
        if post.data_change:
            out.append(f"<h3>{report.HEADS['change']}</h3>" + _ul(post.data_change))
            if post.search_series:
                out.append(spark(post.search_series, post.search_onset))
        if post.data_events:
            out.append(f"<h3>{report.HEADS['events']}</h3><ul>" + "".join(_event_li(x) for x in post.data_events) + "</ul>")
        if post.data_reading:
            near = [x for x in body_unknown if x == report.UNKNOWN_GUESS] if post.post_type and post.post_type != "scope" else []
            out.append(f"<h3>{report.HEADS['reading']}</h3>" + _ul(post.data_reading)
                       + "".join(f"<p class=muted>{e(x)}</p>" for x in near))
        rest = [x for x in body_unknown if not (post.post_type and post.post_type != "scope" and x == report.UNKNOWN_GUESS)]
        if rest:
            out.append(f"<h3>{report.HEADS['unknown']}</h3>" + _ul(rest, cls="muted"))

    def criteria() -> None:
        if post.criteria:
            rules = [c for c in post.criteria if not c.startswith(_FACT_PREFIX)]
            facts = [c for c in post.criteria if c.startswith(_FACT_PREFIX)]
            out.append(f"<h2>{next(num)} " + ("필요해지면 볼 기준" if hold else "이번에 볼 기준") + "</h2>"
                       + (_ul(rules, "ol") if rules else "") + "".join(f"<p class=muted>{e(f)}</p>" for f in facts))
        if not hold and post.post_type != "compare" and not post.intro:   # 글 틀 절 — 비교형은 맨 앞, 다듬은 글은 재료 앞
            sections()

    def sections() -> None:
        for sec in _template_sections(post):
            out.append(f"<h3>{e(sec[0])}</h3>" + _ul(sec[1]))

    def compare_head() -> None:
        secs = _template_sections(post)
        if secs:
            out.append(f"<h2>{next(num)} 두 상품 나란히</h2>")
            for h, ls in secs:
                out.append(f"<h3>{e(h)}</h3>" + _ul(ls))

    def howto() -> None:     # 2026-12-03 만드는 법 (단계 번호)
        if post.howto and post.howto.items:
            prep = [x for x in post.howto.items if x.startswith("준비할 것")]      # 재료 줄은 번호 없이 위에
            steps = [x for x in post.howto.items if not x.startswith("준비할 것")]
            out.append(f"<h2 id=howto>{next(num)} {e(post.howto.heading)}</h2>"
                       + "".join(f"<p class=prep>{linkify(x)}</p>" for x in prep)
                       + "<ol>" + "".join(f"<li>{linkify(x)}</li>" for x in steps) + "</ol>")

    def purpose() -> None:   # 2026-12-03 구매 상황 유형의 머리 절 (purchase.py — 상품명·가격·출처 레시피로 확인되는 것만)
        if post.purpose and post.purpose.items:
            out.append(f"<h2>{next(num)} {e(post.purpose.heading)}</h2>" + _ul(post.purpose.items))

    THEAD = ("<div class=tbl><table class=pt><thead><tr><th>#</th><th>상품</th>"
             "<th>중량·수량</th><th>배송 표시</th><th>가격(확인 시각)</th><th></th></tr></thead><tbody>")

    def products() -> None:
        mains = main_products(post.products)
        if not mains:
            return
        out.append(f"<h2 id=products>{next(num)} 상품</h2>" + THEAD)
        unit_any = False
        notes = product_notes(mains, now)
        for n, p in enumerate(post.products, start=1):   # 번호 = /go/{n} (전체 목록 기준)
            if p.pairing:
                continue
            amount = frame.amount_label(p.title)   # 2026-12-01: 낱개×수량 근거 · 모호하면 확인 안내 · 부속품 따로
            unit = per_100g_of(p, now)             # 2026-11-21 report v1.1: 100g당 값 (가격이 살아 있고 계산될 때만)
            unit_any = unit_any or bool(unit)
            kind, fee = frame.delivery_label(p.title, p.rocket, p.free_shipping, p.shipping_krw,
                                             _md_hm(p.price_checked_at))     # 2026-12-03 배송 종류 · 배송비 안내
            ship = f"{e(p.platform)} · {e(kind)}<br><small class=unit>{e(fee)}</small>"
            img = (f'<img class=tthumb src="{e(p.image_url)}" alt="" loading=lazy referrerpolicy=no-referrer '
                   f'width=48 height=48>' if p.image_url and policy.coupang_image(p.image_url) else "")
            note = notes[mains.index(p)]
            pos = (f"<br><small class=pos>이 상품은: {e(' · '.join(note))}</small>" if note else "")
            out.append(f"<tr><td class=n>{n}</td><td class=t><div class=tc>{img}<div class=tx>{e(p.title)}{pos}</div></div></td>"
                       f"<td data-k=\"중량·수량\">{e(amount)}</td><td data-k=\"배송 표시\">{ship}</td>"
                       f"<td class=price data-k=\"가격\">{e(price_short(p, now))}"
                       + (f"<br><small class=unit>{e(unit)}</small>" if unit else "") + "</td>"
                       f'<td class=g><a class=go href="{post_url(post)}/go/{n}" rel="sponsored nofollow noopener" '
                       f"target=_blank>판매처에서 보기</a></td></tr>")
        out.append("</tbody></table></div><p class=muted>중량·수량은 상품명 표기, 배송은 확인한 시점의 검색 결과 표시 기준이에요."
                   " 로켓배송·판매자로켓은 와우 회원이면 무료, 비회원은 실결제 금액이 기준을 넘어야 무료예요."
                   + (" 100g당 값은 상품명에 적힌 중량(낱개 중량 × 수량)으로 계산했고, 총중량이 분명하지 않은 상품은 계산하지 않았어요."
                      if unit_any else "") + "</p>")
        pairings()
        if post.checklist:
            out.append(f"<p><b>결제 전 확인</b> — {e(post.checklist)}</p>")
        if post.constraints:
            out.append("<h3>구매 전에 알아 둘 것</h3>" + _ul(post.constraints))

    def pairings() -> None:   # 2026-12-03 함께 볼 재료 — 묶음마다 이유 한 줄 + 작은 표 (번호는 전체 목록 기준)
        labels: list[str] = []
        for p in post.products:
            if p.pairing and p.pairing not in labels:
                labels.append(p.pairing)
        if post.intro and not hold:   # 2026-12-03 다듬은 글: 직접 만들기 안내 절(예: 밀가루 고르기)을 재료 묶음 바로 위에
            sections()
        if not labels:
            return
        from app.services.trend_posts.draft import ALT_KIND

        alt = [x for x in labels if x.startswith(ALT_KIND)]
        labels = [x for x in labels if not x.startswith(ALT_KIND)]
        if labels:
            out.append("<h3>직접 만들거나 곁들일 때 — 함께 볼 재료</h3>")
        group(labels)
        if alt:   # 2026-12-08 GPT 검토(머랭롤): 다른 종류는 접어서 — 그 종류를 찾는 분만 펼쳐 본다
            n_alt = sum(1 for p in post.products if (p.pairing or "").startswith(ALT_KIND))
            names = "·".join(x.split("—", 1)[-1].strip() for x in alt)
            out.append(f"<details class=alt><summary><b>함께 검색된 다른 종류 — {e(names)} {n_alt}개 보기</b></summary>")
            group(alt)
            out.append("</details>")

    def group(labels: list[str]) -> None:
        for label in labels:
            grp = [(n, p) for n, p in enumerate(post.products, start=1) if p.pairing == label]
            why = grp[0][1].pairing_why
            from app.services.trend_posts.keyword_links import pair_id

            out.append(f"<p id={pair_id(label)}><b>{e(label)}</b>" + (f" — {e(why)}" if why else "") + "</p>" + THEAD)
            for n, p in grp:
                kind, fee = frame.delivery_label(p.title, p.rocket, p.free_shipping, p.shipping_krw, _md_hm(p.price_checked_at))
                unit = per_100g_of(p, now)
                img = (f'<img class=tthumb src="{e(p.image_url)}" alt="" loading=lazy referrerpolicy=no-referrer '
                       f'width=48 height=48>' if p.image_url and policy.coupang_image(p.image_url) else "")
                out.append(f"<tr><td class=n>{n}</td><td class=t><div class=tc>{img}<div class=tx>{e(p.title)}</div></div></td>"
                           f"<td data-k=\"중량·수량\">{e(frame.amount_label(p.title))}</td>"
                           f"<td data-k=\"배송 표시\">{e(p.platform)} · {e(kind)}<br><small class=unit>{e(fee)}</small></td>"
                           f"<td class=price data-k=\"가격\">{e(price_short(p, now))}"
                           + (f"<br><small class=unit>{e(unit)}</small>" if unit else "") + "</td>"
                           f'<td class=g><a class=go href="{post_url(post)}/go/{n}" rel="sponsored nofollow noopener" '
                           f"target=_blank>판매처에서 보기</a></td></tr>")
            out.append("</tbody></table></div>")

    def recipe() -> None:
        if not post.recipe:
            return
        r = post.recipe
        src = (f'<a href="{e(r.source_url)}" rel="nofollow noopener" target=_blank>{e(r.source_label)}</a>'
               if r.source_url else e(r.source_label))
        out.append(f"<h2>{next(num)} 레시피 — {e(r.name)}</h2>")
        if r.ingredients:
            out.append("<p>재료: " + e(", ".join(r.ingredients)) + "</p>")
        if r.step_count:
            out.append(f"<p class=muted>조리 {r.step_count}단계 — 자세한 순서는 원문에서 확인해 주세요.</p>")
        out.append(f"<p class=muted>출처: {src} · {e(r.note)}</p>")

    if hold:
        data()
        criteria()
        out.append("<h2>결론</h2>")
        if post.answer:
            out.append("<p>" + " ".join(e(a) for a in post.answer) + "</p>")
        for sec in post.sections:
            if sec.items:
                out.append(f"<h3>{e(sec.heading)}</h3>" + _ul(sec.items))
        out.append(f"<p>{e(templates.HOLD_LINE['site'])}</p>")
        recipe()
    else:
        blocks = {"data": data, "criteria": criteria, "products": products, "recipe": recipe, "sections": compare_head,
                  "purpose": purpose, "howto": howto, "brief": brief}
        for name in body_order(post):
            blocks[name]()
    # 공통 안내 — 접어 둠(사용자 결정 2026-12-01). 광고·AI 기본법 고지는 post_page 맨 위 그대로.
    out.append("<details class=notes><summary>데이터 기준 및 안내</summary>")
    if note_unknown:
        out.append(_ul(note_unknown, cls="muted"))
    if post.products and not hold:
        out.append(f"<p class=muted>가격 참고: {e(post.price_note)}</p>")
    if post.experience == "data":
        out.append(f"<p class=muted>{e(frame.experience_line(post.topic, 'site', hold or not post.products))}</p>")
    out.append("<h3>확인한 곳</h3>")
    if post.sources:
        out.append(sources_html(post))
    out.append("</details>")
    out.append(feedback_block(post))
    out.append(ask_block(post))
    return out


def tags_html(tags: list[str]) -> str:
    return ("<p class=tags>" + "".join(f'<a href="/trends?tag={quote(t)}">#{escape(t)}</a>' for t in tags) + "</p>")


_TIMES = re.compile(r"평소의 약 (\d+(?:\.\d+)?)배")


def search_times(post: Post) -> str | None:
    """목록 배지 '검색 약 N배' — 글 본문(관심 변화)에 이미 적힌 값만. 글을 쓴 때의 값이라 날짜 옆에 둔다."""
    m = next((m for x in post.data_change if (m := _TIMES.search(x))), None)
    return m.group(1) if m else None


def index_page(posts: list[Post], tag: str | None = None) -> str:
    e = escape
    if tag:                                       # 2026-12-04 태그별 글 목록
        posts = [p for p in posts if tag in p.tags]
        body = [f"<h1>#{e(tag)}</h1><p class=meta>'{e(tag)}' 태그가 달린 트렌드 글이에요. "
                '<a href="/trends">전체 글 보기</a></p>']
    else:
        body = ['<h1>트렌드 글</h1>'
                '<p class=meta>검색이 갑자기 늘어난 식품을 데이터로 살펴본 글이에요. 운영자가 확인한 글만 올려요.</p>']
    if not posts:
        body.append("<p>이 태그가 달린 글이 아직 없어요.</p>" if tag else "<p>아직 게시된 글이 없어요.</p>")
    body.append("<div class=list>")
    for p in posts:
        hero = cover(p)
        product = bool(hero) and hero["kind"] == "product"      # 상품 사진은 잘리지 않게 흰 바탕에 통째로
        thumb = (f'<img class="lthumb{" lproduct" if product else ""}" src="{e(hero["src"])}" alt="" loading=lazy'
                 + (" referrerpolicy=no-referrer" if product else "") + ">") if hero else (
                     f'<div class="lthumb lnone" aria-hidden=true>{e(p.topic)}</div>')      # 사진 없는 글: 주제 이름 칸
        times = search_times(p)
        body.append(f'<div class=card>{thumb}<div class=ltext><div class=lmeta><span class=meta>{e(_kst(p.approved_at))}</span>'
                    + (f"<span class=times>검색 약 {times}배</span>" if times else "") + "</div>"
                    f'<a class=t href="{post_url(p)}">{e(p.title)}</a><p class=lsum>{e(p.summary)}</p>'
                    f'<div class=lfoot>{tags_html(p.tags[:3]) if p.tags else ""}<span class=read aria-hidden=true>글 읽기 →</span></div></div></div>')
    body.append("</div>")
    return _page("트렌드 글", "".join(body), "검색이 갑자기 늘어난 식품 트렌드 글", head=_canonical("/trends"), wide=True)
