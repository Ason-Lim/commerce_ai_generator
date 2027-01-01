"""상품 라인 관계 — 손님이 '비요뜨 초코링'처럼 한 브랜드의 제품을 이름으로 찾을 때 (2026-12-18 사용자 PDF).

문제: '비요뜨 초코링'에 다른 회사 초코링 시리얼 600g · 다른 회사 요거트 세트 · 그래놀라 · 비요뜨 토핑 단독이 한 목록에
섞여 100g당 가격으로 견줘졌다 — 1등이 비요뜨가 아닌 상품이었다. 요거트 컵과 토핑만 든 상품, 다른 회사 상품은 같은 기준으로
견줄 수 없다 (GPT 검토 12-18: '요거트 제품과 토핑 단독 제품은 형태가 다르면 정보를 공유하지 않는다').

규칙 (표 data/product_lines.yaml 에 있는 라인만 — 표에 없는 말을 라인으로 짐작하지 않는다):
    same    라인 이름 + 찾은 맛이 맞고 형태도 같은 상품        → 추천 후보 (이것끼리만 견준다)
    form    같은 라인, 형태가 다름 (토핑만·당저감 …)            → '다른 형태' 칸
    flavor  같은 라인, 다른 맛 · 여러 맛 묶음 · 맛 표기 없음    → '다른 맛' 칸
    other   라인 이름이 상품명에 없음 (다른 회사)              → '비슷한 다른 회사 상품' 칸 (접어 둠)
본품(same)이 하나도 없으면 같은 라인 상품(형태·맛이 다른 것)을 대신 견주고 그 사실을 안내한다.
같은 라인 상품이 하나도 없으면 아무것도 바꾸지 않고 '그 제품을 찾지 못했어요' 안내만 붙인다.
따로 둔 상품은 버리지 않는다 — 추천 후보 아래에 관계 안내와 함께 보인다 (연계 정보).
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).resolve().parents[3] / "data" / "product_lines.yaml"
# '비요뜨 같은 요거트' · '비요뜨 말고' — 그 제품이 아니라 비슷한 것을 찾는 말이면 라인 규칙을 쓰지 않는다
_LIKE = r"\s*(?:같은|처럼|비슷|대신|말고|빼고|대체|제외)"
GROUP_ORDER = ("form", "flavor", "other")


def _flat(s: str | None) -> str:
    return re.sub(r"[\s\-·'’_/]+", "", s or "").lower()


@lru_cache(maxsize=4)
def _load(mtime: float) -> dict[str, dict]:
    import yaml

    raw = yaml.safe_load(PATH.read_text(encoding="utf-8")) or {}
    out: dict[str, dict] = {}
    for name, v in raw.items():
        if not isinstance(v, dict):
            continue
        aliases = [a for a in dict.fromkeys([name] + list(v.get("aliases") or [])) if len(_flat(a)) >= 2]
        out[name] = {
            "name": name,
            "maker": v.get("maker"),
            "kind": v.get("kind"),
            "aliases": aliases,
            "flavors": sorted((f for f in v.get("flavors") or [] if _flat(f)), key=lambda f: -len(_flat(f))),
            "forms": [f for f in v.get("forms") or [] if isinstance(f, dict) and f.get("words")],
            "similar": [s for s in v.get("similar") or [] if isinstance(s, dict) and s.get("all")],
            # base: 맛 표기 없는 '기본 제품'이 있는 라인 (신라면 ↔ 신라면 블랙·건면). 목록의 맛은 기본으로 친다 (스팸 클래식)
            "base": None if v.get("base") is None else list(v.get("base") or []),
        }
    return out


def table() -> dict[str, dict]:
    try:
        return _load(PATH.stat().st_mtime)
    except OSError, ValueError:  # 표가 없거나 깨졌으면 규칙을 쓰지 않는다
        return {}


def _alias_in(line: dict, flat: str) -> str | None:
    return next((a for a in sorted(line["aliases"], key=lambda a: -len(_flat(a))) if _flat(a) in flat), None)


def find(text: str | None) -> dict | None:
    """질문에서 표에 있는 라인 (가장 긴 별칭). '비요뜨 같은 …'·'비요뜨 말고'처럼 그 제품을 찾는 말이 아니면 None."""
    flat = _flat(text)
    if not flat:
        return None
    best = None
    for line in table().values():
        a = _alias_in(line, flat)
        if a and (best is None or len(_flat(a)) > best[0]):
            best = (len(_flat(a)), a, line)
    if best is None:
        return None
    _n, alias, line = best
    words = r"\s*".join(map(re.escape, re.sub(r"\s+", "", alias)))
    if re.search(words + _LIKE, text or ""):
        return None
    return line


def flavors_in(line: dict, text: str | None) -> list[str]:
    """글에 든 맛 — 긴 이름부터 찾고 찾은 부분은 지운다 ('초코링크런치볼' → 크런치볼·초코링, '링크'로 다시 세지 않음)."""
    flat, got = _flat(text), []
    for f in line["flavors"]:
        k = _flat(f)
        if k and k in flat:
            got.append(f)
            flat = flat.replace(k, "\x00")
    return got


def form_of(line: dict, text: str | None, *, ask: bool = False) -> dict | None:
    """형태 (토핑만·당저감 …). 상품명은 unless 말이 있으면 그 형태가 아니다 ('초코링 토핑 요거트'는 요거트 컵)."""
    flat = _flat(text)
    for f in line["forms"]:
        if any(_flat(w) in flat for w in f["words"]) and (
            ask or not any(_flat(u) in flat for u in f.get("unless") or [])
        ):
            return f
    return None


def relation(line: dict, title: str | None, ask: str | None) -> dict:
    """{'rel': same|form|flavor|other, 'note': 상품 한 줄 안내 또는 None}."""
    name, t = line["name"], _flat(title)
    if not _alias_in(line, t):
        # 2026-12-30: '비비고 푸짐한 왕교자'·'비비고 김치만두 + 왕교자' — 이름이 떨어져 있을 뿐이라 '아니에요'라고 하지 않는다
        for a in line["aliases"]:
            parts = [_flat(x) for x in a.split()]
            if len(parts) > 1 and all(len(x) > 1 and x in t for x in parts):
                return {"rel": "flavor", "note": f"{a}의 다른 맛이나 묶음일 수 있어요. 구성을 확인해 주세요"}
        note = next((s.get("note") for s in line["similar"] if all(_flat(w) in t for w in s["all"])), None)
        return {"rel": "other", "note": note or f"{name} 제품이 아니에요 — 검색 결과에 함께 나온 다른 상품이에요"}
    want, have = form_of(line, ask, ask=True), form_of(line, title)
    if (want or {}).get("name") != (have or {}).get("name"):
        if have:
            return {"rel": "form", "note": have.get("note") or f"{have['name']} 상품이에요"}
        return {"rel": "form", "note": f"찾으신 '{want['name']}' 상품이 아니라 {name} 일반 제품이에요"}
    asked = flavors_in(line, ask)
    if not asked and line.get("base") is not None:
        # 2026-12-18 사용자: '신라면'처럼 맛을 말하지 않으면 기본 제품끼리 견주고, 블랙·건면은 따로 두고 어느 쪽인지 묻는다
        got = [f for f in flavors_in(line, title) if f not in line["base"]]
        if got:
            return {"rel": "flavor", "note": f"기본 {name}{_ga(name)} 아닌 {name} {got[0]}{_ida(got[0])}"}
    if asked:
        got = flavors_in(line, title)
        if len(got) >= 2:
            return {"rel": "flavor", "note": f"여러 맛({'·'.join(got)})이 함께 든 묶음이에요"}
        if not got:
            return {"rel": "flavor", "note": f"상품명에 맛 표기가 없어 '{asked[0]}'인지 확인하지 못했어요"}
        if got[0] != asked[0]:
            return {"rel": "flavor", "note": f"찾으신 {asked[0]}{_ga(asked[0])} 아닌 {name} {got[0]}{_ida(got[0])}"}
    return {"rel": "same", "note": None}


def _label(line: dict, ask: str | None) -> str:
    fl = flavors_in(line, ask)
    form = form_of(line, ask, ask=True)
    return " ".join([line["name"]] + fl[:1] + ([form["words"][0]] if form else []))


def group_title(line: dict, rel: str, form: str | None = None) -> str:
    name = line["name"]
    if rel == "form":
        return f"같은 {name}, 다른 형태" + (f" ({form})" if form else "")
    if rel == "flavor":
        return f"{name} 다른 맛·묶음"
    return f"{name}{_ga(name)} 아닌 비슷한 상품"


def group_note(line: dict, rel: str) -> str:
    name = line["name"]
    if rel == "form":
        return (
            f"같은 {name}{'' if _vowel_end(name) else '이'}지만 형태가 달라 위 후보와 값·영양을 함께 견주지 않았어요."
        )
    if rel == "flavor":
        return f"찾으신 맛과 다른 {name} 상품이에요. 위 후보와 함께 견주지 않았어요."
    return (
        f"{name} 제품이 아니에요. 검색 결과에 함께 나와 참고로 남겼고, 위 후보와 함께 견주지 않았어요. "
        "값은 용량·구성이 달라 단순 비교가 어려워요."
    )


def _vowel_end(word: str) -> bool:
    ch = (word or " ")[-1]
    return "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 == 0


def _ga(word: str) -> str:
    return "가" if _vowel_end(word) else "이"


def _eun(word: str) -> str:
    return "는" if _vowel_end(word) else "은"


def _ida(word: str) -> str:
    return "예요" if _vowel_end(word) else "이에요"


def split(
    line: dict, cards: list[dict], ask: str | None, keep_keys: set | frozenset = frozenset()
) -> tuple[list, list, dict]:
    """(추천 후보, 따로 둘 상품, 안내).  따로 둘 상품에는 more_as(칸 이름)·related_note·related_rel 을 붙인다.

    keep_keys: 붙여 넣은 상품명과 같은 상품 — 고객이 그 상품을 찾았으므로 늘 추천 후보에 둔다."""
    label = _label(line, ask)
    rels = [(c, relation(line, c.get("title"), ask)) for c in cards]
    by: dict[str, list] = {"same": [], "form": [], "flavor": [], "other": []}
    for c, r in rels:
        by["same" if c.get("key") in keep_keys else r["rel"]].append((c, r))
    info: dict = {"line": line["name"], "label": label, "counts": {k: len(v) for k, v in by.items()}, "promoted": None}
    in_line = by["same"] or by["form"] or by["flavor"]
    if not in_line:
        info["note"] = (
            f"검색 결과에 {line['name']} 상품이 없었어요 — 아래는 {line['name']}{_ga(line['name'])} "
            "아닌 다른 상품이에요"
        )
        info["chips"], info["in_line"] = [], False
        return cards, [], info
    if not by["same"]:  # 본품이 없으면 같은 라인 상품 중 한 칸을 대신 견준다 (형태 먼저)
        info["promoted"] = "form" if by["form"] else "flavor"
        by["same"], by[info["promoted"]] = by[info["promoted"]], []
    main = [c for c, _ in by["same"]]
    related: list[dict] = []
    for rel in GROUP_ORDER:
        for c, r in by[rel]:
            form = form_of(line, c.get("title")) if rel == "form" else None
            related.append(
                dict(
                    c,
                    more_as=group_title(line, rel, form["name"] if form else None),
                    related_rel=rel,
                    related_note=r["note"],
                    related_group_note=group_note(line, rel),
                    related_collapsed=rel == "other",
                )
            )
    info["in_line"] = True
    info["note"] = _note(line, label, len(main), info["promoted"], by)
    if line.get("base") is not None and not flavors_in(line, ask) and by["flavor"] and not info["promoted"]:
        kinds = list(dict.fromkeys(f for c, _ in by["flavor"] for f in flavors_in(line, c.get("title")) if f not in line["base"]))
        if kinds:
            info["note"] += f". 찾으시는 게 {line['name']} {'·'.join(kinds[:3])} 쪽이면 말씀해 주세요 — 그것끼리 다시 견줄게요"
    info["chips"] = chips(line, ask, [c.get("title") for c in cards], promoted=info["promoted"])
    return main, related, info


def _note(line: dict, label: str, n: int, promoted: str | None, by: dict) -> str:
    name = line["name"]
    head = ""
    if line.get("maker") and line.get("kind"):
        head = f"{name}{_eun(name)} {line['maker']}의 {line['kind']}{_ida(line['kind'])}. "
    if promoted == "form":
        body = f"'{label}' 일반 제품은 이번 검색 결과에 없어 같은 {name}의 다른 형태 상품 {n}개를 견줬어요"
    elif promoted == "flavor":
        body = f"'{label}'로 확인되는 상품이 없어 같은 {name}의 다른 맛·묶음 {n}개를 견줬어요"
    else:
        body = f"'{label}' 상품 {n}개끼리만 견줬어요"
    apart = [w for rel, w in (("form", "다른 형태"), ("flavor", "다른 맛"), ("other", "이름이 다른 상품")) if by[rel]]
    if apart:
        body += f". {'·'.join(apart)}{_eun(apart[-1])} 아래에 따로 두었어요"
    return head + body


def chips(line: dict, ask: str | None, titles: list[str | None], *, promoted: str | None = None) -> list[str]:
    """다음에 물어볼 만한 것 (연계 정보) — 모두 그냥 검색 문장이라 지금 경로로 바로 찾는다. 최대 3개."""
    name, out = line["name"], []
    asked = flavors_in(line, ask)
    seen = [f for t in titles if _alias_in(line, _flat(t)) for f in flavors_in(line, t)]  # 그 라인 상품에 나온 맛 먼저
    others = [f for f in dict.fromkeys(seen + line["flavors"]) if f not in asked]
    out += [f"{name} {f} 추천해 줘" for f in others[:2]]
    want = form_of(line, ask, ask=True)
    if promoted == "form":
        pass  # 이미 다른 형태 상품을 견줬다 — 같은 칩을 다시 권하지 않는다
    elif not want:
        have = next((f for t in titles if (f := form_of(line, t)) and _alias_in(line, _flat(t))), None)
        if have:
            out.append(f"{' '.join([name] + asked[:1])} {have['words'][0]}만 추천해 줘")
    else:
        out.append(f"{' '.join([name] + asked[:1])} 추천해 줘")
    return out[:3]


def sort_more(line: dict, cards: list[dict], ask: str | None) -> tuple[list[dict], list[dict]]:
    """다른 검색어로 더 찾은 상품도 같은 관계로 — (그 제품인 것, 관계 칸으로 옮길 것)."""
    keep, moved = [], []
    for c in cards:
        r = relation(line, c.get("title"), ask)
        if r["rel"] == "same":
            keep.append(c)
            continue
        form = form_of(line, c.get("title")) if r["rel"] == "form" else None
        moved.append(
            dict(
                c,
                more_as=group_title(line, r["rel"], form["name"] if form else None),
                related_rel=r["rel"],
                related_note=r["note"],
                related_group_note=group_note(line, r["rel"]),
                related_collapsed=r["rel"] == "other",
            )
        )
    return keep, moved
