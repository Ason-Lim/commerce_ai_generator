"""요즘 뜨는 식품을 물었을 때의 첫 문장·이어지는 칩 (2026-12-04 사용자).

'고객이 짧게 ○○ 키워드를 넣거나 ○○ 추천해줘라고 하면, 요즘 ○○는 검색이 많아요 · 요즘 뜨는 상품이에요 · 이런 상품은
어떠세요? 같은 문장이 있으면 좋겠다. 매번 같은 문장보다 입력 단어에 따라 대화하듯 바뀌면 더 좋다.'
→ 데이터가 있을 때만, 데이터에 맞게. 근거 없는 '인기·최고' 말은 쓰지 않는다 (트렌드 글 정책과 같은 검사).
   문장 틀은 그 키워드에 있는 사실 조합(게시 글 요약 · 급상승 배수 · 시작일 · 순위 변화 · 새로 등장)으로 고르고,
   같은 조합이면 키워드마다 다른 틀(해시로 고정 — 같은 키워드는 늘 같은 문장).
이어지는 칩: 만드는 법(요리 이름일 때) · 함께 볼 재료(게시 글의 재료 묶음) · 연관 상품(승인된 키워드 연결) — 최대 4개.
"""

from __future__ import annotations

import hashlib
import re

from app.services.trend_posts.frame import _j
from app.services.trends import hot_names

# 12-04 GPT 검토: '같은 기준으로 견줘 봤어요'는 비교 가능한 상품이 2개 이상일 때만 맞는 말이고, 상품 목록 머리말이 이미
# 그 말을 한다 — 맺음말에서 뺀다.
CLOSE = ("이런 상품은 어떠세요?", "지금 찾을 수 있는 상품을 모아 봤어요.")
SURGE = ("요즘 **{k}** 검색이 평소보다 약 {r}배 많아졌어요.",
         "최근 **{k}**{을} 찾는 분이 부쩍 늘었어요 — 검색량이 평소의 약 {r}배예요.",
         "**{k}**{은} {d} 무렵부터 검색이 크게 늘고 있는 식품이에요.")
# 'new' = 네이버 검색량이 전에는 거의 없다가 최근 생김 (식품 순위 등장이 아님) — 관측 범위를 문장에 밝힌다
NEW = ("**{k}**{은} 전에는 거의 검색되지 않다가 최근 네이버에서 검색되기 시작했어요.",
       "네이버 검색 기준으로 **{k}**{을} 찾기 시작한 분이 최근 생겼어요.")
GUIDE = ("**{k}**{을} 찾고 계시네요. 관련 상품과 고르는 법을 정리한 트렌드 글도 함께 볼 수 있어요.",
         "**{k}** 상품을 모아 봤어요. 구성과 조리 방법을 정리한 트렌드 글도 아래에 있어요.")
RANK = "네이버 식품 검색어 순위도 {a}위에서 {b}위로 올랐어요."
_PRICE = re.compile(r"\d[\d,.]*\s*(?:천\s*|만\s*)?원")


def _pick(options: tuple, key: str) -> str:
    return options[int(hashlib.sha1(key.encode()).hexdigest(), 16) % len(options)]


def _md(day: str | None) -> str:
    m = re.match(r"\d{4}-(\d{2})-(\d{2})", day or "")
    return f"{int(m.group(1))}월 {int(m.group(2))}일" if m else ""


def find_item(keyword: str, report: dict | None) -> dict | None:
    from app.services.chat import trend_facts

    return trend_facts.surge_item(keyword, report)      # 이유를 묻는 길(trend_why)과 같은 자료 — 띄어쓰기는 무시


def find_post(keyword: str, posts: list) -> object | None:
    post = next((p for p in posts if p.topic == keyword), None)
    if post is None:
        try:
            from app.services.trend_posts import keyword_links

            pid = next((r["post_id"] for r in keyword_links.rows_for(keyword)
                        if r["status"] == "approved" and r["relation"] in ("guide", "products")), None)
            post = next((p for p in posts if p.id == pid), None) if pid else None
        except Exception:  # noqa: BLE001 — 연결표를 못 읽으면 글 없이
            post = None
    return post


def lead(keyword: str, item: dict | None, post=None) -> str | None:
    """첫 문장 (마크다운 한두 줄). 사실이 없으면 None."""
    k = keyword
    name = hot_names.display(k)                     # 2026-12-24: 카드와 같은 읽기 쉬운 이름
    fill = {"k": name, "은": _j(name, "은", "는"), "을": _j(name, "을", "를")}
    # 고르는 순서 (12-04 GPT 검토): 출처가 확인된 배경 → 연결된 글 안내 → 검색 변화. 숫자는 한 가지만.
    if post is not None and post.topic == k and post.summary_lines and post.data_events:   # 확인된 출처가 있는 글만
        first = post.summary_lines[0].strip()
        if first and not _PRICE.search(first):
            return first + " " + _pick(CLOSE, k + "·close")
    if post is not None and post.topic != k:                                   # 승인된 연결로 온 글 (예: 파라타생지 → 파라타 글)
        return _pick(GUIDE, k).format(**fill)
    if not item:
        return None
    if item.get("status") == "surging" and item.get("ratio_recent"):
        r = item["ratio_recent"]
        line = _pick(SURGE if item.get("onset") else SURGE[:2], k).format(
            **fill, r=f"{r:.1f}".rstrip("0").rstrip("."), d=_md(item.get("onset")))
    else:
        line = _pick(NEW, k).format(**fill)
        rank = item.get("rank_trend") or {}
        a, b = (rank.get("first") or {}).get("rank"), (rank.get("last") or {}).get("rank")
        if rank.get("status") == "ok" and a and b and b < a:                   # 배수가 없을 때만 순위 한 줄
            line += " " + RANK.format(a=a, b=b)
    return line + " " + _pick(CLOSE, k + "·close")


def miss_line(keyword: str, item: dict | None) -> str:
    """2026-12-08 사용자 결정(머랭롤): 검색은 늘었는데 그 이름의 상품을 찾지 못했을 때의 첫 문장."""
    k = hot_names.display(keyword)
    r = (item or {}).get("ratio_recent") if (item or {}).get("status") == "surging" else None
    more = f"(평소의 약 {f'{r:.1f}'.rstrip('0').rstrip('.')}배)" if r else ""
    return f"요즘 **{k}** 검색이 늘었지만{more} 지금은 **{k}** 상품을 찾지 못했어요."


def chips(keyword: str, post=None, dish: bool = False) -> list[str]:
    out: list[str] = []
    if dish:
        out.append(f"{keyword} 만드는 법")
    if post is not None:
        for label in dict.fromkeys(p.pairing for p in post.products if p.pairing):
            out.append(f"{re.sub(r'[(（].*?[)）]', '', label).strip()} 추천해줘")
    try:
        from app.services.trend_posts import keyword_links

        for r in keyword_links.load():
            if post is not None and r["post_id"] == post.id and r["keyword"] != keyword \
                    and r["status"] == "approved" and r["relation"] == "products":
                out.append(f"{r['keyword']} 추천해줘")
    except Exception:  # noqa: BLE001
        pass
    return list(dict.fromkeys(out))[:4]
