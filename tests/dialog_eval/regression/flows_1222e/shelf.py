"""랍스터 가짜 상품 — 활·자숙·냉동·대용량, 배송비를 아는 것과 모르는 것을 섞었다."""

from tests.services.chat.test_evoo_retry_2026_11_22 import _cp
from tests.services.chat.test_trend_snack_2026_12_18 import _ship

LOBSTER = [
    _cp("캐나다산 활랍스터 1마리", 32900, 3001),
    _ship("활 랍스터 600g 1마리", 38900, 3002, 0),
    _cp("자숙 랍스터 500g 1마리", 21900, 3003),
    _cp("활랍스터 12kg 업소용", 219000, 3004),
    _cp("냉동 랍스터 테일 400g", 25900, 3005),
]
