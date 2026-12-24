"""검색량 급상승 리포트 (2026-10-31) — 모의 시험: 데이터랩·블로그·순위·구글 트렌드를 가짜로 둔다 (실제 호출 없음).

휘태커스초콜릿 모양: 평소 지수 ~10, 10/12~13 급등 후 높은 수준 유지 · 다크초콜릿: 평소 그대로 · 할로윈: 한 번 튀고 꺼짐.
"""
from __future__ import annotations

import datetime as dt
import json

import pytest

from app.services.trends import surge as S

END = "2026-10-30"


def days(n=60):
    e = dt.date.fromisoformat(END)
    return [(e - dt.timedelta(days=k)).isoformat() for k in range(n - 1, -1, -1)]


def shape(kind):
    out = {}
    for d in days():
        v = 10.0
        if kind == "whittakers" and d >= "2026-10-12":
            v = 100.0 if d in ("2026-10-13", "2026-10-14") else 55.0
        if kind == "spike" and d == "2026-10-26":
            v = 90.0
        out[d] = v
    return out


SHAPES = {"휘태커스초콜릿": "whittakers", "다크초콜릿": "flat", "할로윈사탕": "spike"}


def fake_http(calls):
    def post(url, body):
        calls.append([g["groupName"] for g in body["keywordGroups"]])
        groups = body["keywordGroups"]
        res = [{"title": g["groupName"], "data": [{"period": d, "ratio": v} for d, v in shape(SHAPES.get(g["groupName"], "flat")).items()]}
               for g in groups]
        return 200, {"results": res}
    return post


def blog_posts(keyword):
    if keyword != "휘태커스초콜릿":
        return []
    posts = [{"title": "휘태커스초콜릿 편의점 1+1 행사 발견", "link": "https://blog.naver.com/a/1", "date": "2026-10-13", "source": "A"},
             {"title": "요즘 SNS에서 난리난 휘태커스초콜릿 후기", "link": "https://blog.naver.com/b/2", "date": "2026-10-14", "source": "B"}]
    posts += [{"title": f"휘태커스초콜릿 맛 비교 {n}", "link": f"https://blog.naver.com/c/{n}", "date": "2026-10-2" + str(n % 10),
               "source": "C"} for n in range(20)]
    posts += [{"title": "휘태커스초콜릿 선물", "link": "https://blog.naver.com/d/9", "date": "2026-09-05", "source": "D"}]
    return posts


@pytest.fixture
def data_dirs(tmp_path):
    ranks = tmp_path / "ranks"; ranks.mkdir()
    for d, r in (("2026-10-19", 388), ("2026-10-25", 269), ("2026-10-30", 165)):
        (ranks / f"food_{d}.csv").write_text(
            f"date,rank,keyword\n{d},{r},휘태커스초콜릿\n{d},190,다크초콜릿\n{d},281,할로윈사탕\n{d},200,휘태커스초콜릿\n",
            encoding="utf-8-sig")
    google = tmp_path / "google"; google.mkdir()
    (google / "trends_v4_2026-10-28.csv").write_text(
        "query,value,category_name,anchor_keyword,trend_type,date\n휘태커스 초콜릿,120,간식,초콜릿,rising,2026-10-28\n", encoding="utf-8-sig")
    return ranks, google


def test_metrics_read_a_keyword_against_its_own_normal():
    m = S.metrics(shape("whittakers"), END)
    assert m["status"] == "surging" and m["onset"] == "2026-10-12" and m["ratio_recent"] == 5.5
    assert S.metrics(shape("flat"), END)["status"] == "flat"
    assert S.metrics(shape("spike"), END)["status"] == "spike_faded"         # one day and gone is not a surge


def test_pipeline_screens_rechecks_and_cross_checks(data_dirs, tmp_path, monkeypatch):
    ranks, google = data_dirs
    calls = []
    report = S.run(datalab=S.DataLab("id", "secret", http=fake_http(calls), pause=0), blog_search=blog_posts,
                   rank_dir=ranks, google_dir=google, chat_terms=["휘태커스초콜릿", "과메기"], end=END,
                   ask=lambda text: {"cause": "편의점 행사와 SNS 후기가 함께 늘어난 것으로 보여요", "kind": "할인·행사",
                                     "confidence": "low"})
    assert report["universe"] == {"total": 4, "food_rank": 3, "chat_search": 1}   # rank keywords + new customer word
    assert calls[0] == ["휘태커스초콜릿", "다크초콜릿", "할로윈사탕", "과메기"]          # screening in groups of up to 5
    assert ["휘태커스초콜릿"] in calls                                                # the candidate re-queried alone
    [item] = report["items"]
    assert item["keyword"] == "휘태커스초콜릿" and item["status"] == "surging" and item["rank"] == 165
    assert item["rank_trend"]["first"] == {"date": "2026-10-19", "rank": 388} and item["rank_trend"]["improved"]
    assert item["blog"]["clues"]["편의점"] == 1 and item["blog"]["clues"]["SNS·유튜브"] == 1
    assert [p["date"] for p in item["blog"]["around_onset"]] == ["2026-10-13", "2026-10-14"]
    assert item["google"]["status"] == "ok" and item["cross"]["n"] == 3
    assert item["cause"]["label"] == "AI 추정 · 블로그 제목 기준" and item["ask"] == "휘태커스초콜릿 추천해줘"
    monkeypatch.setenv("TREND_SURGE_DIR", str(tmp_path / "out"))
    S.save(report)
    assert S.load()["data_until"] == END and S.history_dates() == [report["generated_at"][:10]]


def test_failed_datalab_requests_are_reported_not_guessed(data_dirs):
    ranks, google = data_dirs
    report = S.run(datalab=S.DataLab("id", "s", http=lambda u, b: (429, None), pause=0), blog_search=None,
                   rank_dir=ranks, google_dir=google, end=END)
    assert report["items"] == [] and report["datalab"]["errors"][0].startswith("HTTP 429")


def test_customer_view_and_blog_draft_keep_it_honest(data_dirs):
    ranks, google = data_dirs
    report = S.run(datalab=S.DataLab("id", "s", http=fake_http([]), pause=0), blog_search=blog_posts,
                   rank_dir=ranks, google_dir=google, end=END)
    view = S.public_view(report)
    [card] = view["items"]
    assert card["keyword"] == "휘태커스초콜릿" and card["times"] == 5.5 and len(card["spark"]) == 30
    assert "calls" not in json.dumps(view) and "queries" not in json.dumps(view)    # nothing internal for customers
    draft = S.blog_draft(report)
    assert draft["title"].startswith("[광고] [트렌드 리포트] 요즘 검색이 갑자기 늘어난 식품 — 휘태커스초콜릿")  # 2026-11-20 고지 있으면 [광고]
    body = draft["body"]
    assert body.startswith(S.DISCLOSURE) and "평소의 약 5.5배" in body and "388위 → 2026-10-30 165위" in body
    assert "원인은 확정된 사실이 아니라 추정" in body and "원" not in body.split("가격")[0][-3:]   # no prices
    assert "▶ [여기에 스마트에디터 '쇼핑커넥트'로 상품 삽입: 휘태커스초콜릿]" in body
    assert "쿠팡" not in body                                        # 쿠팡 링크를 주지 않으면 예전과 같다


def test_admin_trend_pages_need_the_token_and_public_view_is_short(admin_client, tmp_path, monkeypatch, data_dirs):
    ranks, google = data_dirs
    monkeypatch.setenv("TREND_SURGE_DIR", str(tmp_path / "out"))
    # 2026-11-02: 블로그 초안은 저장소 기준(S.ROOT)/var/blog_drafts 에 저장된다 — 실제 폴더의 초안을 덮어쓰거나 지우지 않도록
    # 이 시험에서는 저장소 기준을 임시 폴더로 바꾼다
    monkeypatch.setattr(S, "ROOT", tmp_path)
    report = S.run(datalab=S.DataLab("id", "s", http=fake_http([]), pause=0), blog_search=blog_posts,
                   rank_dir=ranks, google_dir=google, end=END)
    S.save(report)
    assert admin_client.get("/admin/api/trends").status_code == 401
    h = {"X-Access-Token": "test-token"}
    d = admin_client.get("/admin/api/trends", headers=h).json()
    assert d["report"]["items"][0]["keyword"] == "휘태커스초콜릿"
    out = admin_client.post("/admin/api/trends/blog-draft", headers=h, json={"keywords": ["휘태커스초콜릿"]}).json()
    assert out["keywords"] == ["휘태커스초콜릿"] and out["file"].startswith("var/blog_drafts/trend_2026-10-30_")
    assert (tmp_path / out["file"]).is_file()                       # 임시 폴더에만 생기고
    (S.ROOT / out["file"]).unlink()                                  # 시험이 만든 파일만 지운다
    from app.api.chat_routes import trends_surge

    view = trends_surge()
    assert view["items"][0]["ask"] == "휘태커스초콜릿 추천해줘"


def test_network_errors_are_retried_but_quota_errors_are_not():
    attempts = []

    def flaky(url, body):
        attempts.append(1)
        if len(attempts) == 1:
            return None, {"error": "TimeoutError"}
        return 200, {"results": [{"title": g["groupName"], "data": [{"period": "2026-10-30", "ratio": 50}]}
                                 for g in body["keywordGroups"]]}

    lab = S.DataLab("id", "s", http=flaky, pause=0, retry_waits=(0, 0))
    assert lab.series(["귤"], "2026-10-01", "2026-10-30") == {"귤": {"2026-10-30": 50.0}} and len(attempts) == 2

    quota = []
    lab = S.DataLab("id", "s", http=lambda u, b: (quota.append(1), (429, None))[1], pause=0, retry_waits=(0, 0))
    assert lab.series(["귤"], "2026-10-01", "2026-10-30") == {} and len(quota) == 1
    down = S.DataLab("id", "s", http=lambda u, b: (None, {"error": "URLError"}), pause=0, retry_waits=(0, 0))
    down.series(["귤"], "2026-10-01", "2026-10-30")
    assert down.errors == ["HTTP None (URLError) · 귤"]


def test_cause_with_price_or_health_claim_stays_admin_only():
    blog = {"status": "ok", "around_onset": [{"title": "귤 10kg 후기"}], "clues": {}}
    priced = S.ai_cause("귤", blog, lambda t: {"cause": "9,900원 무료배송 행사로 늘어난 듯", "kind": "할인·행사"})
    health = S.ai_cause("굴", blog, lambda t: {"cause": "노로바이러스 검출 이슈로 늘어난 듯", "kind": "불명"})
    plain = S.ai_cause("귤", blog, lambda t: {"cause": "제철 귤 구매 후기가 늘어난 듯", "kind": "선물·시즌"})
    assert priced["public"] is False and health["public"] is False and plain["public"] is True


def test_guest_view_is_read_only(admin_client, tmp_path, monkeypatch, data_dirs):
    ranks, google = data_dirs
    monkeypatch.setenv("TREND_SURGE_DIR", str(tmp_path / "out"))
    S.save(S.run(datalab=S.DataLab("id", "s", http=fake_http([]), pause=0), blog_search=blog_posts,
                 rank_dir=ranks, google_dir=google, end=END))
    monkeypatch.setattr("app.admin.routes.guest_trends_on", lambda: True)
    assert admin_client.get("/admin/trends", follow_redirects=False).status_code == 200
    d = admin_client.get("/admin/api/trends").json()
    assert d["guest"] is True and d["report"]["items"][0]["keyword"] == "휘태커스초콜릿"
    assert admin_client.post("/admin/api/trends/run").status_code == 401
    assert admin_client.post("/admin/api/trends/blog-draft", json={}).status_code == 401
    assert admin_client.get("/admin", follow_redirects=False).status_code == 303
    assert admin_client.get("/admin/api/trends", headers={"X-Access-Token": "test-token"}).json()["guest"] is False


def test_blog_drafts_naver_has_no_coupang_and_coupang_has_no_connect(data_dirs):
    """2026-11-17 (사용자 결정): 네이버 블로그용 = 쇼핑커넥트만(쿠팡 링크·쿠팡 고지 없음),
    쿠팡용 = 쿠팡 링크·고지만(쇼핑커넥트 문구·삽입 자리·태그 없음). 쇼핑커넥트 고지는 connect_ok 일 때만."""
    ranks, google = data_dirs
    report = S.run(datalab=S.DataLab("id", "s", http=fake_http([]), pause=0), blog_search=blog_posts,
                   rank_dir=ranks, google_dir=google, end=END)
    links = {"휘태커스초콜릿": [{"title": f"휘태커스 다크 {i}", "url": f"https://link.coupang.com/a/w{i}"} for i in range(3)]}

    naver = S.blog_draft(report, coupang=links, variant="naver", connect_ok=True)
    assert naver["body"].startswith(S.DISCLOSURE + "\n\n")
    assert "쿠팡" not in naver["body"] and "coupang" not in naver["body"]      # 쿠팡 링크를 줘도 넣지 않음
    assert "▶ [여기에 스마트에디터 '쇼핑커넥트'로 상품 삽입: 휘태커스초콜릿]" in naver["body"]
    held = S.blog_draft(report, variant="naver", connect_ok=False)["body"]
    assert "쇼핑 커넥트 활동" not in held and "쿠팡" not in held and held.startswith("네이버 데이터랩")
    assert "▶ [여기에 스마트에디터 '쇼핑커넥트'로 상품 삽입: 휘태커스초콜릿]" in held      # 삽입 자리·발급 흐름은 그대로

    only = S.blog_draft(report, coupang=links, variant="coupang")
    lines = only["body"].split("\n")
    assert lines[:2] == [S.COUPANG_DISCLOSURE, S.SITE_OPS] and lines[-1] == S.COUPANG_DISCLOSURE
    at = lines.index("▶ 쿠팡에서 보기")
    assert lines[at + 1:at + 3] == ["- 휘태커스 다크 0: https://link.coupang.com/a/w0",
                                    "- 휘태커스 다크 1: https://link.coupang.com/a/w1"]          # 키워드당 2개
    assert "쇼핑 커넥트" not in only["body"] and "쇼핑커넥트" not in only["body"] and "쇼핑커넥트" not in only["tags"]
    assert "쿠팡파트너스" in only["tags"] and only["variant"] == "coupang"
    assert "▶ 쿠팡에서 보기" not in S.blog_draft(report, coupang={}, variant="coupang")["body"]


def test_coupang_blog_draft_follows_frame_04(data_dirs):
    """2026-11-20 프레임 0.4 (쿠팡용): [광고] 제목 · 고지 → 먼저 답부터 → 직접 사용 아님 → 고르기 전에 볼 것 →
    키워드별 결제 전 확인 + 링크(근거 줄) → 구매 전에 알아 둘 것. 가격·사용 후기 표현은 없음."""
    from app.services.trend_posts import frame

    ranks, google = data_dirs
    report = S.run(datalab=S.DataLab("id", "s", http=fake_http([]), pause=0), blog_search=blog_posts,
                   rank_dir=ranks, google_dir=google, end=END)
    links = {"휘태커스초콜릿": [{"title": "휘태커스 다크 250g 2개", "url": "https://link.coupang.com/a/w0", "rocket": True}]}
    d = S.blog_draft(report, coupang=links, variant="coupang")
    assert d["title"].startswith("[광고] ")
    body = d["body"]
    kw = "휘태커스초콜릿"
    order = [S.COUPANG_DISCLOSURE, frame.blog_hook(report["items"][0]), frame.question(kw, "blog"),
             frame.heading("answer", kw, "blog"), frame.experience_line(kw, "blog"), frame.heading("criteria", kw, "blog", 0),
             frame.criteria(kw, "blog")[0], frame.checklist(kw, "blog", 0),
             "▶ 쿠팡에서 보기", "- 휘태커스 다크 250g 2개: https://link.coupang.com/a/w0",
             "  · 중량·수량: 250g, 2개 (상품명 표기) · 로켓배송 표시 (검색 결과 표시)",
             frame.heading("constraints", kw, "blog")]
    at = [body.index(x) for x in order]
    assert at == sorted(at) and body.startswith(S.COUPANG_DISCLOSURE)
    assert "로켓배송" in body.split("▶ 쿠팡에서 보기")[0]                      # 블로그 말투의 로켓배송 안내
    no_links = S.blog_draft(report, coupang={}, variant="coupang")["body"]
    assert frame.checklist(kw, "blog") not in no_links and frame.heading("criteria", kw, "blog") in no_links
    assert not S.blog_draft(report, variant="naver", connect_ok=False)["title"].startswith("[광고]")


def test_coupang_blog_mixed_types_do_not_repeat_lines():
    """2026-11-20: 유형이 섞인 글(김장·제철·이벤트)은 일반 질문으로 시작, 키워드 블록마다 자기 유형 기준,
    확인 문장·기준 제목은 한 글 안에서 되풀이하지 않음, 제약은 유형별 먼저·공통은 끝에 한 번."""
    from app.services.trend_posts import frame

    def it(k, st="surging"):
        return {"keyword": k, "status": st, "ratio_recent": 2.0, "ratio_peak": 2.5, "onset": None,
                "rank_trend": {}, "blog": {}, "google": {}, "cross": {"n": 1, "of": 2}, "cause": None}
    rep = {"data_until": "2026-11-19", "items": [it("절임배추"), it("대방어"), it("빼빼로")]}
    links = {k: [{"title": f"{k} 1kg", "url": f"https://link.coupang.com/a/{i}", "rocket": False}]
             for i, k in enumerate(("절임배추", "대방어", "빼빼로"))}
    body = S.blog_draft(rep, coupang=links, variant="coupang")["body"]
    assert frame.question("절임배추·대방어 같은 식품", "blog", "general") in body
    heads = [ln for ln in body.split("\n") if ln in frame.CRITERIA_HEAD["blog"]]
    assert len(heads) == 3 and len(set(heads)) == 3
    assert "김장은 날짜가 먼저" not in body.split("■ 1.")[0]
    checks = [ln for ln in body.split("\n") if ln in frame.CHECKLIST_TEXT["blog"]]
    assert len(checks) == 3 and len(set(checks)) == 3
    assert any("포기" in ln for ln in body.split("■ 2.")[0].split("■ 1.")[1].split("\n"))
    assert any("손질" in ln for ln in body.split("■ 3.")[0].split("■ 2.")[1].split("\n"))
    tail = body.split(frame.CONSTRAINTS_COMMON["blog"][0])[0]
    assert all(frame.CONSTRAINTS_TYPE[t]["blog"] in tail for t in ("kimjang", "seasonal", "anniversary"))


def test_coupang_blog_uses_topic_templates():
    """2026-11-20: 키워드마다 주제 → 글 틀. 제목은 첫 키워드 틀, 절은 키워드 블록 안 (기준 앞), 결과에 templates."""
    from app.services.trend_posts import templates as T

    def it(k, st="surging"):
        return {"keyword": k, "status": st, "ratio_recent": 2.0, "ratio_peak": 2.5, "onset": None,
                "rank_trend": {}, "blog": {}, "google": {}, "cross": {"n": 1, "of": 2}, "cause": None}
    rep = {"data_until": "2026-11-19", "items": [it("절임배추"), it("두쫀쿠", "new"), it("한우선물세트")]}
    links = {"절임배추": [{"title": "절임배추 20kg", "url": "https://link.coupang.com/a/1", "rocket": True}],
             "두쫀쿠": [{"title": "두쫀쿠 4개입", "url": "https://link.coupang.com/a/2"}],
             "한우선물세트": [{"title": "한우 선물세트 1.2kg", "url": "https://link.coupang.com/a/3"}]}
    d = S.blog_draft(rep, coupang=links, variant="coupang")
    assert {k: v["id"] for k, v in d["templates"].items()} == {"절임배추": "05", "두쫀쿠": "32", "한우선물세트": "14"}
    assert d["title"].startswith("[광고] ") and d["title"].endswith("(+두쫀쿠·한우선물세트)")
    assert T.choose("절임배추", products=links["절임배추"], channel="blog").title in d["title"]
    block1 = d["body"].split("■ 1.")[1].split("■ 2.")[0]
    assert block1.index("받는 날") < block1.index("1. ")             # 05 절이 기준보다 먼저
    assert "유행" in d["body"].split("■ 2.")[1].split("■ 3.")[0]       # 32 유행 상품 검토
    forced = S.blog_draft(rep, coupang=links, variant="coupang", template="01")
    assert {v["id"] for v in forced["templates"].values()} == {"01"}



BUY_MARKERS = ("coupang.com", "▶ 쿠팡에서 보기", "쿠팡 파트너스", "결제", "주문 버튼", "장바구니", "옵션 이름",
               "판매처에서 확인", "판매 페이지에서", "[광고]")


def _hold_rep():
    def it(k, st="surging"):
        return {"keyword": k, "status": st, "ratio_recent": 2.0, "ratio_peak": 2.5, "onset": None,
                "rank_trend": {}, "blog": {}, "google": {}, "cross": {"n": 1, "of": 2}, "cause": None}
    return {"data_until": "2026-11-19", "items": [it("두쫀쿠", "new"), it("절임배추")]}


def test_coupang_blog_hold_removes_every_buy_element():
    """2026-11-20 사용자 결정: 보류 결론이면 마지막 링크뿐 아니라 본문의 구매 유도 요소(링크·버튼·결제 확인·
    상품 비교 안내·구매 전 제약·[광고]·고지) 전체를 뺀다. 판단 근거 출처 문장은 남긴다."""
    from app.services.trend_posts import frame, templates

    links = {"두쫀쿠": [{"title": "두쫀쿠 4개입", "url": "https://link.coupang.com/a/2", "rocket": True}],
             "절임배추": [{"title": "절임배추 20kg", "url": "https://link.coupang.com/a/1"}]}
    d = S.blog_draft(_hold_rep(), coupang=links, variant="coupang", hold=True)
    body = d["body"]
    assert d["hold"] and {k: v["id"] for k, v in d["templates"].items()} == {"두쫀쿠": "32", "절임배추": "20"}
    for m in BUY_MARKERS:
        assert m not in body and m not in d["title"], m
    assert S.COUPANG_DISCLOSURE not in body and "쿠팡파트너스" not in d["tags"]
    assert not any(x in body for x in frame.COMPARE["blog"] + frame.ROCKET["blog"] + frame.NO_PRODUCTS["blog"])
    assert not any(x in body for x in frame.CHECKLIST_TEXT["blog"])
    assert frame.heading("constraints", "두쫀쿠", "blog") not in body
    # 32: 유행과 필요를 나누고 '기존 제품으로 충분'이라는 결론이 실제로 나온다
    block1 = body.split("■ 1.")[1].split("■ 2.")[0]
    assert "기존 제품으로 충분하다면" in block1 and "관심이 늘었다는 뜻" in block1
    assert templates.HOLD_ANSWER["blog"] in body and templates.HOLD_LINE["blog"] in body
    assert "네이버 데이터랩" in body                                       # 판단 근거(출처) 문장은 유지
    assert d["title"] == templates.hold("두쫀쿠", status="new", channel="blog").title + " (+절임배추)"
    buy = S.blog_draft(_hold_rep(), coupang=links, variant="coupang")
    assert not buy["hold"] and "coupang.com" in buy["body"] and buy["title"].startswith("[광고]")

def test_coupang_blog_hold_has_no_links_or_ad(data_dirs):
    """2026-11-20 55종 v1.2: 구매 보류 결론 — 쿠팡 링크·고지·[광고] 없이 보류 문장."""
    from app.services.trend_posts import templates

    ranks, google = data_dirs
    report = S.run(datalab=S.DataLab("id", "s", http=fake_http([]), pause=0), blog_search=blog_posts,
                   rank_dir=ranks, google_dir=google, end=END)
    links = {"휘태커스초콜릿": [{"title": "휘태커스 다크 250g 2개", "url": "https://link.coupang.com/a/w0", "rocket": True}]}
    d = S.blog_draft(report, coupang=links, variant="coupang", hold=True)
    assert d["hold"] and not d["title"].startswith("[광고]")
    assert "coupang.com" not in d["body"] and S.COUPANG_DISCLOSURE not in d["body"]
    assert templates.HOLD_LINE["blog"] in d["body"] and "쿠팡파트너스" not in d["tags"]
    assert not S.blog_draft(report, coupang=links, variant="coupang")["hold"]


def test_cause_below_rank_ten_is_admin_only(data_dirs, tmp_path, monkeypatch):
    """2026-12-21: 11위 아래도 계기를 추정하되 손님 화면에는 내보내지 않는다."""
    ranks, google = data_dirs
    names = [f"시험식품{n}호" for n in range(12)]
    monkeypatch.setattr(S, "ai_cause", lambda kw, blog, ask, found=None: {"cause": "후기가 늘어난 듯", "public": True})
    for n in names:
        monkeypatch.setitem(SHAPES, n, "whittakers")
    report = S.run(datalab=S.DataLab("id", "s", http=fake_http([]), pause=0), blog_search=blog_posts,
                   rank_dir=ranks, google_dir=google, chat_terms=names, end=END, ask=lambda t: {})
    assert len(report["items"]) == 13
    assert all(i["cause"]["public"] for i in report["items"][:10])
    assert all(i["cause"]["public"] is False and i["cause"]["hidden"] == "rank" for i in report["items"][10:])


def test_customers_see_only_confirmed_causes_with_their_source():
    """2026-12-22 사용자 결정: 손님 화면(지금 뜨는 식품·채팅 목록)에는 날짜·출처가 확인된 계기만 출처 주소와 함께 — AI 추정은 관리자에게만."""
    def item(kw, cause):
        return {"keyword": kw, "status": "surging", "ratio_recent": 3.0, "onset": None, "rank_trend": {},
                "series": [{"value": 1}], "blog": {}, "cross": {"n": 1, "of": 2}, "cause": cause, "ask": f"{kw} 추천해줘"}

    ai = {"cause": "연말 선물 후기가 늘어난 듯", "kind": "선물·시즌", "label": "AI 추정 · 블로그 제목 기준", "public": True}
    report = {"data_until": "2026-12-21", "generated_at": "2026-12-22T06:00:00+09:00",
              "items": [item("가", ai), item("나", None), item("다", dict(ai))]}
    report = S.with_confirmed_causes(report, lambda kw: [{"label": "12월 14일 방송 소개", "kind": "broadcast", "date": "2026-12-14",
                                                          "url": "https://example.com/a"}] if kw == "다" else [])
    view = S.public_view(report)
    rows = {r["keyword"]: S.customer_item(r) for r in view["items"]}
    assert rows["가"]["cause"] is None and rows["가"]["cause_url"] is None         # AI 추정은 public 이어도 손님에게 안 나간다
    assert rows["나"]["cause"] is None
    assert rows["다"]["cause"] == "12월 14일 방송 소개" and rows["다"]["cause_url"] == "https://example.com/a"
    assert "추정" not in json.dumps(view, ensure_ascii=False)


# 2026-12-24 관리자 화면 검토: 12-20 에 뛴 김이 '추정 시작 12-04' 로 나왔다 (실제 데이터랩 지수)
GIM = [2.4, 2.726, 2.82, 3.23, 5.768, 2.519, 3.264, 2.825, 4.025, 8.405, 3.61, 6.42, 2.336, 2.528, 2.677, 2.795, 2.272,
       2.573, 4.8, 2.163, 100.0, 66.79, 48.084, 32.38]  # fmt: skip


def _days_to(end, n):
    end_d = S.dt.date.fromisoformat(end)
    return [(end_d - S.dt.timedelta(days=k)).isoformat() for k in range(n - 1, -1, -1)]


def test_onset_is_the_day_this_rise_started_not_an_earlier_ripple():
    assert S.onset_day(_days_to("2026-12-23", len(GIM)), GIM, 2.76) == "2026-12-20"


def test_onset_of_a_gradual_rise_keeps_its_first_high_day_through_a_short_dip():
    vals = [10.0] * 14 + [10, 22, 25, 19, 30, 45, 60, 80, 90, 100]
    assert S.onset_day(_days_to("2026-12-23", len(vals)), vals, 10.0) == "2026-12-15"
    assert S.onset_day(_days_to("2026-12-23", 20), [10.0] * 20, 10.0) is None


def test_refresh_recomputes_the_onset_of_a_saved_report(tmp_path, monkeypatch):
    monkeypatch.setenv("TREND_SURGE_DIR", str(tmp_path))
    days = _days_to("2026-12-23", len(GIM))
    item = {"keyword": "소문난할아버지김", "status": "surging", "ratio_recent": 17.78, "onset": "2026-12-04", "baseline": 2.76,
            "series": [{"date": d, "value": v} for d, v in zip(days, GIM)], "blog": {}, "rank_trend": {}}  # fmt: skip
    saved = {}
    monkeypatch.setattr(S, "load", lambda **kw: {"data_until": "2026-12-23", "items": [item]})
    monkeypatch.setattr(S, "fill_causes", lambda *a, **kw: None)
    monkeypatch.setattr(S, "cause_ask_from_env", lambda src: None)
    monkeypatch.setattr(S, "causes_from_env", lambda *a: {})
    monkeypatch.setattr(S, "save", lambda rep, src: saved.update(rep))
    S.refresh_causes({})
    assert saved["items"][0]["onset"] == "2026-12-20"


def test_admin_list_reads_the_daily_rank_folder(tmp_path):
    """2026-12-24: 목록은 묶음 순위로 '488→419(▲69)', 하루 단위로는 329→426 으로 내려가는 중이었다."""
    for day, rank in (("2026-12-21", 329), ("2026-12-23", 426), ("2026-12-24", 1)):
        (tmp_path / f"food_{day}.csv").write_text(f"date,rank,keyword\n{day},{rank},서울우유생크림\n", encoding="utf-8-sig")
    rep = {"data_until": "2026-12-23", "items": [{"keyword": "서울우유생크림", "rank": 419, "rank_trend": {"status": "ok"}},
                                                 {"keyword": "없는식품", "rank": 7, "rank_trend": {"status": "ok"}}]}  # fmt: skip
    a, b = S.with_daily_ranks(rep, tmp_path)["items"]
    assert (a["rank_trend"]["first"]["rank"], a["rank_trend"]["last"]["rank"], a["rank"]) == (329, 426, 426)
    assert b["rank"] is None and b["rank_trend"]["status"] == "none"
    assert rep["items"][0]["rank"] == 419  # 리포트는 그대로
