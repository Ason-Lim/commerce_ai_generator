"""손님이 어림으로 말한 보유량 — '종이컵 반'·'밥숟가락 하나'·'한 줌'·'절반쯤' (2026-12-16 사용자 요청·자료).

* 정확한 양을 재기 어렵다 → 집에 있는 도구·손으로 말해도 받는다. 기준은 data/approx_measures.csv (출처 칸 포함).
* 자료마다 값이 달라 **범위**(lo~hi)로 갖는다. 범위 전체가 필요량 이상이면 충분, 범위 전체가 모자라면 부족,
  걸쳐 있으면 '비슷함'(손님이 정한다). 모자란 양도 '약'으로만 말한다.
* 2026-12-17: 재료별 1큰술 무게 표(data/spoon_weights.csv)가 있으면 그 무게로 잇는다. 가루는 깎아서 뜬 숟가락만 — 컵은 담는 방식에 따라
  달라 g으로 바꾸지 않는다. 제조사마다 다를 수 있다는 자료의 안내대로 가루에는 ±10% 여유를 둔다.
* 표에 없는 부피와 무게는 액체(1mL≈1g, 사용자 자료 '1큰술 15cc=15g 액체 기준')·장류·마늘(1쪽 5g ≈ 다진 것 1작은술)만 잇는다. 가루·건더기는 재료마다 달라
  계산하지 않는다 — 그때는 '필요한 양의 절반쯤'으로 말할 수 있다.
* 레시피의 정확한 보유량 기록에는 쓰지 않는다 (어림을 정확한 값처럼 저장하지 않음).
"""

from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

from app.services.recipe_chat.gauge import _parse

PATH = Path(__file__).resolve().parents[3] / "data" / "approx_measures.csv"
WEIGHT_PATH = PATH.with_name("spoon_weights.csv")
HALF = "필요한 양의 절반쯤"
POWDER_SPOON_MAX_G = 60  # 이보다 많이 필요한 가루에는 숟가락 선택지를 내밀지 않는다

_LIQUID = re.compile(
    r"간장|액젓|식초|맛술|미림|청주|육수|^물$|우유|두유|생크림|식용유|기름|오일|올리브유|카놀라유|주스|소주|와인|굴소스|쯔유"
)
_PASTE = re.compile(r"고추장|된장|쌈장|춘장")
_POWDER = re.compile(r"소금|설탕|후추|후춧|가루|깨$|깨소금|조미료|다시다|미원|전분")
_DRIED = re.compile(r"멸치|건새우|마른|말린|건어물|북어|황태|미역|다시마")
_GREEN = re.compile(
    r"시금치|콩나물|숙주|부추|미나리|나물|쑥갓|깻잎|상추|파$|배추|버섯|고사리|봄동|냉이|청경채|무청|시래기"
)
_MEAT = re.compile(
    r"고기|한우|한돈|등심|안심|목살|삼겹|양지|사태|갈비|닭|오리|생선|문어|오징어|낙지|주꾸미|대구|고등어|동태|연어|갈치|새우"
)
_GARLIC = re.compile(r"마늘")
PASTE_G = (15, 20)  # 장류 1큰술 — 깎아서 15g, 봉긋하게 20g (사용자 정리)

_NUM = {
    "한": 1,
    "하나": 1,
    "두": 2,
    "둘": 2,
    "세": 3,
    "셋": 3,
    "서너": 3.5,
    "두세": 2.5,
    "한두": 1.5,
    "네": 4,
    "넷": 4,
    "다섯": 5,
    "여섯": 6,
    "일곱": 7,
    "여덟": 8,
    "아홉": 9,
    "열": 10,
    "반": 0.5,
}
_N = r"(?:\d+(?:\.\d+)?|서너|두세|한두|하나|한|둘|두|셋|세|넷|네|다섯|여섯|일곱|여덟|아홉|열|반)"
_COUNT_UNIT = r"개|대|마리|장|모|통|뿌리|알|봉지?|포기|병|캔|토막|쪽|톨"


def kind(name: str) -> str:
    n = re.sub(r"\(.*?\)|\s+", "", name or "")
    for k, rx in (
        ("마늘", _GARLIC),
        ("장류", _PASTE),
        ("가루", _POWDER),
        ("액체", _LIQUID),
        ("건어물", _DRIED),
        ("고기", _MEAT),
        ("채소", _GREEN),
    ):
        if rx.search(n):
            return k
    return "덩어리"


@lru_cache(maxsize=1)
def _rows() -> tuple[dict, ...]:
    with PATH.open(encoding="utf-8", newline="") as fh:
        return tuple(
            dict(r, lo=float(r["lo"]), hi=float(r["hi"]), rx=re.compile(r["words"])) for r in csv.DictReader(fh)
        )


@lru_cache(maxsize=1)
def _weights() -> tuple[tuple, ...]:
    with WEIGHT_PATH.open(encoding="utf-8", newline="") as fh:
        return tuple((re.compile(r["words"]), float(r["g_lo"]), float(r["g_hi"])) for r in csv.DictReader(fh))


def per_ml(name: str, spoon: bool) -> tuple[float, float] | None:
    """이 재료 1mL 의 무게(g) 범위 — 모르면 None. spoon: 숟가락으로 잰 양인가 (가루는 숟가락만)."""
    n = re.sub(r"\(.*?\)|\s+", "", name or "")
    k = kind(name)
    if not re.search(r"굵은|천일염|꽃소금", n):  # 알갱이가 굵으면 표의 소금과 무게가 다르다
        for rx, lo, hi in _weights():
            if rx.search(n):
                if k == "가루" or re.search(r"가루|파우더|분유|이스트|소다", n):
                    return (lo / 15 * 0.9, hi / 15 * 1.1) if spoon else None
                return lo / 15, hi / 15
    if k == "장류":
        return PASTE_G[0] / 15, PASTE_G[1] / 15
    return (1.0, 1.0) if k in ("액체", "마늘") else None


def _qty(text: str) -> float:
    """'반' .5 · '두' 2 · '하나 반' 1.5 · 없으면 1. '크게 한 줌'은 두 줌 (블로그 자료)."""
    nums = re.findall(_N, text)
    vals = [float(n) if n[0].isdigit() else _NUM[n] for n in nums]
    if not vals:
        return 1.0
    total = vals[0] + (0.5 if len(vals) > 1 and nums[-1] == "반" and vals[0] >= 1 else 0)
    return total * (2 if re.search(r"크게|듬뿍", text) else 1)


_LITTLE = re.compile(r"(?:아주\s*|진짜\s*|정말\s*)?(?:조금만?|쪼금|쪼끔|약간|좀)")
_SINO = "일이삼사오육칠팔구"
_MASS_VOL = {
    "g": ("g", 1),
    "그램": ("g", 1),
    "그람": ("g", 1),
    "kg": ("g", 1000),
    "킬로": ("g", 1000),
    "ml": ("mL", 1),
    "미리": ("mL", 1),
    "밀리": ("mL", 1),
    "밀리리터": ("mL", 1),
    "l": ("mL", 1000),
    "리터": ("mL", 1000),
}
_ABOUT = re.compile(
    rf"(?:한|약|대략)?\s*(?P<n>\d{{2,4}}(?:\s*[~-]\s*\d{{2,4}})?|[{_SINO}십백천](?:\s?[{_SINO}십백천])*)\s*(?P<u>그램|그람|밀리리터|밀리|미리|g|ml)?",
    re.IGNORECASE,
)


def _about(t: str, need: str | None) -> dict | None:
    """'한 이백쯤' → 약 200mL (단위는 레시피의 필요량에서) · '이삼백 그램' → 200~300g. 하나로 정한 '200g'은 정확한 기록이 받는다."""
    from app.services.recipe_chat.parsing import _said_number

    if not (m := _ABOUT.fullmatch(t)):
        return None
    said = re.sub(r"\s+", "", m["n"])
    if two := re.fullmatch(rf"([{_SINO}])([{_SINO}])([십백천])", said):  # 이삼백 = 200~300
        nums = [_said_number(two[1] + two[3]), _said_number(two[2] + two[3])]
        if nums[1] <= nums[0]:
            return None
    elif said[0].isdigit():
        nums = [int(x) for x in re.split(r"[~-]", said)]
    else:
        nums = [_said_number(said)]
    if not all(nums) or nums[0] < 10 or len(nums) == 1 and m["u"]:
        return None
    unit = (m["u"] or (got[1] if (got := _parse(need or "")) else "")).lower()
    if unit not in _MASS_VOL:
        return None
    unit = _MASS_VOL[unit][0]  # '한 이백'은 1L 가 필요해도 200mL 이다
    lo, hi = (min(nums), max(nums)) if len(nums) == 2 else (nums[0] * 0.9, nums[0] * 1.1)
    text = f"{lo}~{hi}{unit}" if len(nums) == 2 else f"약 {nums[0]}{unit}"
    return {"text": text, "key": "약", "n": float(nums[0]), "lo": float(lo), "hi": float(hi), "unit": unit}


def read(amount: str | None, name: str, need: str | None = None) -> dict | None:
    """'종이컵 반' → {'text','key','n','lo','hi','unit'} · 어림 표현이 아니면 None (정확한 g·mL 은 여기서 받지 않는다).
    '조금'은 견줄 수 없는 양으로 말 그대로 둔다 (2026-12-26)."""
    t = re.sub(r"\s*(?:정도|쯤|가량|만큼|크기)\s*", " ", (amount or "").strip()).strip()
    if not t or len(t) > 20:
        return None
    if _LITTLE.fullmatch(t):
        return {"text": "조금", "key": "조금", "n": 0.0}
    if got := _about(t, need):
        return got
    t = re.sub(rf"^한\s+(?={_N}\s*(?:{_COUNT_UNIT}))", "", t)  # '한 열 장쯤'의 '한'은 수가 아니라 어림
    if re.fullmatch(r"(?:필요한\s*양의\s*|딱\s*)?(?:절반|반)", t):
        return {"text": "필요한 양의 절반", "key": "절반", "n": 0.5}
    if re.search(r"\d\s*(?:g|kg|ml|l|cc|그램|킬로|리터|밀리)", t, re.IGNORECASE):
        return None
    k = kind(name)
    rows = [r for r in _rows() if not r["applies"] or r["applies"] == k]
    for r in sorted(
        rows, key=lambda r: (not r["applies"], r["key"] != "작은술", "큰" not in r["words"] and r["key"] == "작은술")
    ):  # 재료에 맞는 줄 먼저 · '작은 큰술'을 큰술로 읽지 않게
        if not (m := r["rx"].search(t)):
            continue
        rest = t[: m.start()] + " " + t[m.end() :]
        left = re.sub(rf"{_N}|크게|듬뿍|가득|약|한가득|깎아서|수북이?|스푼|컵|잔|번|개|으로|로|에|이|\s", "", rest)
        if left:
            return None
        n = _qty(rest)
        return {
            "text": " ".join(t.split()),
            "key": r["key"],
            "n": n,
            "lo": r["lo"] * n,
            "hi": r["hi"] * n,
            "unit": r["unit"],
        }
    if m := re.fullmatch(rf"({_N}(?:\s*반)?)\s*({_COUNT_UNIT})(?:\s*(반))?", t):
        n = _qty(f"{m[1]} {m[3] or ''}")
        return {"text": " ".join(t.split()), "key": f"수:{m[2]}", "n": n}
    return None


def _fmt(v: float, u: str) -> str:
    """모자란 양은 어림이라 둥글게 — 무게·부피는 100 이상 10 단위, 10 이상 5 단위. 숟가락·개수는 '반'까지."""
    if u in ("g", "mL"):
        step = 10 if v >= 100 else 5 if v >= 10 else 1
        return f"{max(step, round(v / step) * step):g}{u}"
    whole, half = divmod(max(1, int(v * 2 + 1e-6)), 2)
    return f"반 {u}" if not whole else f"{whole}{u}" + (" 반" if half else "")


def compare(ap: dict, name: str, need: str | None) -> tuple[str, str | None]:
    """('enough'|'short'|'near'|'unknown', 모자란 양 '약 200g')."""
    got = _parse(need or "")
    if not got:
        return "unknown", None
    n, unit = float(got[0]), got[1]
    if n <= 0:
        return "unknown", None
    u = {"ml": "mL", "ML": "mL", "cc": "mL", "T": "큰술", "t": "작은술"}.get(unit, unit)
    if u in ("kg", "L"):
        n, u = n * 1000, {"kg": "g", "L": "mL"}[u]
    if ap["key"] == "절반":
        return "short", f"약 {_fmt(n / 2, u)}"
    # 같은 말로 잰 것은 그대로 견준다 ('1큰술' 필요 ↔ 밥숟가락 하나)
    same_word = ap["key"] == u or ap["key"] == f"수:{u}" or (ap["key"] == "쪽" and u in ("쪽", "톨", "알"))
    if same_word:
        return ("enough", None) if ap["n"] >= n else ("short", f"약 {_fmt(n - ap['n'], u)}")
    if "lo" not in ap:
        return "unknown", None
    per = {"큰술": (15.0, "mL"), "작은술": (5.0, "mL"), "컵": (200.0, "mL"), "쪽": (5.0, "g"), "톨": (5.0, "g")}.get(u)
    want, base = (n * per[0], per[1]) if per else (n, u)
    lo, hi, have = ap["lo"], ap["hi"], ap["unit"]
    if have != base:
        spoon = ap["key"] in ("큰술", "작은술") or (have == "g" and u in ("큰술", "작은술"))
        if {have, base} != {"mL", "g"} or not (w := per_ml(name, spoon)):
            return "unknown", None
        lo, hi = (lo * w[0], hi * w[1]) if have == "mL" else (lo / w[1], hi / w[0])
    if lo >= want:
        return "enough", None
    if hi < want:
        miss = want - (lo + hi) / 2
        return "short", f"약 {_fmt(miss / per[0], u) if per else _fmt(miss, u)}"
    return "near", None


def options(name: str, need: str | None) -> list[str]:
    """양 입력 칸에 먼저 보일 어림 말 — 재료와 필요량 단위에 맞는 것만."""
    got = _parse(need or "")
    unit = got[1] if got else ""
    k = kind(name)
    if re.fullmatch(_COUNT_UNIT, unit) and unit not in ("쪽", "톨"):
        out = [f"반 {unit}", f"1{unit}", f"2{unit}"]
        return [o for o in out if not got or _qty(o) < float(got[0]) * 2][:3] or out[:1]
    if k == "마늘":
        out = ["1쪽", "3쪽", "5쪽"]
    elif k == "가루" and unit not in ("g", "kg", "컵"):
        out = ["한 꼬집", "티스푼 하나", "밥숟가락 하나"]
    elif k in ("액체", "장류", "가루") or unit in ("큰술", "작은술", "컵", "mL", "ml", "L"):
        out = ["티스푼 하나", "밥숟가락 하나", "종이컵 반", "종이컵 하나"]
    elif k in ("채소", "건어물"):
        out = ["한 줌", "두 줌"]
    elif k == "고기":
        out = ["손바닥 하나 크기", "손바닥 둘 크기"]
    else:
        out = ["주먹 하나 크기", "주먹 둘 크기"]
    if got:  # 이 재료의 필요량과 견줄 수 없는 말은 내밀지 않는다 (밀가루 g ↔ 종이컵)
        out = [o for o in out if (a := read(o, name)) and compare(a, name, need)[0] != "unknown"]
        if k == "가루" and unit in ("g", "kg") and float(got[0]) * (1000 if unit == "kg" else 1) > POWDER_SPOON_MAX_G:
            out = []
        out.append(HALF)
    return out


__all__ = ["HALF", "compare", "kind", "options", "read"]
