"""2026-12-03 레시피 모으기 — 관리자가 '레시피 적는 양식'대로 레시피를 적어 저장하고, Claude 가 받아 우리 기본 레시피로 넣는다."""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.admin import admin_nav, routes
from app.admin.ops import recipe_drafts as RD

FORM = """```markdown
### 요리 이름: 딸기 모찌
- 다른 이름: 딸기찹쌀떡, 딸기모찌
- 분류: 디저트
- 몇 인분 / 몇 개: 6개
- 걸리는 시간: 40분
- 난이도: 쉬움
- 필요한 도구: 전자레인지, 전자레인지용 볼, 주걱

#### 재료와 분량
[재료]
- 딸기(중소과) — 6개
- 흰앙금 — 180g
[찹쌀 반죽]
- 찹쌀가루(건식) — 150g
- 물 — 170mL

#### 만드는 순서
1. 딸기를 짧게 씻고 꼭지를 떼어 물기를 완전히 닦아요.
2. 랩을 씌워 구멍을 내고 전자레인지(700W)에 2분, 꺼내 섞고 1분 30초 더 돌려요.
3. 반죽으로 딸기를 감싸 오므려요.

#### 팁
- 실패하기 쉬운 곳: 딸기에 물기가 남으면 반죽이 질척해져요.
- 이렇게도 해 보세요: 앙금 대신 단단하게 휘핑한 생크림.
- 어울리는 제철 재료·품종: 금실·매향처럼 단단한 중소과.

#### 보관
- 냉장하면 피가 금방 굳어요. 하나씩 랩에 싸서 냉동해요.

#### 참고한 자료 (우리 기록용)
- 널리 쓰이는 전자레인지 찹쌀떡 비율

#### 직접 만들어 봤나요?
- 예 2026-12-05
- 만들어 보고 고친 점: 물을 160mL로 줄였어요.
```"""


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("RECIPE_DRAFTS_DIR", str(tmp_path))
    return tmp_path


def test_parse_form_fills_every_field():
    d = RD.clean(RD.parse_form(FORM))
    assert d["title"] == "딸기 모찌" and d["aliases"] == ["딸기찹쌀떡", "딸기모찌"]
    assert (d["category"], d["servings"], d["time"], d["level"]) == ("디저트", "6개", "40분", "쉬움")
    assert [g["name"] for g in d["ingredients"]] == ["재료", "찹쌀 반죽"]
    assert d["ingredients"][1]["items"][0] == {"name": "찹쌀가루(건식)", "amount": "150g"}
    assert len(d["steps"]) == 3 and d["steps"][0].startswith("딸기를 짧게")
    assert d["tips"] == ["딸기에 물기가 남으면 반죽이 질척해져요."] and d["twist"].startswith("앙금 대신")
    assert d["season_note"].startswith("금실") and "냉동" in d["storage"] and "전자레인지" in d["refs"]
    assert (d["tried"], d["tried_on"], d["tried_fix"]) == ("yes", "2026-12-05", "물을 160mL로 줄였어요.")
    assert RD.check(d) == []          # 원칙에 맞는 양식은 점검 통과


def test_checks_follow_the_principles():
    d = RD.clean({"title": "누텔라 크레페", "ingredients": "- 생크림\n- 박력분 — 100g", "steps": "팬에 구워요."})
    msgs = " ".join(c["msg"] for c in RD.check(d))
    assert "분량이 없는 재료: 생크림" in msgs and "1단계는 불·전자레인지·오븐을 쓰는데" in msgs
    assert "누텔라" in msgs and "보관 칸" in msgs and "직접 만들어 보지 않았어요" in msgs
    assert [c for c in RD.check(RD.clean({})) if c["level"] == "need"]  # 이름·재료·순서는 꼭


def test_save_update_delete_and_reopen_after_added(store):
    a = RD.save({"title": "크레페", "ingredients": "- 박력분 — 100g", "steps": "약불에서 1분 구워요.", "status": "ready"})
    assert a["id"] == 1 and a["status"] == "ready" and (store / "drafts.json").exists()
    b = RD.save(dict(a, status="added"), 1)
    assert b["status"] == "added"
    c = RD.save({"title": "크레페", "ingredients": "- 박력분 — 120g", "steps": "약불에서 1분 구워요.", "status": "added"}, 1)
    assert c["status"] == "ready" and c["ingredients"][0]["items"][0]["amount"] == "120g"   # 반영된 뒤 고치면 다시 넣어 주세요
    assert RD.save({"title": "x"}, None)["id"] == 2
    assert RD.delete(2) and not RD.delete(2) and [r["id"] for r in RD.list_all()] == [1]
    with pytest.raises(ValueError):
        RD.save({"title": " "})


def test_routes_need_admin_and_round_trip(store, monkeypatch):
    app = FastAPI()
    app.include_router(routes.router)
    c = TestClient(app)
    assert c.get("/admin/api/recipe-drafts").status_code == 401
    app.dependency_overrides[routes.require_admin] = lambda: None
    p = c.post("/admin/api/recipe-drafts/parse", json={"text": FORM}).json()
    assert p["draft"]["title"] == "딸기 모찌" and p["draft"]["ingredients_text"].startswith("[재료]\n- 딸기(중소과) — 6개")
    s = c.post("/admin/api/recipe-drafts", json=dict(p["draft"], status="ready")).json()
    assert s["id"] == 1 and s["checks"] == []
    assert c.get("/admin/api/recipe-drafts").json()["drafts"][0]["title"] == "딸기 모찌"
    assert c.post("/admin/api/recipe-drafts", json={"title": ""}).status_code == 400
    assert c.post("/admin/api/recipe-drafts/9", json={"title": "x"}).status_code == 404
    assert c.post("/admin/api/recipe-drafts/1/delete").json() == {"ok": True}


def test_page_is_in_the_ai_menu_and_buttons_have_names():
    assert ("/admin/recipes", "레시피 모으기") in admin_nav.GROUPS[0][2]
    html = (routes.WEB / "recipes.html").read_text(encoding="utf-8")
    assert "/admin/api/recipe-drafts" in html and "양식 통째로 붙여넣기" in html
    assert 'aria-label="${esc(d.title)} 지우기"' in html
    # 2026-12-03 사용자: 적기·모은 목록이 한 화면에 있어 왼쪽 하위 목록은 두지 않는다
    assert 'aria-label="레시피 모으기 메뉴"' not in html


# ── 참고 사진 (2026-12-03 사용자: 화면에는 안 쓰지만 Claude 가 이해하도록) ─────────────────────────────
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def test_reference_images_add_serve_delete(tmp_path, monkeypatch):
    from app.admin.ops import recipe_drafts as RD

    monkeypatch.setenv("RECIPE_DRAFTS_DIR", str(tmp_path))
    d = RD.save({"title": "딸기 모찌"})
    img = RD.add_image(d["id"], PNG, "../../etc/my photo.png", "반죽 농도")
    assert img["name"] == "01.png" and img["original"] == "my photo.png" and img["note"] == "반죽 농도"
    assert (tmp_path / "images" / str(d["id"]) / "01.png").read_bytes() == PNG
    assert RD.save({"title": "딸기 모찌", "memo": "고침"}, d["id"])["images"][0]["name"] == "01.png"   # 고쳐 저장해도 사진 유지
    with pytest.raises(ValueError):
        RD.add_image(d["id"], b"<script>alert(1)</script>", "x.png")                       # 내용이 사진이 아니면 거절
    with pytest.raises(KeyError):
        RD.add_image(999, PNG)
    assert RD.image_path(d["id"], "../drafts.json") is None and RD.image_path(d["id"], "01.png")
    assert RD.delete_image(d["id"], "01.png") and not (tmp_path / "images" / str(d["id"]) / "01.png").exists()
    RD.add_image(d["id"], PNG)
    assert RD.delete(d["id"]) and not (tmp_path / "images" / str(d["id"])).exists()           # 레시피를 지우면 사진도


def test_reference_image_routes(admin_client, tmp_path, monkeypatch):
    monkeypatch.setenv("RECIPE_DRAFTS_DIR", str(tmp_path))
    h = {"X-Access-Token": "test-token"}
    did = admin_client.post("/admin/api/recipe-drafts", json={"title": "딸기 모찌"}, headers=h).json()["id"]
    r = admin_client.post(f"/admin/api/recipe-drafts/{did}/images", files={"file": ("a.png", PNG, "image/png")},
                          data={"note": "완성 모양"}, headers=h)
    assert r.status_code == 200 and r.json()["name"] == "01.png"
    assert admin_client.get(f"/admin/api/recipe-drafts/{did}/images/01.png").status_code == 401        # 로그인 필요
    got = admin_client.get(f"/admin/api/recipe-drafts/{did}/images/01.png", headers=h)
    assert got.status_code == 200 and got.content == PNG and got.headers["content-type"] == "image/png"
    assert admin_client.post(f"/admin/api/recipe-drafts/{did}/images", files={"file": ("a.png", b"nope", "image/png")},
                             headers=h).status_code == 400
    assert admin_client.post(f"/admin/api/recipe-drafts/{did}/images/01.png/delete", headers=h).json() == {"ok": True}
    html = admin_client.get("/admin/recipes", headers=h).text
    assert 'id="img-file"' in html and ".field{align-content:start}" in html and 'id="tried_on" type="date"' in html


# ── 2026-12-05 사용자: '강력분 582g'(띄어쓰기만)도 분량으로 · 설명 줄은 메모로 · 사진은 저장 전에도 ──────────
BREAD = """강력분 582g
박력분 250g
미온수 632g
설탕 20g
드라이 이스트 3g
소금 13g

수분율 76%
강력분 : 박력분 = 7 : 3
총 반죽량 1,500g

샌드위치 속재료

와일드 루꼴라
슬라이스 햄
"""


def test_amount_written_with_a_space_and_note_lines():
    gs = RD.parse_ingredients(BREAD)
    assert [g["name"] for g in gs] == ["재료", "샌드위치 속재료"]
    assert gs[0]["items"][0] == {"name": "강력분", "amount": "582g"}
    assert {i["name"]: i["amount"] for i in gs[0]["items"]}["드라이 이스트"] == "3g"
    assert gs[0]["notes"] == ["수분율 76%", "강력분 : 박력분 = 7 : 3", "총 반죽량 1,500g"]
    assert [i["amount"] for i in gs[1]["items"]] == ["", ""]                    # 속재료는 정말 분량이 없다
    assert RD.parse_ingredients(RD.ingredients_text(gs)) == gs                 # 저장했다 다시 열어도 같다
    msg = " ".join(c["msg"] for c in RD.check({"title": "샌드위치", "ingredients": gs, "steps": ["a"]}))
    assert "강력분" not in msg and "와일드 루꼴라" in msg
    one = lambda t: RD.parse_ingredients(t)[0]["items"][0]  # noqa: E731
    assert one("2큰술 간장") == {"name": "간장", "amount": "2큰술"}
    assert one("물 1~2컵") == {"name": "물", "amount": "1~2컵"}
    assert one("후추 약간") == {"name": "후추", "amount": "약간"}
    assert one("생크림") == {"name": "생크림", "amount": ""}
    assert RD.parse_ingredients("소스:\n간장 2큰술")[0]["name"] == "소스"


def test_photo_upload_is_open_before_the_first_save():
    html = (routes.WEB / "recipes.html").read_text(encoding="utf-8")
    assert '$("#img-up").disabled=!id' not in html and "if(!CUR)await saveForm();" in html
