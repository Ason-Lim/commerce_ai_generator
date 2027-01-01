"""관심 상품 · 최근 본 상품 (2026-11-01).

* 최근 본 상품: 대화 세션 상태(recipe_chat_session)의 ``seen`` — 최근 검색 5번의 후보.
  다른 질문으로 넘어가도 지난 후보와 판매처 링크가 그대로 남는다.
* 관심 상품: 브라우저별 보관함 id(owner) 하나에 묶는다 → '새 대화'를 눌러도 남는다.
  같은 테이블에 ``saved:<owner>`` 행으로 저장한다 (새 테이블·DDL 없음).
  담을 때는 서버가 보여 준 후보(seen)에서만 복사한다 — 브라우저가 보낸 URL·가격은 받지 않는다.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.services.chat.state_store import ChatStateStore
from app.services.recipe_session.store import RevisionConflict

KST = timezone(timedelta(hours=9))
MAX_SEEN_SETS = 5
MAX_SAVED = 30
# 2026-11-12: 액체 100ml당 — 값이 있을 때만 저장 (기존 저장 카드 모양 유지)
OPTIONAL_KEEP = ("volume_ml", "volume_formula", "per100ml", "shipping_status",
                 "same_name_options", "category",   # 2026-11-21: 같은 이름 옵션 묶음 · 쿠팡 분류
                 "more_as",                          # 2026-11-22: 다른 말로 더 찾은 상품 (추천순 아님)
                 "more_q", "more_broad", "more_partial",   # 2026-12-01: 바꿔 쓸 말 학습 — 클릭을 (검색어, 바꾼 말)에 붙임
                 "cacao_pct",                        # 2026-11-24: 상품명 표기 카카오 함량 ('함량 낮은 순으로')
                 "bulk",                             # 2026-12-22: 대용량 표시 — 가격순으로 바꿔도 따로 둔 채로
                 "twin",                             # 2026-12-26: 추천 자리에 한 번만 둔, 이름·가격·양이 거의 같은 상품
                 "small",                            # 2026-12-25: 대용량을 찾을 때 뒤로 둔 작은 포장
                 "off_plain",                        # 까닭이 상품명 표기가 아닌 것 (bake_kind._tiny)
                 "off_ask",                          # 2026-12-24: 찾은 식품과 다른 까닭 — 예산을 바꿔 다시 골라도 뒤에
                 "uses", "use_fit", "off_use",       # 2027-01-02: 상품명에 적힌 쓰임 — 다시 골라도 다른 쓰임과 단가를 견주지 않는다
                 "price_compare_blocked", "made_of",  # 2026-12-24: 케이크·키트는 예산을 바꿔 다시 골라도 100g당으로 견주지 않는다
                 "over_budget",                      # 2026-12-24: 말한 예산 밖 — 비교 표에서 뺀다
                 "pid")                              # 2026-12-10: 상품 번호 — '2번 상세 확인해 줘'에 일반 상품 주소용 (제휴 링크는 열지 않음)
KEEP = ("key", "rank", "title", "image", "price", "shipping_fee", "total", "mall", "source", "url", "weight_g",
        "weight_source", "weight_formula", "weight_found", "weight_verified",   # p31·p32·p34: 중량 출처·근거
        "unit_count", "per100g", "per_unit", "rocket", "free_shipping", "seller_claims", "check_at_mall",
        "delivery_hint", "affiliate", "affiliate_program", "role", "role_label", "why", "reason",
        "partner",                                   # 2026-11-09: 업체 제공 상품 표시 (비교 표에서 제외)
        "weight_note",                               # 2026-11-11: 중량 옵션·증정분 안내
        "frozen",                                    # 2026-11-11: 냉동 상품 (비교 표에서 제외)
        "variety_mix")                               # 2026-11-11: 여러 품종 구성 표시


def now_label() -> str:
    return datetime.now(KST).strftime("%m/%d %H:%M")


def compact(card: dict) -> dict:
    out = {k: card.get(k) for k in KEEP}
    out.update({k: card[k] for k in OPTIONAL_KEEP if card.get(k) is not None})   # 2026-11-12: 있을 때만
    return out


def push_seen(state: dict, query: str, cards: list[dict], budget_label: str | None = None) -> dict:
    sets = [s for s in (state.get("seen") or []) if s.get("query") != query]
    sets.append({"query": query, "at": now_label(), "budget": budget_label, "cards": [compact(c) for c in cards]})
    return dict(state, seen=sets[-MAX_SEEN_SETS:])


def past_seen(state: dict, term: str) -> dict | None:
    """지금 목록 앞에 찾았던 묶음 가운데 그 식품의 것 — 찾은 말이 그 이름으로 끝날 때만 ('사과' → '감홍 사과', '사과즙'은 아니다)."""
    word = "".join((term or "").split())
    for s in reversed((state.get("seen") or [])[:-1]):
        query = "".join((s.get("query") or "").split())
        if len(word) > 1 and query.endswith(word) and s.get("cards"):
            return s
    return None


def find_seen(state: dict, key: str) -> tuple[dict, dict] | None:
    for s in reversed(state.get("seen") or []):
        for c in s.get("cards") or []:
            if c.get("key") == key:
                return s, c
    # 2026-12-16: 원산지 확인 필요 상품은 견준 후보(seen)와 섞지 않고 따로 둔다 — 이동 링크만 여기서 찾는다.
    #   묶음 이름도 달리해 관심 상품 비교에서 국내산 표기 상품과 한 묶음이 되지 않게 한다
    origin = state.get("origin") or {}
    for c in origin.get("unsure") or []:
        if c.get("key") == key:
            return {"query": f"{origin.get('label')} (원산지 확인 필요)", "at": origin.get("at"), "cards": origin["unsure"]}, c
    return None


class SavedStore:
    def __init__(self, conn, statement_factory=None):
        self.store = ChatStateStore(conn, statement_factory)

    @staticmethod
    def _sid(owner: str) -> str:
        return "saved:" + owner

    def load(self, owner: str) -> tuple[list[dict], int]:
        state, rev = self.store.load(self._sid(owner))
        return list(state.get("saved") or []), rev

    def save(self, owner: str, saved: list[dict], revision: int) -> None:
        from app.services.chat.state_store import new_state

        self.store.save(self._sid(owner), dict(new_state(), saved=saved[:MAX_SAVED]), revision)


def add(saved: list[dict], set_: dict, card: dict) -> list[dict]:
    out = [c for c in saved if c.get("key") != card.get("key")]
    out.insert(0, dict(compact(card), query=set_.get("query"), seen_at=set_.get("at"), saved_at=now_label()))
    return out[:MAX_SAVED]


def remove(saved: list[dict], key: str) -> list[dict]:
    return [c for c in saved if c.get("key") != key]


__all__ = ["SavedStore", "RevisionConflict", "add", "remove", "push_seen", "find_seen", "compact", "now_label"]
