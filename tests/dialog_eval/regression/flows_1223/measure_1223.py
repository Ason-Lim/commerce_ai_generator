"""측정기 (2026-12-23, PR 271 뒤) — 새로 받은 세 묶음(90장면)을 새 대화에서 차례대로 말하고 답·상태·실행만 적는다.

앱 코드는 고치지 않는다. 앞 측정기(regression/flows_1222d)에 이번 묶음에 나오는 식품의 가짜 상품만 더했다
(조건에 맞는 것과 어기는 것을 함께 둔다). 실행: ADHOC_FILE=... ADHOC_OUT=... pytest 이 파일 -q -s
"""

from __future__ import annotations

import json

from tests.dialog_eval.regression.flows_1221d.measure_1221d import REPORT
from tests.dialog_eval.regression.flows_1222 import measure_1222 as first
from tests.dialog_eval.regression.flows_1222d import measure_1222d as prev
from tests.dialog_eval.regression.flows_1222e.shelf import LOBSTER
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp
from tests.services.chat.test_trend_snack_2026_12_18 import _ship

MORE = (
    (r"랍스터|바닷가재", LOBSTER),
    (r"고등어", [
        _cp("국내산 손질 고등어 5마리 냉동", 18900, 4001),
        _cp("노르웨이산 순살 고등어 10팩", 24900, 4002),
        _cp("순살 고등어 국내 제조 1kg", 16900, 4003),
        _cp("고등어조림 양념 소스 500g", 5900, 4004),
    ]),
    (r"만두(?! ?전골)", [
        _ship("냉동 고기왕만두 1.4kg", 12900, 4011, 0),
        _cp("냉동 김치만두 400g 3봉", 10900, 4012),
        _ship("냉동 새우 물만두 370g", 5900, 4013, 3000),
        _cp("만두피 500g", 3900, 4014),
    ]),
    (r"한끼통살|허닭", [
        _cp("한끼통살 수비드 닭가슴살 100g 10팩", 21900, 4021),
        _cp("허닭 닭가슴살 스테이크 100g 10팩", 20900, 4022),
    ]),
)

NAMES = ("홍화씨오일", "두바이쫀득쿠키", "밀푀유나베", "딸기케이크", "동지팥죽", "곤약젤리", "과메기", "양배추전")


def test_adhoc(sqlite_db, monkeypatch, tmp_path):
    # 실제 급상승 리포트는 맥에만 있다 — 없으면 이름만 있는 시험용 목록 (숫자는 모두 지어낸 시험 값)
    if not (first.ROOT / "var/trends/surge_2026-12-22.json").exists():
        one = REPORT["items"][0]
        report = {**REPORT, "items": [{**one, "keyword": k} for k in NAMES]}
        (tmp_path / "var/trends").mkdir(parents=True)
        (tmp_path / "var/trends/surge_2026-12-22.json").write_text(json.dumps(report, ensure_ascii=False))
        monkeypatch.setattr(first, "ROOT", tmp_path)
    monkeypatch.setattr(prev, "MORE", MORE + prev.MORE)
    prev.test_adhoc(sqlite_db, monkeypatch)
