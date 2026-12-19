"""트렌드 식품 × 쿠팡 식품 랭킹 — 답하는 그 순간에만 확인 (2026-12-19 사용자 결정).

검토: claude/naver_coupang_link_review_2026-12-19.md — 네이버(키워드)와 쿠팡(상품 100개)이 따로 쓰이고 있었다.
사용자 결정 (23:35·23:36): "쿠팡 순위 데이터는 저장하지 않습니다. 확인만 합니다." "실시간으로 확인하고 그 순간만 보여 준다."

- 대화에서 트렌드 식품을 말할 때, 그 순간의 쿠팡 식품 랭킹(파트너스 bestcategories, coupang_best.current —
  홈과 같은 메모리 10분, 파일 저장 없음)에서 그 이름이 상품명에 든 가장 높은 순위를 찾아 그 답에만 붙인다.
- 파일·DB·대화 상태·급상승 리포트에 남기지 않는다 (날짜별 기록·순위 변화 계산 없음).
- 없으면 말하지 않는다: 식품 전체 100개뿐이라 없음 ≠ 안 팔림.
- 보여 준 판매자 상품의 판매량이라고 말하지 않는다. 쿠팡이 정한 순위를 그대로 쓴다.
"""

from __future__ import annotations

import os
import re

MIN_LEN = 2
NOTE = "쿠팡 식품 랭킹은 쿠팡이 정한 식품 전체 순위를 방금 확인한 것이에요. 위에 보여 드린 판매자 상품의 판매량이 아니에요."


def _flat(s: str | None) -> str:
    return re.sub(r"[\s\[\]()+·,/_\-]", "", s or "").lower()


def live_on(env=None) -> bool:
    source = env if env is not None else os.environ
    return str(source.get("COUPANG_LINK_LIVE", "on")).lower() not in ("0", "off", "false", "no")


def snapshot(env=None) -> dict | None:
    """지금의 쿠팡 식품 랭킹 (홈과 같은 메모리 10분 — 없거나 지났으면 한 번 받는다)."""
    if not live_on(env):
        return None
    from app.services.trends import coupang_best

    try:
        return coupang_best.current(env=env)
    except Exception:  # noqa: BLE001 — 확인하지 못하면 말하지 않는다
        return None


def lookup(names, snap: dict | None) -> dict | None:
    """그 이름(별칭 포함)이 상품명에 든 가장 높은 순위 — {'rank', 'at'} 또는 None."""
    keys = {_flat(n) for n in ([names] if isinstance(names, str) else names or []) if n}
    keys = {k for k in keys if len(k) >= MIN_LEN}
    if not snap or not keys:
        return None
    ranks = [
        int(it["rank"])
        for it in snap.get("items") or []
        if it.get("rank") and any(k in _flat(it.get("title")) for k in keys)
    ]
    return {"rank": min(ranks), "at": snap.get("fetched_at")} if ranks else None


def _when(at: str | None) -> str:
    m = re.search(r"T(\d{2}):(\d{2})", at or "")
    return f"{m[1]}:{m[2]} 확인" if m else "방금 확인"


def short(names, snap: dict | None) -> str | None:
    """목록 한 줄 끝 — '쿠팡 식품 랭킹 100위 안 상품 이름에도 있음 (가장 높은 3위 · 23:40 확인)'. 없으면 None."""
    hit = lookup(names, snap)
    return (
        f"쿠팡 식품 랭킹 100위 안 상품 이름에도 있음 (가장 높은 {hit['rank']}위 · {_when(hit['at'])})" if hit else None
    )


def sentence(names, snap: dict | None) -> str | None:
    hit = lookup(names, snap)
    if not hit:
        return None
    return f"방금 확인한 쿠팡 식품 랭킹 100위 안에도 이 이름이 든 상품이 있어요 (가장 높은 {hit['rank']}위 · {_when(hit['at'])})"
