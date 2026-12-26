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
