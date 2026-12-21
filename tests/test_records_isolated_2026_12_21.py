"""시험은 운영 기록 파일에 쓰지 않는다 (2026-12-21: 가짜 식품 안전 신고와 노출 중지 상품이 실제 var/cs 에 들어갔다)."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_record_stores_are_outside_the_repository():
    from app.services.affiliate import naver_shopping_connect as sc
    from app.services.chat import answer_feedback
    from app.services.cs import blocked, review, tickets

    for path in (tickets.store_dir(), blocked._path(), review._dir(), answer_feedback.default_path(), sc.DB_PATH):
        assert Path(path).is_absolute() and ROOT not in Path(path).resolve().parents, path


def test_no_operator_alert_and_no_link_queue():
    assert os.environ["OPERATOR_NOTIFY"] == "off"
    assert os.environ["SC_REQUEST_QUEUE"] == "0"
