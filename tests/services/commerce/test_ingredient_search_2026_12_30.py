"""쿠팡 상세 대신 웹 검색으로 원재료 찾기 (2026-12-30 사용자 요청) — 기본은 꺼짐, 출처가 확인된 같은 제품만."""

from __future__ import annotations

import json

import pytest

from app.services import public_usage
from app.services.chat import among_shown as am
from app.services.chat import next_say
from app.services import image_ocr
from app.services.commerce import ingredient_search as web
from app.services.commerce import page_check

TITLE = "면사랑 조랭이떡 1kg, 2개"
PAGE = "https://www.noodlelovers.com/product/1"


def reply(sources=(PAGE,), **over):
    got = {
        "same_product": True,
        "product": "조랭이떡",
        "maker": "(주)면사랑",
        "ingredients": "쌀 90%(국산), 찹쌀 5%, 정제소금",
    }
    body = {
        "output": [
            {"type": "web_search_call", "action": {"sources": [{"url": u} for u in sources]}},
            {"type": "message", "content": [{"text": json.dumps({**got, "url": PAGE, **over}), "annotations": []}]},
        ],
        "usage": {"input_tokens": 9000, "output_tokens": 100},
    }

    class R:
        def raise_for_status(self): ...

        def json(self):
            return body

    calls = []

    def post(url, **kw):
        calls.append(kw)
        return R()

    post.calls = calls
    return post


@pytest.fixture
def switched_on(monkeypatch):
    monkeypatch.setenv("INGREDIENT_SEARCH", "on")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(page_check, "agrees", lambda *_a, **_k: "조랭이떡 500g")


def test_off_by_default(monkeypatch):
    monkeypatch.delenv("INGREDIENT_SEARCH", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    post = reply()
    assert web.look(TITLE, post=post) is None and not post.calls and web.look_many([TITLE]) == [None]


def test_found_with_source_and_only_the_name_is_sent(switched_on):
    post = reply(sources=(PAGE + "?utm_source=openai",))
    got = web.look(TITLE, post=post)
    sent = post.calls[0]["json"]
    assert got["host"] == "noodlelovers.com" and "찹쌀 5%" in got["raw"]
    assert sent["input"] == "면사랑 조랭이떡" and sent["store"] is False
    assert "coupang.com" in sent["tools"][0]["filters"]["blocked_domains"]


@pytest.mark.parametrize(
    "over",
    [
        {"same_product": False},
        {"product": "떡국떡"},  # 다른 종류
        {"ingredients": ""},
        {"ingredients": "원재료명 및 함량 해당없음"},
        {"url": "https://www.noodlelovers.com/product/2"},  # 검색이 보지 않은 주소
        {"url": "https://www.coupang.com/vp/products/1"},
        {"url": "http://www.noodlelovers.com/product/1"},
    ],
)
def test_dropped_when_not_sure(switched_on, over):
    sources = (PAGE, "https://www.coupang.com/vp/products/1", "http://www.noodlelovers.com/product/1")
    assert web.look(TITLE, post=reply(sources=sources, **over)) is None


@pytest.mark.parametrize(
    "title,sent,over",
    [
        ("[로켓프레시] 면사랑 조랭이떡", "면사랑 조랭이떡", {}),
        (
            "창억떡 부드럽고 쫄깃한 호박인절미 1kg",
            "창억떡 부드럽고 쫄깃한 호박인절미",
            {"product": "호박인절미 / 1BOX", "maker": "(주)창억"},
        ),
    ],
)
def test_names_seen_on_the_real_site(switched_on, title, sent, over):
    """12-30 실제로 재어 보니 버려지던 이름."""
    post = reply(**over)
    assert web.look(title, post=post) and post.calls[0]["json"]["input"] == sent


def test_frozen_is_not_the_room_temperature_one(switched_on):
    post = reply(product="호박인절미 (상온제품)", maker="(주)창억")
    assert web.look("창억떡 호박인절미 (냉동)", post=post) is None and "냉동" in post.calls[0]["json"]["input"]


def test_daily_cap(switched_on, monkeypatch):
    monkeypatch.setenv("INGREDIENT_SEARCH_DAILY", "2")
    post = reply()
    assert [bool(web.look(TITLE, post=post)) for _ in range(3)] == [True, True, False]
    assert len(post.calls) == 2 and public_usage.over_limit(web.API)


def test_failure_is_just_not_found(switched_on):
    def post(*_a, **_k):
        raise TimeoutError

    assert web.look(TITLE, post=post) is None


GOT = {"raw": "쌀 90%, 찹쌀 5%", "url": PAGE, "host": "noodlelovers.com", "product": "조랭이떡"}
CARDS = [{"title": TITLE, "rank": 1}, {"title": "달방아 떡국떡 500g", "rank": 2}]


def test_nth_answer_shows_the_source(monkeypatch):
    monkeypatch.setattr(web, "look", lambda _t: GOT)
    md = "\n".join(next_say.nth_md({"n": 1, "attrs": ["원재료"]}, CARDS[0], 2))
    assert "찹쌀 5%" in md and PAGE in md and "포장에서" in md


def test_among_shown_uses_it(switched_on, monkeypatch):
    monkeypatch.setattr(web, "look_many", lambda ts: [GOT if "면사랑" in t else None for t in ts])
    got = am.read("그중 찹쌀 비율이 가장 높은 것을 골라 주세요")
    md, show, _chips = am.answer(got, CARDS, "조랭이떡")
    assert "①번에 찹쌀이 적혀 있어요" in md and PAGE in md and [c["rank"] for c in show] == [1]
    monkeypatch.setattr(web, "look_many", lambda ts: [None for _ in ts])
    md, show, _chips = am.answer(got, CARDS, "조랭이떡")
    assert "모르겠어요" in md and not show


RAW = "쌀 90%(국산), 찹쌀 5%, 정제소금"


class Site:
    """가짜 웹 — 주소별 (상태, 본문)."""

    def __init__(self, page, robots=(404, ""), url=PAGE):
        self.pages, self.opened = {url: (200, page), "https://www.noodlelovers.com/robots.txt": robots}, []

    def get(self, url, **_kw):
        self.opened.append(url)
        code, body = self.pages.get(url, (403, ""))
        raw = body if isinstance(body, bytes) else body.encode()

        class R:
            status_code, headers = code, {}

            def iter_content(self, _n):
                yield raw

        return R()


def html(title="[면사랑] 조랭이떡 500g", raw=RAW):
    return f"<html><head><title>{title}</title></head><body><td>원재료명 및 함량</td><td>{raw}</td></body></html>"


def check(site, monkeypatch, words=("면사랑", "조랭이떡")):
    monkeypatch.setattr(image_ocr, "_public_https", lambda u: u.startswith("https://"))
    return page_check.agrees(PAGE, list(words), RAW, web._ok_host, http=site)


def test_page_really_says_so(monkeypatch):
    assert check(Site(html()), monkeypatch)
    assert check(Site(html().encode("cp949")), monkeypatch)


@pytest.mark.parametrize(
    "site",
    [
        Site(html(title="면사랑 쌀떡볶이떡 1.5kg")),  # 12-30 실제: 다른 제품 페이지
        Site(html(raw="상세설명 참조")),
        Site(html(raw="쌀(수입산) 99%, 정제염")),
        Site(html(title="면사랑 떡 모음 (조랭이떡, 떡국떡)")),
        Site(html(title="면사랑 현미 조랭이떡")),
        Site("%PDF-1.7 면사랑 조랭이떡 " + RAW),  # 카탈로그
        Site(html(), robots=(200, "User-agent: *\nDisallow: /")),
        Site(html(), robots=(503, "")),
        Site(html(), url="https://www.noodlelovers.com/other"),  # 403
    ],
)
def test_page_that_does_not_agree(monkeypatch, site):
    try:
        ok = check(site, monkeypatch)
    except Exception:  # noqa: BLE001 — look() 이 '못 찾음'으로 받는다
        ok = False
    assert not ok


def test_needs_the_label_table_and_tells_the_size(monkeypatch):
    assert not check(Site(html().replace("원재료명 및 함량", "원재료명.")), monkeypatch)
    assert check(Site(html()), monkeypatch) == "면사랑 조랭이떡 500g"


def test_never_opens_coupang(monkeypatch):
    monkeypatch.setattr(image_ocr, "_public_https", lambda _u: True)
    site = Site(html())
    with pytest.raises(ValueError):
        page_check.agrees("https://www.coupang.com/vp/1", ["면사랑", "조랭이떡"], RAW, web._ok_host, http=site)
    assert not site.opened


def test_not_shown_when_the_page_disagrees(switched_on, monkeypatch):
    monkeypatch.setattr(page_check, "agrees", lambda *_a, **_k: None)
    assert web.look(TITLE, post=reply()) is None


def test_wrong_maker_on_the_page(monkeypatch):
    assert not check(Site(html(title="칠갑농산 조랭이떡")), monkeypatch)


def test_product_name_cell_counts(monkeypatch):
    page = html(title="상하 체다슬라이스 340g", raw="</td><td>제품명</td> <td>상하치즈 체다 슬라이스</td><td>" + RAW)
    assert check(Site(page), monkeypatch, ("매일", "상하치즈", "체다", "슬라이스", "치즈")) is None  # 상표가 없다
    assert check(Site(page + "매일유업"), monkeypatch, ("매일", "상하치즈", "체다", "슬라이스", "치즈"))


def test_gives_up_in_time_and_skips_files(monkeypatch):
    site = Site(html())
    assert page_check.read(PAGE + ".pdf", web._ok_host, http=site) is None and not site.opened
    monkeypatch.setattr(page_check, "WITHIN", -1.0)
    with pytest.raises(TimeoutError):
        check(site, monkeypatch)


def test_every_ingredient_is_on_the_page(monkeypatch):
    long = "쌀 90%(국산), 찹쌀 5%, 정제소금, 주정, 정제수, 설탕"
    monkeypatch.setattr(image_ocr, "_public_https", lambda _u: True)
    ask = lambda raw: page_check.agrees(PAGE, ["면사랑", "조랭이떡"], raw, web._ok_host, http=Site(html(raw=long)))  # noqa: E731
    assert ask(long) and not ask("쌀 90%(국산), 찹쌀 5%, 정제소금, 카라기난, 잔탄검, 설탕")


@pytest.mark.parametrize(
    "name,page,same",
    [
        ("청정원 순창 고추장", "청정원 순창 초고추장 500g", False),  # 12-30 실제로 틀렸던 둘
        ("풀무원 쌀 떡국떡", "풀무원 우리쌀 떡국떡 500g", False),
        ("풀무원 쌀 떡국떡", "풀무원 쌀 떡국떡 (700g)", True),
        ("서울우유 버터", "서울우유 버터 (450G)ㅣ롯데마트 제타", True),
        ("서울우유 버터", "서울우유 무염버터 450g", False),
        ("CJ 비비고 왕교자", "비비고왕교자350g*3", True),
        ("종가 맛김치", "맛김치 900g(비닐)", True),
        ("오리온 초코파이情", "오리온초코파이468g(12입) / 이마트 에브리데이", True),
        ("해태 허니버터칩", "허니버터칩 청양트러플맛 60g", False),
    ],
)
def test_same_name_both_ways(monkeypatch, name, page, same):
    words = web._words(name)
    site = Site(html(title=page) + words[0])
    assert bool(check(site, monkeypatch, words)) is same
