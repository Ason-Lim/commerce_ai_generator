"""많은 인원 분량으로 만들 때 — 만드는 순서에 적힌 양을 함께 바꾸고, 나눠 만드는 법을 덧붙인다 (2027-01-01 사용자 PDF).

2인분 레시피를 보고 '30인분 만드는 방법'이라고 물었는데 2인분 카드가 그대로 다시 나왔다.
재료표만 30인분으로 바꾸면 순서에는 '계란 3개'가 남아 서로 어긋난다.

- step: AI 제안 레시피의 순서에 '재료 이름 + 양'으로 적힌 양만 같은 배수로 바꾼다. '1장씩'·'1개당'처럼 하나마다의 양,
  시간·온도·횟수는 그대로 둔다. 원문이 있는 레시피의 순서는 원문이라 바꾸지 않는다 (부르는 쪽이 가린다).
- guide: 레시피의 여러 배를 만들 때의 일반 조리 제안. 순서에 나온 도구에 맞는 말만 하고, 조리 시간은 지어내지 않는다.
요리 이름으로 가르는 코드는 없다. AI 호출 없음.
"""
from __future__ import annotations

import re
from fractions import Fraction

from app.services.recipe_chat import servings as S

TITLE = "나눠서 만드세요"
MANY_TIMES = 3      # 레시피의 세 배부터
MANY_PEOPLE = 8     # 그리고 8인분부터 — 1인분 레시피를 3인분으로 늘릴 때는 나눠 만들 일이 없다

_NUM = r"(?:\d+\s*과\s*\d+/\d+|\d+(?:\.\d+)?/\d+|\d+[½⅓⅔¼¾]|[½⅓⅔¼¾]|\d+(?:\.\d+)?|반|한|두|세|네)"
_UNIT = (r"(?:kg|mL|ml|g|L|큰술|작은술|스푼|숟가락|컵|개|장|쪽|알|줌|꼬집|대|공기|마리|모|단|줄기|줄|포기|봉지|봉|팩|캔|통|송이|뿌리|"
         r"토막|톨|잎)")
# 하나마다의 양('1장씩'·'1개에')·크기('200g짜리')·차례('3개째')는 인분과 함께 늘지 않는다
_EACH = r"(?!\s*(?:씩|당|마다|짜리|째|에(?![가-힣])))"
_HALF_EACH = re.compile(r"(?<![가-힣])(?:절반|반)씩(?=\s*(?:올|담|얹|나눠|나누|덜|끼))")


def _names(ingredients: list[dict]) -> list[str]:
    got = {re.sub(r"\([^)]*\)", "", i.get("name") or "").strip() for i in ingredients}
    return sorted((n for n in got if n), key=len, reverse=True)


def step(text: str, ingredients: list[dict], base: int, target: int) -> str:
    """'볼에 계란 3개를' ×15 → '볼에 계란 45개를'. 2인분의 '절반씩 올려'는 '1인분씩 올려'."""
    names = _names(ingredients)
    if not names or base == target:
        return text
    factor = Fraction(target, base)
    rx = re.compile(r"(?<![가-힣])(?P<n>" + "|".join(re.escape(n).replace(r"\ ", r"\s*") for n in names) + r")"
                    r"(?P<s>(?:은|는|을|를)?\s*)(?P<a>" + _NUM + r"\s*" + _UNIT + r")(?![a-zA-Z])" + _EACH)

    def sub(m: re.Match) -> str:
        scaled = S.scale(m["a"], factor)
        return f"{m['n']}{m['s']}{scaled}" if scaled else m.group(0)

    out = rx.sub(sub, text)
    return _HALF_EACH.sub("1인분씩", out) if base == 2 else out


def is_many(base: int | None, target: int | None) -> bool:
    return bool(base and target and target >= MANY_PEOPLE and target >= base * MANY_TIMES)


def _spoons(ingredients: list[dict]) -> list[str]:
    """['우유 30큰술은 약 450mL'] — 계량스푼(1큰술 15mL, 1작은술 5mL)으로 세기 어려운 만큼일 때만."""
    out = []
    for i in ingredients:
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(큰술|작은술)\s*", i.get("amount") or "")
        if not m or not i.get("scaled"):
            continue
        ml = float(m[1]) * (15 if m[2] == "큰술" else 5)
        if ml >= 60:
            out.append(f"{i['name']} {m[1]}{m[2]} → 약 {f'{ml / 1000:g}L' if ml >= 1000 else f'{ml:g}mL'}")
    return out


_PAN = re.compile(r"프라이팬|(?<![가-힣])팬(?=[에을이\s])|볶|부치|부쳐|지지|지져")
_POT = re.compile(r"냄비|끓|삶|데치|데쳐")
_OVEN = re.compile(r"오븐|에어프라이어|전자레인지")
_PERISHABLE = re.compile(r"계란|달걀|고기|[가-힣]살|닭|오리|베이컨|햄|소시지|새우|오징어|생선|연어|참치|조개|굴|우유|생크림|치즈|두부|마요네즈")


def guide(card: dict, base: int, target: int) -> str | None:
    """카드 아래에 붙는 '나눠 만들기'. 세 배·8인분이 안 되면 None."""
    if not is_many(base, target):
        return None
    steps = " ".join(s.get("text") or "" for s in card.get("steps") or [])
    names = [i["name"] for i in card.get("ingredients") or []]
    lines = []
    if _PAN.search(steps):
        part = base * 2
        times, left = -(-target // part), target % part
        lines.append(f"**팬에 익히는 것은 나눠서** 하세요. 한 번에 {part}인분쯤이면 {times}번{f'(마지막은 {left}인분)' if left else ''}이에요. "
                     "팬 크기에 맞춰 늘리거나 줄이시면 돼요. 한꺼번에 많이 넣으면 고르게 익지 않아요.")
        once = [f"{re.sub(r' *[(][^)]*[)]', '', i['name'])} {amount}" for i in card.get("ingredients") or []
                if i.get("scaled") and (amount := S.scale(i.get("source_amount") or "", Fraction(part, base)))]
        if once:
            lines.append(f"**한 번({part}인분) 재료**: {', '.join(once)}. 위 순서에 적힌 양은 {target}인분 전체 양이에요.")
    if _POT.search(steps):
        lines.append("**냄비는 넉넉한 것으로** 쓰거나 여러 개에 나누세요. 양이 많으면 끓기까지 더 오래 걸려요.")
    if _OVEN.search(steps):
        lines.append("**오븐·에어프라이어·전자레인지는 겹치지 않게** 담아 여러 번 돌리세요.")
    lines.append(f"**시간은 {base}인분 기준**이에요. 적힌 시간만 보지 말고 회차마다 다 익었는지 확인하세요.")
    vague = [i["name"] for i in card.get("ingredients") or [] if re.match(r"약간|조금|적당|소량", i.get("amount") or "")]
    if vague:
        lines.append(f"**{'·'.join(vague[:4])}**: '약간'이라 계산하지 않았어요. 조금씩 넣고 맛을 보며 맞추세요.")
    if spoons := _spoons(card.get("ingredients") or []):
        lines.append("**계량컵으로 재면 편해요** (1큰술 15mL 기준): " + ", ".join(spoons[:4]))
    if any(_PERISHABLE.search(n) for n in names):
        lines.append("**바로 먹지 않을 것은 냉장**하세요. 먼저 만든 것을 실온에 오래 두지 마세요.")
    return f"**{target}인분은 {TITLE}** (레시피 밖 일반 제안)\n" + "\n".join(f"- {x}" for x in lines)
