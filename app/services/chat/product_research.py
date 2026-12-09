"""블로그·유튜브에서 자주 언급된 제품 (2026-12-09 사용자: '구글·GPT 는 블로그·유튜브를 찾아 제품을 추천했는데 우리는 사라졌다').

쿠팡 파트너스 검색은 '엑스트라버진 올리브유'에 해표 압착만, 브랜드 이름('모니니 엑스트라버진')에도 엑스트라버진 상품을
거의 주지 않는다(12-09 운영 키 확인). 그래서 **블로그(네이버 검색 API 요약)·유튜브(Data API 설명란)** 에서 브랜드가 몇 번
언급됐는지 세어 출처와 함께 보여 주고, 사는 곳은 검색 링크(쿠팡 제휴·네이버)로 연결한다.
  - 글 본문은 긁지 않는다 — 검색 API 의 제목·요약, 영상 설명란만.
  - AI 로 브랜드를 지어내지 않는다 — data/dish_rules.yaml `_brands` 표에 있는 이름만 센다(사람이 검토하는 표).
  - 언급 수는 '많이 이야기된다'는 뜻일 뿐 맛·품질·진품 보장이 아니다 (답에서 밝힘). 추천 순위·후보에는 섞지 않는다.
  - 검색 API 호출을 아끼려고 (재료, 요리) 별로 하루 동안 기억한다.
"""

from __future__ import annotations

import logging
import re
import time
from typing import Callable

from app.services.chat import prep_plan

log = logging.getLogger(__name__)
TTL = 24 * 3600
MIN_MENTIONS = 2          # 글·영상 두 곳 이상에서 언급된 브랜드만
MAX_BRANDS = 4
_cache: dict[tuple, tuple[float, list[dict]]] = {}


def brands(ingredient: str) -> dict[str, list[str]]:
    return ((prep_plan.rules().get("_brands") or {}).get(ingredient) or {})


def queries(ingredient: str, dish: str | None) -> list[str]:
    qs = [f"{dish} {ingredient} 추천"] if dish else []
    return qs + [f"엑스트라버진 {ingredient} 추천", f"엑스트라버진 {ingredient} 비교", f"{ingredient} 브랜드 추천"]


def _flat(s: str) -> str:
    return re.sub(r"\s+", "", (s or "")).lower()


def count(ingredient: str, posts: list[dict]) -> list[dict]:
    """posts [{kind, title, link, text}] → [{brand, blogs, videos, sources: [{kind,title,link}]}] (언급 많은 순)."""
    table = brands(ingredient)
    out = []
    for name, aliases in table.items():
        keys = [_flat(a) for a in aliases]
        seen, srcs = set(), []
        for p in posts:
            if p["link"] in seen:
                continue
            if any(k in _flat(f"{p['title']} {p.get('text') or ''}") for k in keys):
                seen.add(p["link"])
                srcs.append({"kind": p["kind"], "title": p["title"], "link": p["link"]})
        if len(srcs) >= MIN_MENTIONS:
            out.append({"brand": name, "blogs": sum(1 for s in srcs if s["kind"] == "blog"),
                        "videos": sum(1 for s in srcs if s["kind"] == "video"), "sources": srcs})
    out.sort(key=lambda b: -(b["blogs"] + b["videos"]))
    return out[:MAX_BRANDS]


def make(blog=None, video=None) -> Callable[[str, str | None], list[dict]] | None:
    """(재료, 요리) → 브랜드 언급 목록. 블로그·유튜브 키가 둘 다 없으면 None."""
    if blog is None and video is None:
        return None

    def run(ingredient: str, dish: str | None) -> list[dict]:
        if not brands(ingredient):
            return []
        key = (ingredient, dish)
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < TTL:
            return hit[1]
        posts: list[dict] = []
        if blog is not None:
            for q in queries(ingredient, dish):
                try:
                    for h in blog.search(q, kind="blog", display=50, sort="sim"):
                        posts.append({"kind": "blog", "title": h.title, "link": h.link, "text": h.desc or ""})
                except Exception as exc:  # noqa: BLE001 — 하나가 실패해도 나머지로
                    log.warning("product research blog failed: %s", type(exc).__name__)
        if video is not None:
            try:
                hits, _total = video.search(f"{dish or ''} {ingredient} 추천".strip(), max_results=10)
                ids = [h.link.rsplit("v=", 1)[-1] for h in hits]
                full = video.descriptions(ids) if hasattr(video, "descriptions") else {}
                for h, vid in zip(hits, ids):
                    posts.append({"kind": "video", "title": h.title, "link": h.link, "text": full.get(vid) or ""})
            except Exception as exc:  # noqa: BLE001
                log.warning("product research video failed: %s", type(exc).__name__)
        found = count(ingredient, posts)
        _cache[key] = (time.time(), found)
        return found

    return run


def render_md(ingredient: str, dish: str | None, found: list[dict]) -> str:
    """'블로그·유튜브에서 자주 언급된 올리브유' — 출처 링크 포함, 보장 아님을 밝힘."""
    what = f"{dish}용으로 " if dish else ""
    lines = [f"**블로그·유튜브에서 {what}자주 언급된 {ingredient}** — 검색 결과의 제목·요약·영상 설명에서 이름이 나온 횟수예요. "
             "많이 이야기된다는 뜻일 뿐 맛·품질을 확인한 것은 아니고, 수수료와도 관계없어요."]
    for b in found:
        cnt = " · ".join(x for x in (f"블로그 {b['blogs']}곳" if b["blogs"] else "", f"영상 {b['videos']}개" if b["videos"] else "")
                         if x)
        srcs = " · ".join(f"[{_short(s['title'])}]({s['link']})" for s in b["sources"][:2])
        lines.append(f"- **{b['brand']}** ({cnt}) — {srcs}")
    lines.append("상품명의 등급(엑스트라버진 등)·용량은 판매처에서 확인해 주세요. 아래 검색 링크로 찾아볼 수 있어요.")
    return "\n".join(lines)


def _short(t: str, n: int = 24) -> str:
    t = re.sub(r"<[^>]+>|\[|\]", "", t or "").strip()
    return t if len(t) <= n else t[: n - 1] + "…"
