"""2026-12-02 화면 나누기 2단계 — trends.html 한 파일을 주소별 네 화면(탐색·예보·검증·시세·콘텐츠)으로. 코드는 옮기기만, 결과는 같게."""
from __future__ import annotations

import re
from pathlib import Path

H = {"X-Access-Token": "test-token"}
WEB = Path("app/admin/web")
VIEWS = {"/admin/trends": "explore", "/admin/trends/forecast": "forecast", "/admin/trends/prices": "prices",
         "/admin/trends/content": "content"}


def test_each_address_serves_its_view(admin_client, monkeypatch):
    from app.admin import routes

    monkeypatch.setattr(routes, "guest_trends_on", lambda: False)  # Mac 의 .env 값과 무관하게
    pages = {}
    for path, view in VIEWS.items():
        assert admin_client.get(path, follow_redirects=False).status_code == 303          # 로그인 필요
        r = admin_client.get(path, headers=H)
        assert r.status_code == 200 and f'<body data-view="{view}">' in r.text
        pages[view] = r.text.replace(f'<body data-view="{view}">', "<body>")
    assert len(set(pages.values())) == 1                       # 화면만 다르고 HTML 은 같다 (분리 전후 결과 같음)


def test_guest_view_keeps_the_address(admin_client, monkeypatch):
    from app.admin import routes

    monkeypatch.setattr(routes, "guest_trends_on", lambda: True)   # .env 의 ADMIN_GUEST_TRENDS=1 (환경 변수보다 먼저 읽힘)
    r = admin_client.get("/admin/trends/forecast")
    assert r.status_code == 200 and '<body data-view="forecast">' in r.text


def test_every_section_belongs_to_exactly_one_view():
    html = (WEB / "trends.html").read_text(encoding="utf-8")
    css = (WEB / "trends_common.css").read_text(encoding="utf-8")
    sections = re.findall(r'<section id="([a-z0-9]+)"', html)
    owner = {}
    for view, ids in re.findall(r"body\[data-view=(\w+)\] main>section((?::not\(#\w+\))+)\{display:none\}", css):
        for sid in re.findall(r"#(\w+)", ids):
            owner.setdefault(sid, []).append(view)
    assert sorted(owner) == sorted(sections) and all(len(v) == 1 for v in owner.values())
    # 칸 순서를 앞당기면(order 음수) 위 탭 줄이 그 뒤로 밀린다 — 탭 줄이 더 앞이어야 함
    orders = [int(n) for n in re.findall(r"#\w+\{order:(-?\d+)\}", css)]
    tab = re.search(r"main>\.subtabs\{order:(-?\d+)\}", css)
    assert tab and all(int(tab.group(1)) < n for n in orders)
    js = html[html.index("const VIEW_OF="):html.index("const VIEW_PATH=")]
    for sid, (view,) in owner.items():                        # 예전 주소 #칸 → 새 화면으로 옮김 (탐색 칸은 그대로)
        assert (f'"#{sid}":"{view}"' in js) == (view != "explore")


def test_each_view_loads_only_its_data():
    html = (WEB / "trends.html").read_text(encoding="utf-8")
    for guard in ('ON("forecast")&&loadEvents()', 'ON("explore")&&loadPeriod(', '(ON("explore")||ON("content"))&&load(',
                  'if(ON("prices"))loadPrices()', 'if(ON("forecast"))initRcard()', 'if(ON("forecast"))loadNext4w(false)',
                  'if(ON("forecast"))loadTshift()', 'if(ON("forecast"))loadLedger()', 'else if(ON("content")) {loadLinks()'):
        assert guard in html, guard
    for page in ("trends.html", "trend_keyword.html", "trend_posts.html"):  # 화면 탭이 세 화면에 같게
        t = (WEB / page).read_text(encoding="utf-8")
        assert all(f'href="{p}"' in t for p in VIEWS) and "/admin/trends#naver" not in t and "/admin/trends#blog" not in t
