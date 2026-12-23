"""측정기 (2026-12-23, PR 272 뒤) — 특정 시나리오 12장면. 받은 자료의 가상 상품(전골 밀키트 셋, 저녁 밀키트 셋)을 그대로 둔다.

가격은 모두 시험용이다. 실행: ADHOC_FILE=... ADHOC_OUT=... pytest 이 파일 -q -s
"""

from __future__ import annotations

from tests.dialog_eval.regression.flows_1222d import measure_1222d as prev
from tests.dialog_eval.regression.flows_1223 import measure_1223 as last
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp
from tests.services.chat.test_trend_snack_2026_12_18 import _ship


def _free(name, price, item_id):
    """쿠팡이 주는 모양 그대로 — 무료배송은 배송비 0원이 아니라 표시로 온다."""
    return dict(_cp(name, price, item_id), is_free_shipping=True)


MORE = (
    (
        r"전골",
        [
            _ship("소고기 전골 밀키트 2인분", 14900, 5001, 3000),
            _free("버섯 전골 밀키트 4인분", 28900, 5002),
            _cp("전골 밀키트 1kg", 19900, 5003),
        ],
    ),
    (
        r"밀키트",
        [
            _ship("소고기 샤브샤브 밀키트 2인분", 15900, 5011, 3000),
            _free("10분 완성 부대찌개 밀키트 2~3인분", 12900, 5012),
            _ship("감바스 알 아히요 밀키트", 14500, 5013, 3500),
        ],
    ),
    (
        r"식혜",
        [
            _ship("전통 엿기름 수제 식혜 1.5L", 8900, 5021, 3000),
            _cp("무가당 단호박 식혜 500ml 3병", 11900, 5022),
            _cp("수정과 1.5L", 7900, 5023),
            _cp("식혜 만들기 엿기름 가루 1kg", 6900, 5024),
        ],
    ),
    (
        r"유과",
        [
            _ship("찹쌀 유과 300g", 9900, 5031, 3000),
            _cp("전통 쌀유과 500g", 15900, 5032),
            _free("수제 유과 선물세트 1kg", 32000, 5033),
            _cp("유과 틀 제조 도구", 12000, 5034),
            _free("미니 유과 개별포장 400g", 13900, 5035),
            _cp("유과 바탕 반대기 재료 1kg", 11000, 5036),
            _cp("미니약과 1kg", 9900, 5037),
        ],
    ),
    (
        r"한과",
        [
            _cp("전통 한과 선물세트 1호", 29900, 5041),
            _ship("모둠 한과 가정용 500g", 12900, 5042, 3000),
            _cp("한과 만들기 체험 키트", 15000, 5043),
        ],
    ),
)


def test_adhoc(sqlite_db, monkeypatch, tmp_path):
    monkeypatch.setattr(last, "MORE", MORE + last.MORE)
    last.test_adhoc(sqlite_db, monkeypatch, tmp_path)
    assert prev.MORE
