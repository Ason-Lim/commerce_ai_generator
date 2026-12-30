"""원재료·알레르기 성분 (2026-12-18 사용자 '1~4번 진행' · claude/ingredients_2026-12-18.md).

자료: var/nutrition/ingredients.csv (scripts/fetch_food_ingredients.py · 식품안전나라 C002 품목제조보고 원재료 · 공공데이터).
잇는 법: 쿠팡 상품명 → 영양 자료(nutrition.find, 이름이 빠짐없이 맞을 때만) → 그 자료의 **품목제조보고번호** → 원재료.
이름이 비슷한 다른 제품의 원재료를 붙이지 않으려고 이름으로 직접 잇지 않는다.

지키는 것 (GPT 검토 12-18 · 사용자 승인):
- 알레르기 성분은 **원재료명에 적힌 것만** '보여요'라고 말한다. 못 찾았다고 '없다'고 하지 않는다 —
  '기타가공품'처럼 묶어 적힌 원재료의 속 재료, 같은 제조시설 표시는 이 자료로 알 수 없다.
- 포장의 알레르기 표시를 확인하라는 말을 늘 붙인다.
"""

from __future__ import annotations

import csv
import html
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PATH = ROOT / "var/nutrition/ingredients.csv"
# 2026-12-18 밤: 푸드QR(제조사가 포장 표시로 등록한 정보) — 알레르기 '함유'·'같은 제조시설'을 그대로. scripts/fetch_foodqr.py
QR_PATH = ROOT / "var/nutrition/foodqr.csv"
CHECK = "알레르기 표시는 포장에서 꼭 확인해 주세요"

# 알레르기 유발물질 표시 대상 → 원재료명에 쓰이는 말 (먼저 맞는 것). 확인된 '있음'에만 쓴다.
ALLERGENS: tuple[tuple[str, str], ...] = (
    (
        "우유",
        r"우유|원유|(?:전지|탈지|혼합|가공)?분유|유청|(?<!땅콩)(?<!피넛)(?<!카카오)(?<!코코아)(?<!아몬드)(?<!시어)(?<!쉐어)버터|치즈|연유|카제인|유당|유크림|(?<!식물성)(?<!식물성\s)생크림|발효유|요구르트|요거트",
    ),
    ("알류", r"계란|달걀|난백|난황|전란|메추리알|알가공품"),
    ("밀", r"(?<!메)밀가루|소맥|통밀|글루텐|(?<![가-힣])밀(?![크감])"),  # 밀크·메밀은 밀이 아니다
    ("대두", r"대두|두유|두부|된장"),
    ("땅콩", r"땅콩|피넛"),
    ("메밀", r"메밀"),
    ("호두", r"호두"),
    ("잣", r"(?<![가-힣])잣"),
    ("고등어", r"고등어"),
    ("게", r"꽃게|대게|홍게|게살|게엑기스|크랩"),
    ("새우", r"새우"),
    ("오징어", r"오징어"),
    ("조개류", r"조개|(?<![가-힣])굴(?![레])|전복|홍합|바지락|가리비"),  # 덩굴·둥굴레는 굴이 아니다
    ("돼지고기", r"돼지(?!감자)|돈육|돈지"),
    ("쇠고기", r"쇠고기|소고기|우육|우지"),
    ("닭고기", r"(?<!불)닭|계육"),  # '불닭소스'는 맛 이름
    ("복숭아", r"복숭아"),
    ("토마토", r"토마토"),
    ("아황산류", r"아황산|이산화황"),
)
# 향료·맛 이름 ('복숭아향', '소고기맛분말') — 그 재료가 들었다는 뜻이 아닐 수 있어 성분으로 세지 않는다
_FLAVOR_ONLY = re.compile(r"향(?:분말|료|오일)?$|맛(?:분말|시즈닝|베이스|가루)*$|맛본다시|향\s*\(")
# 이름만 보고는 속 재료를 알 수 없는 원재료 ('기타가공품', '당류가공품' …)
_BUNDLE = re.compile(r"가공품|혼합제제|복합원재료")


@lru_cache(maxsize=2)
def _load(_mtime: float) -> dict[str, dict]:
    with PATH.open(encoding="utf-8", newline="") as f:
        return {r["report"]: r for r in csv.DictReader(f) if r.get("report") and r.get("raw")}


def table() -> dict[str, dict]:
    try:
        return _load(PATH.stat().st_mtime)
    except OSError:
        return {}


def items(raw: str | None) -> list[str]:
    """'밀가루, 정제수, 기타가공품' → 원재료 이름들 (괄호 안 쉼표는 나누지 않는다)."""
    out, depth, cur = [], 0, ""
    for ch in raw or "":
        depth += ch in "([" and 1 or ch in ")]" and -1 or 0
        if ch == "," and depth <= 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    out.append(cur.strip())
    return [x for x in dict.fromkeys(out) if x]


def allergens(raw: str | None) -> list[tuple[str, str]]:
    """원재료명에 **적혀 있는** 알레르기 성분 — [(성분, 적힌 원재료)]. 없다는 뜻이 아니다."""
    got = []
    for name, rx in ALLERGENS:
        hit = next((it for it in items(raw) if re.search(rx, it) and not _FLAVOR_ONLY.search(it)), None)
        if hit:
            got.append((name, hit))
    return got


def written(allergen: str, raw: str | None) -> str | None:
    """원재료명에서 그 성분을 적은 말 — '초코(설탕, 혼합분유)' → '혼합분유'. '땅콩향'·'버터맛분말'은 재료가 아니다."""
    raw = raw or ""
    for m in re.finditer(dict(ALLERGENS)[allergen], raw):
        head, tail = re.search(r"[가-힣]*$", raw[: m.start()])[0], re.match(r"[가-힣]*", raw[m.end() :])[0]
        if not re.search(r"향|맛", word := head + m[0] + tail):
            return word
    return None


@lru_cache(maxsize=2)
def _load_qr(_mtime: float) -> dict[str, list[dict]]:
    """품목제조보고번호 → 푸드QR 줄들 (바코드마다 한 줄 — 같은 번호에 용량별 바코드가 여럿일 수 있다)."""
    out: dict[str, list[dict]] = {}
    with QR_PATH.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("report"):
                clean = {k: re.sub(r"\s+", " ", html.unescape(v or "")).strip() for k, v in r.items()}
                out.setdefault(clean["report"], []).append(clean)
    return out


def qr_table() -> dict[str, list[dict]]:
    try:
        return _load_qr(QR_PATH.stat().st_mtime)
    except OSError:
        return {}


def _split(v: str | None) -> list[str]:
    return [x.strip() for x in (v or "").split("|") if x.strip()]


def label(title: str | None) -> dict | None:
    """푸드QR 포장 표시 — {'allergens': [...], 'facility': [...], 'raw', 'name'}. 같은 번호의 바코드끼리 알레르기 표시가
    다르면(용량·리뉴얼별로 다를 수 있음) 어느 쪽인지 몰라 None."""
    from app.services.commerce import nutrition

    report = (nutrition.find(title) or {}).get("report")
    rows = qr_table().get(report or "") or []
    if not rows or len({r.get("allergens") or "" for r in rows}) > 1:
        return None
    r = max(rows, key=lambda x: x.get("updated") or "")
    return {"allergens": _split(r.get("allergens")), "facility": _split(r.get("facility")), "raw": r.get("raw") or "",
            "name": r.get("name") or ""}  # fmt: skip


def find(title: str | None) -> dict | None:
    """이 상품과 같은 제품으로 확인된 원재료 자료 (영양 자료의 품목제조보고번호로). 모르면 None."""
    from app.services.commerce import nutrition

    fact = nutrition.find(title)
    report = (fact or {}).get("report")
    return table().get(report) if report else None


def line(title: str | None, *, limit: int = 8) -> str | None:
    """'원재료(식약처 품목제조보고): 밀가루, 설탕, … · 원재료명에 우유(탈지분유)·대두(분리대두단백)가 적혀 있어요'"""
    qr = label(title)
    if qr:  # 제조사가 등록한 포장 표시가 있으면 그것이 먼저 (짐작이 아니라 표시 그대로)
        out = "알레르기 표시(푸드QR, 제조사 등록): " + (
            "·".join(qr["allergens"]) + " 함유"
            if qr["allergens"]
            else "함유 표시가 등록되어 있지 않아요 (없다는 뜻인지는 포장에서 확인해 주세요)"
        )
        if qr["facility"]:
            out += f" · 같은 제조시설: {'·'.join(qr['facility'])} (함유가 아니에요)"
        if qr["raw"]:
            names = items(qr["raw"])
            out += f" · 원재료: {', '.join(names[:limit])}" + (
                f" 외 {len(names) - limit}가지" if len(names) > limit else ""
            )
        return out + " · 표시는 바뀔 수 있어 포장에서도 확인해 주세요"
    got = find(title)
    if not got:
        return None
    names = items(got["raw"])
    head = ", ".join(names[:limit]) + (f" 외 {len(names) - limit}가지" if len(names) > limit else "")
    out = f"원재료(식약처 품목제조보고 · 적힌 순서가 함량 순은 아니에요): {head}"
    hits = allergens(got["raw"])
    if hits:
        out += " · 원재료명에 " + "·".join(f"{a}({w})" if a != w else a for a, w in hits) + " 성분이 적혀 있어요"
    if any(_BUNDLE.search(n) for n in names):
        out += " · '가공품'으로 묶어 적힌 원재료의 속 재료는 이 자료로 알 수 없어요"
    return out + f" · {CHECK}"


def unknown_line() -> str:
    return (
        "같은 제품의 공공 원재료 자료를 찾지 못해 **모르겠어요.** 자료가 없다고 들어 있지 않은 것은 아니에요 — "
        "포장의 원재료명과 알레르기 표시를 확인해 주세요."
    )


def per_unit(title: str | None, fact: dict | None, nuts: tuple[str, ...] = ("열량", "당류", "단백질")) -> str | None:
    """영양 자료의 내용량과 상품명의 낱개 중량이 같으면 1개 기준으로 환산 — '1개(138g) 기준 열량 약 200kcal · 당류 약 22g'.
    100g당 값에 곱한 계산이라 '약'을 붙인다. 중량이 다르거나 없으면 None (다른 크기 제품에 쓰지 않는다)."""
    if not fact:
        return None
    m = re.match(r"\s*([\d.]+)\s*g", fact.get("size") or "", re.I)
    base = (fact.get("base") or "").lower()
    if not m or base != "100g":
        return None
    g = float(m.group(1))
    if not g or not re.search(rf"(?<![\d.]){g:g}\s*g(?![a-z])", title or "", re.I):
        return None
    keys = {"열량": ("kcal", "kcal"), "당류": ("sugar", "g"), "단백질": ("protein", "g"), "나트륨": ("sodium", "mg")}
    parts = []
    for n in nuts:
        k, unit = keys[n]
        v = fact.get(k)
        if isinstance(v, (int, float)):
            parts.append(f"{n} 약 {round(v * g / 100):,}{unit}")
    return f"1개({g:g}g) 기준 {' · '.join(parts)} (100g당 값으로 계산)" if parts else None
