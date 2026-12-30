"""2026-12-18 사용자 '1~4번 진행': 원재료·알레르기(공공 자료, 품목제조보고번호로 잇기) · 1개 기준 영양 · 셀러 상세 OCR 영양표·알레르기."""

from __future__ import annotations

import csv

import pytest

from app.services.chat import next_say
from app.services.commerce import ingredients as ig
from app.services.commerce import nutrition
from app.services.seller import detail_ocr

N_COLS = "code,name,maker,kind,base,size,kcal,protein,fat,carb,sugar,sodium,date,report".split(",")
COOKIE = "서울우유 비요뜨 쿠키앤크림 131g 8개"
BAR = "닥터유 프로 단백질바 크런치 70g 12개"


@pytest.fixture
def data(monkeypatch, tmp_path):
    n = tmp_path / "snacks.csv"
    with n.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, N_COLS)
        w.writeheader()
        w.writerow(dict(code="1", name="비요뜨 쿠키앤크림", maker="서울우유협동조합", kind="농후발효유", base="100g",
                        size="131.000g", kcal="118", protein="3.5", fat="3.5", carb="18.5", sugar="13.74",
                        sodium="80", date="2025-12-26", report="202002671927"))  # fmt: skip
        w.writerow(dict(code="2", name="닥터유 프로 단백질바 크런치", maker="오리온", kind="과자", base="100g",
                        size="70.00g", kcal="507", protein="28", fat="25", carb="40", sugar="12.86",
                        sodium="300", date="2024-12-31", report="19830487051189"))  # fmt: skip
    i = tmp_path / "ingredients.csv"
    with i.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["report", "name", "maker", "kind", "raw", "permit", "changed"])
        w.writeheader()
        w.writerow(dict(report="19830487051189", name="닥터유 프로 단백질바 크런치", maker="오리온", kind="과자",
                        raw="식물성유지, 전지분유, 두류가공품, 땅콩버터, 분리대두단백, 코코아버터, 복숭아향, 백설탕",
                        permit="20240101", changed="20241231"))  # fmt: skip
    monkeypatch.setattr(nutrition, "PATH", n)
    monkeypatch.setattr(ig, "PATH", i)
    return tmp_path


def _qr(tmp_path, monkeypatch, *rows):
    q = tmp_path / "foodqr.csv"
    with q.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["barcode", "report", "name", "maker", "allergens", "facility", "raw", "updated"])
        w.writeheader()
        for r in rows:
            w.writerow(r)
    monkeypatch.setattr(ig, "QR_PATH", q)


@pytest.mark.parametrize(
    ("raw", "want"),
    [
        ("밀가루, 탈지분유, 계란", ["우유", "알류", "밀"]),
        ("땅콩버터, 코코아버터, 카카오버터", ["땅콩"]),  # 땅콩버터·코코아버터는 우유가 아니다
        ("메밀가루, 밀크향분말", ["메밀"]),  # 메밀가루·밀크향은 밀이 아니다
        ("건조덩굴월귤, 둥굴레", []),  # 덩굴·둥굴레는 굴이 아니다
        ("불닭소스, 돼지감자", []),
        ("복숭아향, 소고기맛분말", []),  # 향료·맛 이름은 성분으로 세지 않는다
        ("굴소스, 새우", ["새우", "조개류"]),
        ("콩기름(대두유), 정제수", ["대두"]),
    ],
)
def test_allergens_only_written_ones(raw, want):
    assert sorted(a for a, _ in ig.allergens(raw)) == sorted(want)


def test_items_keep_brackets():
    assert ig.items("콩기름(대두유, 정제), 설탕") == ["콩기름(대두유, 정제)", "설탕"]


def test_line_joins_by_report_number(data):
    got = ig.line(BAR)
    assert got.startswith("원재료(식약처 품목제조보고")
    assert "우유(전지분유)" in got and "땅콩(땅콩버터)" in got and "대두(분리대두단백)" in got
    assert "가공품" in got and ig.CHECK in got
    assert ig.line(COOKIE) is None  # 영양 자료는 있지만 원재료 자료가 없다 (축산물)
    assert ig.line("오리온 초코파이 12개") is None  # 같은 제품이 확인되지 않으면 아무것도 말하지 않는다


def test_per_unit_only_same_weight(data):
    fact = nutrition.find(COOKIE)
    assert (
        ig.per_unit(COOKIE, fact) == "1개(131g) 기준 열량 약 155kcal · 당류 약 18g · 단백질 약 5g (100g당 값으로 계산)"
    )
    assert ig.per_unit("서울우유 비요뜨 쿠키앤크림 4개", fact) is None  # 낱개 중량을 모름
    assert ig.per_unit(COOKIE, None) is None


def _card(title):
    return {"title": title, "price": 9900}


def test_nth_answer_ingredients(data):
    out = "\n".join(next_say.nth_md({"n": 1, "attrs": ["원재료"]}, _card(BAR), 3))
    assert "**원재료**" in out and "땅콩(땅콩버터)" in out
    out = "\n".join(next_say.nth_md({"n": 1, "attrs": ["원재료"]}, _card("오리온 초코파이 바나나 12개"), 3))
    assert "모르겠어요" in out and "들어 있지 않은 것은 아니에요" in out


def test_nth_answer_nutrition_per_unit(data):
    out = "\n".join(next_say.nth_md({"n": 1, "attrs": ["영양"]}, _card(COOKIE), 3))
    assert "식약처 자료" in out and "1개(131g) 기준" in out


@pytest.mark.parametrize("text", ["두 번째 거 원재료 뭐야", "1번 알레르기 성분 있어?", "세 번째 거 우유 들어가?"])
def test_attr_detect(text):
    assert next_say.ATTRS["원재료"].search(text)


OCR = """영양정보 총 내용량 138 g 200 kcal
나트륨 100 mg 5%
탄수화물 25 g 8%
당류 22 g 22%
지방 8 g 15%
트랜스지방 0 g
포화지방 5 g 33%
단백질 7 g 13%
알레르기 유발물질: 우유, 대두 함유
이 제품은 밀, 땅콩, 계란을 사용한 제품과 같은 제조시설에서 제조하고 있습니다."""


def test_ocr_nutrition_table():
    got = detail_ocr.nutrition_facts(OCR)["value"]
    assert got == ("총 내용량 138g · 열량 200kcal · 나트륨 100mg · 탄수화물 25g · 당류 22g · 지방 8g · "
                   "트랜스지방 0g · 포화지방 5g · 단백질 7g")  # fmt: skip
    assert detail_ocr.nutrition_facts("원산지 국산\n중량 1kg 3팩") is None


def test_ocr_allergy_keeps_facility_apart():
    got = detail_ocr.allergy_facts(OCR)["value"]
    assert got.startswith("함유: 우유, 대두 · 같은 제조시설: 계란, 땅콩, 밀")
    assert "판매자 확인" in got


QR = dict(barcode="8801117", report="19830487051189", name="닥터유 프로 단백질바 크런치", maker="오리온",
          allergens="우유|대두|땅콩", facility="밀|&nbsp;호두|조개류(전복,홍합포함)",
          raw="땅콩버터, 분리대두단백, 전지분유, 백설탕", updated="2026-11-01")  # fmt: skip


def test_foodqr_label_comes_first(data, monkeypatch):
    _qr(data, monkeypatch, QR)
    got = ig.line(BAR)
    assert got.startswith("알레르기 표시(푸드QR, 제조사 등록): 우유·대두·땅콩 함유")
    assert "같은 제조시설: 밀·호두·조개류(전복,홍합포함) (함유가 아니에요)" in got
    assert "원재료: 땅콩버터, 분리대두단백, 전지분유, 백설탕" in got


def test_foodqr_conflicting_barcodes_fall_back(data, monkeypatch):
    _qr(data, monkeypatch, QR, dict(QR, barcode="8801118", allergens="우유|대두"))
    assert ig.label(BAR) is None
    assert ig.line(BAR).startswith("원재료(식약처 품목제조보고")  # 표시가 엇갈리면 품목제조보고 원재료로


def test_foodqr_blank_is_not_none(data, monkeypatch):
    _qr(data, monkeypatch, dict(QR, allergens="", facility=""))
    got = ig.line(BAR)
    assert "등록되어 있지 않아요" in got and "없다는 뜻인지는 포장에서" in got


def test_scripts_helpers():
    import importlib
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[3] / "scripts"
    sys.path.insert(0, str(root))
    try:
        qr = importlib.import_module("fetch_foodqr")
        key = importlib.import_module("set_api_key")
    finally:
        sys.path.remove(str(root))
    assert qr.facility_names("이제품은메밀,땅콩,조개류(전복,홍합포함),잣을사용한제품과같은제조시설에서제조") == [
        "메밀", "땅콩", "조개류(전복,홍합포함)", "잣"]  # fmt: skip
    assert qr.plain('<a><span>멥쌀(<p class="bold">국산</p>)</span></a>,  <span>정제수</span>') == "멥쌀(국산), 정제수"
    assert key.put("A=1\nFOODQR_API_KEY=old\n", "FOODQR_API_KEY", "new") == "A=1\nFOODQR_API_KEY=new\n"
    assert key.put("A=1", "X", "y") == "A=1\nX=y\n"
