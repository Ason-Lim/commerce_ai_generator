"""쿠팡 상세 대신 웹에서 원재료 찾기 (2026-12-30 사용자 요청) — 기본은 꺼짐, 페이지에서 확인된 같은 제품만."""

from __future__ import annotations

import json

import pytest

from app.services import food_report, image_ocr, public_usage
from app.services.chat import among_shown as am
from app.services.chat import next_say
from app.services.commerce import ingredient_saved, page_check
from app.services.commerce import ingredient_search as web

TITLE = "[로켓프레시] 면사랑 조랭이떡 1kg, 2개"
ROOT = "https://www.noodlelovers.com"
PAGE = f"{ROOT}/product/1"
RAW = "쌀 90%(국산), 찹쌀 5%, 정제소금"


class Site:
    """가짜 웹 — 주소별 본문. 없는 주소는 403."""

    def __init__(self, pages, robots=(404, "")):
        self.pages = {u: (200, p) for u, p in pages.items()} | {f"{ROOT}/robots.txt": robots}
        self.opened = []

    def get(self, url, **_kw):
        self.opened.append(url)
        code, body = self.pages.get(url, (403, ""))
        raw = body if isinstance(body, bytes) else body.encode()

        class R:
            status_code, headers = code, {}

            def iter_content(self, _n):
                yield raw

        return R()


def html(title="[면사랑] 조랭이떡 500g", raw=RAW, label="원재료명 및 함량", cell=""):
    return (
        f"<html><head><title>{title}</title></head><body><table>{cell}<tr><th>{label}</th><td>{raw}</td></tr>"
        "<tr><th>영양성분</th><td>열량 200kcal</td></tr></table></body></html>"
    )


@pytest.fixture(autouse=True)
def clean_start(monkeypatch):
    web._kept.clear()
    monkeypatch.setattr(image_ocr, "_public_https", lambda u: u.startswith("https://"))
    monkeypatch.setattr(food_report, "store", food_report.Store(engine_getter=lambda: None))


@pytest.fixture
def switched_on(monkeypatch):
    monkeypatch.setenv("INGREDIENT_SEARCH", "on")
    monkeypatch.setenv("OPENAI_API_KEY", "test")


def reply(*urls, sources=()):
    body = {
        "output": [
            {"type": "web_search_call", "action": {"sources": [{"url": u} for u in sources]}},
            {"type": "message", "content": [{"text": json.dumps({"urls": list(urls)}), "annotations": []}]},
        ],
        "usage": {"input_tokens": 9000, "output_tokens": 100},
    }

    class R:
        def raise_for_status(self): ...

        def json(self):
            return body

    def post(url, **kw):
        post.calls.append(kw)
        return R()

    post.calls = []
    return post


def test_off_by_default(monkeypatch):
    monkeypatch.delenv("INGREDIENT_SEARCH", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    post = reply(PAGE)
    assert web.look(TITLE, post=post) is None and not post.calls and web.look_many([TITLE]) == [None]


def test_reads_the_page_and_sends_only_the_name(switched_on):
    post = reply(PAGE)
    got = web.look(TITLE, post=post, http=Site({PAGE: html()}))
    sent = post.calls[0]["json"]
    assert got == {"product": "면사랑 조랭이떡 500g", "raw": RAW, "url": PAGE, "host": "noodlelovers.com"}
    assert sent["input"] == "면사랑 조랭이떡" and sent["store"] is False
    assert "coupang.com" in sent["tools"][0]["filters"]["blocked_domains"]


def test_looks_at_other_pages_it_saw(switched_on):
    site = Site({f"{ROOT}/2": html(title="면사랑 쌀떡볶이떡"), PAGE: html()})
    post = reply("https://www.coupang.com/vp/1", f"{ROOT}/2", sources=(PAGE, f"{ROOT}/a.pdf"))
    assert web.look(TITLE, post=post, http=site)["url"] == PAGE
    assert not any("coupang" in u or u.endswith(".pdf") for u in site.opened)


def test_same_product_is_not_paid_twice(switched_on):
    post = reply(PAGE)
    for _ in range(2):
        assert web.look(TITLE, post=post, http=Site({PAGE: html()}))
        assert web.look("없는식품 조랭이떡", post=post, http=Site({})) is None
    assert len(post.calls) == 2


def test_daily_cap(switched_on, monkeypatch):
    monkeypatch.setenv("INGREDIENT_SEARCH_DAILY", "2")
    post, site = reply(PAGE), Site({PAGE: html()})
    for name in ("면사랑 조랭이떡", "칠갑농산 떡국떡", "송학식품 떡국떡"):
        web.look(name, post=post, http=site)
    assert len(post.calls) == 2 and public_usage.over_limit(web.API)


def test_failure_is_just_not_found(switched_on):
    def post(*_a, **_k):
        raise TimeoutError

    assert web.look(TITLE, post=post) is None


def read(page, words=("면사랑", "조랭이떡"), **kw):
    return page_check.extract(PAGE, list(words), web._ok_host, http=Site({PAGE: page}, **kw))


def test_reads_only_the_ingredient_cell():
    assert read(html())["raw"] == RAW
    assert read(html().encode("cp949"))["raw"] == RAW
    cell = "<tr><th>제품명</th><td>면사랑 조랭이떡 1kg</td></tr>"
    assert read(html(title="면사랑몰", cell=cell))["product"] == "면사랑 조랭이떡 1kg"


@pytest.mark.parametrize(
    "page,kw",
    [
        (html(title="면사랑 쌀떡볶이떡 1.5kg"), {}),  # 12-30 실제: 다른 제품 페이지
        (html(raw="상세설명 참조"), {}),
        (html(raw="해당없음"), {}),
        (html(raw="상품 상세페이지를 참고해 주세요"), {}),
        (html(label="원재료명."), {}),  # 몇 가지만 적어 둔 작은 쇼핑몰
        (html(title="면사랑 떡 모음 (조랭이떡, 떡국떡)"), {}),
        (html(title="칠갑농산 조랭이떡"), {}),
        ("%PDF-1.7 면사랑 조랭이떡 원재료명 및 함량 " + RAW, {}),
        (html(), {"robots": (200, "User-agent: *\nDisallow: /")}),
        (html(), {"robots": (503, "")}),
    ],
)
def test_not_read_when_not_sure(page, kw):
    try:
        got = read(page, **kw)
    except Exception:  # noqa: BLE001 — from_pages 가 다음 페이지로 넘어간다
        got = None
    assert got is None


@pytest.mark.parametrize(
    "name,page,same",
    [
        ("청정원 순창 고추장", "청정원 순창 초고추장 500g", False),  # 12-30 실제로 틀렸던 둘
        ("풀무원 쌀 떡국떡", "풀무원 우리쌀 떡국떡 500g", False),
        ("풀무원 쌀 떡국떡", "풀무원 쌀 떡국떡 (700g)", True),
        ("서울우유 버터", "서울우유 버터 (450G)ㅣ롯데마트 제타", True),
        ("서울우유 버터", "서울우유 무염버터 450g", False),
        ("CJ 비비고 왕교자", "CJ 비비고왕교자350g*3", True),
        ("종가 맛김치", "종가 맛김치 900g(비닐)", True),
        ("오리온 초코파이情", "오리온초코파이468g(12입) / 이마트 에브리데이", True),
        ("창억떡 부드럽고 쫄깃한 호박인절미", "(주)창억 호박인절미 / 1BOX", True),
        ("해태 허니버터칩", "해태 허니버터칩 청양트러플맛 60g", False),
    ],
)
def test_same_name_both_ways(name, page, same):
    first, *rest = web._words(name)
    assert bool(read(html(title=page), (web._brand(first), *rest))) is same


def test_never_opens_coupang():
    site = Site({})
    with pytest.raises(ValueError):
        page_check.extract("https://www.coupang.com/vp/1", ["면사랑"], web._ok_host, http=site)
    assert not site.opened


def test_gives_up_in_time(monkeypatch):
    monkeypatch.setattr(page_check, "WITHIN", -1.0)
    with pytest.raises(TimeoutError):
        read(html())


GOT = {"raw": "쌀 90%, 찹쌀 5%", "url": PAGE, "host": "noodlelovers.com", "product": "면사랑 조랭이떡 500g"}
CARDS = [{"title": TITLE, "rank": 1}, {"title": "달방아 떡국떡 500g", "rank": 2}]
SAVED = {"items": {"면사랑 조랭이떡": {k: GOT[k] for k in ("product", "raw", "url")} | {"checked": "2026-12-30"}}}


@pytest.fixture
def saved(monkeypatch):
    monkeypatch.setattr(food_report, "get", lambda topic: SAVED if topic == ingredient_saved.TOPIC else {})


def test_saved_one_is_used_without_searching(saved, monkeypatch):
    monkeypatch.setattr(web, "look", lambda _t: pytest.fail("검색하지 않는다"))
    md = "\n".join(next_say.nth_md({"n": 1, "attrs": ["원재료"]}, CARDS[0], 2))
    assert "찹쌀 5%" in md and PAGE in md and "2026-12-30 확인" in md and "포장에서" in md
    got = am.read("그중 찹쌀 비율이 가장 높은 것을 골라 주세요")
    md, show, _chips = am.answer(got, CARDS, "조랭이떡")
    assert "①번에 찹쌀이 적혀 있어요" in md and "면사랑 조랭이떡 500g" in md and [c["rank"] for c in show] == [1]


@pytest.mark.parametrize(
    "title", ["면사랑 현미 조랭이떡 1kg", "칠갑농산 조랭이떡", "면사랑 떡국떡", "조랭이떡 1kg", ""]
)
def test_saved_one_is_only_for_that_product(saved, title):
    assert ingredient_saved.find(title) is None


def test_unknown_stays_unknown(switched_on, monkeypatch):
    monkeypatch.setattr(web, "look_many", lambda ts: [None for _ in ts])
    md, show, _chips = am.answer(am.read("그중 찹쌀 비율이 가장 높은 것을 골라 주세요"), CARDS, "조랭이떡")
    assert "모르겠어요" in md and not show


def test_saved_file_is_sound():
    items = food_report.load_file(ingredient_saved.TOPIC)["items"]
    for name, row in items.items():
        assert web._ok_host(web._host(row["url"])), name
        assert row["product"] and not page_check.NOT_RAW.search(row["raw"][:40]) and str(row["checked"]) >= "2026-12-30"
        got = ingredient_saved.find(f"{name} {row.get('needs', '')}")
        assert got and got["url"] == row["url"], name


def test_imported_beans_do_not_end_the_cell():
    raw = "밀가루(밀:수입산), 대두(수입산), 에스테르화교환유지, 정제소금"
    assert read(html(raw=raw))["raw"] == raw  # 12-30 실제로 '수입'·'교환'에서 잘렸다
    assert read(html(raw="밀가루 &amp;amp; 소금 <b class='x'>")) is not None
    assert read(html(raw="&lt;td class=&quot;x&quot;&gt;밀가루")) is None


def test_allergy_label_outside_the_cell():
    page = html(cell="<tr><td>밀, 대두, 조개류(굴) 함유</td></tr>")
    assert read(page)["allergy"] == "밀, 대두, 조개류(굴)"
    assert "allergy" not in read(html())


def test_saved_names_as_shops_write_them(monkeypatch):
    items = food_report.load_file(ingredient_saved.TOPIC)
    monkeypatch.setattr(food_report, "get", lambda topic: items)
    for title in (
        "오뚜기 참깨라면 115g, 5개",
        "CJ 비비고 왕교자 1.05kg",
        "오리온초코파이 정, 468g, 1개",
        "창억떡 호박인절미 상온 1kg",
    ):
        assert ingredient_saved.find(title), title
    for title in (
        "오뚜기 참깨라면 용기 110g",
        "오뚜기 참깨라면컵 65g",
        "농심 안성탕면 큰사발",
        "창억떡 호박인절미 냉동",
        "창억떡 호박인절미",
        "오리온 초코파이 정 바나나",
        "비비고 새우왕교자",
        "비비고 왕교자 김치",
        "청정원 순창 고추장",
        "크라운 쿠크다스",
    ):
        assert ingredient_saved.find(title) is None, title


def test_long_list_says_it_was_cut():
    assert web.short("밀가루, 소금") == "밀가루, 소금"
    assert "앞부분만" in web.short("밀가루, " * 300)
    items = food_report.load_file(ingredient_saved.TOPIC)["items"]
    assert all("앞부분만" not in web.short(r["raw"]) for r in items.values())


def test_same_brand_is_not_called_another_company():
    from app.services.commerce import product_line

    line = product_line.find("비비고 왕교자 추천해줘")
    note = product_line.relation(line, "비비고 새우 교자 만두 400g", "비비고 왕교자")["note"]
    assert note and "다른 회사" not in note
    for title in ("CJ제일제당 비비고 푸짐한 쫄깃한 왕교자 1.4kg x 3", "비비고 김치만두 400g + 왕교자 1kg"):
        got = product_line.relation(line, title, "비비고 왕교자")
        assert got["rel"] == "flavor" and "아닌" not in got["note"], title
    assert product_line.relation(line, "해태 고향만두 왕교자", "비비고 왕교자")["rel"] == "other"
