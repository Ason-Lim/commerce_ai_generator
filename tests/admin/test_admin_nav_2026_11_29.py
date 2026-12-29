"""2026-11-29 관리 메뉴 5개 영역 묶음."""
from app.admin import admin_nav as N


def test_groups_and_current():
    html = N.render("/admin/b2b/settle")
    assert [g[1] for g in N.GROUPS] == ["AI추천 운영", "트렌드", "B2B 입찰", "폐쇄몰 관리", "셀러 관리", "인스타그램"]
    assert '<a href="/admin/b2b/mall" aria-current="page">폐쇄몰 관리</a>' in html
    assert '<a href="/admin/b2b/settle" aria-current="page">정산</a>' in html
    assert N.group_of("/admin/b2b/files/x.pdf")[0] == "b2b" and N.group_of("/admin/cs")[0] == "ai"
    assert "tabs-sub" not in N.render("/admin/instagram")          # 화면이 하나뿐인 영역은 2단 메뉴 없음


def test_apply_replaces_old_tabs():
    page = ('<html><head></head><body><aside><nav class="tabs-top" aria-label="관리자 탭"><a href="/admin">운영</a></nav>'
            '<nav aria-label="B2B 메뉴"><a href="/admin/b2b">프롬프트 콘솔</a></nav></aside></body></html>')
    out = N.apply(page, "/admin/b2b")
    assert "관리자 탭" not in out and "B2B 메뉴" not in out and 'id="admin-nav"' in out
    assert '<a href="/admin/b2b" aria-current="page">프롬프트 콘솔</a>' in out
    assert N.apply("<p>no nav</p>", "/admin") == "<p>no nav</p>"


def test_area_tab_icons_2026_12_01():
    """2026-12-01 사용자: 브라우저 탭만 보고 트렌드·B2B 입찰·폐쇄몰·셀러 화면을 구별 — 영역별 아이콘, 메인과 다름."""
    from urllib.parse import unquote

    from app.admin import admin_nav as N

    page = "<html><head><title>x</title></head><body></body></html>"
    got = {}
    for path, gid in (("/admin/trends", "trend"), ("/admin/trend-posts", "trend"), ("/admin/b2b/monitor", "b2b"),
                      ("/admin/b2b/mall", "mall"), ("/admin/b2b/settle", "mall"), ("/admin/seller", "seller"),
                      ("/admin/instagram", "insta"), ("/admin", "ai")):
        html = N.with_icon(page, path)
        assert html.count('rel="icon"') == 1 and N.ICONS[gid] in unquote(html), path
        got.setdefault(gid, set()).add(html)
    assert all(len(v) == 1 for v in got.values()) and len({next(iter(v)) for v in got.values()}) == 6   # 영역마다 다름
    assert "#17181c" not in "".join(N.ICONS.values())                                # 메인 아이콘 바탕색과 다름
    assert N.with_icon('<head><link rel="icon" href="/x.svg"></head>', "/admin/trends").count('rel="icon"') == 1
    assert N.apply(page, "/admin/seller").count('rel="icon"') == 1                  # 위 탭이 없는 페이지도 아이콘은 넣음
