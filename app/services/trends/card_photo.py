"""첫 화면 카드에 이름이 맞는 음식 사진이 있는가 (2026-12-25).

계기: '참송이버섯' 카드에 비빔밥 상차림 사진이 나왔다 — 맞는 사진이 없으면 화면이 종류 사진으로 채웠다. 카드를 고르는 아침 검사가
사진까지 보고 고르도록, 화면이 쓰는 표(frontend/src/lib/foodPhotos.ts)를 그대로 읽어 같은 순서로 찾는다.
두 쪽 결과가 같은지는 tests/test_card_photo_2026_12_25.py 가 견준다.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TABLE = ROOT / "frontend" / "src" / "lib" / "foodPhotos.ts"


@lru_cache(maxsize=1)
def _tables() -> tuple[dict[str, str], list[tuple[str, str]], list[str], list[str]]:
    code = re.sub(r"//[^\n]*", "", TABLE.read_text(encoding="utf-8"))

    def part(name: str, close: str) -> str:
        start = code.index("= ", code.index(f"const {name}"))
        return code[start : code.index(close, start)]

    names = dict(re.findall(r'([가-힣A-Za-z0-9]+):\s*"([a-z-]+)"', part("NAMES", "\n};")))
    dishes = re.findall(r'\["([^"]+)",\s*"([a-z-]+)"\]', part("DISHES", "\n];"))
    words = [re.findall(r'"([^"]+)"', part(name, "];")) for name in ("VARIETIES", "LOOKS_OTHER")]
    return names, dishes, words[0], words[1]


def _bare(keyword: str) -> str:
    k = re.sub(r"\s+", "", keyword)
    k = re.sub(r"\d+(?:\.\d+)?(?:kg|g|개|팩|봉)$", "", k, flags=re.IGNORECASE)
    return re.sub(r"^(?:냉동|국내산|국산|햇)", "", k)


def photo_of(keyword: str | None, question: str = "") -> str | None:
    """사진 파일 이름(확장자 없이). 맞는 것이 없으면 None — 화면의 foodPhoto 와 같은 순서."""
    names, dishes, varieties, looks_other = _tables()

    def dish(word: str) -> str | None:
        if any(word.endswith(name) for name in looks_other):
            return None
        hit = next((photo for name, photo in dishes if word.endswith(name)), None)
        return hit or ("gim" if re.search(r"[^튀]김$", word) else None)

    k = _bare(keyword or "")
    recipe = re.search(r"(\S+) 레시피", question or "")
    if recipe and (hit := dish(recipe[1])):
        return hit
    if hit := names.get(k) or dish(k):
        return hit
    if re.match(r"건|말린|동결건조", k):
        return None
    return next((names.get(v) for v in varieties if k.endswith(v)), None)
