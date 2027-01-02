"""브랜드커넥트 계정을 바꾼 뒤(2027-01-02) 예전 계정 링크를 블로그 초안에 넣지 않는다 — 등록부에서는 지우지 않는다."""
import pytest

from app.admin import routes
from app.services.affiliate import connect_registry as reg, naver_shopping_connect as sc
from app.services.chat.service import registry_links

CSV = (
    "상품명,스토어명,판매가,링크 발급일,쇼핑커넥트 링크,키워드\n"
    "절임배추 20kg,해남농장,39000,2026.11.20,https://naver.me/old1,절임배추\n"
    "굴비 10마리,영광굴비,50000,,https://naver.me/old2,굴비\n"
    "딸기 1kg,논산농장,15000,2027.1.2,https://naver.me/new1,딸기\n"
)


@pytest.fixture
def registry(tmp_path, monkeypatch):
    p = tmp_path / "links.csv"
    p.write_text(CSV, encoding="utf-8")
    monkeypatch.setenv("NAVER_CONNECT_REGISTRY_CSV", str(p))
    monkeypatch.delenv("CONNECT_ACCOUNT_SINCE", raising=False)
    return p


def test_old_links_become_needs_but_stay_in_registry(registry, monkeypatch):
    keywords = ["절임배추", "굴비", "딸기"]
    assert sc.link_needs(keywords)["need"] == []
    monkeypatch.setenv("CONNECT_ACCOUNT_SINCE", "2027-01-02")
    needs = sc.link_needs(keywords)
    assert needs["need"] == ["절임배추", "굴비"] and needs["have"] == ["딸기"]
    assert [x["url"] for x in registry_links(["딸기"])] == ["https://naver.me/new1"]
    assert len(reg.rows()) == 3


def test_draft_link_options_skip_old_account(registry, monkeypatch):
    assert "old1" in str(routes._connect_options(["절임배추"]))
    monkeypatch.setenv("CONNECT_ACCOUNT_SINCE", "2027-01-02")
    assert "old1" not in str(routes._connect_options(["절임배추", "딸기"]))
    assert "new1" in str(routes._connect_options(["절임배추", "딸기"]))


def test_bad_setting_keeps_everything(registry, monkeypatch):
    monkeypatch.setenv("CONNECT_ACCOUNT_SINCE", "새 계정")
    assert registry_links(["절임배추"])
