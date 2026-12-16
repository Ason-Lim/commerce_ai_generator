"""준비 목록 보관·복원 (2026-12-10 사용자 결정 · claude/dialog_algorithm_design_2026-12-10.md 4절).

사례집 E1 48·48 후속 / G20: 요리를 바꾸면 앞 목록은 보관, 보관 조건은 새 요리에 쓰지 않음, '○○ 이어서'로 다시 찾지 않고 복원.
"""
from __future__ import annotations

import json

from app.services.chat import plan_archive


def _texts(res) -> str:
    return json.dumps(res.get("blocks") or res, ensure_ascii=False)


# ── 순수 함수 ────────────────────────────────────────────────────────────────
def test_stash_keeps_everything_and_clears_active_memory():
    st = {"plan": None, "kimchi_ctx": {"main_kg": 20, "region": "전라도", "have": ["마늘"]}, "turns": []}
    out = plan_archive.stash(st, 5, now=1)
    assert out["kimchi_ctx"] is None and out["kimchi_parked"] is True
    assert out["plan_archive"][0]["dish"] == "김장" and out["plan_archive"][0]["kimchi_ctx"]["region"] == "전라도"


def test_archive_is_not_trimmed_by_count_and_same_dish_replaces():
    st = {}
    for i, d in enumerate(["알리오 올리오", "봉골레", "김장", "딸기 인절미", "알리오 올리오"]):
        st = dict(st, plan={"dish": {"name": d}, "items": []})
        st = plan_archive.stash(st, i, now=i)
    dishes = [e["dish"] for e in st["plan_archive"]]
    assert sorted(dishes) == sorted(["봉골레", "김장", "딸기 인절미", "알리오 올리오"])   # 4개 — 3개로 자르지 않음
    assert plan_archive.quick(st) == ["알리오 올리오", "딸기 인절미", "김장"]                 # 칩은 최근 3개만


def test_resume_target_needs_resume_word_and_archived_dish():
    st = {"plan_archive": [{"dish": "김장"}]}
    assert plan_archive.resume_target("다시 김장 이어서 하자", st) == "김장"
    assert plan_archive.resume_target("아까 김장으로 돌아가", st) == "김장"
    assert plan_archive.resume_target("김장 양념 추천해 줘", st) is None          # 이어서 말이 없으면 아님
    assert plan_archive.resume_target("봉골레 이어서", st) is None                # 보관함에 없는 요리


def test_resume_swaps_and_parks_current():
    st = {"plan": {"dish": {"name": "알리오 올리오"}, "items": []},
          "plan_archive": [{"dish": "김장", "plan": None, "kimchi_ctx": {"region": "전라도"}, "wrap_dish": None}]}
    out, entry = plan_archive.resume(st, "김장", 9, now=1)
    assert out["kimchi_ctx"] == {"region": "전라도"} and out["plan"] is None and out["kimchi_parked"] is False
    assert [e["dish"] for e in out["plan_archive"]] == ["알리오 올리오"]


def test_resume_md_flags_recheck_for_chosen():
    entry = {"dish": "알리오 올리오", "plan": {"items": [{"ingredient": "올리브유", "chosen": {"no": 2}}]}}
    md = plan_archive.resume_md(entry, [])
    assert "다시 찾지 않았어요" in md and "가격·재고를 다시 확인" in md


# ── 대화 ────────────────────────────────────────────────────────────────────
def test_kimchi_then_pasta_then_resume_kimchi(make_service, shopping):
    svc = make_service()
    sid = None
    for t in ["김장용 절임배추 20kg 추천해줘", "전라도식으로 할게", "마늘은 집에 있어"]:
        sid = svc.handle(sid, message=t)["session_id"]
    res = svc.handle(sid, message="알리오 올리오 만들고 싶어")
    assert "김장 준비 목록은 그대로 보관" in _texts(res)
    # 보관 뒤 '생강은 집에 있어'는 김장 기억으로 가지 않는다 (보관 조건이 새 요리에 번지지 않음)
    res = svc.handle(sid, message="생강은 집에 있어")
    assert "절임배추" not in _texts(res) and "전라도" not in _texts(res)
    before = len(shopping.calls)
    res = svc.handle(sid, message="김장 이어서 하자")
    assert len(shopping.calls) == before                       # 다시 찾지 않음
    txt = _texts(res)
    assert "김장 준비 목록" in txt and "다시 찾지 않았어요" in txt
    assert "전라도" in txt and "마늘" in txt
    assert "알리오 올리오" in txt                               # 지금 목록은 보관으로


def test_pasta_to_bongole_parks_pasta(make_service):
    svc = make_service()
    sid = svc.handle(None, message="알리오 올리오 만들고 싶어")["session_id"]
    res = svc.handle(sid, message="봉골레 만들고 싶어")
    assert "알리오 올리오 준비 목록은 그대로 보관" in _texts(res)
    res = svc.handle(sid, message="알리오 올리오 이어서")
    assert "알리오 올리오 준비 목록" in _texts(res) and "봉골레" in _texts(res)
