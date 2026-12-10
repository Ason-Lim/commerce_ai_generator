"""공공데이터 특산물 원본(data/reference/specialty_raw) → data/regions_specialties.yaml (2026-12-10 지역 엔진 2단계).

데이터마다 품목 칸·지역 칸이 달라 아래 표(SPEC)로 읽는다. 판매 실적·인증업체·음식점·판매소 목록은 특산물 근거가 아니라 쓰지 않는다.
관계: specialty(지자체가 특산물로 소개) · production(재배 현황 — 재배 면적 상위 품목).

  uv run python scripts/build_specialties.py
"""

from __future__ import annotations

import csv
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
    return out


def main() -> None:
    import sys

    sys.path.insert(0, str(ROOT))
    import yaml

    data = build()
    head = ("# 자동 생성 — scripts/build_specialties.py (원본: data/reference/specialty_raw, 공공데이터포털 지자체 파일데이터)\n"
            "# 손으로 고치지 말고 SPEC 표를 고쳐 다시 만든다.\n")
    OUT.write_text(head + yaml.safe_dump(data, allow_unicode=True, sort_keys=True, width=200), encoding="utf-8")
    print(f"{len(data)}개 시·군, 품목 {sum(len(v) for v in data.values())}개 → {OUT}")


if __name__ == "__main__":
    main()
