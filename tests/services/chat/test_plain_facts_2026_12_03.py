"""2026-12-03 사용자: '경도 11.0 g·mm⁻²' 같은 어려운 문장은 풀어서 — 화면 본문은 쉬운 말, 숫자·출처는 작은 근거 줄."""
import pytest

from app.services.ai import facts
from app.services.chat import food_tips


@pytest.fixture(autouse=True)
def real_facts(monkeypatch):
    monkeypatch.setenv("VERIFIED_FACTS_FILE", str(facts.DEFAULT_FILE))  # 시험용 빈 파일 대신 실제 저장본


def test_verified_variety_note_is_plain_korean():
    got, used = facts.apply("딸기", {"varieties": [{"name": "설향", "note": "AI 문장"}, {"name": "금실", "note": "AI"}]})
    seol = got["varieties"][0]["note"]
    assert seol.startswith("수확량이 많은 대표 품종이에요. 과육은 조금 무른 편이에요")
    assert "g·mm" not in seol and "다수성" not in seol and "경도" not in seol
    assert "g·mm⁻²" in used[("variety", 0)]["evidence"]  # 숫자는 근거 줄에 남는다
    assert "저장성" not in got["varieties"][1]["note"]


def test_every_fact_with_units_has_plain_wording():
    for f in facts.all_facts():
        if any(u in f["statement"] for u in ("g·mm", "Brix", "브릭스", "다수성", "경도")):
            assert f.get("plain") and f.get("evidence"), f["id"]


def test_prompt_asks_for_plain_words_and_use_first():
    assert "전문 용어·측정 단위" in food_tips.PROMPT and "쓰임새" in food_tips.PROMPT
