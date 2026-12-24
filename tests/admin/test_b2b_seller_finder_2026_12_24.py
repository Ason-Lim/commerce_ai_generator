"""판매자 찾기 (2026-12-24): 제품명·지역 → 후보, 후보함, 업체 연결표, 공고에서 바로 열기, 견적 요청서 초안."""

from __future__ import annotations

import csv
import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest

from app.admin.b2b import bids, seller_book, seller_index
from app.admin.b2b.bids import BidNotice

H = {"X-Access-Token": "test-token"}
ROOT = Path(__file__).resolve().parents[2]
FOOD, MEAT = "localdata_food_manufacturing_csv", "mois_packing"


def _p(
    key,
    name,
    kind="식품제조가공업",
    source=FOOD,
    address="경기도 화성시 가짜로 1",
    phone="031-000-0001",
    status="active",
    **kw,
):
    return {"record_key": key, "name": name, "business_type": kind, "source": source, "address": address, "phone": phone,
            "operation_status": status, "dataset_effective_date": "2026-12-01", **kw}  # fmt: skip


SELLERS = [
    _p("1", "(주)가나식품", biz=1),
    _p("2", "가나식품 주식회사", address="부산광역시 사하구 가짜로 2", phone=""),
    _p("3", "다라푸드", address="충청남도 천안시 가짜로 3", phone="041-000-0003"),
    _p("4", "구운란마을", address="경기도 광주시 가짜로 4", phone="", status="unknown"),
    _p("5", "마바미트", "식육포장처리업", MEAT, "서울특별시 성동구 가짜로 5", "02-000-0005", license_no="LIC-5"),
    _p("6", "사아축산", "식육포장처리업", MEAT, "경기도 안성시 가짜로 6", ""),
]
PRODUCTS = [
    {"report": "R1", "name": "맛있는 구운란", "maker": "가나식품(주)"},
    {"report": "R2", "name": "훈제란 30구", "maker": "㈜가나식품"},
    {"report": "R3", "name": "무항생제 구운란", "maker": "다라푸드"},
    {"PRDLST_REPORT_NO": "R4", "PRDLST_NM": "구운 달걀", "BSSH_NM": "명부에없는회사"},
    {"report": "R5", "name": "천일염", "maker": "다라푸드"},
    {"report": "R6", "name": "이름만", "maker": ""},
]


@pytest.fixture
def index(tmp_path, monkeypatch):
    p = tmp_path / "seller_index.sqlite3"
    monkeypatch.setenv("B2B_SELLER_INDEX", str(p))
    seller_index.build(SELLERS, PRODUCTS, built_at="2026-12-24 10:00")
    return p


@pytest.fixture
def book(index):
    with seller_book.engine().begin() as c:
        for t in (seller_book.t_short, seller_book.t_link, seller_book.t_link_event, seller_book.t_terms):
            c.execute(t.delete())
    return seller_book


def _ref(name: str) -> str:
    return next(f"public:{p['source']}|{p['record_key']}" for p in SELLERS if p["name"] == name)


# ── 찾기 ──
def test_names_and_regions_are_read_the_same_way():
    assert len({seller_index.norm_name(n) for n in ("(주) 가나 식품", "가나식품 주식회사", "㈜가나식품")}) == 1
    assert seller_index.norm_name("농업회사법인 가나") != seller_index.norm_name("가나")
    assert seller_index.region_terms("경기 광주시") == ("경기", ["광주시"])
    assert seller_index.region_terms("광주광역시 북구") == ("광주", ["북구"])
    assert seller_index.region_terms("전국") == (None, [])
    assert seller_index.query_words("천일염 3종 세트")[0][0] == "천일염" and seller_index.query_words("선물세트") == []


def test_product_name_finds_makers_first_and_says_what_is_unknown(index):
    got = seller_index.search("구운란")
    names = [(r["name"], r["match"]) for r in got["items"]]
    assert set(names[:3]) == {("(주)가나식품", "product"), ("가나식품 주식회사", "product"), ("다라푸드", "product")}
    first = next(r for r in got["items"] if r["name"] == "(주)가나식품")
    assert first["product_count"] == 1 and first["same_name"] == 2 and "주소로 구분" in first["checks"][0]
    assert "단가와 견적 유효기간" in first["checks"]
    no_phone = next(r for r in got["items"] if r["name"] == "가나식품 주식회사")
    assert any("전화번호" in x for x in no_phone["checks"])
    assert not any(r["status"] != "active" for r in got["items"])
    assert any(r["name"] == "구운란마을" and "지금 영업 중인지" in r["checks"]
               for r in seller_index.search("구운란", include_unknown=True)["items"])  # fmt: skip
    # '계란'은 달걀·구운란도 찾고, 명부에 없는 제조사는 숨기지 않고 알려 준다
    egg = seller_index.search("계란")
    assert "명부에없는회사" in egg["unlisted"]


def test_region_filters_but_delivery_place_only_reorders(index):
    assert [r["name"] for r in seller_index.search("구운란", "부산")["items"]] == ["가나식품 주식회사"]
    near = seller_index.search("구운란", near="충남 아산시")
    assert near["items"][0]["name"] == "다라푸드" and near["total"] == 3


def test_raw_meat_falls_back_to_the_trade_kind(index):
    got = seller_index.search("한우 등심", "서울")
    assert [(r["name"], r["match"]) for r in got["items"]] == [("마바미트", "kind")]
    assert "취급 품목은 모름" in got["items"][0]["reason"]


def test_widens_to_the_last_word_and_tells(index):
    got = seller_index.search("유기농 구운란")
    assert got["widened"] == "구운란" and got["counts"]["product"] == 3
    assert seller_index.search("")["need"] and seller_index.search("", "경기")["total"] == 2


def test_empty_build_keeps_the_old_table(index):
    with pytest.raises(ValueError):
        seller_index.build([], PRODUCTS)
    assert seller_index.info()["sellers"] == 6 and seller_index.info()["makers_linked"] == 2


def test_build_script_reads_the_evidence_db(tmp_path, monkeypatch, capsys):
    db, out, csvf = tmp_path / "e.sqlite3", tmp_path / "out.sqlite3", tmp_path / "p.csv"
    c = sqlite3.connect(db)
    c.executescript("CREATE TABLE registry_snapshots(snapshot_id,source,as_of);"
                    "CREATE TABLE registry_observations(snapshot_id,record_key,payload);")  # fmt: skip
    c.execute("INSERT INTO registry_snapshots VALUES('s',?,'2026-12-01')", (FOOD,))
    for p in (SELLERS[0], _p("9", "문닫은곳", status="inactive")):
        c.execute("INSERT INTO registry_observations VALUES('s',?,?)", (p["record_key"], json.dumps(p)))
    c.commit()
    c.close()
    with csvf.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["PRDLST_REPORT_NO", "PRDLST_NM", "BSSH_NM"])
        w.writeheader()
        w.writerow({"PRDLST_REPORT_NO": "X", "PRDLST_NM": "구운란", "BSSH_NM": "가나식품"})
    spec = importlib.util.spec_from_file_location("bidx", ROOT / "scripts/build_b2b_seller_index.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "PRODUCTS", tmp_path / "none.csv")
    monkeypatch.setenv("B2B_EVIDENCE_DB", str(db))
    assert mod.main(["--products", str(csvf), "--out", str(out)]) == 0
    assert "업체 1곳" in capsys.readouterr().out
    monkeypatch.setenv("B2B_EVIDENCE_DB", str(tmp_path / "no.sqlite3"))
    assert mod.main(["--out", str(out)]) == 1 and out.exists()


# ── 업체 연결표 ──
def test_same_name_needs_a_written_reason_and_release_keeps_history(book, monkeypatch):
    me = _ref("(주)가나식품")
    monkeypatch.setitem(book.READERS, "trade", lambda: [book._entry("trade", "S1", "가나식품", biz_no="1234567890")])
    s = next(x for x in book.suggest(me)["suggestions"] if x["ref"] == "trade:S1")
    assert s["strength"] == "weak" and s["basis"] == "이름만 같음"
    with pytest.raises(book.BookError):
        book.link(me, "trade:S1")
    lid = book.link(me, "trade:S1", "사업자등록증 확인")["id"]
    assert [x["ref"] for x in book.suggest(me)["linked"]] == ["trade:S1"]
    book.release(lid, "다른 회사였음")
    row = book.links()[0]
    assert row["status"] == "released" and [h["action"] for h in row["history"]] == ["이음", "해제"]
    assert next(x for x in book.suggest(me)["suggestions"] if x["ref"] == "trade:S1")["released"]


def test_same_business_number_links_without_a_note(book, monkeypatch):
    me = _ref("다라푸드")
    monkeypatch.setitem(
        book.READERS, "trade", lambda: [book._entry("trade", "S2", "전혀다른이름", biz_no="222-33-44444")]
    )
    with pytest.raises(book.BookError):
        book.link(me, "trade:S2")
    sid = book.add(me)["id"]
    book.edit(sid, contact={"biz_no": "222-33-44444"})
    assert book.suggest(me)["suggestions"][0]["strength"] == "number"
    assert "사업자등록번호" in book.link(me, "trade:S2")["basis"]


def test_a_broken_register_is_reported_not_hidden(book, monkeypatch):
    def boom():
        raise OSError

    monkeypatch.setitem(book.READERS, "dome", boom)
    assert book.search_known("구운란")["unavailable"] == ["도매꾹 판매자"]
    assert any(x["book"] == "garak" for x in book.search_known("사과")["items"])


# ── 후보함 ──
def test_shortlist_keeps_contacts_out_of_the_list(book):
    a = book.add(_ref("다라푸드"), "", "구운란", products=["무항생제 구운란"])
    assert book.add(_ref("다라푸드"))["already"] and len(book.shortlist()) == 1
    book.edit(
        a["id"],
        contact={"name": "담당", "phone": "010-0000-0000", "email": "a@example.com"},
        memo="전화함",
        status="asked",
    )
    row = book.shortlist()[0]
    assert row["has_contact"] and "contact" not in row and "010-0000" not in json.dumps(row, ensure_ascii=False)
    assert book.detail(a["id"])["contact"]["phone"] == "010-0000-0000"
    for bad in ({"status": "moved"}, {"contact": {"email": "x"}}, {"contact": {"biz_no": "12"}}):
        with pytest.raises(book.BookError):
            book.edit(a["id"], **bad)
    with pytest.raises(book.BookError):
        book.add("public:없는곳")


def test_move_to_suppliers_links_and_reuses_the_same_business(book):
    a = book.add(_ref("다라푸드"), "", "구운란")["id"]
    book.edit(a, contact={"biz_no": "555-66-77777"})
    got = book.to_supplier(a)
    assert got["created"] and book.detail(a)["status"] == "moved"
    assert book.links()[0]["status"] == "confirmed"
    with pytest.raises(book.BookError):
        book.to_supplier(a)
    b = book.add(_ref("다라푸드"), "BID-2", "천일염")["id"]
    assert book.to_supplier(b) == {"supplier_id": got["supplier_id"], "created": False}


# ── 공고에서 바로 열기 · 요청서 ──
def _bid(bid_id="G2B-SF-1"):
    text = ("계약일로부터 5영업일 이내 배송\n\n【첨부: 규격서.txt】\n품명: 구운란\n배송지: 서울특별시 중구 청사 1층\n")  # fmt: skip
    n = BidNotice(bid_id=bid_id, title="직원 간식 단가계약(구운란 선물세트)", agency="가짜기관", deadline="2099-01-20 10:00",
                  budget=5_000_000, summary=text, attachments=[{"name": "규격서.txt"}], verification="verified")  # fmt: skip
    bids.save(bids.reparse(n))
    return n


def test_bid_opens_with_its_terms_and_operator_changes_win(book):
    _bid()
    d = book.bid_terms("G2B-SF-1")
    assert d["terms"]["region"] == {"value": "서울특별시 중구 청사 1층", "source": "규격서.txt"}
    assert d["terms"]["item"]["value"] == "구운란 선물세트" and "5,000,000원" in d["terms"]["budget"]["value"]
    d = book.save_terms(
        "G2B-SF-1", {"item": "구운란 선물세트", "region": "서울 중구", "quantity": "500세트", "note": ""}
    )
    assert d["terms"]["region"] == {"value": "서울 중구", "source": "운영자 입력"}
    assert d["terms"]["item"]["source"] == "공고명"  # 그대로 둔 칸은 공고 값으로 남는다
    with pytest.raises(book.BookError):
        book.bid_terms("없는공고")


def test_request_draft_says_we_are_buying_and_hides_our_budget(book):
    _bid()
    book.save_terms("G2B-SF-1", {"region": "서울 중구", "quantity": "500세트"})
    sid = book.add(_ref("다라푸드"), "G2B-SF-1", "구운란")["id"]
    d = book.request_draft(sid, {"due": "1월 20일까지"})
    assert "직접 구매하려는 요청" in d["text"] and "발주가 아닙니다" in d["text"]
    assert all(x in d["text"] for x in ("500세트", "서울 중구", "1월 20일까지", "다라푸드 담당자님"))
    assert "5,000,000" not in d["text"] and "예산" not in d["text"]
    assert d["reply_by"] == "2099-01-17" and "자동 발송 없음" in d["status"]


# ── 화면·API ──
def test_everything_needs_the_admin_token(admin_client, index):
    assert admin_client.get("/admin/b2b/sellers", follow_redirects=False).status_code == 303
    for m, u in (("get", "/admin/api/b2b-sellers?q=구운란"), ("get", "/admin/api/b2b-sellers/info"), ("get", "/admin/api/b2b-shortlist"),
                 ("get", "/admin/api/b2b-links"), ("get", "/admin/api/b2b-links/suggest?ref=trade:S1"),
                 ("post", "/admin/api/b2b-shortlist"), ("post", "/admin/api/b2b-links"),
                 ("post", "/admin/api/b2b-shortlist/C1/request"), ("delete", "/admin/api/b2b-shortlist/C1")):  # fmt: skip
        assert getattr(admin_client, m)(u).status_code == 401, u


def test_page_and_flow(admin_client, book):
    c = admin_client
    page = c.get("/admin/b2b/sellers", headers=H).text
    assert '<a href="/admin/b2b/sellers" aria-current="page">판매자 찾기</a>' in page
    assert "/admin/b2b/sellers?bid=" in c.get("/admin/b2b/monitor", headers=H).text
    got = c.get("/admin/api/b2b-sellers", params={"q": "구운란", "region": "충남"}, headers=H).json()
    assert got["items"][0]["name"] == "다라푸드"
    r = c.post("/admin/api/b2b-shortlist", json={"ref": got["items"][0]["ref"], "item": "구운란"}, headers=H).json()
    assert c.post(f"/admin/api/b2b-shortlist/{r['id']}/request", json={}, headers=H).json()["text"]
    assert c.post("/admin/api/b2b-shortlist", json={"ref": "public:x"}, headers=H).status_code == 400
    assert c.post("/admin/api/b2b-shortlist", json={"ref": "public:x", "phone": "1"}, headers=H).status_code == 422
    assert c.delete(f"/admin/api/b2b-shortlist/{r['id']}", headers=H).json() == {"ok": True}


def test_without_the_table_the_page_still_opens(admin_client, monkeypatch, tmp_path):
    monkeypatch.setenv("B2B_SELLER_INDEX", str(tmp_path / "none.sqlite3"))
    assert (
        "build_b2b_seller_index"
        in admin_client.get("/admin/api/b2b-sellers/info", headers=H).json()["index"]["missing"]
    )
    assert admin_client.get("/admin/api/b2b-sellers?q=구운란", headers=H).status_code == 503


def test_a_namesake_supplier_is_not_reused_silently(book):
    from app.services.corpmall import store, suppliers

    suppliers.save(store.engine(), {"name": "사아축산", "order_method": "excel"})
    sid = book.add(_ref("사아축산"))["id"]
    with pytest.raises(book.BookError, match="같은 업체 확인"):
        book.to_supplier(sid)
    assert book.detail(sid)["status"] == "new"
