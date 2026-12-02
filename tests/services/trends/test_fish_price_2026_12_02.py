"""2026-12-02 사용자: 생선 경매가는 수협·노량진·가락에서 — 대방어가 KAMIS 에 없어 행사 곡선에 가격이 안 보였다."""
from __future__ import annotations

import csv
import datetime as dt

import pytest

from app.services.trends.forecast import fish_price as F
from app.services.trends.forecast import price_link as L

# pdftotext -layout 로 뽑은 월간 리포트 표 (규격 두 줄짜리 '광어'는 이름이 따로 한 줄)
MONTHLY = """
❚ 노량진수산시장 경매가격
                                                                               (단위 : 원, 일평균시세)
                               (2.1~2.28)   (1.1~1.31)   (2.1~2.28)
            자연산1kg    11,700       19,600     22,000        21,900     87.2%    11.7%     -0.5%
    광어
            양식산1kg    20,500       19,300     20,700        20,400     -0.5%    5.7%      -1.4%
수꽃게           1kg     11,100       19,800     14,600             - -100.0% -100.0% -100.0%
 방어           1kg     16,500       19,400     17,500        10,900 -33.9% -43.8%    -37.7%
■   출처 : ㈜노량진수산시장
"""
# pypdf 는 규격 두 줄을 한 줄로 붙이고, 주간 리포트는 기간이 주 단위
WEEKLY_PYPDF = """노량진수산시장 경매가격
(12.18~12.23) (12.9~12.14) (12.16~12.21)
광어 자연산1kg 12,100 23,000 23,700 19,800 63.6% -13.9% -16.5% 양식산1kg 19,200 21,100 23,400 23,300 21.4% 10.4% -0.4%
방어 1kg 14,400 17,100 15,000 20,600 43.1% 20.5% 37.3%
■ 출처 : ㈜노량진수산시장"""


def _pick(rows, item, spec=""):
    return [(r["start"], r["end"], r["price"]) for r in rows if r["item"] == item and r["spec"] == spec]


def test_parse_monthly_years_from_reg_date():
    rows = F.parse_noryangjin_text(MONTHLY, dt.date(2026, 3, 11), "17190")
    assert _pick(rows, "방어") == [("2025-02-01", "2025-02-28", 19400), ("2026-01-01", "2026-01-31", 17500),
                                   ("2026-02-01", "2026-02-28", 10900)]
    assert _pick(rows, "광어", "양식산")[-1] == ("2026-02-01", "2026-02-28", 20400)    # 이름이 다른 줄에 있어도
    assert _pick(rows, "수꽃게")[-1][1] == "2026-01-31"                                # '-'(거래 없음)는 버린다


def test_parse_weekly_pypdf_layout():
    rows = F.parse_noryangjin_text(WEEKLY_PYPDF, dt.date(2024, 12, 27))
    assert _pick(rows, "광어", "양식산") == [("2023-12-18", "2023-12-23", 21100), ("2024-12-09", "2024-12-14", 23400),
                                          ("2024-12-16", "2024-12-21", 23300)]
    assert _pick(rows, "방어")[-1] == ("2024-12-16", "2024-12-21", 20600)


def test_fish_keyword_matching():
    assert F.fish_for("대방어")["item"] == "방어" and F.fish_for("광어회")["item"] == "넙치"
    assert F.fish_for("제주 은갈치")["item"] == "갈치류"
    assert F.fish_for("대구막창") is None and F.fish_for("생대구")["item"] == "대구"   # 지명과 겹치는 말은 정확히 같을 때만
    assert F.fish_for("떡볶이") is None


def test_aggregate_wipan_weighted():
    raw = [{"수산물표준코드명": "방어", "어종상태명": "활어", "위판일자": "2026-10-01", "위판중량": "10", "위판금액": "50000"},
           {"수산물표준코드명": "방어", "어종상태명": "활어", "위판일자": "2026-10-01", "위판중량": "30", "위판금액": "210000"},
           {"수산물표준코드명": "방어", "어종상태명": "활어", "위판일자": "2026-10-01", "위판중량": "0", "위판금액": "9"},
           {"수산물표준코드명": "방어", "어종상태명": "선어", "위판일자": "2026-10-01", "위판중량": "x", "위판금액": "1"}]
    assert F.aggregate_wipan(raw) == [{"date": "2026-10-01", "item": "방어", "state": "활어", "count": 2, "kg": 40.0,
                                      "amount": 260000}]


@pytest.fixture
def fish(tmp_path, monkeypatch):
    wd = tmp_path / "wipan"
    wd.mkdir()
    with open(wd / "20261031.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=F.WIPAN_COLS)
        w.writeheader()
        for i in range(31):
            d = f"2026-10-{i + 1:02d}"
            w.writerow({"date": d, "item": "방어", "state": "선어", "count": 3, "kg": 100, "amount": 200000})
            w.writerow({"date": d, "item": "방어", "state": "활어", "count": 5, "kg": 100, "amount": 500000 + i * 1000})
            w.writerow({"date": d, "item": "넙치", "state": "활어", "count": 5, "kg": 10, "amount": 230000})
    ny = tmp_path / "noryangjin.csv"
    rows = F.parse_noryangjin_text(MONTHLY, dt.date(2026, 3, 11), "a") + \
        F.parse_noryangjin_text(WEEKLY_PYPDF, dt.date(2024, 12, 27), "b")
    with open(ny, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=F.NY_COLS)
        w.writeheader()
        w.writerows(rows)
    monkeypatch.setattr(F, "WIPAN_DIR", wd)
    monkeypatch.setattr(F, "NORYANG", ny)
    F._wipan.cache_clear()
    F._noryang.cache_clear()
    monkeypatch.setattr(L, "WHOLESALE", tmp_path / "none_w.csv")     # KAMIS 비움 → 생선 경로
    monkeypatch.setattr(L, "RETAIL", tmp_path / "none_r.csv")
    return tmp_path


def test_series_wipan_live_first_and_step(fish):
    r = L.price_series("방어", start="2026-10-01")                  # 노량진 기록이 이 기간엔 없어 위판
    assert r["status"] == "ok" and r["cls"] == "wipan" and r["item"] == "방어 (활어)"
    assert r["series"][0] == ["2026-10-01", 5000] and r["series"][-1] == ["2026-10-31", 5300]
    # 노량진이 두 달 넘게 더 길면 노량진 (위판 백필 전에도 지난해 행사와 비교)
    r = L.price_series("대방어")
    assert r["cls"] == "noryangjin" and r["cls_label"] == "노량진 경락"
    ser = dict(r["series"])
    assert ser["2024-12-18"] == 20600 and ser["2024-12-10"] == 15000 and ser["2026-02-15"] == 10900
    assert "2024-12-15" not in ser                                   # 기간 밖 날은 비운다


def test_noryang_overlap_prefers_week(fish, tmp_path):
    with open(F.NORYANG, "a", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerow(["2024-12-01", "2024-12-31", "방어", "", "18800", "c", "2025-01-09"])
    F._noryang.cache_clear()
    ser = dict(F.noryang_series("방어", "", None, None))
    assert ser["2024-12-18"] == 20600 and ser["2024-12-05"] == 18800


def test_event_change_on_fish(fish):
    r = L.price_series("대방어")
    ch = L.event_change(r["series"], dt.date(2024, 12, 21), base=(-12, -7), near=(-3, 0))
    assert ch == {"base": 15000, "near": 20600, "pct": 37.3}
