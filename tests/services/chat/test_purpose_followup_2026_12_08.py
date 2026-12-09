"""2026-12-08 GPT 검토(단감 → '샐러드할때 넣을 단감 추천해 주세요'): 같은 8개 목록을 같은 순서로 다시 보여 줬다.

용도를 덧붙인 이어지는 질문 → 용도 기준(일반 정보) · 앞 후보 상품명 표기(판매자 표기라고 밝힘) · 필요한 양 질문 ·
앞 목록은 다시 붙이지 않고 칩으로. 새로 검색하지 않는다.
"""

from __future__ import annotations

from app.services.chat import purpose
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.conftest import FakeShopping

DANGAM = [
    ("농가직송 진영 햇 단감, 1박스, 10kg (혼합)", 15000),
    ("맛있으면 단감 아삭달콤 경남 햇 단감, 1박스, 단감 10kg(40-80과내외) 혼합", 17900),
    ("경남 단감 가정용, 단감 10kg 랜덤, 1박스", 17900),
    ("초고당도 꿀맛 국내산 단감, 1박스, 10kg(중과)", 24900),
    ("최대16brix 고당도 꿀 단감", 14900),
]


def _items(rows):
    return [{"product_name": t, "price": p, "product_url": f"https://www.coupang.com/{i}", "is_coupang": True}
            for i, (t, p) in enumerate(rows)]


def _md(res):
    return "\n".join(str((b.get("data") or {}).get("md", "")) for b in res["blocks"] if isinstance(b.get("data"), dict))


def test_detect_needs_same_food_or_reference():
    assert purpose.detect("샐러드할때 넣을 단감 추천해 주세요", "단감")["purpose"] == "샐러드"
    assert purpose.detect("이 중에 샐러드용으로는 뭐가 좋아?", "단감")["purpose"] == "샐러드"
    assert purpose.detect("샐러드용 양상추 추천해줘", "단감") is None        # 다른 식품 — 평소 검색
    assert purpose.detect("단감 샐러드 레시피 알려줘", "단감") is None         # 레시피는 레시피 경로
    assert purpose.detect("단감 10kg 추천", "단감") is None                   # 용도 없음
    assert purpose.detect("단감 주스 추천해줘", "단감") is None               # 완제품 상품 이름 — 평소 검색
    assert purpose.detect("단감으로 주스 만들 건데 뭐가 좋아?", "단감")["purpose"] == "주스·즙"
    assert purpose.detect("단감 샐러드에 넣을 거 추천", "단감")["purpose"] == "샐러드"


def test_salad_followup_changes_the_answer_without_relisting(sqlite_db):
    shop = FakeShopping(items=_items(DANGAM))
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    first = svc.handle(None, message="단감 요즘 시세랑 같이 가격 보여줘")
    n_calls = len(getattr(shop, "calls", []) or [])
    res = svc.handle(first["session_id"], message="샐러드할때 넣을 단감 추천해 주세요")
    assert not [b for b in res["blocks"] if b.get("type") == "product_list"]       # 같은 목록을 다시 붙이지 않음
    assert len(getattr(shop, "calls", []) or []) == n_calls                       # 새로 찾지 않음
    md = _md(res)
    assert "샐러드용 단감" in md and "단가(같은 양 기준 가격)로 고른 것이라" in md
    assert "과육이 단단하고 무르지 않은 것" in md
    assert "'아삭'" in md and "판매자 표기라 실제 식감·상태는 확인하지 못했어요" in md   # ② 아삭달콤
    assert "모두 10kg 이상" in md and "몇 번(몇 인분)" in md and "'가정용'" not in md   # 필요한 양
    chips = [b["data"]["items"] for b in res["blocks"] if b.get("type") == "chips"][0]
    assert "단감 2kg 추천해줘" in chips and "단감 소포장 추천해줘" in chips and "단감 상품 다시 보기" in chips


def test_particle_follows_last_syllable():
    assert purpose._eul("단감") == "을" and purpose._eul("사과") == "를"
