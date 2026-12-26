"""2026-12-26 실제 서버: 확인된 핵심 재료가 '소스'처럼 넓은 말이면 제대로 쓴 레시피도 떨어졌다."""
import pytest

from app.services.recipe_chat.ai_recipe import consistency


def _missing(core, names):
    record = {"ingredients": [{"name": n, "amount": "1큰술"} for n in names], "tools": [],
              "steps": [{"text": f"{'와 '.join(names)}를 냄비에 넣고 끓인다."}], "tips": []}
    return [p for p in consistency(record, core=core) if "재료표에 없음" in p]


@pytest.mark.parametrize("core, names", [
    (["배추", "소고기", "소스"], ["알배추", "샤부샤부용 소고기", "깻잎", "간장", "식초"]),   # 밀푀유나베
    (["배추", "육수"], ["알배추", "다시마", "물"]),
    (["오렌지", "드레싱"], ["오렌지", "올리브유", "레몬즙"]),
    (["두부", "기름"], ["두부", "식용유"]),
    (["떡", "양념"], ["떡", "고추장", "설탕"]),
    (["만두", "찍어 먹는 소스"], ["만두", "간장"]),
    (["파스타면", "소스"], ["파스타면", "생크림"]),
])
def test_broad_word_is_met_by_what_does_its_job(core, names):
    assert _missing(core, names) == []


@pytest.mark.parametrize("core, names, missing", [
    (["배추", "소고기", "소스"], ["알배추", "간장"], "소고기"),        # 다른 핵심 재료는 그대로 본다
    (["두부", "기름"], ["두부", "간장"], "기름"),
    (["핫케이크 가루", "기름"], ["핫케이크 가루", "우유"], "기름"),     # 우유는 기름이 아니다
    (["오렌지", "드레싱"], ["오렌지", "양상추"], "드레싱"),
    (["가지", "토마토소스"], ["가지", "간장"], "토마토소스"),          # 그대로 사는 소스는 넓은 말이 아니다
])
def test_a_really_missing_core_is_still_caught(core, names, missing):
    assert len(found := _missing(core, names)) == 1 and f"'{missing}'" in found[0]


def _record(names, steps, tools=()):
    return {"name": "요리", "ingredients": [{"name": n, "amount": "1개"} for n in names], "tools": list(tools),
            "steps": [{"text": t} for t in steps], "tips": []}


def test_short_name_in_the_steps_is_the_same_ingredient():
    r = _record(["떡볶이 떡", "사각 어묵", "익은 배추김치"], ["떡과 어묵을 넣어 주세요.", "김치를 깔고 끓여 주세요."])
    assert consistency(r) == []


@pytest.mark.parametrize("names, step, lost", [
    (["떡볶이 떡", "대파"], "떡볶이에 대파를 넣어 주세요.", "떡볶이 떡"),            # 요리 이름의 떡은 재료를 쓴 것이 아니다
    (["배추김치", "깍두기김치"], "김치를 넣어 주세요.", "배추김치"),                  # 둘 중 어느 것인지 모른다
    (["카레 가루", "감자"], "감자에 밀가루를 묻혀 주세요.", None),
])
def test_an_unused_ingredient_is_still_caught(names, step, lost):
    got = consistency(_record(names, [step]))
    assert any("단계에 나오지 않음" in p and (lost or names[0]) in p for p in got)


def test_rice_cake_written_as_one_word():
    r = _record(["가래떡 떡볶이떡", "라면"], ["떡과 라면을 넣어 주세요."])
    assert consistency(r) == [] and consistency(_record(["떡볶이떡"], ["떡볶이를 끓여 주세요."]))


def test_either_method_is_enough():
    r = _record(["떡"], ["냄비에 떡을 넣고 끓여 주세요."], ["냄비"])
    assert consistency(r, method="양념에 볶거나 끓이기") == []
    assert consistency(r, method="볶은 뒤 끓이기") == ["확인된 조리 방식(볶기)이 단계에 없음"]
    assert len(consistency(r, method="굽거나 튀기기")) == 2


def test_cheese_melted_on_top_is_used():
    from app.services.recipe_chat.cook_knowledge import _melted_used

    top = _record(["슬라이스 치즈(선택)"], ["불을 끄고 슬라이스 치즈를 올려 남은 열로 살짝 녹여 주세요."])
    alone = _record(["화이트초콜릿"], ["화이트초콜릿을 전자레인지에 녹여 주세요."])
    assert _melted_used(top) is None and _melted_used(alone)


def test_a_boiled_tteokbokki_is_not_missing_the_frying():
    r = dict(_record(["떡"], ["냄비에 떡을 넣고 끓여 주세요."], ["냄비"]), name="매콤 떡볶이")
    assert consistency(r, method="양념장에 떡을 넣고 볶기") == []
    assert consistency(dict(r, name="제육볶음"), method="양념장에 볶기")


def test_a_long_oil_name_is_shortened_in_the_steps():
    assert consistency(_record(["엑스트라 버진 올리브 오일"], ["올리브 오일을 둘러 주세요."])) == []
