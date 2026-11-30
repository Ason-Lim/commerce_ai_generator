"""2026-11-29 관리 메뉴 5개 영역 묶음."""
from app.admin import admin_nav as N


def test_groups_and_current():
    html = N.render("/admin/b2b/settle")
    assert [g[1] for g in N.GROUPS] == ["AI추천 운영", "트렌드", "B2B 입찰", "폐쇄몰 관리", "셀러 관리"]
    assert '<a href="/admin/b2b/mall" aria-current="page">폐쇄몰 관리</a>' in html
    assert '<a href="/admin/b2b/settle" aria-current="page">정산</a>' in html
    assert N.group_of("/admin/b2b/files/x.pdf")[0] == "b2b" and N.group_of("/admin/cs")[0] == "ai"
    assert "tabs-sub" not in N.render("/admin/seller")          # 화면이 하나뿐인 영역은 2단 메뉴 없음


def test_apply_replaces_old_tabs():
    page = ('<html><head></head><body><aside><nav class="tabs-top" aria-label="관리자 탭"><a href="/admin">운영</a></nav>'
            '<nav aria-label="B2B 메뉴"><a href="/admin/b2b">프롬프트 콘솔</a></nav></aside></body></html>')
    out = N.apply(page, "/admin/b2b")
    assert "관리자 탭" not in out and "B2B 메뉴" not in out and 'id="admin-nav"' in out
    assert '<a href="/admin/b2b" aria-current="page">프롬프트 콘솔</a>' in out
    assert N.apply("<p>no nav</p>", "/admin") == "<p>no nav</p>"
