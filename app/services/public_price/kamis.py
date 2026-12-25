"""KAMIS(농산물유통정보) 일일 시세 — 상품 카드의 '공공 시세 참고' 근거 (2026-11-02).

원칙
* 근거로 보여 주기만 한다. 순위·역할 선택(explain.choose)에는 쓰지 않는다 — choose 가 끝난 뒤 붙인다.
* 단위를 맞출 수 있을 때만 비교한다 (중량 g, 용량 ml, 계란 '구'). 개수·포기·마리 단위는 상품 중량과 견줄 수 없어 쓰지 않는다.
* 가공품(주스·즙·말랭이·과자 등)은 원물 시세와 견주지 않는다.
* 소매 시세를 먼저 쓰고, 소매가 개수 단위뿐이면 도매 시세를 '도매'로 밝혀 참고로 보여 준다.
* 시세는 하루 한 번 받아 data/kamis/daily_YYYY-MM-DD.json 에 둔다. 받지 못하면 근거를 붙이지 않는다 (추정하지 않음).

환경 변수: KAMIS_API_KEY, KAMIS_CERT_ID (신청 아이디), KAMIS_REFERENCE=0 이면 끔, KAMIS_CACHE_DIR(선택)
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import re
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from statistics import median

log = logging.getLogger(__name__)

API_URL = "https://www.kamis.or.kr/service/price/xml.do"
KST = dt.timezone(dt.timedelta(hours=9))
SOURCE = "KAMIS"
_ROOT = Path(__file__).resolve().parents[3]  # app/services/public_price/kamis.py → 저장소 루트
_lock = threading.Lock()
_mem: dict = {"day": None, "entries": None, "failed_at": 0.0}
RETRY_AFTER_FAIL_S = 3600

# ── 시세 받기·보관 ─────────────────────────────────────────
def cache_dir() -> Path:
    return Path(os.getenv("KAMIS_CACHE_DIR") or (_ROOT / "data" / "kamis"))


def enabled() -> bool:
    return (os.getenv("KAMIS_REFERENCE") or "1").strip() != "0"


def fetch_daily(timeout: float = 10.0) -> dict | None:
    key = (os.getenv("KAMIS_API_KEY") or "").strip()
    cid = (os.getenv("KAMIS_CERT_ID") or "").strip()
    if not key or not cid:
        return None
    q = urllib.parse.urlencode({"action": "dailySalesList", "p_cert_key": key, "p_cert_id": cid,
                                "p_returntype": "json"})
    with urllib.request.urlopen(f"{API_URL}?{q}", timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8", "replace"))
    if str(data.get("error_code")) != "000" or not data.get("price"):
        raise ValueError(f"KAMIS error_code={data.get('error_code')}")
    return data


def save_daily(data: dict, day: str | None = None) -> Path:
    day = day or dt.datetime.now(KST).date().isoformat()
    d = cache_dir()
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"daily_{day}.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def _latest_file() -> Path | None:
    files = sorted(cache_dir().glob("daily_*.json"))
    return files[-1] if files else None


def entries(allow_fetch: bool = True) -> list[dict]:
    """오늘 받은 시세(없으면 한 번 받아 보고, 실패하면 가장 최근 보관본)."""
    today = dt.datetime.now(KST).date().isoformat()
    with _lock:
        if _mem["day"] == today and _mem["entries"] is not None:
            return _mem["entries"]
        path = cache_dir() / f"daily_{today}.json"
        if not path.exists() and allow_fetch and time.time() - _mem["failed_at"] > RETRY_AFTER_FAIL_S:
            try:
                data = fetch_daily()
                if data:
                    path = save_daily(data, today)
            except Exception as e:  # noqa: BLE001 — 시세가 없으면 근거를 붙이지 않을 뿐
                _mem["failed_at"] = time.time()
                log.warning("KAMIS fetch failed: %s", e)
        if not path.exists():
            path = _latest_file()
        data = json.loads(path.read_text(encoding="utf-8")) if path else {}
        out = parse(data)
        _mem.update(day=today, entries=out, all=parse(data, keep_counts=True))
        return out


def all_entries(allow_fetch: bool = False) -> list[dict]:
    """entries() 와 같은 날 시세 — 개수 단위(사과 10개·고등어 1마리) 소매까지 (2026-12-03 시세 요약)."""
    entries(allow_fetch=allow_fetch)
    return _mem.get("all") or []


# ── 시세 정리 ─────────────────────────────────────────────
_UNIT = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(kg|g|L|ml|구)\s*$", re.I)


def unit_amount(unit: str) -> tuple[float, str] | None:
    """'10kg' → (10000, 'g'), '1L' → (1000, 'ml'), '30구' → (30, '구').  개·포기·마리 등은 None."""
    m = _UNIT.match(unit or "")
    if not m:
        return None
    n, u = float(m.group(1)), m.group(2).lower()
    return {"kg": (n * 1000, "g"), "g": (n, "g"), "l": (n * 1000, "ml"), "ml": (n, "ml"), "구": (n, "구")}[u]


def _int(v) -> int | None:
    try:
        return int(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def parse(data: dict, *, keep_counts: bool = False) -> list[dict]:
    """keep_counts: '10개'·'1마리' 같은 개수 단위도 남긴다 (amount·measure None) — 시세 요약의 소매 흐름용."""
    out = []
    for it in data.get("price") or []:
        name = it.get("productName") or it.get("item_name") or ""
        item, _, kind = name.partition("/")
        price = _int(it.get("dpr1"))
        amount = unit_amount(it.get("unit") or "")
        if not price or (not amount and not keep_counts):
            continue
        amount = amount or (None, None)
        out.append({"cls": "소매" if it.get("product_cls_code") == "01" else "도매", "item": item.strip(),
                    "kind": kind.strip(), "unit": it.get("unit"), "price": price, "amount": amount[0],
                    "measure": amount[1], "day": it.get("lastest_day") or "", "category": it.get("category_name"),
                    # 2026-12-02: 시세 요약용 — 1일 전·1개월 전·1년 전 (없으면 None)
                    "prev_day": _int(it.get("dpr2")), "month_ago": _int(it.get("dpr3")),
                    "year_ago": _int(it.get("dpr4"))})
    return out


# ── 상품명 → 시세 품목 ─────────────────────────────────────
_PROCESSED = re.compile(r"주스|즙|잼|칩|말랭이|건조|분말|(?<!고춧)가루|과자|쿠키|스낵|소스|통조림|캔|젤리|음료|식초|"
                        r"청\b|절임|장아찌|떡|국수|면\b|빵|케이크|아이스|시럽|티백|차\b|양념|가공|훈제|햄|소시지|육포|"
                        r"스테이크|볶음(?!용)|조림|구이용\s*양념|밀키트|도시락")
# (시세 품목, 상품명에서 찾는 말) — 한 글자 품목은 오인이 많아 단어로만 찾는다
_ALIASES: list[tuple[str, re.Pattern]] = [
    ("방울토마토", re.compile(r"방울\s*토마토|대추\s*토마토|스테비아\s*토마토")),
    ("토마토", re.compile(r"(?<!방울)(?<!대추)토마토")),
    ("사과", re.compile(r"사과")),
    ("배", re.compile(r"(?:^|[\s\]\)])(?:나주|신고|햇)?배(?:\s|$|\d)|신고배|나주배")),
    ("포도", re.compile(r"포도|샤인\s*머스[캣켓]|캠벨")),
    ("감귤", re.compile(r"감귤|귤(?!즙)|한라봉")),
    ("단감", re.compile(r"단감|부유\s*감")),
    ("바나나", re.compile(r"바나나")),
    ("블루베리", re.compile(r"블루베리")),
    ("키위", re.compile(r"키위|참다래")),
    ("쌀", re.compile(r"(?:^|[\s\]\)])(?:햅|백미|현미)?쌀(?!국수|과자|떡|가루)|백미")),
    ("찹쌀", re.compile(r"찹쌀(?!떡|가루)")),
    ("현미", re.compile(r"현미(?!유|차|가루)")),
    ("고구마", re.compile(r"고구마")),
    ("감자", re.compile(r"감자(?!칩|탕|전분)")),
    ("양파", re.compile(r"양파")),
    ("당근", re.compile(r"당근")),
    ("깐마늘(국산)", re.compile(r"깐\s*마늘|다진\s*마늘")),
    ("생강", re.compile(r"생강")),
    ("고춧가루", re.compile(r"고춧가루|고추가루")),
    ("참깨", re.compile(r"참깨")),
    ("땅콩", re.compile(r"땅콩")),
    ("콩", re.compile(r"(?:^|\s)(?:백태|흰콩|메주콩|서리태|콩)(?:\s|$|\d)")),
    ("팥", re.compile(r"(?:^|\s)(?:국산\s*)?팥(?:\s|$|\d)")),
    ("시금치", re.compile(r"시금치")),
    ("느타리버섯", re.compile(r"느타리")),
    ("새송이버섯", re.compile(r"새송이")),
    ("팽이버섯", re.compile(r"팽이")),
    ("소", re.compile(r"한우|소고기|쇠고기")),
    ("수입 소고기", re.compile(r"(?:미국산|호주산|수입).*(?:소고기|갈비|갈비살)|(?:소고기|갈비살).*(?:미국산|호주산|수입)")),
    ("돼지", re.compile(r"삼겹살|목살|목심|앞다리|돼지\s*갈비|돼지고기|한돈")),
    ("수입 돼지고기", re.compile(r"(?:수입|스페인|칠레|캐나다|멕시코).*삼겹|삼겹.*(?:수입|스페인|칠레|캐나다|멕시코)")),
    ("닭", re.compile(r"생닭|통닭|닭고기|백숙용|닭\s*\d+\s*호|육계")),
    ("계란", re.compile(r"계란|달걀|특란|왕란")),
    ("우유", re.compile(r"흰\s*우유|우유(?!\s*식빵)")),
    ("고등어필렛", re.compile(r"고등어\s*필렛|순살\s*고등어")),
    ("굴", re.compile(r"(?:^|\s)(?:생굴|굴|석화)(?:\s|$|\d)")),
    ("바지락", re.compile(r"바지락")),
    ("홍합", re.compile(r"홍합")),
    ("꼬막", re.compile(r"꼬막")),
    ("꽃게", re.compile(r"꽃게")),
    ("가리비", re.compile(r"가리비")),
    ("마른멸치", re.compile(r"멸치(?!액젓|육수)")),
    ("새우젓", re.compile(r"새우젓")),
    ("멸치액젓", re.compile(r"멸치\s*액젓")),
    ("천일염", re.compile(r"천일염")),
    ("마른미역", re.compile(r"미역(?!국)")),
    ("건다시마", re.compile(r"다시마")),
    ("낙지", re.compile(r"낙지")),
]
_KIND_SYNONYM = {"후지": ("후지", "부사"), "샤인머스켓": ("샤인머스켓", "샤인머스캣", "샤인 머스캣"), "목심": ("목심", "목살"), "1++등급": ("1++", "투뿔", "1++등급"),
                 "1+등급": ("1+등급", "1+ 등급", "원뿔"), "1등급": ("1등급",)}
_BEEF_CUTS = ("안심", "등심", "설도", "양지", "갈비")


# 2026-12-26 실제 답: '호주산 양고기 통갈비 램 플랩'을 수입 소고기 갈비 시세와 '45% 낮아요'로 견줬다. KAMIS 에 양고기 시세는 없다
_LAMB = re.compile(r"양고기|(?<![가-힣])(?:어린\s*)?양\s*(?:(?:통|고급|숄더|프렌치)?\s*갈비|꼬치|마호크)|(?<![가-힣])램(?![가-힣])|램\s*(?:갈비|랙|찹|플랩)|머튼|"
                   r"숄더\s*[랙렉]|프렌치\s*[랙렉]|\blamb\b", re.I)


def _item_of(title: str) -> str | None:
    hits = [name for name, rx in _ALIASES if rx.search(title)]
    if not hits:
        return None
    # 더 구체적인 품목 우선 (수입 소고기 > 소, 방울토마토 > 토마토, 고등어필렛, 멸치액젓 …)
    for specific, general in (("수입 소고기", "소"), ("수입 돼지고기", "돼지"), ("방울토마토", "토마토"),
                              ("찹쌀", "쌀"), ("현미", "쌀"), ("멸치액젓", "마른멸치"), ("새우젓", "마른멸치")):
        if specific in hits and general in hits:
            hits.remove(general)
    return hits[0] if len(hits) == 1 else None          # 여러 품목이 섞인 상품(세트)은 견주지 않는다


def _base(kind: str) -> str:
    """품종·부위 이름만 ('XL30구(일반란)' → 'XL', '10kg(햅쌀)' → '') — 포장 단위·괄호 표기는 뺀다."""
    return re.sub(r"\d+(?:\.\d+)?\s*(?:kg|g|구)|\(.*?\)", "", kind).strip()


def _base_score(kind: str, title: str) -> int:
    flat = re.sub(r"\s+", "", title)
    base = _base(kind)
    return max((2 * len(w) for w in _KIND_SYNONYM.get(base, (base,)) if w and re.sub(r"\s+", "", w) in flat), default=0)


def _kind_score(kind: str, title: str) -> int:
    """품종·부위 이름이 상품명에 있으면 점수 (긴 이름일수록 높게: '갈비살' > '갈비'), 괄호 안 표기·포장 단위는 +1."""
    score = 0
    flat = re.sub(r"\s+", "", title)
    base = re.sub(r"\(.*?\)", "", kind).strip()
    for word in _KIND_SYNONYM.get(base, (base,)):
        if word and re.sub(r"\s+", "", word) in flat:
            score = max(score, 2 * len(word))
    for tag in re.findall(r"\(([^)]*)\)", kind):
        for word in _KIND_SYNONYM.get(tag, (tag,)):
            if word and word in title:
                score += 1
                break
    for size in re.findall(r"\d+\s*(?:kg|g|구)", kind):
        if re.sub(r"\s+", "", size) in flat:
            score += 1
    return score


def _amount_of(card: dict, measure: str) -> float | None:
    title = card.get("title") or ""
    if measure == "g":
        return card.get("weight_g")
    if measure == "ml":
        m = re.findall(r"(\d+(?:\.\d+)?)\s*(ml|mL|ML|L|리터)\b", title)
        if not m:
            return None
        n, u = m[-1]
        ml = float(n) * (1 if u.lower() == "ml" else 1000)
        k = re.search(r"[x×*]\s*(\d+)\s*(?:개|팩|입)?|(\d+)\s*(?:개입|팩|입)", title)
        return ml * int(k.group(1) or k.group(2)) if k else ml
    if measure == "구":
        m = re.search(r"(\d+)\s*(?:구|알)", title)
        return float(m.group(1)) if m else None
    return None


# 껍데기째 파는 굴 — KAMIS 굴 시세(깐 굴 무게)와 같은 기준이 아니다 ('하프쉘'·'석화'·'각굴'·'5kg(12-15미)'처럼 개수로 파는 굴)
_SHELL_ON = re.compile(r"하프\s*쉘|half\s*shell|껍데기|껍질\s*째|껍질째|각굴|석화|통굴|피굴|\d+\s*[-~]\s*\d+\s*미|\d+\s*미\b", re.I)


def reference(card: dict, rows: list[dict] | None = None) -> dict | None:
    """카드 하나에 견줄 시세 (없으면 None)."""
    title = card.get("title") or ""
    price = card.get("price")
    if card.get("price_compare_blocked"):       # p47: UCP 등 가격 비교 금지 카드는 상품명 수량으로 시세와 견주지 않는다
        return None
    if not title or not price or _PROCESSED.search(title):
        return None
    item = _item_of(title)
    if not item or _LAMB.search(title):
        return None
    if item == "굴" and _SHELL_ON.search(title):
        return None            # 2026-12-10 사용자 PDF(삼배체굴 하프쉘): 껍데기째 무게를 깐 굴 시세와 견주지 않는다
    rows = entries() if rows is None else rows
    same = [r for r in rows if r["item"] == item]
    if item == "소":
        cut = next((c for c in _BEEF_CUTS if c in title), None)
        if not cut:
            return None
        same = [r for r in same if r["kind"].startswith(cut)]
    for cls in ("소매", "도매"):
        cands = [r for r in same if r["cls"] == cls and _amount_of(card, r["measure"])]
        if not cands:
            continue
        bases = {_base(r["kind"]) for r in cands}
        if len(bases) > 1:                               # 품종·부위가 여럿이면 상품명에 그 이름이 있을 때만 견준다
            named = [r for r in cands if _base_score(r["kind"], title) > 0]
            if not named:
                continue                                 # 모르는 품종·부위 시세를 섞지 않는다 ('척아이롤' ≠ 갈비·갈비살)
            top = max(_base_score(r["kind"], title) for r in named)
            cands = [r for r in named if _base_score(r["kind"], title) == top]
        best = max(_kind_score(r["kind"], title) for r in cands)
        cands = [r for r in cands if _kind_score(r["kind"], title) == best]
        r0 = cands[0]
        step = 100 if r0["measure"] in ("g", "ml") else 1
        ref = median(r["price"] / r["amount"] * step for r in cands)
        own = price / _amount_of(card, r0["measure"]) * step
        ratio = own / ref if ref else 0
        if not 0.25 <= ratio <= 4:                       # 너무 동떨어지면 다른 물건으로 보고 쓰지 않는다
            return None
        kinds = sorted({r["kind"] for r in cands})
        if len(kinds) > 1 and len({_base(k) for k in kinds}) == 1:
            kinds = [_base(kinds[0]) + "(등급·산지 평균)"]
        # 2026-12-09 사용자 PDF('감홍 사과'): '홍로감홍부사'처럼 품종이 여럿 적힌 상품을 상품명의 '부사'만 보고 후지 시세와
        #   '102% 높아요'로 견줬다 — 품종이 여럿 적혔으면 같은 품종이라 볼 수 없어 할인율을 쓰지 않는다
        try:
            from app.services.chat import variety_names

            mixed = bool(variety_names.mixed(title, item))
        except Exception:  # noqa: BLE001
            mixed = False
        return {"cls": cls, "item": item, "kinds": kinds, "measure": r0["measure"], "step": step,
                "ref": round(ref), "own": round(own), "pct": round((ratio - 1) * 100), "day": r0["day"],
                "graded": best > 0 and not mixed}
    return None


def _per(step: int, measure: str) -> str:
    return {"g": "100g당", "ml": "100ml당", "구": "1구당"}[measure] if step else ""


# 2026-12-08 GPT 검토(단감 2차): 카드마다 긴 설명을 되풀이하지 말고 답 머리에 한 번 — '도매가는 소매가보다 낮게 나와요' 같은
#   단정은 빼고 거래 단계·조건이 다르다고만 밝힌다. 대화 카드(compact)는 값만, 이 안내는 대화 답에 한 번 붙는다.
UNGRADED_NOTE = ("공공 시세(KAMIS)는 품종·등급·크기와 거래 단계(도매·소매)·조건이 이 상품들과 같다고 확인되지 않아, "
                 "할인율로 견주지 않고 값만 나란히 적었어요.")


def line(ref: dict, compact: bool = False) -> str:
    day = ref["day"][5:].replace("-", "/") if ref.get("day") else ""
    what = ref["item"] + (f" {ref['kinds'][0]}" if len(ref["kinds"]) == 1 and ref["kinds"][0] else "")
    per = _per(ref["step"], ref["measure"])
    if not ref["graded"]:
        # 2026-12-08 GPT 검토(단감): 품종·등급·크기·거래 조건이 같다고 확인되지 않았는데 '58% 낮아요'라고 하면 같은 품질이 크게
        # 싸다고 읽힌다 — 값만 나란히 두고 할인율은 쓰지 않는다
        base = f"참고 KAMIS {ref['cls']} 시세({day}, {what}) {per} {ref['ref']:,}원 · 이 상품 {per} {ref['own']:,}원"
        if compact:
            return base
        return base + " — 품종·등급·크기와 거래 단계·조건이 같다고 확인되지 않아 할인율로 견주지 않았어요"
    if abs(ref["pct"]) < 3:
        cmp = "비슷해요"
    else:
        cmp = f"{abs(ref['pct'])}% {'높아요' if ref['pct'] > 0 else '낮아요'}"
    text = f"KAMIS {ref['cls']} 시세({day}, {what}) {per} {ref['ref']:,}원 · 이 상품 {per} {ref['own']:,}원으로 {cmp}"
    if ref["cls"] == "도매":
        # 2026-11-21: 도매 비교에도 품종·등급 차이를 밝힌다 (못난이 소과를 일반 후지 시세와 견줘 '21% 낮아요'로 보이던 문제)
        text += (" (도매 시세 — 거래 단계가 달라 참고용)" if ref["graded"]
                 else " (도매 시세 — 거래 단계와 품종·등급이 달라 참고용)")
    elif not ref["graded"]:
        text += " (품종·등급이 달라 참고용)"
    return text


def annotate(cards: list[dict], rows: list[dict] | None = None, compact: bool = False) -> None:
    """choose 가 고른 카드에 시세 참고 한 줄을 덧붙인다 (순위·역할은 그대로).
    compact: 대화 답 — 조건이 다른 시세는 카드에 값만, 설명은 UNGRADED_NOTE 로 답에 한 번."""
    if not enabled():
        return
    try:
        rows = entries() if rows is None else rows
    except Exception as e:  # noqa: BLE001
        log.warning("KAMIS reference unavailable: %s", e)
        return
    if not rows:
        return
    for c in cards:
        ref = reference(c, rows)
        if not ref:
            continue
        c["market_ref"] = ref
        why = [w for w in (c.get("why") or []) if w.get("basis") != "public"]
        c["why"] = why + [{"text": line(ref, compact), "basis": "public"}]


# ── 검색어 시세 요약 (2026-12-02) ─────────────────────────
# 오늘 파일의 품목 시세 — public_price.market.summary 가 맨 먼저 쓴다 (없으면 시세 이력·수산물 시세).
MAX_SUMMARY_KINDS = 3


def summary(keyword: str, rows: list[dict] | None = None) -> dict | None:
    """검색어 하나의 공공 시세 — 소매와 도매를 함께 (2026-12-03 사용자: 소매가 어떻게 변하는지도).
    소매는 개수 단위(사과 10개)도 쓴다 — 오르내림은 단위와 상관없이 견줄 수 있다.
    소매·도매가 다 있으면 같은 품종 한 줄씩, 한쪽만 있으면 그쪽 최대 MAX_SUMMARY_KINDS 줄. 품목을 모르면 None."""
    kw = (keyword or "").strip()
    if not kw or _PROCESSED.search(kw):
        return None
    item = _item_of(kw)
    if not item:
        return None
    rows = all_entries() if rows is None else rows
    same = [r for r in rows if r["item"] == item]
    if not same:
        return None
    top = max(_kind_score(r["kind"], kw) for r in same)
    if top > 0:                                       # 검색어에 품종·부위·냉동 같은 말이 있으면 그 시세만
        same = [r for r in same if _kind_score(r["kind"], kw) == top]
    retail = [r for r in same if r["cls"] == "소매"]
    whole = [r for r in same if r["cls"] == "도매" and r["amount"]]

    def price_key(r):
        return -(r["price"] / r["amount"]) if r["amount"] else -r["price"]

    if retail and whole:
        both = [r for r in retail if any(_base(w["kind"]) == _base(r["kind"]) for w in whole)]
        r1 = sorted(both or retail, key=price_key)[0]
        w1 = next((w for w in whole if _base(w["kind"]) == _base(r1["kind"])), sorted(whole, key=price_key)[0])
        picked = [r1, w1]
    else:
        picked = sorted(retail or whole, key=price_key)[:MAX_SUMMARY_KINDS]
    if not picked:
        return None
    return {"item": item, "cls": picked[0]["cls"], "day": max(r["day"] for r in picked), "rows": picked}
