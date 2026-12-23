"""2026-12-23 사용자 '회수·판매중지 제품을 추천에서 빼기' + 축산물 원재료 — 식품안전나라 I0490 · C006."""

from __future__ import annotations

import csv
import sys
from datetime import date
from pathlib import Path

import pytest

from app.services import coupang_api
from app.services.commerce import recalls

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import fetch_food_recalls as fr  # noqa: E402
import fetch_livestock_ingredients as fl  # noqa: E402

DAY = date(2026, 12, 23)


def _raw(name, maker, expiry, made="2026-12-17", **kw):
    return {"PRDTNM": name, "BSSHNM": maker, "DISTBTMLMT": expiry, "CRET_DTM": made, "RTRVLPRVNS": "세균수 기준 부적합",
            "PRDLST_TYPE": "가공식품", "ADDR": "경기도 어디", "TELNO": "031-000-0000", **kw}  # fmt: skip


@pytest.fixture
def data(monkeypatch, tmp_path):
    with (tmp_path / "snacks.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["name", "maker", "report"])
        w.writeheader()
        for name, maker, no in [("강황가루", "가식품", "1"), ("유기농 강황가루", "나식품", "2"), ("녹차모찌", "다제과", "3"),
                                ("플레인 요거트", "라목장", "20001"), ("플레인 요거트", "마목장", "20002")]:  # fmt: skip
            w.writerow({"name": name, "maker": maker, "report": no})
    monkeypatch.setattr(fr, "OUT", tmp_path / "recalls.csv")
    monkeypatch.setattr(fl, "OUT", tmp_path / "ingredients.csv")
    monkeypatch.setattr(recalls, "PATH", tmp_path / "recalls.csv")
    return tmp_path


def _write(data, *items):
    src = data / "in.csv"
    with src.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, list(items[0]))
        w.writeheader()
        w.writerows(items)
    return src


ITEMS = (
    _raw("녹차모찌 붕어빵", "(주)디앤푸드 여주공장", "(소비기한) 2027-10-29"),
    _raw("강황가루", "(주)샘그린유통", "2027-11-03"),
    _raw("마루터 목장 플레인 요거트", "마루터 치즈", "2026-12-22"),
    _raw("스텐 냄비", "그릇상사", "", PRDLST_TYPE="기구용기포장"),
)


def test_recalled_name_is_dropped_only_when_it_is_that_product(data):
    assert fr.main(["--csv", str(_write(data, *ITEMS))]) == 0
    assert recalls.find("디앤푸드 녹차모찌 붕어빵 500g x 2봉", today=DAY)["reason"] == "세균수 기준 부적합"
    assert recalls.find("녹차모찌 20개입", today=DAY) is None  # 이름의 일부만 같다
    assert recalls.find("인도산 강황가루 300g", today=DAY) is None  # 여러 회사가 쓰는 이름
    assert recalls.find("샘그린유통 강황가루 300g", today=DAY)
    assert recalls.find("마루터 목장 플레인 요거트 500ml", today=DAY) is None  # 소비기한이 지난 물량
    assert recalls.find("마루터 목장 플레인 요거트 500ml", today=date(2026, 12, 22))
    assert not any("냄비" in r["name"] for r in recalls.table())
    text = fr.OUT.read_text(encoding="utf-8")
    assert "031-000" not in text and "경기도" not in text  # 업체 연락처·주소는 담지 않는다


def test_no_file_changes_nothing():
    items = [{"product_name": "녹차모찌 붕어빵"}]
    assert recalls.visible(items) == (items, 0) and recalls.note("녹차모찌 붕어빵") is None


def test_coupang_search_drops_recalled(data, monkeypatch):
    fr.main(["--csv", str(_write(data, *ITEMS))])
    got = [
        {"product_id": "1", "product_name": "녹차모찌 붕어빵 500g"},
        {"product_id": "2", "product_name": "팥 붕어빵 500g"},
    ]
    monkeypatch.setattr(coupang_api, "_search_coupang_products_cached", lambda k, n: got)
    assert [i["product_id"] for i in coupang_api.search_coupang_products("붕어빵", 10)] == ["2"]


def test_customer_is_told_why_and_not_told_the_item_itself_is_recalled(data):
    fr.main(["--csv", str(_write(data, *ITEMS))])
    said = recalls.note("녹차모찌 붕어빵 추천해 줘")
    assert "이름이 같은 상품은 추천에서 뺐어요" in said and "2027-10-29" in said and "API" not in said
    assert recalls.note("붕어빵 추천해 줘") is None


def test_empty_answer_keeps_last_list(data):
    fr.main(["--csv", str(_write(data, *ITEMS))])
    before = fr.OUT.read_bytes()
    assert fr.main(["--csv", str(_write(data, ITEMS[3]))]) == 1
    assert fr.OUT.read_bytes() == before


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("(소비기한) 2027-10-29", "2027-10-29"),
        ("①2029.3.10, ②2029.7.1", "2029-07-01"),
        ("'27.04.01., '27.05.20.", "2027-05-20"),
        ("20271130", "2027-11-30"),
        ("2027. 5. 21.", "2027-05-21"),
        ("제조일로부터 6개월", "2027-06-21"),
        ("생산년도 : 2026년", "2027-12-17"),
        ("해당사항없음", "2027-12-17"),
    ],
)
def test_until(text, want):
    assert fr.until(text, date(2026, 12, 17)).isoformat() == want


def test_short_expiry():
    assert fr.short("(소비기한) 2027-10-29") == "2027-10-29" and fr.short("해당사항없음") == ""
    long = fr.short("(소비기한) " + ", ".join(["2027-10-29"] * 9))
    assert long.endswith("2027-10-29 등") and len(long) <= 63


def test_api_error_keeps_last_list(data, monkeypatch, capsys):
    monkeypatch.setattr(fr, "env_values", lambda: {"FOODSAFETY_API_KEY": "secret-key"})

    def boom(url, timeout):
        raise OSError(url)

    monkeypatch.setattr(fr.urllib.request, "urlopen", boom)
    assert fr.main([]) == 1
    assert "secret-key" not in capsys.readouterr().out and not fr.OUT.exists()


def _c006(report, raw, order):
    return {"PRDLST_REPORT_NO": report, "PRDLST_NM": "플레인 요거트", "BSSH_NM": "라목장", "PRDLST_DCNM": "농후발효유",
            "RAWMTRL_NM": raw, "RAWMTRL_ORDNO": order, "PRMS_DT": "20200101", "CHNG_DT": "20261220"}  # fmt: skip


def test_livestock_rows_join_by_report_number_and_keep_what_was_there(data):
    with fl.OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fl.COLS)
        w.writeheader()
        w.writerow(dict.fromkeys(fl.COLS, "") | {"report": "1", "name": "강황가루", "raw": "강황"})
    src = _write(data, _c006("20001", "유산균, 원유", "2,1"), _c006("99999", "원유", "1"))
    assert fl.main(["--csv", str(src)]) == 0
    with fl.OUT.open(encoding="utf-8", newline="") as f:
        rows = {r["report"]: r["raw"] for r in csv.DictReader(f)}
    assert rows == {"1": "강황", "20001": "원유, 유산균"}


@pytest.mark.parametrize(
    ("raw", "order", "want"),
    [("a, b, c", "3,1,2", "b, c, a"), ("a, b", "1", "a, b"), ("a, b", None, "a, b"), ("a, b", "1,1", "a, b")],
)
def test_livestock_order(raw, order, want):
    assert fl.ordered(raw, order) == want
