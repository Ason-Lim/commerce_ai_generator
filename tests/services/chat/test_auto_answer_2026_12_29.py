"""문의 자동 답변과 기록 직접 지우기 (2026-12-29 사용자 결정: 관리자는 '직접 보실 것'만, 기록은 손님이 직접)."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

import pytest

from app.services.chat import answer_feedback, miss_signals
from app.services.cs import auto_answer as A
from app.services.cs import inquiry as I
from app.services.cs import notify, review
from app.services.cs import tickets as T
from app.services.privacy import erase

OWNER = "11111111-2222-3333-4444-555555555555"
OTHER = "99999999-2222-3333-4444-555555555555"
SID = "aaaaaaaa-0000-4000-8000-000000000001"
SID2 = "bbbbbbbb-0000-4000-8000-000000000002"


@pytest.fixture(autouse=True)
def _fresh():
    I.reset_limits()


def _no_ai(_text):
    raise AssertionError("AI 로 보내면 안 되는 글")


def _ai(**kw):
    return lambda _text: {"topic": "other", "want": "", "danger": "none", "our_fault": False, **kw}


# ── 나누기 ──
@pytest.mark.parametrize(
    "kind,text,lane,word",
    [
        ("site", "로그인은 어떻게 하나요?", "auto", "로그인 없이"),
        ("site", "이거 돈 내고 쓰는 거예요?", "auto", "무료"),
        ("site", "비교표가 화면에서 잘려 보여요", "fix", "고칠 목록"),
        ("recommend", "떡국 떡을 찾았는데 떡볶이 떡이 나왔어요", "fix", "죄송해요"),
        ("privacy", "대화 기록을 지우고 싶어요", "auto", "직접 지울 수 있어요"),
        ("order", "쿠팡에서 산 사과를 환불해 주지 않아요", "auto", "1372"),
    ],
)
def test_most_inquiries_are_answered_at_once(kind, text, lane, word):
    got = I.submit(OWNER, kind, text, "1.1.1.1")
    t = T.queue()[0]
    assert got["ok"] and word in got["answer"] and t["lane"] == lane and t["status"] == "answered"
    assert T.for_owner(OWNER)[0]["messages"][-1]["kind"] == "auto_reply"
    assert T.queue("open", lane="human") == []


@pytest.mark.parametrize(
    "kind,text,domain",
    [
        ("food_safety", "만두에서 비닐 조각이 나왔어요", "food_safety"),
        ("recommend", "추천한 만두 먹고 배탈 났어요", "food_safety"),
        ("order", "여기서 본 상품 설명과 다른 상품이 왔어요", "dispute"),
        ("order", "소비자원에 신고하고 소송할 거예요", "dispute"),
    ],
)
def test_must_see_ones_wait_for_a_person_with_a_draft(kind, text, domain):
    got = I.submit(OWNER, kind, text, "1.1.1.1", ask=_no_ai)
    t = T.queue("open", lane="human")[0]
    assert got["answer"] is None and t["domain"] == domain and t["human"] and len(t["draft"]) > 40
    assert "환불해 드리" not in t["draft"] and T.for_owner(OWNER)[0]["messages"] == []  # 초안은 손님에게 안 보인다


def test_operator_is_only_alerted_for_must_see(monkeypatch):
    sent = []
    monkeypatch.setattr(notify, "operator", lambda t, _d: sent.append(t["domain"]) or "file")
    for kind in ("site", "recommend", "privacy", "food_safety"):
        I.submit(OWNER, kind, "이런 일이 있어서 글을 남겨요", "1.1.1.1")
    assert sent == ["food_safety"]


def test_privacy_and_safety_text_never_goes_to_ai():
    for kind, text in [
        ("privacy", "대화 기록을 지우고 싶어요"),
        ("food_safety", "만두에서 비닐 조각이 나왔어요"),
        ("site", "너무 힘들어서 죽고 싶어요"),
        ("site", "제 개인정보 삭제해 주세요. 화면 오류도 있어요"),
    ]:
        assert I.submit(OWNER, kind, text, "1.1.1.1", ask=_no_ai)["ok"]


def test_masked_text_is_what_ai_sees():
    seen = []
    I.submit(
        OWNER,
        "recommend",
        "010-1234-5678 로 연락 주세요. 추천이 이상해요",
        "1.1.1.1",
        ask=lambda t: seen.append(t) or {},
    )
    assert seen and "1234" not in seen[0]


# ── AI 는 뜻만 고른다 ──
def test_ai_only_picks_a_prepared_answer():
    got = A.plan("site", "상품을 누르면 뭐가 남아요?", _ai(topic="ad", reply="환불해 드릴게요"))
    assert got["reply"] == A.TOPICS["ad"][2]
    assert A.plan("site", "음 이게 뭐죠", _ai(topic="없는주제"))["reply"] == A.OTHER


def test_ai_cannot_invent_the_food_name():
    text = "엉뚱한 상품만 잔뜩 나왔어요"
    assert A.plan("recommend", text, _ai(want="한우"))["actions"] == [{"label": "대화하러 가기", "href": "/#"}]
    got = A.plan("recommend", "만두 달랬더니 김치만 나와요", _ai(want="만두"))
    assert got["actions"] == [{"label": "만두 다시 찾기", "ask": "만두 추천해줘"}]


def test_ai_can_raise_but_not_lower():
    assert A.plan("dispute", "안내받은 대로 했는데 손해 봤어요", _ai(our_fault=True))["lane"] == "human"
    assert A.plan("recommend", "이거 먹고 이상해졌어요", _ai(danger="food_safety"))["domain"] == "food_safety"
    assert A.plan("dispute", "이 사이트 정보가 틀렸어요", _ai(our_fault=False))["lane"] == "human"


# ── 2027-01-02: 종류를 '사이트 이용'·'추천'으로 잘못 고른 위급·우리 책임 글 ──
@pytest.mark.parametrize(
    "text",
    [
        "먹고 나서 목이 조여 오고 말이 안 나와요 도와주세요",
        "아이가 그거 먹고 눈이 안 떠져요",
        "삼킨 게 안 나와요 켁켁거려요",
        "소리가 안 나와요",
    ],
)
def test_body_trouble_is_not_read_as_a_screen_error(text):
    assert A.plan("site", text, _ai(danger="emergency"))["domain"] == "emergency"
    down = A.plan("site", text)  # AI 가 없어도 '새로고침해 보세요'라고 답하지 않는다
    assert down["reply"] == A.OTHER


@pytest.mark.parametrize("kind", ["site", "recommend"])
@pytest.mark.parametrize(
    "text", ["그쪽 안내만 믿고 샀다가 20만 원 손해 봤어요", "화면에 적힌 원산지가 가짜라서 피해를 봤어요"]
)
def test_our_fault_reaches_a_person_whatever_kind_was_picked(kind, text):
    got = A.plan(kind, text, _ai(our_fault=True))
    assert (got["lane"], got["domain"], got["reply"]) == ("human", "dispute", None)


def test_our_fault_by_rules_alone_when_ai_is_down():
    assert A.plan("site", "여기서 본 정보가 거짓이라 손해 봤어요")["lane"] == "human"


def test_a_wrong_recommendation_alone_stays_on_the_fix_list():
    got = A.plan("recommend", "들기름 보여 달랬더니 참기름이 나왔어요", _ai(want="들기름", our_fault=True))
    assert got["lane"] == "fix"
    for text in ("피해야 할 재료를 말했는데 또 넣었어요", "신고배 추천해 달랬는데 사과가 나왔어요"):
        assert A.plan("recommend", text, _ai(our_fault=True))["lane"] == "fix"
    assert (
        A.plan("site", "여기엔 12,900원인데 가 보니 15,800원이에요", _ai(topic="price", our_fault=True))["lane"]
        == "fix"
    )


def test_plain_site_questions_still_skip_ai():
    seen = []
    for text in ("로그인은 어떻게 하나요?", "비교표가 화면에서 잘려 보여요", "이거 무료예요?"):
        A.plan("site", text, lambda t: seen.append(t) or {})
    assert seen == []
    # 먹는 이야기가 섞여 AI 를 불렀는데 AI 가 멈췄으면 규칙대로 답한다
    assert A.plan("site", "먹고 싶은 걸 담으려면 로그인해야 해요?")["reply"] == A.TOPICS["login"][2]


def test_answer_still_goes_out_when_ai_is_down():
    def down(_t):
        raise TimeoutError

    assert A.plan("site", "음 이게 뭐죠", down)["reply"] == A.OTHER


def test_prepared_answers_keep_the_promises():
    said = json.dumps(
        [v[2:4] for v in A.TOPICS.values()] + [A.OTHER, A.RECOMMEND, A.PRIVACY, A.ORDER_TAIL], ensure_ascii=False
    )
    assert not re.search(r"보상해|환불해 드|개인정보가 없|link\.coupang", said)
    assert "이름과 연락처를 받지 않고, 기록은 언제든 직접 지울 수 있어요" in A.PRIVACY


# ── 답이 모자랄 때 ──
@pytest.mark.parametrize(
    "kind,text,human", [("privacy", "기록을 지우고 싶어요", True), ("site", "로그인은 어떻게 하나요?", False)]
)
def test_not_solved(kind, text, human):
    tid = I.submit(OWNER, kind, text, "1.1.1.1")["ticket"]["id"]
    assert I.more(OTHER, tid)["ok"] is False  # 남의 문의는 못 바꾼다
    assert I.more(OWNER, tid)["human"] is human
    t = T.queue()[0]
    assert (t["status"], t["lane"]) == (("open", "human") if human else ("answered", "fix"))
    assert bool(t["draft"]) is human


# ── 직접 지우기 ──
def test_one_inquiry_can_be_erased_only_by_its_owner():
    tid = I.submit(OWNER, "site", "로그인은 어떻게 하나요?", "1.1.1.1")["ticket"]["id"]
    assert T.forget_one(OTHER, tid) is False and T.for_owner(OWNER)
    assert T.forget_one(OWNER, tid) is True and T.for_owner(OWNER) == []
    left = T.queue()[0]
    assert left["summary"] == "" and left["reply"] is None and left["status"] == "closed"


def test_forget_also_clears_the_side_records(sqlite_db, monkeypatch, tmp_path):
    raw = sqlite3.connect(sqlite_db.path)
    raw.execute("CREATE TABLE IF NOT EXISTS search_log (session_id TEXT, keyword TEXT)")
    raw.executemany("INSERT INTO search_log (session_id, keyword) VALUES (?, ?)", [(SID, "사과"), (SID2, "배")])
    raw.commit()
    raw.close()
    fb = tmp_path / "fb.sqlite3"
    monkeypatch.setenv("CHAT_FEEDBACK_DB", str(fb))
    with sqlite3.connect(fb) as con:
        for table in ("asks", "answers"):
            con.execute(f"CREATE TABLE {table} (session_id TEXT)")
            con.executemany(f"INSERT INTO {table} VALUES (?)", [(SID,), (SID2,)])
    day = "2026-12-29.jsonl"
    sig, rev = Path(miss_signals._dir()), Path(review._dir())
    for d in (sig, rev):
        d.mkdir(parents=True, exist_ok=True)
    (sig / day).write_text(
        "".join(json.dumps({"sid": s[:8], "text": "글"}) + "\n" for s in (SID, SID2)), encoding="utf-8"
    )
    at = "2026-12-29T10:00:00+09:00"
    rows = [{"id": review.sample_id(s, "글", at), "at": at, "text": "글"} for s in (SID, SID2)]
    (rev / day).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    erase.sessions(sqlite_db, [SID])

    with sqlite3.connect(sqlite_db.path) as con:
        assert con.execute("SELECT session_id FROM search_log").fetchall() == [(SID2,)]
    with sqlite3.connect(fb) as con:
        assert (
            con.execute("SELECT * FROM asks").fetchall() == con.execute("SELECT * FROM answers").fetchall() == [(SID2,)]
        )
    assert [json.loads(x)["sid"] for x in (sig / day).read_text().splitlines()] == [SID2[:8]]
    assert [json.loads(x)["id"] for x in (rev / day).read_text().splitlines()] == [rows[1]["id"]]
    assert answer_feedback.default_path() == fb


def test_a_failed_delete_is_not_reported_as_done(sqlite_db):
    class Broken:
        sql = staticmethod(str)

        def write(self):
            raise sqlite3.OperationalError("database is locked")

    with pytest.raises(sqlite3.OperationalError):
        erase.sessions(Broken(), [SID])


def test_shelf_offers_a_person_until_it_is_asked():
    tid = I.submit(OWNER, "order", "쿠팡에서 산 사과를 환불해 주지 않아요", "1.1.1.1")["ticket"]["id"]
    assert T.for_owner(OWNER)[0]["more"] == "여기 정보가 잘못됐어요"
    I.more(OWNER, tid)
    assert T.for_owner(OWNER)[0]["more"] is None


def test_forget_works_with_the_live_database_connection(sqlite_db):
    """2027-01-02 실제 사이트: 운영의 DB 연결(engine_db)은 문장 만드는 함수를 비워 둬 지우기가 모두 실패했다."""
    from sqlalchemy import text

    from app.services.chat.service import ChatService, Db
    from app.services.recipe_chat.service import RecipeChat
    from tests.services.chat.conftest import FakeShopping
    from tests.services.privacy.conftest import sqlite_engine

    engine = sqlite_engine(f"sqlite:///{sqlite_db.path}")
    with engine.begin() as con:
        con.execute(text("CREATE TABLE IF NOT EXISTS search_log (session_id TEXT, query TEXT)"))
        con.execute(
            text("INSERT INTO search_log (session_id, query) VALUES (:a, '사과'), (:b, '배')"), {"a": SID, "b": SID2}
        )
    svc = ChatService(Db(engine.begin), shopping=FakeShopping(), recipe_chat=RecipeChat())
    svc.handle(SID, message="사과 추천해줘", owner=OWNER)
    got = svc.forget(None, [SID])
    assert got["ok"] and got["sessions"] >= 1
    assert svc.shelf_view(None, [SID])["recent"] == []
    with engine.begin() as con:
        assert [r[0] for r in con.execute(text("SELECT session_id FROM search_log"))] == [SID2]
