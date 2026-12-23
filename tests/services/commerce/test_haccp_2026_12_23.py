"""2026-12-23 'HACCP 맞아?' — 인증원 기록은 품목제조보고번호로 같은 제품이 확인된 상품에만."""

from __future__ import annotations

import pytest

from app.services.chat import buy_help
from app.services.commerce import haccp, nutrition

BAR = "닥터유 프로 단백질바 크런치 70g 12개"
OTHER = "이름 모를 단백질바 HACCP 60g"
OK = {"header": {"resultCode": "OK"}, "body": {"items": [{"item": {
    "prdlstReportNo": "19830487051189", "prdlstNm": "닥터유 프로 단백질바 크런치", "company": "(주)오리온", "appointno": "2016-6-0123"}}]}}  # fmt: skip


class Http:
    def __init__(self, body, code=200):
        self.body, self.code, self.sent = body, code, []

    def get(self, url, **kw):
        self.sent.append(kw["params"])
        return type("R", (), {"status_code": self.code, "json": lambda _s: self.body})()


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("TEST_DATA_KEY", "a%2Bb")
    monkeypatch.setattr(haccp, "KEY_ENVS", ("TEST_DATA_KEY",))
    monkeypatch.setattr(nutrition, "find", lambda t: {"report": "19830487051189"} if t == BAR else None)


def test_record_by_report_number_and_cached(on):
    http = Http(OK)
    cards = [{"title": BAR}, {"title": OTHER}]
    got = haccp.for_cards(cards, http=http)
    assert [(c["title"], r["no"]) for c, r in got] == [(BAR, "2016-6-0123")]
    haccp.for_cards(cards, http=http)
    assert (
        len(http.sent) == 1
        and http.sent[0]["ServiceKey"] == "a+b"
        and http.sent[0]["prdlstReportNo"] == "19830487051189"
    )


@pytest.mark.parametrize("http", [Http({"header": {"resultCode": "99"}}), Http({}, 500), Http("Forbidden")])
def test_failure_says_nothing_and_is_not_cached(on, http):
    assert haccp.for_cards([{"title": BAR}], http=http) == [] and haccp._CACHE == {}


def test_other_product_in_answer_is_not_used(on):
    body = {"header": {"resultCode": "OK"}, "body": {"items": [{"item": {"prdlstReportNo": "1", "appointno": "x"}}]}}
    assert haccp.for_cards([{"title": BAR}], http=Http(body)) == []


def test_answer(on, monkeypatch):
    monkeypatch.setattr(
        haccp, "by_report", lambda r, http=None: {"no": "2016-6-0123", "name": "", "company": "(주)오리온"}
    )
    cards = [{"title": BAR, "rank": 1}, {"title": OTHER, "rank": 2}]
    md = buy_help.label_answer(cards, "단백질바", "HACCP 인증 받은 거야?")[0]
    assert "2016-6-0123" in md and "인증이 없다는 뜻은 아니에요" in md and "API" not in md
    assert "2016-6-0123" not in buy_help.label_answer(cards, "단백질바", "유기농 맞아?")[0]


def test_asks_once_more_when_no_answer_comes(on):
    class Flaky(Http):
        def get(self, url, **kw):
            if not self.sent:
                self.sent.append(kw["params"])
                raise TimeoutError
            return super().get(url, **kw)

    http = Flaky(OK)
    assert haccp.by_report("19830487051189", http=http)["no"] == "2016-6-0123" and len(http.sent) == 2
