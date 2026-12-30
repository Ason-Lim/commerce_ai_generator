"""읽은 조건 가운데 상품명으로 볼 수 있는 것 — 냉장·원산지·양념·개별 포장·크기 (2026-12-24 새 23묶음 측정).

왜: 첫 문장 읽기 시험판(first_read.py)이 '냉장으로, 양념 안 된 거'를 알아듣고도 '이렇게 이해했어요'에만 적고 상품은 그대로 골랐다.

- 찾을 말에 붙일 것(국내산·냉장·무가당): 이미 있는 거르기(asked_for · as_asked · explain.required_attrs)가 그 말을 보고 고른다.
- 상품명과 견줄 것: as_asked.mark 가 이 표를 읽는다. 손님이 싫다고 한 표기가 있으면 빼고(다 빠지면 뒤에만 둔다),
  바란 것과 반대되는 표기가 있으면 뒤에 두고, 바란 표기가 있는 상품이 하나라도 있으면 표기 없는 상품을 그 뒤에 둔다.
- 표에 없는 조건('아이가 좋아할')은 상품명으로 판정하지 않는다.
"""

from __future__ import annotations

import contextvars
import re
from dataclasses import dataclass, replace

# 이 차례에 상품명과 견줄 조건 — first_read 가 적고 as_asked 가 읽는다
WANT: contextvars.ContextVar[tuple] = contextvars.ContextVar("first_read_want", default=())
# 손님이 '그 상품은 빼 줘'라고 한 상품 이름 — 그 상품만 다시 보이지 않게
HIDE: contextvars.ContextVar[tuple] = contextvars.ContextVar("first_read_hide", default=())


@dataclass(frozen=True)
class Trait:
    label: str
    group: str  # 같은 묶음의 새 조건은 앞 조건을 대신한다 (냉장 ↔ 냉동)
    said: str  # 손님 말
    need: str = ""  # 상품명에 있으면 맞는 표기
    bad: str = ""  # 상품명에 있으면 어긋나는 표기
    word: str = ""  # 찾을 말 앞에 붙일 낱말
    refused: bool = False  # 싫다고 한 것 — 있으면 뺀다


TRAITS = (
    Trait("국내산", "원산지", r"국내산|국산(?!화)|수입산?\s*(?:말고|빼|아닌|싫)", word="국내산"),
    Trait("양념 안 된 것", "양념", r"양념\s*(?:이|은|을)?\s*(?:안|없|되지|하지|말고|빼)|무양념|안\s*양념",
          bad=r"(?<!무)양념|소스|시즈닝|불고기|주물럭|훈제|염지"),
    Trait("양념된 것", "양념", r"양념\s*(?:이|은)?\s*(?:된|한\b|돼|되어|돼서)|양념육", need=r"양념|불고기|주물럭"),
    Trait("냉장", "보관", r"냉장(?!고)", need=r"냉장(?!고)", bad=r"냉동", word="냉장"),
    Trait("냉동", "보관", r"냉동(?!실)", need=r"냉동(?!실)", bad=r"냉장", word="냉동"),
    Trait("상온 보관", "보관", r"실온|상온|냉장고\s*(?:없|안|못)", bad=r"냉동|냉장"),
    Trait("개별 포장", "포장", r"개별\s*포장|개별로|낱개|하나씩|소포장|한\s*개씩", need=r"개별|낱개|소포장|스틱"),
    Trait("뼈 없는 것", "뼈", r"뼈\s*(?:가|는)?\s*(?:없|안|발라|바른)|순살", need=r"순살|뼈\s*없|뼈\s*제거|필렛|살코기|정육"),
    Trait("손질된 것", "손질", r"손질", need=r"손질|세척|절단|깐\s|자른"),
    Trait("얇은 것", "두께", r"얇", need=r"얇|슬라이스|대패|샤브"),
    Trait("두꺼운 것", "두께", r"두꺼|두껍|두툼", need=r"두꺼|두툼|통(?:삼겹|목살)"),
    Trait("덜 짠 것", "간", r"저염|저나트륨|싱거|싱겁|덜\s*짠|안\s*짠|짜지\s*않", need=r"저염|저나트륨|싱거|덜\s*짠"),
    Trait("무가당", "당", r"무가당|무설탕|설탕\s*(?:이|은)?\s*(?:없|안)", word="무가당"),
    Trait("저당", "당", r"저당", word="저당"),
    Trait("유기농", "인증", r"유기농", word="유기농"),
    Trait("무농약", "인증", r"무농약", word="무농약"),
    Trait("무항생제", "인증", r"무항생제", word="무항생제"),
    # 2026-12-30: 이름에 고기가 안 적힌 만두에도 고기가 들어 있다 — 안 들었다고 적힌 것부터 찾고, 없으면 확인되지 않는다고 말한다
    Trait("고기 안 든 것", "고기", r"(?:고기|육류)(?:가|는|은|도)?\s*(?:안|없|빼|말고|못|들어가지)|비건|채식", need=r"비건|채식|식물성|베지|콩고기|대체육", word="비건"),
    Trait("통밀", "곡물", r"통밀", word="통밀"),
)  # fmt: skip
SMALL = Trait("큰 묶음이 아닌 것", "크기", r"큰\s*(?:봉|묶|것|거|건|상자|박스|포장)|대용량")
_COUNTRY = re.compile(
    r"(미국|호주|뉴질랜드|캐나다|스페인|칠레|노르웨이|덴마크|독일|프랑스|이탈리아|태국|베트남|일본|브라질|멕시코)산"
)
_NOT = re.compile(r"말고|빼|아닌|아니|싫|없|안\s|못|않")
# 상품명에서 그것이 없다는 표기 — '설탕 무첨가'에 '설탕'이 있다고 빼지 않는다
_WITHOUT = r"(?!\s*(?:무첨가|없|제로|프리|0|안\s|을?\s*넣지|미사용|불필요))"


# '1.5cm 두께' — 상품명의 두께 숫자와 그대로 견준다
_THICK = re.compile(r"(\d+(?:\.\d+)?)\s*(cm|mm|센티|센치|밀리|미리)(?:미터)?", re.I)


def _mm(m: re.Match) -> float:
    return float(m[1]) * (10 if m[2].lower() in ("cm", "센티", "센치") else 1)


def of(row: str) -> Trait | None:
    """바라는 조건 한 줄 → 견줄 것."""
    if m := _THICK.search(row or ""):
        v = _mm(m)
        same = (
            rf"(?<![\d.]){v / 10:g}\s*(?:cm|센티|센치)|(?<![\d.]){v:g}\s*(?:mm|밀리|미리)|(?<![\d.]){v:g}T(?![A-Za-z])"
        )
        return Trait(f"두께 {m[0]}", "두께", m[0], need=f"(?i:{same})")
    if (m := _COUNTRY.search(row or "")) and not _NOT.search(row):
        return Trait(m[0], "원산지", m[0], need=m[1], word=m[0])
    if hit := next((t for t in TRAITS if re.search(t.said, row or "")), None):
        if hit.group == "보관" and hit.label != "상온 보관" and _NOT.search(row):
            return refused(hit.label)  # '냉동 아닌 것'
    return hit


def refused(row: str) -> Trait | None:
    """싫다는 조건 한 줄 → 견줄 것. 식품 이름은 buy_conds.out 이 이미 거른다."""
    row = " ".join((row or "").split())
    if re.search(SMALL.said, row):
        return SMALL
    if re.search(r"수입|외국산|중국산", row):
        return replace(TRAITS[0], refused=True)
    if re.search(r"양념", row):
        return replace(TRAITS[1], refused=True)
    if re.fullmatch(
        r"(?:육|물)?(?:고기|육류)(?:\s*(?:들어간|든|들어\s*있는)?\s*(?:거|것|건|걸)?)?", row
    ) and not row.startswith("물"):
        return next(t for t in TRAITS if t.group == "고기")
    word = re.sub(r"\s*(?:된|한|인|든|들어간|들어\s*있는|표기)?\s*(?:거|것|건|걸|제품|상품)?$", "", row)
    if not re.fullmatch(r"[가-힣A-Za-z]{2,6}", word) or _VAGUE.search(word):
        return None
    group = next((t.group for t in TRAITS if re.search(t.said, word)), word)
    return Trait(f"{word} 아닌 것", group, word, bad=rf"(?<!무)(?<!無){re.escape(word)}" + _WITHOUT, refused=True)


# 상품명에 그대로 적히지 않거나, 다른 낱말 속에 끼는 말
_VAGUE = re.compile(
    r"운$|은$|는$|한$|린$|큰|작|많|적은|너무|냄새|가루|부스러기|소리|느낌|맛$|비싼|조리|불$|설거지|국물|기름|[거것건걸]$"
)


def read(state: dict | None) -> list[Trait]:
    """지금 적어 둔 조건에서 상품명으로 볼 것."""
    m = dict((state or {}).get("talk_read") or {})
    rows = [of(x) for x in m.get("keep") or []] + [refused(x) for x in m.get("avoid") or []]
    conds = (state or {}).get("buy_conds") or {}
    if any(x in ("고기", "육류") for x in conds.get("out") or []):
        rows.append(refused("고기"))
    rows += [SMALL] if conds.get("no_big") else []
    rows += [of("개별 포장")] if conds.get("indiv") else []
    last = {t.group: t for t in rows if t}
    return list(last.values())


def origin_now(state: dict) -> dict:
    """국내산 조건을 풀었거나 다른 식품으로 넘어갔으면, 앞 검색이 적어 둔 원산지 조건도 잇지 않는다."""
    if state.get("origin") and not any(t.group == "원산지" and t.word == "국내산" for t in read(state)):
        return dict(state, origin=None)
    return state


def about_state(row: str) -> bool:
    """식품이 아니라 상태를 두고 싫다는 말인가 ('양념된 것'·'냉동') — 다른 식품으로 넘어가면 접는다."""
    t = refused(row)
    return bool(t and t.group != t.label.removesuffix(" 아닌 것"))


def ready(state: dict | None) -> list[Trait]:
    from app.services.chat import texture_fit

    got = read(state)
    WANT.set(tuple(got))
    HIDE.set(tuple(((state or {}).get("talk_read") or {}).get("hide") or ()))
    texture_fit.KEPT.set(" / ".join(((state or {}).get("talk_read") or {}).get("keep") or ()))
    return got


def words(state: dict | None, kind: str = "") -> list[str]:
    """찾을 말 앞에 붙일 낱말 — 셋 이상 붙이면 상품이 나오지 않아 둘까지만."""
    sea = ((state or {}).get("talk_read") or {}).get("sea_ok")  # '해물은 괜찮아' — 비건만 찾으면 새우만두가 빠진다
    got = ["해물" if t.group == "고기" and sea else t.word for t in read(state) if t.word]
    return [w for w in got if w not in kind][:2]


def newer(rows: list[str], added: list[str]) -> list[str]:
    """새 조건과 같은 묶음인 앞 조건을 지운다 — '냉장으로' 뒤의 '냉동도 아니고 상온으로'."""
    groups = {t.group for x in added for t in (of(x) or refused(x),) if t}
    return [x for x in rows if x in added or (t := of(x) or refused(x)) is None or t.group not in groups]


# ── 상품 (as_asked 가 부른다) ───────────────────────────────────────────────────────────────────────────────────────
def mark(cards: list[dict]) -> list[dict]:
    """조건에 어긋나는 상품에 off_ask 를 붙이고, 싫다고 한 표기가 있는 상품은 뺀다."""
    want = WANT.get()
    if hide := set(HIDE.get()):
        cards = [c for c in cards if c.get("title") not in hide]
    if not want or not cards:
        return cards
    from app.services.chat import consult

    def clash(c: dict) -> tuple[str, bool] | None:
        title = c.get("title") or ""
        for t in want:
            if t is SMALL and consult.big(c):
                return "큰 묶음은 피하고 싶다고 하셨는데 큰 구성으로 보여요", False
            if t.bad and (m := re.search(t.bad, title)) and not (t.label in ("냉장", "냉동") and t.label in title):
                return f"{t.label}을 원하셨는데 상품명에 '{m.group(0).strip()}' 표기가 있어요", t.refused
        return None

    out = []
    for c in cards:
        hit = clash(c)
        out.append((dict(c, off_ask=c.get("off_ask") or hit[0]) if hit else c, bool(hit and hit[1])))
    left = [c for c, gone in out if not gone] or [c for c, _ in out]
    for t in want:
        fits = [bool(t.need and re.search(t.need, c.get("title") or "")) for c in left]
        if t.need and any(f and not c.get("off_ask") for f, c in zip(fits, left, strict=True)):
            left = [
                c if f or c.get("off_ask") else dict(c, off_ask=f"상품명에 '{t.label}'이라는 표기가 없어요")
                for f, c in zip(fits, left, strict=True)
            ]
    return left


def unseen(cards: list[dict]) -> str | None:
    """바라신 표기가 어느 상품명에도 없을 때 — 맞춘 것처럼 보이지 않게 밝힌다."""
    miss = [t.label for t in WANT.get() if t.need and not any(re.search(t.need, c.get("title") or "") for c in cards)]
    if not cards or not miss:
        return None
    return f"상품명으로 **{'·'.join(miss)}**이라고 확인되는 상품은 없었어요. 사기 전에 상세 페이지에서 확인해 주세요"


def grams(state: dict | None) -> float | None:
    """'모두 1.5kg 필요해'처럼 말한 총무게."""
    for x in reversed(((state or {}).get("talk_read") or {}).get("keep") or []):
        if m := re.search(r"(\d+(?:\.\d+)?)\s*(kg|킬로|키로|g|그램)(?![가-힣a-z]*당)", x, re.I):
            return float(m[1]) * (1 if m[2].lower() in ("g", "그램") else 1000)
    return None


def seen_md(state: dict, card: dict) -> str:
    """맨 앞 상품에서 실제로 읽은 것과 읽지 못한 것 — 표기가 없는데 맞는 상품처럼 말하지 않는다."""
    from app.services.chat import consult, explain

    title, price = card.get("title") or "", card.get("price") or 0
    yes, no = [], []
    for t in read(state):
        rx = t.need or (r"국내산|국산(?!화)|한우|한돈" if t.word == "국내산" else re.escape(t.word) if t.word else "")
        if t.bad and re.search(t.bad, title) and not (t.need and re.search(t.need, title)):
            no.append(t.label)
        elif rx:
            (yes if re.search(rx, title) else no).append(t.label)
    out = []
    if yes:
        out.append(f"맨 앞 상품은 상품명에 **{'·'.join(yes)}** 표기가 있어요.")
    if no:
        out.append(f"맨 앞 상품은 상품명만으로 **{'·'.join(no)}**인지 확인되지 않아요. 상세 페이지에서 확인해 주세요.")
    if (need := grams(state)) and (one := (explain.parse_weight(title) or {}).get("weight")):
        n = int(-(-need // one))
        kg = f"{need / 1000:g}kg" if need >= 1000 else f"{need:g}g"
        if n > 1:
            out.append(
                f"말씀하신 {kg}에 맞추려면 이 상품은 **{n}개**가 필요해요" + (f" ({price * n:,}원)." if price else ".")
            )
    conds = (state or {}).get("buy_conds") or {}
    known = card.get("free_shipping") or card.get("shipping_fee") is not None
    if conds.get("with_ship") and price and not known and (cap := consult.cap_of(conds)) and price <= cap:
        out.append(f"이 상품의 배송비는 몰라요. 배송비가 **{cap - price:,}원**을 넘으면 말씀하신 예산을 넘어요.")
    return " ".join(out)
