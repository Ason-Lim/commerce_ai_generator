"""2026-12-03 급상승 키워드 원인 출처 (data/keyword_events.csv) — 함께 확인한 보도만 글에 붙고, 붙으면 원인 탐색형이 먼저."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from app.services.trend_posts import keyword_events, policy, report

from .helpers import item, search_result, service
from .helpers import report as surge_report

ROOT = Path(__file__).resolve().parents[3]
URL = "https://news.example.com/a/1"
HEAD = "keywords,date,label,url,kind,note,added\n"


@pytest.fixture
def csv_file(tmp_path, monkeypatch):
    p = tmp_path / "keyword_events.csv"
    p.write_text(HEAD + f"대방어|방어회,2026-11-10,예시 신문 보도: 겨울 방어 축제 소개,{URL},press,메모는 글에 안 나감,2026-11-16\n"
                 "대방어,2026-11-11,출처 없는 줄,,press,,2026-11-16\n"
                 "대방어,2026-11-12,파일 주소,file:///etc/passwd,press,,2026-11-16\n", encoding="utf-8")
    monkeypatch.setattr(keyword_events, "FILE", p)
    return p


def test_only_rows_with_label_and_web_url_and_exact_keyword(csv_file):
    got = keyword_events.for_keyword("대방어")
    assert got == [{"label": "예시 신문 보도: 겨울 방어 축제 소개", "url": URL, "date": "2026-11-10", "kind": "press"}]
    assert keyword_events.for_keyword("방어회") == got
    assert keyword_events.for_keyword("방어") == [] and keyword_events.for_keyword("") == []
    assert keyword_events.load(csv_file.parent / "없는파일.csv") == []


def test_with_events_adds_once_and_keeps_existing(csv_file):
    it = {"keyword": "대방어", "events": [{"label": "기존", "url": URL}]}
    assert keyword_events.with_events(it)["events"] == [{"label": "기존", "url": URL}]   # 같은 url 은 다시 안 넣음
    plain = {"keyword": "참외"}
    assert keyword_events.with_events(plain) is plain


def test_new_post_gets_the_source_and_cause_type(csv_file, tmp_path):
    svc = service(tmp_path)
    post, _ = svc.create_from_surge(surge_report(item("대방어")), "대방어", find_products=lambda k: search_result())
    assert post.post_type == "cause" and post.trend_angle == "cause"
    assert post.data_events == [f"11월 10일 예시 신문 보도: 겨울 방어 축제 소개 (출처: {URL})"]
    assert "메모는 글에 안 나감" not in post.model_dump_json()
    assert post.summary_lines[2] == "11월 10일 예시 신문 보도: 겨울 방어 축제 소개 — 출처는 아래 데이터 절에 적었어요."
    assert not [i for i in policy.check(post, [], svc.clock()) if i["code"] == "report_data"]


def test_refresh_adds_source_and_repicks_cause(csv_file, tmp_path, monkeypatch):
    monkeypatch.setattr(keyword_events, "FILE", tmp_path / "none.csv")      # 처음엔 출처 없이 만든 글
    svc = service(tmp_path)
    post, _ = svc.create_from_surge(surge_report(item("대방어")), "대방어", find_products=lambda k: search_result())
    assert post.post_type != "cause" and not post.data_events
    surge = tmp_path / "surge"
    surge.mkdir()
    (surge / "surge_2026-11-16.json").write_text(json.dumps(surge_report(item("대방어")), ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(keyword_events, "FILE", csv_file)
    spec = importlib.util.spec_from_file_location("refresh_facts", ROOT / "scripts" / "refresh_trend_post_facts.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    diff = mod.proposed(post, surge)
    assert diff["data_events"] == [f"11월 10일 예시 신문 보도: 겨울 방어 축제 소개 (출처: {URL})"]
    assert diff["post_type"] == "cause" and diff["trend_angle"] == "cause"
    svc.update(post.id, diff)                     # trend_angle·purpose 도 고칠 수 있는 칸이어야 --apply 가 된다
    assert svc.get(post.id).post_type == "cause"
    assert mod.proposed(svc.get(post.id), surge).get("data_events") is None    # 두 번째엔 다시 안 붙음


def test_real_file_rows_are_sourced_and_free_of_prices():
    rows = keyword_events.load()
    assert rows, "data/keyword_events.csv 가 비었어요"
    for r in rows:
        assert r["url"].startswith("https://") and r["kind"] in keyword_events.KINDS
        line = report.events_of({"events": [r]})[0]
        assert not policy._PRICE_TEXT.search(r["label"]) and not policy.CLAIM.search(r["label"]), line
    assert keyword_events.explained("파라타") and keyword_events.explained("파라타생지")


def test_unexplained_list_puts_unknown_first(csv_file, tmp_path):
    spec = importlib.util.spec_from_file_location("unexplained", ROOT / "scripts" / "list_unexplained_surges.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rep = surge_report(item("대방어", ratio_recent=9.0), item("참외", ratio_recent=2.0), item("수박무", ratio_recent=30.0))
    rows = mod.rows(rep, csv_file)
    assert [r["keyword"] for r in rows] == ["수박무", "참외", "대방어"]
    assert rows[-1]["sources"] == 1


def test_keyword_page_shows_sources_box():
    html = (ROOT / "app" / "admin" / "web" / "trend_keyword.html").read_text(encoding="utf-8")
    assert "h.cause_sources" in html and "확인된 원인 출처" in html and 'rel="noopener"' in html


# ── 2026-12-03 관리자 화면에서 바로 적기 (엑셀 없이) ─────────────────────────────────────
def test_save_edit_delete_roundtrip(tmp_path):
    from datetime import date

    p = tmp_path / "ke.csv"
    row = keyword_events.save({"keywords": "장어캔, 장어 통조림", "date": "2026-12-01", "kind": "sns",
                               "label": "유튜브 쇼츠: 장어캔 덮밥 만들기 영상이 여러 채널에 올라옴", "url": "https://www.youtube.com/shorts/x",
                               "note": "처음 채널 모름"}, path=p, today=date(2026, 12, 3))
    assert row["keywords"] == ["장어캔", "장어 통조림"] and row["added"] == "2026-12-03" and row["kind"] == "sns"
    assert keyword_events.for_keyword("장어 통조림", p)[0]["url"] == "https://www.youtube.com/shorts/x"
    edited = keyword_events.save({"keywords": "장어캔", "date": "2026-11-30", "kind": "sns", "label": "고친 설명 한 줄입니다",
                                  "url": "https://www.youtube.com/shorts/x"}, row["id"], path=p)
    assert edited["id"] == row["id"] and edited["date"] == "2026-11-30" and edited["added"] == "2026-12-03"
    assert len(keyword_events.load(p)) == 1
    with pytest.raises(ValueError):           # 같은 키워드·같은 주소 두 번
        keyword_events.save({"keywords": "장어캔", "label": "또 같은 출처를 적음", "url": "https://www.youtube.com/shorts/x"}, path=p)
    with pytest.raises(LookupError):
        keyword_events.save({"keywords": "장어캔", "label": "없는 줄 고치기", "url": "https://a.example/1"}, "zzzzzzzz", path=p)
    assert keyword_events.delete(row["id"], p) and keyword_events.load(p) == []
    assert not keyword_events.delete(row["id"], p)


@pytest.mark.parametrize("bad", [
    {"keywords": "", "label": "설명 한 줄입니다", "url": "https://a.example/1"},
    {"keywords": "장어캔", "label": "짧", "url": "https://a.example/1"},
    {"keywords": "장어캔", "label": "설명 한 줄입니다", "url": "https://a.example/1", "public_label": "한 캔 3,900원으로 화제가 된 장어캔"},
    {"keywords": "장어캔", "label": "설명 한 줄입니다", "url": "https://a.example/1", "public_label": "최저가로 화제가 된 장어캔이에요"},
    {"keywords": "장어캔", "label": "설명 <b>굵게</b> 넣기", "url": "https://a.example/1"},
    {"keywords": "장어캔", "label": "설명 한 줄입니다", "url": "javascript:alert(1)"},
    {"keywords": "장어캔", "label": "설명 한 줄입니다", "url": "https://a.example/1", "date": "12월 1일"},
    {"keywords": "장어캔", "label": "설명 한 줄입니다", "url": "https://a.example/1", "kind": "rumor"},
])
def test_clean_refuses_bad_rows(bad):
    with pytest.raises(ValueError):
        keyword_events.clean(bad)


def test_hand_written_row_without_id_gets_stable_id(tmp_path):
    p = tmp_path / "ke.csv"
    p.write_text(HEAD + f"대방어,2026-11-10,Claude 가 적은 줄 한 줄,{URL},press,,\n", encoding="utf-8")
    a, b = keyword_events.load(p)[0]["id"], keyword_events.load(p)[0]["id"]
    assert a == b and keyword_events.delete(a, p) and keyword_events.load(p) == []


def test_keyword_event_routes(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.admin import routes

    monkeypatch.setattr(keyword_events, "FILE", tmp_path / "ke.csv")
    monkeypatch.setattr(keyword_events, "ask_from_env", lambda env=None: None)     # 테스트에서 외부 AI 를 부르지 않음
    app = FastAPI()
    app.include_router(routes.router)
    c = TestClient(app)
    assert c.post("/admin/api/trends/keyword-events", json={"keywords": "x", "label": "설명 한 줄", "url": URL}).status_code == 401
    app.dependency_overrides[routes.require_admin] = lambda: None
    r = c.post("/admin/api/trends/keyword-events", json={"keywords": "대방어", "label": "예시 신문 보도: 방어 축제", "url": URL,
                                                       "date": "2026-11-10"})
    assert r.status_code == 200 and r.json()["row"]["keywords"] == ["대방어"]
    rid = r.json()["row"]["id"]
    # 2026-12-07: 적은 설명은 대충 적어도 저장되고, 고객용 문장이 없으면 고객에게 안 나간다 (테스트에선 AI 없음)
    rough = c.post("/admin/api/trends/keyword-events", json={"keywords": "대방어", "label": "1만원 행사", "url": URL + "2"})
    assert rough.status_code == 200 and rough.json()["row"]["public"] is None
    assert c.post("/admin/api/trends/keyword-events", json={"keywords": "대방어", "label": "설명", "url": URL + "4",
                                                         "public_label": "1만원 행사로 화제"}).status_code == 400
    assert c.post("/admin/api/trends/keyword-events", json={"id": "nothere1", "keywords": "대방어", "label": "없는 줄 고치기",
                                                         "url": URL + "3"}).status_code == 404
    assert c.post("/admin/api/trends/keyword-events", content=b"[1]", headers={"Content-Type": "application/json"}).status_code == 400
    assert c.post(f"/admin/api/trends/keyword-events/{rid}/delete").json() == {"ok": True}
    assert c.post(f"/admin/api/trends/keyword-events/{rid}/delete").status_code == 404


def test_keyword_page_has_search_links_and_form():
    html = (ROOT / "app" / "admin" / "web" / "trend_keyword.html").read_text(encoding="utf-8")
    for s in ('id="cause-form"', "search.naver.com/search.naver?where=news", "youtube.com/results", "/admin/api/trends/keyword-events",
              "data-cdel", "data-cedit", 'id="c-timing"'):
        assert s in html, s
