"""2026-12-03 사용자: 도입 문단(이 음식이 무엇인지) + 위키미디어 공용 사진(출처·라이선스 표시) + Claude 와 다듬은 문장 넣기."""
from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.services.trend_posts import policy, render
from app.services.trend_posts.model import Post, PostFigure, PostSection

from .helpers import item, report, search_result, service

ROOT = Path(__file__).resolve().parents[3]
NOW = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)
FIG = PostFigure(file="2026-12-02-파라타-1.jpg", alt="겹겹이 층이 보이는 둥근 파라타", caption="층을 내어 구운 인도식 파라타",
                 author="Sonia Goyal", license="CC BY-SA 2.0", license_url="https://creativecommons.org/licenses/by-sa/2.0",
                 source_url="https://commons.wikimedia.org/wiki/File:Lachha-paratha.jpg")


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _post(**kw):
    base = dict(id="2026-12-02-파라타", topic="파라타", title="파라타", format="report", created_at="2026-12-03T00:00:00+00:00",
                updated_at="2026-12-03T00:00:00+00:00", summary_lines=["요약 한 줄"], criteria=["몇 장 — 1번은 20장"],
                data_change=["검색이 늘었어요."])
    base.update(kw)
    return Post(**base)


def test_intro_and_figure_come_first_with_credit():
    html = render.post_page(_post(intro=["파라타는 인도식 납작빵이에요."], figures=[FIG],
                                  purpose=PostSection(heading="처음이라면", items=["한 봉부터"])), NOW)
    i_intro, i_fig, i_sum = html.index("인도식 납작빵"), html.index("<figure"), html.index("요약 한 줄")
    assert i_intro < i_fig < i_sum
    assert "사진: Sonia Goyal" in html and 'href="https://creativecommons.org/licenses/by-sa/2.0"' in html
    assert "/trends/img/" in html and 'alt="겹겹이 층이 보이는 둥근 파라타"' in html
    assert html.index("몇 장 — 1번은 20장") < html.index("처음이라면") < html.index("검색이 늘었어요.")   # 기준 → 고르는 법 → 변화


def test_bad_figure_file_is_not_drawn():
    bad = FIG.model_copy(update={"file": "../../etc/passwd.jpg"})
    assert render.figure_html(bad) == ""


def test_intro_is_policy_checked():
    issues = policy.check(_post(intro=["한 장 900원이면 충분해요."]), [], NOW)
    assert any(i.get("where") == "intro[0]" for i in issues)


@pytest.mark.parametrize("lic,ok", [("CC BY-SA 2.0", True), ("CC BY 4.0", True), ("CC0", True), ("Public domain", True),
                                    ("CC BY-NC 2.0", False), ("CC BY-ND 4.0", False), ("Fair use", False), ("", False)])
def test_only_free_licenses(lic, ok):
    assert bool(_load("add_trend_figure").OK_LICENSE.match(lic)) is ok


def test_apply_fields_script(tmp_path, monkeypatch):
    svc = service(tmp_path)
    post, _ = svc.create_from_surge(report(item("대방어")), "대방어", find_products=lambda k: search_result())
    from app.services.trend_posts import service as S

    monkeypatch.setattr(S, "TrendPosts", lambda: svc)
    f = tmp_path / "edit.json"
    f.write_text(json.dumps({"intro": ["대방어는 겨울 생선이에요."], "figures": [FIG.model_dump(mode="json")],
                             "purpose": {"heading": "처음이라면", "items": ["작은 구성부터"]}}, ensure_ascii=False),
                 encoding="utf-8")
    mod = _load("apply_trend_post_fields")
    assert mod.main([post.id, str(f)]) == 0 and svc.get(post.id).intro == []          # 보기만
    assert mod.main([post.id, str(f), "--apply"]) == 0
    got = svc.get(post.id)
    assert got.intro == ["대방어는 겨울 생선이에요."] and got.figures[0].license == "CC BY-SA 2.0"
    f.write_text(json.dumps({"status": "approved"}), encoding="utf-8")
    assert mod.main([post.id, str(f), "--apply"]) == 1                                   # 상태 같은 칸은 못 고침


def test_paratha_edit_file_passes_policy_words():
    p = ROOT / "var" / "trend_post_edits" / "2026-12-02-파라타.json"
    if not p.exists():
        pytest.skip("편집 파일 없음")
    d = json.loads(p.read_text(encoding="utf-8"))
    texts = [d["title"], *d["intro"], *d["summary_lines"], *d["criteria"], *d["purpose"]["items"],
             *[x for sec in d.get("sections", []) for x in [sec["heading"], *sec["items"]]],
             *d.get("howto", {}).get("items", [])]
    assert not [t for t in texts if policy._PRICE_TEXT.search(t) or policy.CLAIM.search(t)]


# ── 함께 볼 재료 (2026-12-03 사용자: 파라타 글에 기버터·밀가루도) ─────────────────────────────
def _pp(title, price, **kw):
    from app.services.trend_posts.model import PostProduct

    return PostProduct(title=title, url="https://link.coupang.com/a/" + str(abs(hash(title)) % 10**6), price_krw=price,
                       price_checked_at="2026-12-03T11:00:00+00:00", rocket=True, **kw)


def test_pairings_render_apart_and_keep_go_numbers():
    post = _post(products=[_pp("파라타 1.6kg/20장", 10060), _pp("파라타 400g, 6개, 400g", 26980),
                           _pp("오뚜기 기버터 200g", 9000, pairing="기버터", pairing_why="굽기 전에 발라요.")])
    html = render.post_page(post, NOW)
    main_tbl = html.split("함께 볼 재료")[0]
    assert "기버터 200g" not in main_tbl and "기버터 200g" in html
    assert "<b>기버터</b> — 굽기 전에 발라요." in html and "/go/3" in html
    notes = render.product_notes([p for p in post.products if not p.pairing], NOW)
    assert len(notes) == 2


def test_refresh_products_keeps_pairings(tmp_path):
    svc = service(tmp_path)
    post, _ = svc.create_from_surge(report(item("대방어")), "대방어", find_products=lambda k: search_result())
    mod = _load("add_trend_pairing")
    from app.services.trend_posts import service as S

    calls = []

    def fake(q):
        calls.append(q)
        return search_result()

    orig = S.TrendPosts
    S.TrendPosts = lambda: svc
    try:
        assert mod.main([post.id, "초장", "초고추장", "--why", "회에 곁들여요.", "--n", "1"], find_products=fake) == 0
        assert mod.main([post.id, "초장", "초고추장", "--why", "한 장 900원"], find_products=fake) == 1
    finally:
        S.TrendPosts = orig
    got = svc.get(post.id)
    assert [p.pairing for p in got.products].count("초장") == 1 and got.products[-1].pairing_why == "회에 곁들여요."
    again = svc.refresh_products(post.id, fake)
    assert [p.pairing for p in again.products].count("초장") == 1 and calls[-1] == "초고추장"


def test_guide_post_puts_howto_section_above_pairings():
    post = _post(intro=["파라타는 납작빵이에요."], sections=[PostSection(heading="밀가루는 어떤 걸 쓰나요?", items=["중력분이 쉬워요."])],
                 products=[_pp("파라타 1.6kg/20장", 10060), _pp("기버터 200g", 9000, pairing="기버터")])
    html = render.post_page(post, NOW)
    assert html.index("<h2>") < html.index("밀가루는 어떤 걸 쓰나요?") < html.index("함께 볼 재료")
    assert html.count("밀가루는 어떤 걸 쓰나요?") == 1


def test_howto_first_and_safe_links():
    post = _post(intro=["호떡이 퍼졌어요([레이디경향 보도](https://lady.khan.co.kr/a/1))."],
                 howto=PostSection(heading="냉동 파라타로 호떡 만들기", items=["팬에 구워요.", "설탕을 채워요."]),
                 products=[_pp("파라타 1.6kg/20장", 10060)])
    html = render.post_page(post, NOW)
    assert '<a href="https://lady.khan.co.kr/a/1" rel="nofollow noopener" target=_blank>레이디경향 보도</a>' in html
    assert html.index("냉동 파라타로 호떡 만들기") < html.index("몇 장 — 1번은 20장")      # 만드는 법 → 기준
    assert "<ol><li>팬에 구워요.</li>" in html
    assert render.linkify("[x](javascript:alert(1)) <b>") == "[x](javascript:alert(1)) &lt;b&gt;"
    assert render.linkify('[x](https://a.example/"onmouseover=1)').count("<a ") == 0


def test_pairing_rows_have_thumbnails_and_title_block():
    img = "https://thumbnail6.coupangcdn.com/thumbnails/remote/x.jpg"
    post = _post(products=[_pp("파라타 1.6kg/20장", 10060, image_url=img),
                           _pp("기버터 500g", 38400, pairing="기버터", image_url=img)])
    html = render.post_page(post, NOW)
    pair = html.split("함께 볼 재료")[1]
    assert "class=tthumb" in pair and "<div class=tc>" in pair and "<div class=tx>기버터 500g</div>" in pair


def test_data_sources_are_folded_into_one_line():
    from app.services.trend_posts.model import PostSource

    post = _post(sources=[PostSource(label="네이버 데이터랩 검색어 트렌드", url="https://datalab.naver.com/"),
                          PostSource(label="네이버 블로그 검색 (글 제목·날짜만)"), PostSource(label="유튜브 영상 제목·게시일"),
                          PostSource(label="위키백과: 파라타 (도입 설명)", url="https://en.wikipedia.org/wiki/Paratha")])
    html = render.post_page(post, NOW)
    assert "trendguide 방식으로 분석" not in html and "<li>네이버 데이터랩</li>" in html and "datalab.naver.com" not in html and "네이버 블로그 검색 (글 제목·날짜만)" not in html and "유튜브 영상 제목·게시일" not in html
    assert 'href="https://en.wikipedia.org/wiki/Paratha"' in html
    assert 'class=hotcta href="/#/hot"' in html


def test_ask_block_chips_send_question_to_chat():
    html = render.post_page(_post(asks=["집에서 파라타 만드는 법 알려 줘"]), NOW)
    assert '/?ask=%EC%A7%91%EC%97%90%EC%84%9C' in html and "&amp;send=1" in html
    assert '<form class=askform method=get action="/">' in html and 'name=send value=1' in html
    plain = render.post_page(_post(), NOW)
    assert "요즘 파라타 왜 유행해?" in plain and "파라타 어떻게 먹으면 맛있어?" in plain     # 기본 질문 3개
    chat = (ROOT / "frontend" / "src" / "ChatWindow.tsx").read_text(encoding="utf-8")
    assert "searchParams.get('send') === '1'" in chat
