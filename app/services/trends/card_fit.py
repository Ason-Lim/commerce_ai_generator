"""홈 카드 큐레이션 — 이 식품이 이 주제에 어울리는가, 네 장이 서로 다른가 (2026-12-28 사용자 '주제 맞는 문장'·'큐레이션 측면').

무엇이 잘못됐나 (열네 달치 카드를 만들어 봄): 식품을 태그(과일·수산·요리…)로만 봐서 '퇴근하고 데우기만 하면 되는 미역',
'도시락 반찬으로 고춧가루', '과일선물세트 제철이 언제야?', '설 명절에 가족이 함께 먹을 한우선물세트', '총각김치 레시피'가 나왔다.
→ 식품이 '집에서 어떤 상태로 쓰이는가'(form)를 더 읽어 틀의 조건(card_plan.Tpl.kinds·avoid)으로 쓴다.

form 은 이름만 보고 정한다. 모르는 이름은 아무 form 도 붙이지 않는다 — 그러면 누구에게나 맞는 문장만 쓰인다.
표준 라이브러리만 쓴다 (scripts/update_trend_examples.py 가 맥의 시스템 파이썬으로 이 모듈을 읽는다).
"""

from __future__ import annotations

import csv
import datetime as dt
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PICKS = ROOT / "data" / "broad_picks.csv"

_GIFTSET = re.compile(r"세트$|선물|답례|기프트")
_HEALTH = re.compile(r"홍삼|산양삼|인삼|정관장|공진단|경옥고|침향|녹용|진액|영양제|유산균|비타민|오메가|콜라겐|프로틴")
_SEASONING = re.compile(
    r"가루|오일|올리브유|들기름|참기름|식용유|간장$|된장|고추장|쌈장|소금|식초|액젓|새우젓|설탕|소스|양념|육수|드레싱|레몬즙|버터$|잼$|시럽|꿀$|믹스$|^메주|(?:참치|멸치|까나리)액$"
)
# 끓이거나 데우면 한 끼가 되는 것 — '피자치즈'·'만두피'처럼 재료인 이름은 끝말로 거른다
_READY = re.compile(
    r"(?:국밥|곰탕|설렁탕|갈비탕|삼계탕|감자탕|매운탕|해물탕|어묵탕|알탕|추어탕|찌개|전골|나베|샤브샤브|순대국|순댓국|해장국|육개장|떡국|미역국|만둣국"
    r"|만두|떡볶이|족발|보쌈|피자|치킨|수제비|칼국수|우동|짬뽕|짜장면|라면|냉면|쌀국수|파스타|스파게티|잔치국수|콩국수|밀키트|볶음밥|덮밥|비빔밥|김밥"
    r"|핫도그|돈까스|돈가스|함박스테이크|떡갈비|너겟|감바스|순대|팥죽|호박죽|전복죽|죽$|김치전|감자전|파전|부침개|닭강정|닭갈비|제육|불고기|훈제오리|닭가슴살)$"
)
# 집에서도 흔히 만들고 밀키트로도 파는 요리 — '직접 만들까 밀키트로 살까?'를 물을 수 있는 것 (2026-12-28)
_MAKE_OR_KIT = re.compile(r"(?:찌개|전골|나베|샤브샤브|떡볶이|감바스|칼국수|수제비|파스타|스파게티|닭갈비|제육|제육볶음|매운탕|짬뽕|월남쌈|마라탕)$")
_SOUP = re.compile(r"국밥|[가-힣]탕$|찌개|전골|나베|샤브|국$|해장국|육개장|우동|칼국수|수제비|짬뽕|국수$|팥죽|죽$|^어묵$")
# 그대로 상에 올리는 완성 반찬 — 이것의 '레시피'나 '데워 먹기'는 묻지 않는다
_SIDE = re.compile(r"김치$|깍두기$|동치미$|젓$|젓갈$|명란|게장$|새우장$|장아찌|조림$|자반$|콩자반|진미채|볶음$|나물$|피클|올리브$")
_DRIED = re.compile(r"과메기|멸치|황태|북어|먹태|노가리|미역$|다시마|김$|해각포|쥐포|어포|오징어채|포$|채$|^건|말린|건조|시래기|^마른|굴비|코다리|가문어|^간고등어|자반고등어")
# 이미 회를 뜨거나 조리한 것 — '황가오리회 생물이랑 냉동 중에 뭘 살까?'라고 묻지 않는다 (2026-12-28 사이트 기록)
_PREPARED = re.compile(r"회$|초밥$|찜$|튀김$|구이$|무침$|강정$")
_EGG = re.compile(r"계란|달걀|메추리알|구운란|맥반석|훈제란")
_LUNCHBOX = re.compile(r"어묵|멸치|소시지|햄$|베이컨|계란|달걀|메추리알|만두|우엉|연근|김$|조림$|볶음$|콩자반|진미채|떡갈비|너겟|돈까스|돈가스|동그랑땡|닭가슴살|두부|불고기|제육")
_SPECIAL = re.compile(r"대게|홍게|킹크랩|랍스터|방어|전복|과메기|양갈비|LA갈비|한우|스테이크|장어|꽃게|참치회|연어|가리비|석화|감바스|훈제연어")
_DRINK = re.compile(r"차$|식혜|수정과|주스|음료|커피|에이드|라떼|두유$|우유$")
_FROZEN = re.compile(r"냉동|얼린|동결")
_GRAIN = re.compile(r"쌀$|현미|잡곡|보리$|귀리|오트밀|그래놀라|누룽지|떡국떡|가래떡|소면|국수면|콩$")
# 늘 사는 식품 — '처음 사 보는데'·'맛만 보게'가 어색하다
_COMMON = re.compile(
    r"^(?:햇|국산|국내산)?(?:사과|배|귤|감귤|단감|딸기|바나나|포도|수박|참외|복숭아|토마토|방울토마토|레몬|오렌지|양파|대파|쪽파|마늘|생강|감자|고구마|당근|무|배추|절임배추|양배추"
    r"|상추|시금치|콩나물|오이|애호박|버섯|표고버섯|팽이버섯|새송이버섯|두부|계란|달걀|우유|쌀|현미|김|미역|멸치|고등어|갈치|오징어|새우|굴|어묵|만두|라면|김치|배추김치|총각김치"
    r"|삼겹살|목살|닭고기|닭가슴살|소고기|돼지고기|고춧가루|소금|설탕|간장|된장|고추장|참기름|들기름|식용유|식빵|우동|떡국떡|떡볶이)\d*(?:kg|g|구|개)?$"
)
_NOT_COOK = ("giftset", "health", "seasoning", "side", "ready", "drink", "snack")   # 그 이름으로 '레시피'를 묻기 어려운 것


def forms(kw: str, tags: set[str] | frozenset = frozenset()) -> set[str]:
    """식품이 쓰이는 모습들. 선물 묶음·양념처럼 분명한 것이 먼저다 ('과일선물세트'는 과일이 아니라 선물)."""
    k = re.sub(r"\s+", "", kw or "")
    if _GIFTSET.search(k):
        return {"giftset"}
    out: set[str] = set()
    if _HEALTH.search(k) or "health" in tags:
        out.add("health")
    if _SEASONING.search(k) and "snack" not in tags and not _READY.search(k):
        out.add("seasoning")
    if _READY.search(k):
        out.add("ready")
    if _MAKE_OR_KIT.search(k):
        out.add("makekit")
    if not out:
        if _SIDE.search(k):
            out.add("side")
        elif _DRIED.search(k) and "snack" not in tags:
            out.add("dried")
        elif _DRINK.search(k):
            out.add("drink")
        elif _GRAIN.search(k):
            out.add("grain")
    if not out & {"seasoning", "health"}:
        if _LUNCHBOX.search(k) and not re.search(r"젓|게장|김치", k):
            out.add("lunchbox")
        if _SPECIAL.search(k) and not re.search(r"포$|채$|젓", k):
            out.add("special")
    if _PREPARED.search(k):
        out.add("prepared")
    if _EGG.search(k):
        out.add("egg")
    if _FROZEN.search(k):
        out.add("frozen")
    if _COMMON.match(k):
        out.add("common")
    return out


def cookable(kinds: frozenset | set) -> bool:
    """재료로 요리를 묻는 카드(오늘의 식탁)에 맞는가 — 고춧가루·새우젓·총각김치·선물세트는 아니다."""
    return not kinds & set(_NOT_COOK)


# ── 철 ─────────────────────────────────────────────────────────────────────
@lru_cache(maxsize=1)
def _months() -> tuple[tuple[re.Pattern, str, frozenset[int]], ...]:
    """출처가 적힌 달만 (농촌진흥청·해양수산부·한국농촌경제연구원 자료 — data/broad_picks.csv)."""
    out = {}
    try:
        with open(PICKS, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                if (r.get("months") or "").strip() and (r.get("source") or "").strip():
                    months = frozenset(int(m) for m in r["months"].split("|"))
                    out.setdefault(r["name"], set()).update(months)
    except (OSError, ValueError, KeyError):
        return ()
    rows = []
    for name, months in out.items():
        for word in re.split(r"[·|]", name):
            rows.append((re.compile(rf"(?:^|[가-힣]){re.escape(word)}\d*(?:kg|g|개|박스)?$"), word, frozenset(months)))
    return tuple(rows)


def in_season(kw: str, day: dt.date) -> bool | None:
    """그달에 나오는 식품인가 — 자료에 없으면 None (철이라고도, 아니라고도 하지 않는다)."""
    k = "감귤" if re.fullmatch(r"(?:조생|노지)?귤\d*(?:kg)?", kw or "") else (kw or "")
    if _FROZEN.search(k) or _GIFTSET.search(k):
        return None
    for pattern, word, months in _months():
        if pattern.search(k) and (len(word) > 1 or k.startswith(word)):   # '굴'은 '굴5kg'만 — '얼굴' 같은 말 방지
            return day.month in months
    return None


# ── 네 장의 구색 ───────────────────────────────────────────────────────────
def family(kw: str, kinds: frozenset | set) -> str:
    """상차림에서 같은 자리를 차지하는 묶음 — 네 장이 모두 국물이거나 모두 과일이지 않게."""
    if "giftset" in kinds or "health" in kinds:
        return "선물·건강"
    if _SOUP.search(kw or ""):
        return "국물"
    for kind, name in (("ready", "한 끼"), ("snack", "간식"), ("seasoning", "양념"), ("fruit", "과일"), ("side", "반찬"), ("dried", "반찬"),
                       ("seafood", "수산"), ("meat", "고기"), ("drink", "음료"), ("grain", "곡물"), ("cook", "채소")):  # fmt: skip
        if kind in kinds:
            return name
    return "기타"


def _phrases(row: dict) -> set[tuple[str, str]]:
    """문장에서 식품 이름을 뺀 두 낱말 묶음 — '처음 사 보는데'가 두 장에 나오는 것을 찾는다 ('추천해 줘'는 흔해서 뺀다)."""
    out = set()
    for text in (row.get("question"), row.get("title")):      # 화면에는 짧은 제목이, 대화에는 질문이 보인다
        words = re.sub(r"[?,!.]", " ", (text or "").replace(row.get("keyword") or "\0", " ")).split()
        out |= set(zip(words, words[1:]))
    return out - {("추천해", "줘"), ("요즘", "많이"), ("레시피랑", "살"), ("재료", "알려줘")}


def overlap(row: dict, shown: list[dict]) -> int:
    """이미 고른 카드와 겹치는 정도 — 같은 표현 4, 묶음(같은 자리의 음식) 2, 묻는 목적 1."""
    fam, mine = row.get("family"), _phrases(row)
    return (
        4 * any(mine & _phrases(s) for s in shown)
        + 2 * bool(fam and fam != "기타" and any(s.get("family") == fam for s in shown))
        + bool(row.get("purpose") and any(s.get("purpose") == row["purpose"] for s in shown))
    )
