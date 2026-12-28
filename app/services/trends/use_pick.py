"""식품마다 어떻게 먹을지부터 고른다 — '전복, 구이로 할까 죽으로 할까?' (2026-12-28 사용자가 고른 카드 '용도 고르기').

무엇이 모자랐나: 전복을 물으면 버튼이 양·손질·가격뿐이라, 정작 살 것을 가르는 '구이·죽·회'를 물을 수 없었다.
- 쓰임과 볼 점은 data/use_picks.csv 한 곳에 둔다. 표에 없는 식품은 묻지 않는다 (하던 대로).
- 상품 순서는 상품명에 적힌 표기로만 바꾼다. 표기가 없으면 없다고 말하고, 그 쓰임이면 무엇을 볼지만 알려 준다.
표준 라이브러리만 쓴다 (scripts/update_trend_examples.py 가 맥의 시스템 파이썬으로 카드 제목을 만들 때도 읽는다).
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).resolve().parents[3] / "data" / "use_picks.csv"

# 쓰임 → (버튼, 제목에 쓰는 말, 손님 말)
USES: dict[str, tuple[str, str, str]] = {
    "구이": ("구이로 먹을래", "구이로", r"구이|구워|구울|굽"),
    "죽": ("죽으로 먹을래", "죽으로", r"죽"),
    "회": ("회로 먹을래", "회로", r"횟감|생으로|날로|회(?=로|\s|$)"),
    "국물": ("국물로 끓일래", "국물로", r"국물|국거리|국밥|샤브|국(?=으로|에|\s|$)|탕|찌개|전골|끓"),
    "찜": ("찜으로 먹을래", "찜으로", r"찜|쪄|찔"),
    "볶음": ("볶아 먹을래", "볶음으로", r"볶"),
    "조림": ("조려 먹을래", "조림으로", r"조림|조려|조릴"),
    "전": ("전으로 부칠래", "전으로", r"전(?=으로|$|\s*(?:부|할|해\s*먹))|부침|부쳐|부칠"),
    "부침": ("부쳐 먹을래", "부침으로", r"부침|부쳐|부칠"),
    "숙회": ("데쳐 먹을래", "숙회로", r"숙회|데쳐|데칠"),
    "수육": ("수육으로 먹을래", "수육으로", r"수육|보쌈|삶"),
}  # fmt: skip
_SOUP = re.compile(r"(?:국|탕|찌개|샤브샤브)$")
UNSURE = "아직 안 정했어"
_UNSURE = re.compile(
    r"^(?:음|아|글쎄)?[\s,]*(?:아직\s*)?(?:안\s*정했|못\s*정했|정하지\s*(?:않|못)|모르겠|상관\s*없|아무거나)\S*[\s.!~]*$"
)
# 앞에 붙는 산지·상태 — 붙어 있어도 같은 식품이다. '전복죽'·'갈치속젓'처럼 뒤에 붙은 것은 다른 식품이라 받지 않는다
_LEAD = r"(?:(?:국내산|국산|제주|완도|통영|노르웨이|생물|냉동|냉장|손질|햇|활|생)\s*)*"
_TAIL = r"(?:\s*\d+(?:\.\d+)?\s*(?:kg|g|마리|미))?"
_NOT_ANSWER = re.compile(r"레시피|만드는|방법|\?|뭐|왜|어떻게|말고|빼고|싫|아니")
_END = re.compile(
    r"^(?:[가-힣]{0,3}\s*)?(?:용)?(?:으로|로|를|을)?\s*(?:먹|해|할|끓|구|볶|조|부|쓸|쓰|만들|생각|볼|보여|골라|추천|부탁|데|찔|쪄)?[가-힣]{0,5}(?:\s+[가-힣]{1,5}){0,2}[\s.!~]*$"
)


@dataclass(frozen=True)
class Use:
    food: str
    use: str
    dish: str
    ok: str
    also: str
    bad: str
    look: str

    @property
    def ro(self) -> str:
        """'구이로'·'죽으로' — 국물은 그 식품에 흔한 이름으로 (꽃게는 탕으로, 두부는 찌개로)."""
        if self.use == "국물" and (m := _SOUP.search(self.dish)):
            return m[0] + ("으로" if m[0] in ("국", "탕") else "로")
        return USES[self.use][1]

    @property
    def chip(self) -> str:
        return f"{self.ro} 끓일래" if self.use == "국물" else USES[self.use][0]

    @property
    def key(self) -> str:
        """대화 상태에 적어 둘 이름 — '전복:구이'."""
        return f"{self.food.split('|')[0]}:{self.use}"


@lru_cache(maxsize=1)
def table() -> tuple[Use, ...]:
    try:
        with open(PATH, encoding="utf-8-sig", newline="") as fh:
            rows = csv.DictReader(line for line in fh if not line.startswith("#"))
            return tuple(
                Use(**{k: (r.get(k) or "").strip() for k in ("food", "use", "dish", "ok", "also", "bad", "look")})
                for r in rows
            )
    except OSError:
        return ()


def uses(food: str | None) -> list[Use]:
    """이 식품의 쓰임들. 표에 없거나 하나뿐이면 [] — 고를 것이 없다."""
    f = re.sub(r"\s+", " ", food or "").strip()
    got = [u for u in table() if f and re.fullmatch(rf"{_LEAD}(?:{u.food}){_TAIL}", f)]
    return got if len(got) >= 2 else []


def by_key(key: str | None) -> Use | None:
    return next((u for u in table() if u.key == key), None)


def named(text: str | None, food: str | None) -> bool:
    """손님이 이미 쓰임을 말했나 ('이번엔 구이용으로') — 그러면 묻지 않는다."""
    t = (text or "").replace(food or "\0", " ")
    return any(re.search(rf"(?<![가-힣])(?:{USES[u.use][2]})", t) for u in uses(food))


def read(text: str | None, food: str | None) -> Use | None:
    """'구이로 먹을래'·'죽 끓이려고'·'전복죽 할 거야' → 그 쓰임. 요리법을 묻거나 다른 이야기면 None."""
    t = re.sub(r"\s+", " ", text or "").strip()
    if not t or len(t) > 30 or _NOT_ANSWER.search(t):
        return None
    for u in uses(food):
        if t == u.chip:
            return u
        m = re.match(rf"^(?:음|아|네|응|그럼|이번엔|이번에는)?[\s,]*(?:{u.food})?\s*(?:{USES[u.use][2]})", t)
        if m and _END.match(t[m.end() :]):
            return u
    return None


def unsure(text: str | None) -> bool:
    return bool(_UNSURE.match(re.sub(r"\s+", " ", text or "").strip()))


def chips(food: str | None) -> list[str]:
    return [*[u.chip for u in uses(food)][:3], UNSURE] if uses(food) else []


def title(food: str) -> str | None:
    """첫 화면 카드 제목 — '요즘 뜨는 전복, 구이로 할까 죽으로 할까?'"""
    us = uses(food)
    return f"요즘 뜨는 {food}, {us[0].ro} 할까 {us[1].ro} 할까?" if us else None


# ── 상품에 맞춰 보기 ───────────────────────────────────────────────────────
_TOOL = re.compile(r"(?:세척|손질)\s*(?:솔|브러\S*|도구|용품|법)")  # '세척솔 포함'은 손질된 전복이 아니다


def level(u: Use, name: str | None) -> int:
    """작을수록 먼저 — 0 그 쓰임이라고 적힘 · 1 그 쓰임에 편한 표기 · 2 표기 없음 · 3 다른 쓰임 표기."""
    n = _TOOL.sub(" ", name or "")
    if u.ok and re.search(u.ok, n):
        return 0
    if u.bad and re.search(u.bad, n):
        return 3
    return 1 if u.also and re.search(u.also, n) else 2


def mark(u: Use, name: str | None) -> str | None:
    """순서를 바꾼 까닭이 된, 상품명에 적힌 그대로의 말."""
    rx = {0: u.ok, 1: u.also, 3: u.bad}.get(level(u, name))
    return re.search(rx, _TOOL.sub(" ", name or ""))[0].strip() if rx else None


def why(u: Use, name: str | None) -> str:
    lv, m = level(u, name), mark(u, name)
    if lv == 3:
        return f"상품명에 '{m}' 표기가 있어 뒤에 두었어요"
    return f"상품명에 '{m}' 표기" if m else "상품명에 쓰임에 맞는 표기는 없어요"


def fits(u: Use, name: str | None) -> bool:
    return level(u, name) < 2


def marks(u: Use, names: list[str]) -> list[str]:
    """맞는다고 본 까닭이 된 말들 — 쓰임이라고 적힌 것 먼저, 상품명에 적힌 그대로."""
    return list(dict.fromkeys(m for lv in (0, 1) for n in names if level(u, n) == lv and (m := mark(u, n))))[:3]


_SIZE = re.compile(r"(?<![\d.])(\d{1,3})(?:\s*[-~]\s*(\d{1,3}))?\s*미(?![가-힣])")


def sizes(u: Use, names: list[str]) -> str:
    """한 마리 크기가 중요한 쓰임이면, 1kg에 몇 마리인지 상품명에 적힌 것을 짚어 준다 (둘 이상 견줄 수 있을 때만)."""
    if "한 마리 크기" not in u.look:
        return ""
    got = {}
    for n in names:
        if (m := _SIZE.search(n)) and re.search(r"(?<![\d.])1\s*kg", n, re.I):
            got.setdefault((int(m[1]), int(m[2] or m[1])), n)
    if len(got) < 2:
        return ""
    rows = "\n".join(f"- **{a}{f'~{b}' if b != a else ''}마리** · {got[a, b]}" for a, b in sorted(got)[:3])
    return f"\n\n상품명에 적힌 1kg당 마리 수예요. 적을수록 한 마리가 커요.\n\n{rows}"


def lead(u: Use, names: list[str], same: bool = False, more: bool = False) -> str:
    """고른 쓰임이면 무엇을 볼지, 그리고 상품을 어떻게 놓았는지. same=앞 상품 순서가 그대로일 때, more=찾은 식품과 다른 상품이 뒤에 더 있을 때."""
    found = "·".join(f"**'{m}'**" for m in marks(u, names))
    hit = sum(fits(u, n) for n in names)
    md = f"{u.ro} 드실 거군요. {u.look}{sizes(u, names)}\n\n"
    if hit == len(names) and not more:
        return md + f"보시던 상품은 모두 상품명에 {found} 표기가 있어요."
    if hit:
        end = f"{hit}개가 이미 앞에 있어요." if same else f"{hit}개를 먼저 놓았어요."
        return md + f"보시던 상품 가운데 상품명에 {found} 표기가 있는 {end}"
    tail = " 쓰임이 다르다고 적힌 상품은 뒤에 두었어요." if any(level(u, n) == 3 for n in names) else ""
    return (
        md
        + "보시던 상품 가운데 상품명에 쓰임이 맞는다는 표기가 있는 것은 없어요. 표기가 없을 뿐 못 쓴다는 뜻은 아니에요."
        + tail
    )
