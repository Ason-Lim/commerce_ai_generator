"""2026-12-23 입점 심사 — 통신판매업 신고증을 공정위 등록과 대조. 어긋나면 '확인 필요', 못 물으면 예전과 같게."""

from __future__ import annotations

import pytest

from app.services.seller import join

BNO = "2208162517"


def _row(**kw):
    return {"brno": BNO, "prmmiMnno": "2026-제주-0001", "operSttusCdNm": "정상영업", "bzmnNm": "(주)한라농장", "dclrDate": "20260101",
            "rprsvNm": "김한라", "telno": "010-1234-5678"} | kw  # fmt: skip


class Http:
    def __init__(self, body, code=200):
        self.body, self.code, self.sent = body, code, []

    def get(self, url, **kw):
        self.sent.append((url, kw["params"]))
        return type("R", (), {"status_code": self.code, "json": lambda _s: self.body})()


def _ask(rows, code="00", http_code=200):
    http = Http({"resultCode": code, "items": rows}, http_code)
    return join.ftc_records(BNO, http=http, env={"KAT_REALTIME_API_KEY": "a%2Bb"}), http


def test_only_business_number_is_sent_and_personal_fields_are_dropped():
    got, http = _ask([_row()])
    assert got == [{"no": "2026-제주-0001", "status": "정상영업", "name": "(주)한라농장", "date": "20260101"}]
    url, params = http.sent[0]
    assert (
        params["brno"] == BNO
        and params["serviceKey"] == "a+b"
        and set(params) == {"serviceKey", "pageNo", "numOfRows", "resultType", "brno"}
    )


def test_other_business_rows_are_ignored_and_failures_are_unknown():
    assert _ask([_row(brno="1111111111")])[0] == []
    assert _ask([], code="30")[0] is None and _ask([], http_code=403)[0] is None
    assert join.ftc_records(BNO, http=Http({}), env={}) is None


@pytest.mark.parametrize(
    ("submitted", "records", "state", "said"),
    [
        (True, None, "ok", "제출함 (내용은 운영자 확인)"),
        (False, None, "check", "신고 면제 대상인지"),
        (True, [], "check", "찾지 못했어요"),
        (True, [{"no": "1", "status": "정상영업", "name": "주식회사 한라농장", "date": "1"}], "ok", "상호도 같아요"),
        (True, [{"no": "1", "status": "폐업", "name": "한라농장", "date": "1"}], "check", "영업 상태"),
        (True, [{"no": "1", "status": "정상영업", "name": "백두상회", "date": "1"}], "check", "달라요"),
        (False, [{"no": "1", "status": "정상영업", "name": "한라농장", "date": "1"}], "check", "제출하지 않았어요"),
    ],
)
def test_item(submitted, records, state, said):
    it = join.mail_order_item("한라농장", submitted, records)
    assert state in it.values() and said in str(it)
