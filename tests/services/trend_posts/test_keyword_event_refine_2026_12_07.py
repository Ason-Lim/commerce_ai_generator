"""2026-12-07 사용자: '출처를 대충 적어요 — AI 가 한 번 더 검토·정제해서 고객이 보기 편한 문장으로'.

적은 설명(label)은 운영 메모, 고객에게는 다듬은 문장(public_label)만 — 글·고객 화면·급상승 목록 계기 칸 모두.
"""
from __future__ import annotations

import json

from app.services.trend_posts import keyword_events as K

URL = "https://youtu.be/XAVQ1vVeJLQ"
ROUGH = ("입칠의 추억 유튜버 대방어 대체용으로 황새치 소개 , 참치회 블럭 황새치 뱃살 200g 1개 수수료 지급 · 쿠팡 보기 "
         "'가격을 알면 방어 못 먹습니다' 아는 사람만 썰어 먹는다는 '극강의 기름기' 냉동회")
GOOD = "입질의 추억 유튜브에서 방어 대신 즐길 횟감으로 냉동 황새치 뱃살을 소개했어요"


def _ask(text, calls=None):
    if calls is not None:
        calls.append(json.loads(text))
    return {"text": GOOD, "ok": True}


def test_rough_note_is_saved_and_ai_sentence_goes_to_customers(tmp_path):
    p, calls = tmp_path / "ke.csv", []
    row = K.save({"keywords": "황새치뱃살", "date": "2026-12-04", "kind": "youtube", "label": ROUGH, "url": URL},
                 path=p, ask=lambda t: _ask(t, calls))
    assert row["label"] == ROUGH and row["public_label"] == GOOD and row["public"] == GOOD
    assert calls and calls[0]["메모"] == ROUGH and calls[0]["종류"] == "유튜브" and calls[0]["출처 사이트"] == "youtu.be"
    assert K.for_keyword("황새치뱃살", p) == [{"label": GOOD, "url": URL, "date": "2026-12-04", "kind": "youtube"}]


def test_rough_note_without_ai_is_kept_but_not_shown(tmp_path):
    p = tmp_path / "ke.csv"
    row = K.save({"keywords": "황새치뱃살", "kind": "youtube", "label": ROUGH, "url": URL}, path=p, ask=None)
    assert row["public"] is None and K.for_keyword("황새치뱃살", p) == [] and not K.explained("황새치뱃살", p)


def test_ai_output_that_breaks_the_rules_is_dropped(tmp_path):
    for bad in ("200g 1개에 극강의 기름기", "쿠팡에서 수수료 지급 상품으로 소개했어요", "3만원대로 즐기는 황새치 뱃살을 소개했어요",
                "면역에 좋은 황새치 뱃살을 소개했어요", ""):
        assert K.refine({"label": ROUGH, "url": URL}, lambda t, b=bad: {"text": b, "ok": True}) == ""
    assert K.refine({"label": ROUGH, "url": URL}, lambda t: {"text": GOOD, "ok": False}) == ""
    assert K.refine({"label": ROUGH, "url": URL}, lambda t: (_ for _ in ()).throw(RuntimeError("down"))) == ""


def test_manual_customer_sentence_wins_and_edit_keeps_it_until_note_changes(tmp_path):
    p = tmp_path / "ke.csv"
    mine = "입질의 추억 유튜브가 냉동 황새치 뱃살 손질법을 소개했어요"
    row = K.save({"keywords": "황새치뱃살", "label": ROUGH, "url": URL, "public_label": mine}, path=p, ask=_ask)
    assert row["public"] == mine
    # 다른 칸만 고침(public_label 안 보냄) → 그대로
    row = K.save({"keywords": "황새치뱃살", "label": ROUGH, "url": URL, "note": "메모"}, row["id"], path=p, ask=_ask)
    assert row["public"] == mine
    # 설명을 바꾸고 고객용 문장을 비움 → AI 가 다시 다듬음
    row = K.save({"keywords": "황새치뱃살", "label": ROUGH + " 홍메카도로", "url": URL, "public_label": ""}, row["id"], path=p, ask=_ask)
    assert row["public"] == GOOD


def test_old_rows_with_clean_label_still_show(tmp_path):
    p = tmp_path / "ke.csv"
    p.write_text("keywords,date,label,url,kind,note,added\n파라타,2026-12-01,레이디경향 보도: 냉동 파라타로 호떡을 만드는 레시피가 SNS에 퍼져 있다고 소개,"
                 "https://lady.khan.co.kr/a,press,,2026-12-03\n", encoding="utf-8")
    assert K.for_keyword("파라타", p)[0]["label"].startswith("레이디경향")


def test_refine_row_route_style(tmp_path):
    p = tmp_path / "ke.csv"
    rid = K.save({"keywords": "황새치뱃살", "label": ROUGH, "url": URL}, path=p, ask=None)["id"]
    assert K.refine_row(rid, _ask, p)["public"] == GOOD
    for ask in (None, lambda t: {"text": "", "ok": False}):
        try:
            K.refine_row(rid, ask, p)
            raise AssertionError("should refuse")
        except ValueError:
            pass


def test_keyword_page_has_refine_controls():
    from pathlib import Path

    html = (Path(__file__).resolve().parents[3] / "app/admin/web/trend_keyword.html").read_text(encoding="utf-8")
    for s in ('id="c-public"', "data-crefine", "/refine", "고객에게 보이는 문장", "고객용 문장 없음"):
        assert s in html, s
