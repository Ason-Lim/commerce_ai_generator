"""trendguide 가 무엇인지 묻는 말 (2026-12-18 사용자: 정체성을 묻는 대화가 없다). 상품 검색·급상승 목록으로 보내지 않는다."""

from __future__ import annotations

import pytest

from app.services.chat import about_us
from tests.dialog_eval.world import World


@pytest.fixture
def ask(sqlite_db):
    def run(*says):
        w = World(sqlite_db)
        return [w.ask(s) for s in says][-1]

    return run


@pytest.mark.parametrize(
    "text, part",
    [
        ("트렌드가이드가 뭐야?", "식품을 고르는 걸 돕는 AI"),  # 급상승 목록으로 갔다
        ("trendguide가 뭐야", "식품을 고르는 걸 돕는 AI"),
        ("무슨 서비스야?", "직접 물건을 파는 곳은 아니고"),  # 상품 검색으로 갔다
        ("여기 뭐하는 곳이야?", "상품 찾기·비교"),
        ("넌 뭘 할 수 있어?", "요즘 뜨는 식품"),
        ("트렌드가이드는 뭘 잘해?", "레시피"),
        ("너 누구야?", "trendguide"),
        ("누구냐 넌", "trendguide"),  # 12-18 화면: 첫인사로 답했다
        ("넌 정체가 뭐야?", "trendguide"),
        ("누구세요", "trendguide"),
        ("너 이름이 뭐야?", "사람이 아니라"),
        ("너 AI야?", "Trendguide AI입니다."),
        ("너 챗GPT야?", "Trendguide AI입니다."),
        ("사람이 답하는 거야?", "Trendguide AI입니다."),
        ("누가 만든 거야?", "trendguide에서 만들었습니다."),
        ("어느 회사에서 만들었어?", "trendguide에서 만들었습니다."),
        ("쿠팡이랑 무슨 관계야?", "쿠팡 파트너스"),
        ("왜 쿠팡만 나와?", "네이버 쇼핑 검색 링크"),
        ("너 쿠팡 거야?", "같은 회사는 아니에요"),
        ("무료야?", "무료"),
        ("가격은 실시간이야?", "확인 시각"),
        ("다른 쇼핑몰이랑 뭐가 달라?", "고르는 걸 돕는 곳"),
        ("쿠팡에서 바로 검색하면 되지 않아?", "같은 기준"),
        ("믿어도 돼?", "틀릴 수 있어요"),
        ("추천 순서는 어떻게 정해?", "수수료 순서가 아니에요"),
        ("너 맛 볼 수 있어?", "직접 맛을 볼 수는 없어요"),
        ("트렌드가이드 이름은 왜 그렇게 지었어?", "가이드(안내)"),
        # 12-18 검토 문서 두 개에서 고른 것
        ("꼭 유행하는 것만 추천해?", "유행은 참고 정보"),
        ("그럼 네가 제일 좋은 걸 골라주는 거야?", "이유와 함께"),
        ("검색량이 많이 늘었으면 맛있다는 뜻이야?", "그 뜻은 아니에요"),
        ("나는 유행보다 가성비가 중요해.", "가격과 필요한 양"),
        ("상품을 안 사도 이용할 수 있어?", "사지 않아도"),
        ("리뷰도 다 읽어 보고 추천해?", "리뷰는 읽지 않아요"),
        ("그럼 뭘 보고 추천한 거야?", "중량·개수"),
        ("트렌드는 뭘 기준으로 골라?", "네이버 데이터랩"),
        ("뜨는 이유는 어떻게 알아?", "짐작한 것"),
    ],
)
def test_who_we_are(ask, text, part):
    got = ask(text)
    assert got["stage"] == "about_us" and not got["queries"] and not got["items"] and part in got["text"]


@pytest.mark.parametrize(
    "text",
    [
        "사과 추천해 줘",
        "이 사과 믿어도 돼?",
        "유기농 믿어도 돼?",
        "가격 정확한 사과 찾아줘",
        "무료 배송 사과",
        "AI 추천 사과",
        "누가 먹어도 맛있는 거",
        "2번 믿어도 돼?",
        "이름 없는 과자",
        "귤 무료배송 되는 거",
        "오늘 뭐 먹지?",
    ],
)
def test_food_requests_are_not_identity(text):
    assert about_us.topic(text) is None


def test_game_continues_after_asking(ask):
    got = ask("내 마음을 맞춰봐", "너 AI야?", "바삭한 거")
    assert got["stage"] == "guess"


def test_answers_say_nothing_we_cannot_back():
    """수수료·AI 이용은 이용약관·AI 고지에 적힌 대로만 — 숫자·운영사 이름을 지어내지 않는다."""
    for name in {n for n, _ in about_us._TOPICS}:
        md, chips = about_us.answer(name)
        assert md and chips and not any(c.isdigit() for c in md.replace("100g", ""))


def test_first_answer_offers_where_to_start():
    assert about_us.answer("what")[1][:2] == ["요즘 뜨는 식품 뭐야?", "내 마음을 맞춰봐"]


@pytest.mark.parametrize(
    "text",
    [
        "간편하게 데워 먹는 걸로 찾아줘",
        "간편헤 대워 먹는 걸로 찾아줘",  # 12-18 화면: 오타를 '대워'로 검색했다
        "간편하게 데펴 먹는 거",
        "전자레인지로 바로 먹는 거 추천해줘",
        "간편식 추천해 줘",
        "간편하게 먹을 수 있는 아침 추천해줘",
    ],
)
def test_easy_cooking_is_a_condition_not_a_product(ask, text):
    """'간편하게 데워 먹는'을 상품 이름으로 찾았다 (12-18 사용자 PDF)."""
    got = ask(text)
    assert got["stage"] == "ask_easy" and not got["queries"] and "죽·수프" in got["text"]


def test_easy_then_food(ask):
    assert ask("먹고 싶은 거 맞혀봐.", "간편하게 데워 먹는 걸로 찾아줘.", "국밥. 너무 맵지는 않게.")["queries"] == [
        "국밥"
    ]
    assert ask("간편하게 데워 먹는 걸로 찾아줘", "죽")["queries"] == ["즉석죽"]


@pytest.mark.parametrize("text, query", [("데워 먹는 국밥 추천해 줘", "국밥"), ("렌지에 돌려 먹는 만두", "만두")])
def test_easy_words_are_not_searched(ask, text, query):
    assert ask(text)["queries"][0] == query


@pytest.mark.parametrize("text", ["누구나 좋아하는 과자", "대원 김치 추천해 줘", "누구 선물로 좋은 한과"])
def test_not_identity_or_easy(text):
    """'누구나'·'대원'은 정체성·간편식 질문이 아니다."""
    assert about_us.topic(text) is None and not about_us.easy_only(text)
