"""제철 질문의 결론 먼저 (2026-12-22 UI/UX 의견 반영).

'랍스터 제철이 언제야? 지금 사도 맛있어?'(12월)에 '보통 5월부터 8월'이라고만 답해, 지금이 어떤 때인지는 손님이 셈해야 했다.
→ 이미 답에 싣는 제철 한 줄(food_tips·verified_facts)에서 달을 읽어, 오늘 달이 그 안인지만 견준다.
  새 사실은 만들지 않는다 — '1년 내내 살 수 있다'·'많이 찾는다' 같은 말은 확인한 자료가 없어 쓰지 않는다.
  달을 분명히 읽지 못하면(계절 이름만 · 연중 · 저장·금어기 이야기 섞임) 결론을 내지 않고 예전 답 그대로 둔다.
2026-12-22 사용자 PDF: 12월에 '제철이 아니에요'라고 한 뒤 바로 상품을 권해 앞뒤가 어긋나 보였다. 랍스터는 산지마다 잡는 때가 다르다.
→ 산지마다 다른 식품은 data/season_guide.yaml 의 공식 자료로 답하고, '지금 사도 돼?'에는 괜찮은 때·권하지 않는 때를 상품보다 먼저 말한다.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).resolve().parents[3] / "data" / "season_guide.yaml"
_ASK_NOW = re.compile(
    r"(?:지금|요즘|이맘때|이\s*시기|오늘)\S*\s*.{0,8}(?:사도|먹어도|사면|먹으면|시켜도|주문해도|맛있|맛\s*있|괜찮|좋아|제철)"
)
_UNCLEAR = re.compile(r"연중|(?:일|1)\s*년\s*내내|사계절|사철|금어기|산란|저장|피하|제외|빼고|아니|않|외에는|말고")
_M = r"(1[0-2]|[1-9])"
_RANGE = re.compile(
    rf"(?<!\d){_M}\s*월?\s*(?:초|중순|말)?\s*(?:~|∼|〜|-|–|부터|에서)\s*(?:이듬해|다음\s*해|내년)?\s*{_M}\s*월"
)
_LIST = re.compile(rf"(?<!\d)((?:{_M}\s*월?\s*(?:·|,|/|와|과)\s*)*{_M}\s*월)")


def months(line: str) -> list[int]:
    """제철 한 줄 → 달 번호(1~12, 오름차순). 분명하지 않으면 빈 목록."""
    t = line or ""
    if _UNCLEAR.search(t):
        return []
    got: set[int] = set()

    def span(m: re.Match) -> str:
        a, b = int(m.group(1)), int(m.group(2))
        got.update((a - 1 + k) % 12 + 1 for k in range((b - a) % 12 + 1))
        return " "

    rest = _RANGE.sub(span, t)
    for m in _LIST.finditer(rest):
        got.update(int(x) for x in re.findall(r"\d+", m.group(1)))
    return sorted(got) if 0 < len(got) < 12 else []


def label(ms: list[int]) -> str:
    """[5,6,7,8] → '5~8월' · [1,2,11,12] → '11~2월' · [4,9] → '4월·9월'."""
    have, runs = set(ms), []
    for a in (m for m in ms if (m - 2) % 12 + 1 not in have):
        b = a
        while b % 12 + 1 in have:
            b = b % 12 + 1
        runs.append((a, b))
    return "·".join(f"{a}월" if a == b else f"{a}~{b}월" for a, b in runs)


@lru_cache(maxsize=1)
def _table() -> dict:
    import yaml

    try:
        return yaml.safe_load(PATH.read_text(encoding="utf-8")) or {}
    except OSError:
        return {}


def guide(food: str | None) -> dict | None:
    """산지마다 잡는 때가 다른 식품의 공식 자료 — {'name', 'why', 'facts', 'forms', 'unit'}. 없으면 None."""
    flat = re.sub(r"\s+", "", food or "")
    for name, g in _table().items():
        if not name.startswith("_") and any(a in flat for a in g["aliases"]):
            return dict(g, name=name)
    return None


def asks_now(text: str | None) -> bool:
    return bool(_ASK_NOW.search(" ".join((text or "").split())))


def month_fish(ym: str) -> dict | None:
    """'2026-12' → 해양수산부가 그달에 뽑은 수산물. 그달 자료가 없으면 None (지난해 것을 쓰지 않는다)."""
    return (_table().get("_month_fish") or {}).get(ym)


def fish_md(ym: str) -> str:
    from app.services.chat.talk_gate import josa

    got = month_fish(ym)
    if not got:
        return "이번 달에 제철이라고 확인한 다른 해산물 자료는 아직 없어요. 궁금한 해산물 이름을 알려 주시면 그것부터 볼게요."
    return (
        f"해양수산부가 **{int(ym[5:])}월 이달의 수산물**로 뽑은 것은 **{josa(got['names'][0], '과 ', '와 ').join(got['names'])}**예요. "
        f"발표에 제철이라고 적힌 것은 아니에요.\n\n출처: {got['source']}"
    )


def facts_md(g: dict) -> str:
    rows = [f"- **{f['place']}**: {f['md']} ([{f['source']}]({f['url']}))" for f in g["facts"]]
    return "**산지별로 확인한 잡는 때**\n" + "\n".join(rows) + "\n\n잡는 때를 적은 자료이고, 맛을 매긴 자료는 아니에요."


def advice_md(g: dict | None, in_season: bool) -> str:
    """'지금 사도 돼?'의 답 — 괜찮은 때 · 권하지 않는 때 · 고를 때 볼 것."""
    forms = g["forms"] if g else "생물·냉동"
    from app.services.chat.talk_gate import josa

    unit = g["unit"] if g else "용량"
    ga = josa(unit, "이", "가")
    no = "" if in_season else "제철의 맛을 꼭 바라시거나, "
    return (
        f"**이런 때는 괜찮아요**\n- 상품에 산지, {forms} 구분, {unit}{ga} 적혀 있고 받는 날 바로 드실 수 있을 때\n\n"
        f"**이런 때는 권하지 않아요**\n- {no}상품에 {unit}{ga} 적혀 있지 않거나, 받는 날을 맞추기 어려울 때\n\n"
        f"**고를 때 볼 순서**\n1. {forms} 가운데 무엇인지\n2. {unit}\n3. 배송비와 받는 날"
    )


def conclusion(line: str, now: int, food: str | None = None) -> dict | None:
    """{"md", "months", "now", "in_season"} — 답의 첫 줄과 달력 칸. 달을 못 읽으면 None."""
    if g := guide(food):  # AI 정리한 달은 쓰지 않는다 — 같은 랍스터를 '5~8월'·'가을~겨울'로 다르게 말했다
        bar = g.get("bar") or {}
        return {
            "md": f"**지금({now}월) 사도 되는지는 제철만으로 정할 수 없어요.** {g['name']}는 {g['why']}.",
            "months": list(bar.get("months") or []),
            "now": now,
            "in_season": False,
            "varies": True,
            "legend": bar.get("legend"),
        }
    ms = months(line)
    if not ms:
        return None
    if now in ms:
        md = f"**지금({now}월)은 보통 제철로 꼽는 때예요.**"
    else:
        md = f"**지금({now}월)은 보통 말하는 제철({label(ms)})이 아니에요.**"
    return {"md": md, "months": ms, "now": now, "in_season": now in ms}


def arrange(blocks: list) -> list:
    """상품이 있는 답의 순서 — 조건을 바꾸는 칸(예산 안내·칩)을 첫 상품 목록 바로 위로, 제철 결론에 상품 유무를 잇는다.
    (카드를 다 내린 뒤에야 '로켓배송만'이 나와, 바꾸려는 손님은 이미 끝까지 내려간 뒤였다.) 상품 순서는 건드리지 않는다."""
    first = next((i for i, b in enumerate(blocks) if b.get("type") == "product_list"), None)
    if first is None:
        return blocks
    out = list(blocks)
    for i, b in enumerate(out[:first]):
        d = b.get("data") or {}
        if b.get("type") == "season" and not d.get("in_season") and not d.get("sold") and not d.get("varies"):
            out[i] = dict(b, data=dict(d, sold=True, md=f"{d['md']} 지금 찾은 상품은 아래에 있어요."))
    late = [b for b in out[first:] if (b.get("data") or {}).get("refine")]
    if not late:
        return out
    return out[:first] + late + [b for b in out[first:] if not (b.get("data") or {}).get("refine")]
