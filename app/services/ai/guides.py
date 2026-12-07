"""과일 고르는 법 (2026-11-25) — 공공기관 안내를 정리한 저장본(selection_guides.json). AI 답보다 먼저 쓴다.

"귤 처음 사 보는데 뭘 보고 골라야 해?"가 상품 목록만 받은 문제(11-25) 고침의 둘째 부분:
고르는 법을 물으면 이 저장본에서 출처와 함께 바로 답하고(AI 호출 없음), 저장본에 없는 식품만 기존 AI 정리로 간다.
"""

from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path

DEFAULT_FILE = Path(__file__).with_name("selection_guides.json")


def _file() -> Path:
    return Path(os.getenv("SELECTION_GUIDES_FILE") or DEFAULT_FILE)


@lru_cache(maxsize=4)
def _load(path: str, mtime: float) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def data() -> dict:
    p = _file()
    try:
        return _load(str(p), p.stat().st_mtime)
    except OSError, ValueError:
        return {"foods": {}, "sources": {}}


def _n(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


def find(food: str | None, text: str = "") -> tuple[str, dict] | None:
    """식품 이름(먼저) 또는 문장 안의 별칭으로 저장본을 찾는다. 한 글자 이름(배·감)은 식품 이름이 정확히 같을 때만."""
    foods = data().get("foods") or {}
    f = _n(food)
    for name, g in foods.items():
        if f and (f == _n(name) or f in {_n(a) for a in g.get("aliases") or []}):
            return name, g
    t = text or ""
    best = None
    for name, g in foods.items():
        exact = set(g.get("exact_only") or [])
        for a in g.get("aliases") or []:
            if a in exact or len(_n(a)) < 2:
                continue
            m = re.search(rf"(?<![가-힣]){re.escape(a)}", t)
            if m and (best is None or len(a) > best[2]):
                best = (name, g, len(a))
    return (best[0], best[1]) if best else None


def render(name: str, g: dict, *, storage: bool = False) -> tuple[list[str], list[dict]]:
    """(줄 목록, 출처 목록[{name, url}]) — 출처는 쓰인 것만, 나온 순서대로."""
    srcs = data().get("sources") or {}
    used: list[str] = []
    lines: list[str] = []
    for item in list(g.get("tips") or []) + (list(g.get("storage") or []) if storage else []):
        lines.append(item["text"])
        if item.get("src") and item["src"] not in used:
            used.append(item["src"])
    return lines, [srcs[k] for k in used if k in srcs]


# 2026-11-30 (사용자 요청): '딸기 처음 사 보는데…' 답이 너무 상식적 — 품종·눈으로 볼 곳·온라인 구매·보관 네 칸으로 나누고,
# 아래 상품 후보와 연결한다(후보의 품종 구성, 중량 표기 없는 후보, 후보에 없는 품종 칩). varieties·online 이 없는 식품은 예전 모양.
_DEFAULT_HEADINGS = {"varieties": "품종", "tips": "고를 때 볼 곳", "online": "온라인으로 산다면", "storage": "보관"}
_SIZE_WORD = re.compile(r"대과|중과|소과|특과|왕과|특대|(?<![가-힣])특(?![가-힣])")
_WEIGHT = re.compile(r"\d+(?:\.\d+)?\s*(?:g|kg|그램|키로)\b|\d+\s*(?:알|과|구)\b", re.I)


def _batchim(w: str) -> int | None:
    """마지막 글자 받침: None=없음(한글 아님 포함), 8=ㄹ, 그 밖 숫자."""
    c = (w or " ")[-1]
    if not "가" <= c <= "힣":
        return None
    return (ord(c) - 0xAC00) % 28 or None


def _eun(w: str) -> str:
    return w + ("은" if _batchim(w) else "는")


def _ro(w: str) -> str:
    b = _batchim(w)
    return w + ("으로" if b and b != 8 else "로")


def _srcs(item: dict) -> list[str]:
    s = item.get("src")
    return [s] if isinstance(s, str) else list(s or [])


def sectioned(g: dict) -> bool:
    return bool(g.get("varieties") or g.get("online"))


def render_md(name: str, g: dict, *, storage: bool = False, about: bool = False) -> tuple[str, list[dict]]:
    """(본문 markdown, 출처 목록). 칸이 나뉜 식품은 제목 있는 네 칸, 아니면 예전처럼 줄 목록.
    2026-12-07: 소개 질문(about)이고 'sections'(제목 + 줄 목록 여러 칸)가 있으면 그 칸들 그대로 — 고르는 법만 물으면 tips 만."""
    if about and g.get("sections"):
        all_srcs = data().get("sources") or {}
        used: list[str] = []
        parts: list[str] = []
        for sec in g["sections"]:
            rows = []
            for it in sec.get("items") or []:
                rows.append(f"- **{it['name']}**: {it['text']}" if it.get("name") else f"- {it['text']}")
                for k in _srcs(it):
                    if k not in used:
                        used.append(k)
            parts.append(f"**{sec['heading']}**\n" + "\n".join(rows))
        return "\n\n".join(parts), [all_srcs[k] for k in used if k in all_srcs]
    if not sectioned(g):
        lines, srcs = render(name, g, storage=storage)
        return "\n".join(f"- {x}" for x in lines), srcs
    all_srcs = data().get("sources") or {}
    heads = dict(_DEFAULT_HEADINGS, **(g.get("headings") or {}))
    used: list[str] = []
    parts: list[str] = []

    def note(item):
        for k in _srcs(item):
            if k not in used:
                used.append(k)

    if g.get("varieties"):
        rows = []
        for v in g["varieties"]:
            rows.append(f"- **{v['name']}**: {v['text']}")
            note(v)
        parts.append(f"**{heads['varieties']}**\n" + "\n".join(rows))
    for key in ("tips", "online", "storage"):
        if key == "storage" and not (storage or g.get("storage_always")):
            continue
        items = g.get(key) or []
        if not items:
            continue
        for it in items:
            note(it)
        parts.append(f"**{heads[key]}**\n" + "\n".join(f"- {it['text']}" for it in items))
    return "\n\n".join(parts), [all_srcs[k] for k in used if k in all_srcs]


def source_note(g: dict, srcs: list[dict]) -> str:
    head = g.get("source_note") or "공공기관 안내를 정리했어요"
    tail = f" · {g['online_note']}" if g.get("online") and g.get("online_note") else ""
    # 2026-12-07: 주소가 없는 출처(사용자가 PDF로 준 글 등)는 이름만
    return (head + " · 출처: " + " · ".join(f"[{x['name']}]({x['url']})" if x.get("url") else x["name"] for x in srcs) + tail
            + " — 실제 상품 상태는 판매처 사진·설명으로 함께 확인해 주세요.")


def variety_of(g: dict, title: str) -> str | None:
    """상품명에 적힌 품종. '설향보다 맛있는 장희'처럼 견줌 말('○○보다')로 나온 이름은 빼고, 남은 것 중 앞에 나온 것."""
    t = _n(title)
    best = None
    for v in g.get("varieties") or []:
        for m in [v["name"]] + list(v.get("match") or []):
            m = _n(m)
            for hit in re.finditer(re.escape(m), t) if m else ():
                if t.startswith("보다", hit.end()):
                    continue
                if best is None or hit.start() < best[0]:
                    best = (hit.start(), v["name"])
    return best[1] if best else None


def link(name: str, g: dict, cards: list[dict]) -> dict | None:
    """고르는 법 ↔ 상품 후보 연결: {"md": 안내 문장, "chips": [다른 품종 다시 찾기]} — 품종 목록이 없거나 후보가 없으면 None."""
    if not g.get("varieties") or not cards:
        return None
    counts: dict[str, int] = {}
    unknown = 0
    no_weight = 0
    for c in cards:
        title = c.get("title") or ""
        v = variety_of(g, title)
        if v:
            counts[v] = counts.get(v, 0) + 1
        else:
            unknown += 1
        if _SIZE_WORD.search(title) and not _WEIGHT.search(title):
            no_weight += 1
    n = len(cards)
    order = [v["name"] for v in g["varieties"]]
    found = sorted(counts, key=lambda k: (-counts[k], order.index(k)))
    bits = [f"{k} {counts[k]}개" for k in found] + ([f"품종 표기 없음 {unknown}개"] if unknown else [])
    lines = [f"아래 후보 {n}개는 상품명 기준으로 " + " · ".join(bits) + "예요."]
    shorts = {v["name"]: v.get("short") for v in g["varieties"]}
    if found and shorts.get(found[0]):
        lines.append(f"{_eun(found[0])} 위에서 본 것처럼 **{shorts[found[0]]}**이에요.")
    if no_weight:
        lines.append(f"'대과·중과'처럼 크기만 적고 중량(g)·알 수가 없는 후보가 {no_weight}개 있어요. 판매처에서 양을 확인해 주세요.")
    others = [v for v in g["varieties"] if v.get("chip") and v["name"] not in counts]
    if others:
        lines.append("다른 맛을 원하면 " + ", ".join(f"{_eun(v['short'])} **{_ro(v['name'])}**" for v in others if v.get("short"))
                     + " 다시 찾아볼 수 있어요.")
    chips = [f"{v['name']} {name} 추천해 줘" for v in others]
    return {"md": "**고른 후보와 견줘 보면** " + " ".join(lines), "chips": chips}
