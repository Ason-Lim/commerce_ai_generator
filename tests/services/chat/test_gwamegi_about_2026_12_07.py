"""2026-12-07 사용자: 과메기를 물으면 과메기 설명 — 출처 있는 소개 칸(selection_guides.json 'sections')으로 답한다."""
from app.services.ai import guides
from app.services.chat import food_knowledge, food_tips


def test_about_questions():
    for t in ("과메기가 뭐야?", "과메기 무슨 맛으로 먹어?", "과메기 설명해 줘", "과메기에 대해 알려줘", "과메기 유래"):
        assert food_tips.is_food_question(t) and "소개" in food_knowledge.topics(t), t
    for t in ("과메기 추천해줘", "이거 뭐야", "이 상품 설명해 줘", "추천 기준 설명해 줘", "1번 상품이 뭐야", "쿠팡 링크 뭐야"):
        assert not food_tips.asks_about(t), t


def test_gwamegi_sections_with_sources():
    name, g = guides.find("과메기", "과메기가 뭐야?")
    assert name == "과메기"
    md, srcs = guides.render_md(name, g, about=True)
    for head in ("어떤 음식인가요", "무슨 맛인가요", "종류", "산지와 제철", "고를 때 볼 곳", "먹는 법"):
        assert head in md, head
    assert "관목" in md and "통마리" in md and "배지기" in md
    all_srcs = guides.data()["sources"]
    for sec in g["sections"]:
        for it in sec["items"]:
            for k in ([it["src"]] if isinstance(it["src"], str) else it["src"]):
                assert k in all_srcs, k
            assert not food_tips._BAD_LINE.search(it["text"]), it["text"]      # 효능·가격 주장 없음
    note = guides.source_note(g, srcs)
    assert "입질의 추억" in note and "](https://" in note                       # 주소 없는 출처는 이름만, 나머지는 링크


def test_pick_question_gets_tips_only():
    name, g = guides.find("과메기", "과메기 고르는 법")
    md, _ = guides.render_md(name, g)
    assert "어떤 음식인가요" not in md and "탄력" in md
