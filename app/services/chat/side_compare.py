"""'2~3개 비교해서 추천해 줘' — 고른 상품을 나란히 보여 준다 (2026-12-22 Stitch 제안에서 고른 것).

비교를 부탁했는데도 상품 여덟 개가 세로로 나오고, 비교 표는 버튼을 눌러야 열렸다.
→ 이미 고른 추천 목록의 앞 n개를 나란히(data.side) 그리게 하고, 나머지 목록은 접는다.
  상품·순서·번호(①②③)는 바꾸지 않는다. 새 검색도, AI 호출도 없다.
  원재료 함량·인분은 상품명에 적힌 것만 '판매자 표기'로 옮긴다. 식감·퍼짐·'한 끼 딱 맞춤'은 확인할 자료가 없어 쓰지 않는다.
"""

from __future__ import annotations

import re

DEFAULT = 3
MOST = 6

_ASK = re.compile(r"비교\s*(?:를|좀)?\s*(?:해|하고|하며|하면서|부탁)")
_NOT = re.compile(r"비교\s*(?:는|를|은)?\s*(?:하지\s*(?:말|않)|안\s*해|말고|됐|필요\s*없)|비교해\s*(?:봤|보니|봐도)")
_WORDS = {"두": 2, "둘": 2, "세": 3, "셋": 3, "서너": 4, "네": 4, "다섯": 5, "여섯": 6}
_COUNT = re.compile(r"(?:\d{1,2}\s*[~\-∼]\s*)?(\d{1,2}|두|세|서너|네|다섯|여섯)\s*(?:개|가지|종류|종|제품|상품)")

_PCT = re.compile(
    r"(?:(?:국내산|국산|[가-힣]{2,4}산)\s?)?[가-힣]{1,8}\s?\d{1,3}(?:\.\d{1,2})?\s*%|\d{1,3}(?:\.\d{1,2})?\s*%\s*(?:[가-힣]{2,8})(?:\s?[가-힣]{2,6})?"
)
_PCT_NOT = re.compile(r"할인|세일|쿠폰|적립|특가|만족|재구매|환급|당첨|사은|증정|추가|OFF", re.I)
_SERVE = re.compile(r"(?<![\d.])\d{1,2}(?:\s*[~\-∼]\s*\d{1,2})?\s*인(?:분|(?![가-힣A-Za-z]))")


def wanted(text: str) -> int | None:
    """나란히 볼 개수 — 비교를 부탁한 말일 때만. 개수를 말하지 않으면 3개."""
    t = text or ""
    if not _ASK.search(t) or _NOT.search(t):
        return None
    m = _COUNT.search(t)
    if not m:
        return DEFAULT
    n = int(m.group(1)) if m.group(1).isdigit() else _WORDS[m.group(1)]
    return n if 2 <= n <= MOST else DEFAULT


def label_marks(title: str) -> list[str]:
    """상품명에 적힌 함량·인분 그대로 ('국내산찹쌀 50.8%' · '3인분') — 할인율·만족도 같은 숫자는 뺀다."""
    t = re.sub(r"[\[\](){}/|,+·]", " , ", title or "")
    got = [m.group(0) for m in _PCT.finditer(t) if not _PCT_NOT.search(t[max(0, m.start() - 6) : m.end() + 6])]
    got += [m.group(0) for m in _SERVE.finditer(t)]
    return list(dict.fromkeys(re.sub(r"\s+", " ", x).strip() for x in got))[:3]


def apply(response: dict, text: str) -> dict:
    """첫 추천 목록(제목 없는 칸)을 나란히 보기로. 등급별 칸·한 종류만 있는 답·이미 비교 표가 있는 답은 그대로."""
    if (response or {}).get("stage") != "shopping" or (n := wanted(text)) is None:
        return response
    blocks = list(response.get("blocks") or [])
    kinds = [b.get("type") for b in blocks]
    if "compare_cta" not in kinds or "product_compare" in kinds or "product_list" not in kinds:
        return response
    at = kinds.index("product_list")
    data = blocks[at].get("data") or {}
    items = list(data.get("items") or [])
    if data.get("title") or data.get("collapsed") or len(items) < 2:
        return response
    side = [dict(c, label_marks=label_marks(c.get("title") or "")) for c in items[:n]]
    blocks[at] = dict(blocks[at], data=dict(data, items=side, side=True))
    for i in range(at + 1, len(blocks)):
        if blocks[i].get("type") == "product_list" and (blocks[i].get("data") or {}).get("title"):
            blocks[i] = dict(blocks[i], data=dict(blocks[i]["data"], collapsed=True))
    if rest := items[n:]:
        more = {"items": rest, "title": f"같은 기준으로 고른 상품 {len(rest)}개 더", "collapsed": True}
        if (nos := [c["no"] for c in rest if isinstance(c.get("no"), int)]) and max(nos) <= 20:
            a, b = chr(0x245F + nos[0]), chr(0x245F + nos[-1])
            more["range"] = a if a == b else f"{a}~{b}"
        blocks.insert(at + 1, dict(blocks[at], data=more))
        blocks = _say_shown(blocks, at, len(side), len(rest))
    return dict(response, blocks=_products_first(blocks))


def _say_shown(blocks: list, at: int, shown: int, folded: int) -> list:
    """'4개를 골랐어요'라고 하고 3개만 보이지 않게 — 몇 개를 펼치고 몇 개를 접었는지 이어 말한다."""
    for i, b in enumerate(blocks[:at]):
        md = str((b.get("data") or {}).get("md") or "")
        if b.get("type") == "text" and "골랐어요" in md:
            say = f"{md} 먼저 {shown}개를 나란히 보여 드리고, {folded}개는 아래에 접어 두었어요."
            return [*blocks[:i], dict(b, data=dict(b["data"], md=say)), *blocks[i + 1 :]]
    return blocks


def _products_first(blocks: list) -> list:
    """예산 안내·칩은 나란히 본 상품 바로 아래로, 공공 시세 안내는 상품 목록이 끝난 뒤로. 다른 안내·경고와 광고 고지는 제자리."""
    from app.services.public_price.kamis import UNGRADED_NOTE

    def refine(b):
        return bool((b.get("data") or {}).get("refine"))

    def price_note(b):
        return b.get("type") == "notice" and (b.get("data") or {}).get("md") == UNGRADED_NOTE

    rest = [b for b in blocks if not refine(b) and not price_note(b)]
    lists = [i for i, b in enumerate(rest) if b.get("type") == "product_list"]
    first, last = lists[0] + 1, lists[-1] + 1
    return [
        *rest[:first],
        *filter(refine, blocks),
        *rest[first:last],
        *filter(price_note, blocks),
        *rest[last:],
    ]
