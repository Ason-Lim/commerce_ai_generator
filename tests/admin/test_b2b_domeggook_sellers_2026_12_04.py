"""도매꾹 공급업체(판매자)별 상품 조회 (2026-12-04) — 실제 호출 없음: 응답을 가짜로 둔다."""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.admin.b2b import domeggook, domeggook_sellers

H = {"X-Access-Token": "test-token"}


def fake(seen):
    def get(url):
        seen.append(url)
        return {"domeggook": {"header": {"numberOfItems": "123", "numberOfPages": "3", "currentPage": "2"},
                              "list": {"item": [
                                  {"no": "501", "title": "대방어 필렛 1kg", "price": "57,500", "unitQty": "1", "id": "sns@313394",
                                   "nick": "통영수산", "comOnly": True, "url": "https://domeggook.com/501",
                                   "thumb": "https://cdn.domeggook.com/501.jpg", "deli": {"who": "S"}},
                                  {"no": "502", "title": "가짜 링크", "price": 1000, "id": "x1", "url": "javascript:alert(1)"},
                              ]}}}
    return get


def test_items_by_seller_page_and_sort():
    seen = []
    got = domeggook.items(seller_id="sns@313394", page=2, sort="da", size=100, get=fake(seen), key="k")
    assert "id=sns%40313394" in seen[0] and "pg=2" in seen[0] and "so=da" in seen[0] and "sz=100" in seen[0]
    assert "kw=" not in seen[0]
    assert got["total"] == 123 and got["pages"] == 3 and got["page"] == 2
    assert got["items"][0]["business_only"] and got["items"][0]["ship"] == "무료배송"
    assert got["items"][1]["url"] is None                                        # http(s) 아닌 링크는 버린다
    domeggook.items(nick="통영수산", sort="se", get=fake(seen), key="k")           # 정확도 정렬은 키워드 있을 때만
    assert "nick=" in seen[1] and "so=" not in seen[1]
    with pytest.raises(domeggook.DomeggookError):
        domeggook.items(get=fake([]), key="k")                                   # 판매자·키워드 없이 전체 목록 금지
    with pytest.raises(domeggook.DomeggookError):
        domeggook.items(seller_id="a1", get=fake([]), key="")


def test_seller_list_paste_edit_remove(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_DATA_DIR", str(tmp_path))
    r = domeggook_sellers.add_text("sns@313394, 수산 도매 A, 필렛, 회\n\n# 주석\n닉:바다 수산\nhh02134\tㅁ\n나쁜<값>\nsns@313394, 다른 이름, 메모2")
    assert r["added"] == ["id:sns@313394", "nick:바다수산", "id:hh02134"] and len(r["problems"]) == 1
    s = {x["key"]: x for x in r["sellers"]}
    assert s["id:sns@313394"]["label"] == "수산 도매 A" and s["id:sns@313394"]["memo"] == "필렛, 회"   # 같은 판매자는 덮지 않음
    assert domeggook_sellers.parse_line("아이디: ab12")["kind"] == "id" and domeggook_sellers.parse_line("nick:가나")["kind"] == "nick"
    domeggook_sellers.update("id:hh02134", label="아이스박스", supplier_id="S1234ABCD")
    assert domeggook_sellers.get("id:hh02134")["supplier_id"] == "S1234ABCD"
    domeggook_sellers.update("id:hh02134", supplier_id=None)
    assert domeggook_sellers.get("id:hh02134")["supplier_id"] is None and domeggook_sellers.get("id:hh02134")["label"] == "아이스박스"
    assert domeggook_sellers.remove("nick:바다수산") and not domeggook_sellers.remove("nick:바다수산")
    with pytest.raises(KeyError):
        domeggook_sellers.update("id:없음", label="x")


@pytest.fixture
def client(tmp_path, monkeypatch):
    from app.admin import auth, routes

    monkeypatch.setattr(auth, "expected_token", lambda: "test-token")
    monkeypatch.setenv("ADMIN_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DOMEGGOOK_API_KEY", "k" * 32)
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def test_routes(client, monkeypatch):
    seen = []
    monkeypatch.setattr(domeggook, "_get", fake(seen))
    d = client.get("/admin/api/b2b-domeggook/sellers", headers=H).json()
    assert d["enabled"] and d["sellers"] == [] and "rd" in d["sorts"]
    assert client.post("/admin/api/b2b-domeggook/sellers", headers=H, json={"text": "sns@313394, 수산 A"}).json()["added"]
    got = client.get("/admin/api/b2b-domeggook/items", headers=H, params={"key": "id:sns@313394", "page": 2}).json()
    assert got["seller"]["label"] == "수산 A" and got["total"] == 123 and got["items"][0]["in_list"]
    assert "k" * 32 not in str(got)                                               # 키 값은 응답에 없다
    assert client.get("/admin/api/b2b-domeggook/items", headers=H, params={"key": "id:없음"}).status_code == 404
    assert client.get("/admin/api/b2b-domeggook/items", headers=H).status_code == 400
    kw = client.get("/admin/api/b2b-domeggook/items", headers=H, params={"kw": "대방어", "market": "supply"}).json()
    assert kw["seller"] is None and "market=supply" in seen[-1] and kw["market_label"].startswith("도매매")
    assert client.post("/admin/api/b2b-domeggook/sellers/remove", headers=H, json={"key": "id:sns@313394"}).json()["ok"]
    assert client.get("/admin/api/b2b-domeggook/sellers").status_code == 401


def probe_fake(calls):
    """판매자 아이디 sns@313394 · 닉네임 '바다'는 두 판매자 · '한곳'은 한 판매자 · 나머지는 없음."""
    def probe(seller_id=None, nick=None):
        calls.append(("id", seller_id) if seller_id else ("nick", nick))
        if seller_id == "sns@313394":
            return {"total": 970, "items": [{"title": "대방어 필렛 1kg", "seller_id": "sns@313394", "seller": "통영수산"}]}
        if nick == "바다":
            return {"total": 3, "items": [{"title": "광어", "seller_id": "sea1", "seller": "바다1"},
                                          {"title": "우럭", "seller_id": "sea2", "seller": "바다2"}]}
        if nick == "한곳":
            return {"total": 1, "items": [{"title": "굴비", "seller_id": "one1", "seller": "한곳"}]}
        return {"total": 0, "items": []}
    return probe


def test_check_before_adding(tmp_path, monkeypatch):
    """'대방어 1kg' 같은 상품명이 판매자 아이디로 들어가 0개가 나오던 문제 (2026-12-04 오후)."""
    monkeypatch.setenv("ADMIN_DATA_DIR", str(tmp_path))
    calls = []
    p = probe_fake(calls)
    bad = domeggook_sellers.check_line("대방어 1kg", probe=p)
    assert bad["status"] == "notfound" and bad["query"] == "대방어 1kg" and "상품 이름이라면" in bad["message"]
    assert calls[0] == ("nick", "대방어1kg")                                   # 한글이면 닉네임 먼저
    ok = domeggook_sellers.check_line("sns@313394, 수산 A, 필렛", probe=p)
    assert ok["status"] == "ok" and ok["value"] == "sns@313394" and ok["total"] == 970 and ok["label"] == "수산 A"
    assert domeggook_sellers.check_line("sns@313394", probe=p)["label"] == "통영수산"   # 표시명이 없으면 닉네임
    pick = domeggook_sellers.check_line("닉:바다", probe=p)
    assert pick["status"] == "pick" and [c["seller_id"] for c in pick["candidates"]] == ["sea1", "sea2"]
    one = domeggook_sellers.check_line("한곳", probe=p)
    assert one["status"] == "ok" and one["value"] == "one1"                       # 닉네임 → 판매자 아이디
    assert domeggook_sellers.check_line("나쁜<값>", probe=p)["status"] == "invalid"
    r = domeggook_sellers.add_items([{"seller_id": "sns@313394", "label": "수산 A", "nick": "통영수산"}, {"seller_id": "x y<"}])
    assert r["added"] == ["id:sns@313394"] and r["sellers"][0]["checked"]
    assert domeggook_sellers.check_line("sns@313394", probe=p)["status"] == "dup"
    assert len(domeggook_sellers.check_text("a1\n" * 25, probe=p)) == domeggook_sellers.CHECK_MAX + 1


def test_check_route(client, monkeypatch):
    monkeypatch.setattr(domeggook_sellers, "_probe", probe_fake([]))
    rs = client.post("/admin/api/b2b-domeggook/sellers/check", headers=H, json={"text": "대방어 1kg\nsns@313394"}).json()["results"]
    assert [r["status"] for r in rs] == ["notfound", "ok"]
    got = client.post("/admin/api/b2b-domeggook/sellers/add", headers=H, json={"items": [{"seller_id": "sns@313394", "label": "수산"}]}).json()
    assert got["added"] == ["id:sns@313394"]
    assert client.post("/admin/api/b2b-domeggook/sellers/add", headers=H, json={"items": []}).status_code == 422


def test_items_by_raw_seller_id_from_search(client, monkeypatch):
    """업체명을 몰라도: 상품명 검색 → 결과의 판매자 아이디로 바로 그 판매자 상품 보기 (저장 안 해도)."""
    seen = []
    monkeypatch.setattr(domeggook, "_get", fake(seen))
    got = client.get("/admin/api/b2b-domeggook/items", headers=H, params={"seller_id": "sns@313394", "kw": "대방어"}).json()
    assert "id=sns%40313394" in seen[-1] and got["seller"]["value"] == "sns@313394" and got["seller"]["key"] is None
    assert client.get("/admin/api/b2b-domeggook/items", headers=H, params={"seller_id": "나쁜<값>"}).status_code == 400
