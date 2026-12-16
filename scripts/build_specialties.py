"""공공데이터 특산물 원본(data/reference/specialty_raw) → data/regions_specialties.yaml (2026-12-10 지역 엔진 2단계).

데이터마다 품목 칸·지역 칸이 달라 아래 표(SPEC)로 읽는다. 판매 실적·인증업체·음식점·판매소 목록은 특산물 근거가 아니라 쓰지 않는다.
관계: specialty(지자체가 특산물로 소개) · production(재배 현황 — 재배 면적 상위 품목).

  uv run python scripts/build_specialties.py
"""

from __future__ import annotations

import csv
import functools
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "reference" / "specialty_raw"
OUT = ROOT / "data" / "regions_specialties.yaml"

# pk: (품목 칸, 지역 칸 또는 None, 고정 지역 또는 None, 관계, 걸러낼 조건)
SPEC = {
    "15036628": ("특산품명", None, "김포", "specialty"),
    "15041737": ("특산물명", None, "산청", "specialty"),
    "15050021": ("식재료", "지역", None, "specialty"),
    "15055547": ("향토자원", "시군명", None, "specialty"),
    "15088415": ("특산물명", None, "보령", "specialty"),
    "15093749": ("품목", None, "연천", "specialty"),
    "15110411": ("명칭", "지역명", None, "specialty"),
    "15110413": ("품목", "산지", None, "specialty"),
    "15127566": ("종류", None, "진천", "specialty"),
    "15154986": ("특산물명", None, "파주", "specialty"),
    "3036323": ("품 명", None, "문경", "specialty"),
    "3037894": ("특산물명", None, "해남", "specialty"),
    "3072045": ("품목", None, "동두천", "specialty"),
    "15004694": ("상품명", None, "괴산", "specialty"),
    "15040815": ("품명", None, "홍천", "specialty"),
    "15154682": ("지정품목", None, "안동", "specialty"),
    "3079787": ("작물명", None, "광양", "production"),
}
CODES_PK = "15123287"          # 국토교통부_법정동코드 (존재·폐지 모두 — 옛 코드 '전라남도 완도군' 46890 도 지금 지명으로)
CODES_OUT = ROOT / "data" / "regions_codes.yaml"
# 시군구 코드로 지역을 주는 데이터: pk → (품목 칸, 코드 칸, 관계)
CODE_SPEC = {"15127707": ("특산물명", "시도시군구코드", "specialty")}      # 해양수산부 어촌뉴딜300 사업지 특산물
# 지리적 표시 등록: pk → (명칭 칸, 지역 칸 또는 주소 칸, 등록번호 칸, 품목 칸 또는 None)
GI_SPEC = {"15106276": ("등록명칭", "대상지역", "등록번호", None),
           "15069173": ("등록명칭", "주소", "번호", "품목")}
_NOT_FOOD = re.compile(r"한지|탈|목공|도자|공예|모시|화문석|머드|장미|선인장|화훼|부채|죽제품|옻칠|유기|칠기|석물|숯|비누|화장품|"
                       r"주얼리|실크|도예|목기|나전|한산모시|소품|체험|관광|축제|바둑|목상감|가구|붓|벼루|돗자리|짚|한복|공방|침구|석재|비석")


def _clean(x: str) -> str:
    x = re.sub(r"\(.*?\)|\[.*?\]|<.*?>", "", x or "").strip(" -·,")
    return re.sub(r"\s+", " ", x)


def _region(text: str) -> str | None:
    from app.services.region import engine

    for m in engine.find(re.sub(r"(시|군)(전역|일원)", r"\1", text or "")):
        if (p := m.place) and p.level in ("시", "군"):
            return p.short
    t = re.sub(r"(시|군)$", "", (text or "").strip())
    return t if t in engine.place_names() else None


def codes() -> tuple[dict, dict]:
    """(지금 지명 → 코드, 시군구 코드 5자리 → 짧은 시·군 이름) — 법정동코드 원본에서."""
    path = RAW / f"{CODES_PK}.csv"
    if not path.exists():
        return {}, {}
    current: dict[str, str] = {}
    by5: dict[str, str] = {}
    for r in csv.DictReader(path.read_text(encoding="utf-8").splitlines()):
        code, name, alive = r.get("법정동코드") or "", (r.get("법정동명") or "").split(), r.get("폐지여부") == "존재"
        if len(code) != 10:
            continue
        if code.endswith("00000000") and len(name) == 1 and alive:
            current[name[0]] = code[:2]
        elif code.endswith("000000") and len(name) == 1 and alive:          # 세종특별자치시(36110) — 시군구 없는 광역
            current[name[0]] = code[:5]
        elif code.endswith("00000") and len(name) == 2:
            short = re.sub(r"(시|군|구)$", "", name[1]) if not name[1].endswith(("구",)) else None
            if short:
                by5.setdefault(code[:5], short)
                if alive:
                    current[f"{name[0]} {name[1]}"] = code[:5]
    return current, by5


def build() -> dict:
    out: dict[str, list[dict]] = {}
    for pk, (item_col, reg_col, fixed, rel) in SPEC.items():
        path = RAW / f"{pk}.csv"
        if not path.exists():
            continue
        meta = json.loads((RAW / f"{pk}.meta.json").read_text(encoding="utf-8"))
        rows = list(csv.DictReader(path.read_text(encoding="utf-8").splitlines()))
        if rel == "production":           # 재배 면적 상위 8개
            area = next((k for k in rows[0] if "재배면적" in k), None) if rows else None
            rows = sorted(rows, key=lambda r: -float(re.sub(r"[^\d.]", "", r.get(area) or "0") or 0))[:8]
        for r in rows:
            item = _clean(r.get(item_col) or "")
            if not item or len(item) > 20 or _NOT_FOOD.search(item):
                continue
            reg = fixed or _region(r.get(reg_col) or "")
            if not reg:
                continue
            row = {"food": item, "rel": rel, "status": "verified",
                   "source": f"공공데이터포털 「{meta['title']}」"}
            if not any(x["food"] == item for x in out.get(reg, [])):
                out.setdefault(reg, []).append(row)
    _, by5 = codes()
    for pk, (item_col, code_col, rel) in CODE_SPEC.items():
        path = RAW / f"{pk}.csv"
        if not path.exists() or not by5:
            continue
        meta = json.loads((RAW / f"{pk}.meta.json").read_text(encoding="utf-8"))
        for r in csv.DictReader(path.read_text(encoding="utf-8").splitlines()):
            if (r.get("삭제여부") or "N") != "N":
                continue
            reg = by5.get((r.get(code_col) or "")[:5])
            if not reg or reg not in _place_names():
                continue
            for item in re.split(r"[,·/]", re.sub(r"\s*등\s*$", "", r.get(item_col) or "")):
                item = _clean(item)
                if not item or len(item) > 12 or _NOT_FOOD.search(item):
                    continue
                if not any(x["food"] == item for x in out.get(reg, [])):
                    out.setdefault(reg, []).append({"food": item, "rel": rel, "status": "verified",
                                                    "source": f"공공데이터포털 「{meta['title']}」"})
    for pk, (name_col, where_col, no_col, item_col) in GI_SPEC.items():
        path = RAW / f"{pk}.csv"
        if not path.exists():
            continue
        meta = json.loads((RAW / f"{pk}.meta.json").read_text(encoding="utf-8"))
        for r in csv.DictReader(path.read_text(encoding="utf-8").splitlines()):
            name = _clean(r.get(name_col) or "")
            reg = _region(r.get(where_col) or "") or _region(name)
            if not name or not reg:
                continue
            gi = (r.get(no_col) or "").strip()
            gi = (f"수산물 {gi}" if "수산물" in meta["title"] else f"농산물 {gi}") if gi else ""
            row = {"food": name, "rel": "geographical_indication", "status": "verified", "gi_no": gi,
                   "source": f"공공데이터포털 「{meta['title']}」"}
            lst = out.setdefault(reg, [])
            lst[:] = [x for x in lst if not (x["food"] in name or name in x["food"])]      # 지리적 표시가 같은 품목을 대신
            lst.insert(0, row)
    return out


@functools.lru_cache(maxsize=1)
def _place_names() -> frozenset:
    from app.services.region import engine

    return frozenset(engine.place_names())


def main() -> None:
    import sys

    sys.path.insert(0, str(ROOT))
    import yaml

    data = build()
    head = ("# 자동 생성 — scripts/build_specialties.py (원본: data/reference/specialty_raw, 공공데이터포털 지자체 파일데이터)\n"
            "# 손으로 고치지 말고 SPEC 표를 고쳐 다시 만든다.\n")
    OUT.write_text(head + yaml.safe_dump(data, allow_unicode=True, sort_keys=True, width=200), encoding="utf-8")
    current, _ = codes()
    if current:
        CODES_OUT.write_text("# 자동 생성 — scripts/build_specialties.py (국토교통부_법정동코드 — 지금 '존재'하는 것만)\n"
                             "# 광역: 2자리 · 시군구: 5자리 (법정동코드 앞자리)\n"
                             + yaml.safe_dump(current, allow_unicode=True, sort_keys=True, width=200), encoding="utf-8")
        print(f"법정동 코드 {len(current)}개 → {CODES_OUT}")
    print(f"{len(data)}개 시·군, 품목 {sum(len(v) for v in data.values())}개 → {OUT}")


if __name__ == "__main__":
    main()
