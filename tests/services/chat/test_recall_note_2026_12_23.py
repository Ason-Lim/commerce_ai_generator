"""2026-12-23 회수·판매중지 제품을 이름으로 찾으면 — 추천에는 없고, 왜 없는지 말한다."""

from __future__ import annotations

import csv

from app.services.commerce import recalls
from tests.dialog_eval.world import World

COLS = "name,maker,reason,grade,kind,barcode,report,expiry,date,until,need_maker".split(",")


def test_recalled_product_is_explained(sqlite_db, monkeypatch, tmp_path):
    path = tmp_path / "recalls.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        w.writerow(dict.fromkeys(COLS, "") | {"name": "별밤목장 유기농 사과", "maker": "별밤목장", "reason": "잔류농약 기준 초과",
                                              "expiry": "2099-01-01", "date": "2026-12-20", "until": "2099-01-01", "need_maker": "0"})  # fmt: skip
    monkeypatch.setattr(recalls, "PATH", path)
    w = World(sqlite_db)
    said = w.ask("별밤목장 유기농 사과 추천해 줘")["text"]
    assert "추천에서 뺐어요" in said and "잔류농약 기준 초과" in said
    assert "추천에서 뺐어요" not in w.ask("사과 추천해 줘")["text"]
