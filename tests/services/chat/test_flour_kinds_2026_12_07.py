"""2026-12-07 사용자 PDF: '밀가루 종류와 사용용도' — 레시피로 빠져 요리 이름이 '밀가루 사용용'이 되고 AI 가 되물었다.
종류·용도 질문은 식품 상담으로, 밀가루는 출처 있는 저장본(selection_guides.json)으로 답한다."""
from app.services.ai import guides
from app.services.chat import food_knowledge, food_tips
from app.services.recipe_chat.service import RecipeChat


def test_kinds_questions_are_food_questions():
    for t in ("밀가루 종류와 사용용도", "강력분 중력분 차이", "밀가루 용도별로 알려줘", "부침가루 사용 용도"):
        assert food_tips.is_food_question(t), t
        assert "품종" in food_knowledge.topics(t), t
    for t in ("밀가루 추천해줘", "김치찌개 만드는 법"):
        assert not food_tips.is_food_question(t), t


def test_dish_name_never_takes_kinds_words():
    assert RecipeChat._dish_from("밀가루 종류와 사용용도") == "밀가루"


def test_flour_guide_has_sourced_kinds():
    name, g = guides.find("밀가루", "밀가루 종류와 사용용도")
    assert name == "밀가루" and g.get("kinds")
    kinds = [v["name"] for v in g["varieties"]]
    assert kinds[:3] == ["강력분", "중력분", "박력분"] and "티포 00(Tipo 00) 밀가루 · 이탈리아" in kinds and "세몰리나" in kinds
    srcs = guides.data()["sources"]
    for item in g["varieties"] + g["tips"] + g["storage"]:
        for k in ([item["src"]] if isinstance(item["src"], str) else item["src"]):
            assert k in srcs and srcs[k]["url"].startswith("https://")
    assert guides.find("강력분", "강력분 중력분 차이")[0] == "밀가루"


def test_question_words_are_not_searched():
    # 2026-12-07 사용자 PDF: '밀가루 종류와 사용용도'를 문장 그대로 쿠팡에서 찾아 0건
    from app.services.chat import service as S

    for text, want in (("밀가루 종류와 사용용도", "밀가루"), ("과메기가 뭐야?", "과메기"), ("과메기 설명해 줘", "과메기"),
                       ("과메기에 대해 알려줘", "과메기"), ("올리브유 용도", "올리브유")):
        assert S.shopping_terms(S._ASK_WORDS.sub(" ", text).strip())[0] == want, text


def test_flour_answer_sections_and_names():
    # 2026-12-07 사용자·외부 검토: 'Tipo 00' 정확한 이름 · 분류 기준을 나눠서 · 첫 답에 단백질 경계 수치 없이
    name, g = guides.find("밀가루", "밀가루 종류와 사용용도")
    md, srcs = guides.render_md(name, g, about=True)
    assert "티포 00(Tipo 00) 밀가루" in md and "이탈리아 00 밀가루" not in md
    assert "기본 3종" in md and "다른 기준으로 나뉘는 가루" in md and "보관" in md
    assert "12% 이상" not in md and "9.5" not in md
    assert all(x.get("url", "").startswith("https://") for x in srcs)
