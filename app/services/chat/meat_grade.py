"""고기 등급 질문 (2026-12-07 사용자 PDF·GPT 검토 — '위에 추천한 상품 고기 등급은? 추가로 1++ 9 등급 살치살 스테이크도').

예전에는 '추천한 상품'의 '한 상'을 한 상 차림으로, '추가로'를 재료 '추가'로 읽어 '추가국·추가전' 레시피를 만들었다.
이 모듈은 두 요청을 나눈다.
  1) 앞서 보여 준 상품의 등급 — 상품명 표기를 저장소의 고기 지식(app/services/food/knowledge/meat: 쇠고기 등급·부위·품종,
     양고기 연령, 염소 유형)으로 읽어 상품마다 적는다. **판매자 상품명 표기 기준** — 등급판정서를 확인한 것이 아니다.
  2) 추가로 찾을 상품 — 등급(1++ 등)·근내지방도(9)·부위(살치살)를 조건으로 남겨 찾고, 결과를
     조건 확인 / 근내지방도 미확인 / 9 보장 아님(7~9 범위) / 조건 다름 으로 나눈다.
* '1++ 9'는 별도 '9등급'이 아니라 육질등급 1++ 중 근내지방도 9 (1++ 는 근내지방도 7·8·9).
* 돼지고기는 registry_data/pork/grades.yaml (1+·1·2·등외, 1차 도체중·등지방두께 + 2차 외관·육질·결함, 낮은 쪽이 최종)로
  상품명 표기를 읽는다 — 2026-12-07 사용자 제공 한국축산물처리협회·미트밸리 자료.
"""

from __future__ import annotations

import re
from functools import lru_cache

# 앞서 보여 준 상품을 가리키는 말 + 등급을 묻는 말
_REF = re.compile(
    r"(?:위|앞|아까|방금|먼저|이전|지금)\s*(?:에|의|서)?\s*(?:추천|보여\s*준|보여준|본|나온|찾은|고른)?|"
    r"(?:추천|보여\s*준|보여준|찾아\s*준|골라\s*준)\S{0,2}\s*(?:상품|고기|거|것)|(?:이|그|저)\s*(?:상품|고기)들?"
)
_GRADE_WORD = re.compile(
    r"등급|마블링|근내\s*지방|넘버\s*[789]|(?<!\d)[789]\s*번|1\s*\+\s*\+|투\s*뿔|원\s*뿔|1\s*\+(?!\+)"
)
_ASK = re.compile(r"어떻게|뭐|무엇|몇|알려|궁금|확인|인가요|이에요|예요|야\?|\?")
_MORE = re.compile(r"(?:추가로|그리고|또|같이|함께|더불어)\s*(.+?(?:추천|보여|찾아|골라).*)$")

# 근내지방도 — '1++(9)'·'1++ 9'·'1++ No.9'·'넘버9'·'근내지방도 9'·'BMS 9' / 범위 '1++(7~9)'
_MARB = re.compile(
    r"1\s*\+\s*\+\s*[\(\[]?\s*(?:no\.?|넘버|#|근내지방도)?\s*([789])(?!\s*[~\-∼]|\d|\s*(?:g|kg|개|입|팩|인분))\s*(?:번|등급)?\s*[\)\]]?"
    r"|(?:넘버|no\.?|근내지방도|BMS)\s*([789])(?!\d)"
    r"|1\s*\+\s*\+\s*등급\s*[\(\[]\s*([789])\s*[\)\]]",   # 2026-12-17 사용자 PDF: '1++등급 (7)' 을 '표기 없음'으로 읽었다
    re.I,
)
_MARB_RANGE = re.compile(r"[\(\[]\s*([789])\s*[~\-∼]\s*([789])\s*[\)\]]")
_BEEF_WORD = re.compile(r"소고기|쇠고기|한우|육우|우육|와규|스테이크|등심|안심|갈비|채끝|살치살|부채살|토시살|안창살|차돌|양지|사태|우둔|"
                        r"꽃등심|립아이|티본|토마호크|beef", re.I)
# 2026-12-28: '훈제연어필레'의 필레를 소고기 안심으로 읽어 연어 비교 표에 부위 칸이 생겼다 — 생선은 소고기라고 적혀 있을 때만
_FISH_WORD = re.compile(r"연어|참치|방어|참돔|도미(?!노)|광어|우럭|농어|민어|가자미|고등어|삼치|갈치|대구살|대구\s*필[렛레]|명태|동태|황태")
_BEEF_SURE = re.compile(r"소고기|쇠고기|한우|육우|우육|와규|beef", re.I)
_GRADE_MARK = re.compile(r"등급|1\s*\+|투\s*뿔|원\s*뿔|넘버\s*[789]|prime|choice|select|프라임|초이스|셀렉트|A[345]\b|MB\s*\d|"
                         r"마블\s*스코어", re.I)
_PORK = re.compile(r"돼지|한돈|돈육|삼겹|목살|항정|가브리|앞다리살|뒷다리살|포크|이베리코")
_PORK_GRADE = re.compile(r"등외|1\s*\+\s*등급|(?<![\d+])1\s*\+(?!\s*\+)|(?<![\d+])([12])\s*등급")
_PORK_CUT = re.compile(r"오겹살|삼겹살|항정살|가브리살|갈매기살|등갈비|앞다리살|뒷다리살|목살|목심|등심|안심|갈비|사태")
_PORK_1PP = re.compile(r"1\s*\+\s*\+|투\s*뿔")
_LAMB = re.compile(r"양고기|양갈비|램|머튼|양\s*(?:어깨|다리|등심|목살)|숄더랙|프렌치랙")
_GOAT = re.compile(r"염소|흑염소|고트|산양")
_PROCESSED = re.compile(r"시즈닝|양념|직화|조리|훈제|떡갈비|함박|가공|밀키트|완제품")  # '소스 증정'은 곁들임이라 아님
_KR_GRADE_NAME = {"1++": "1++", "1+": "1+", "1": "1등급", "2": "2등급", "3": "3등급"}


@lru_cache(maxsize=1)
def _pork() -> dict:
    """registry_data/pork/grades.yaml — 국내 돼지도체 등급."""
    from pathlib import Path

    import yaml

    path = Path(__file__).resolve().parents[1] / "food" / "registry_data" / "pork" / "grades.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


_PORK_SHORT = {
    "1+": "돼지 등급 4단계(1+·1·2·등외) 중 최상위",
    "1등급": "4단계 중 두 번째",
    "2등급": "4단계 중 세 번째",
    "등외": "4단계 중 가장 아래",
}


def pork_grade_desc(grade: str) -> str:
    return _PORK_SHORT.get(grade, "")


def pork_note() -> str:
    d = _pork()["data"]
    p1 = d["KR_PORK_1P"]["first_grading_scalded"]
    p2 = d["KR_PORK_1"]["first_grading_scalded"]
    return (
        "국내 돼지고기 등급은 **1+·1·2·등외** 4단계예요 (쇠고기처럼 1++·근내지방도 번호는 없어요). "
        f"1차로 도체중·등지방두께를 봐요 — 탕박 기준 1+는 {p1['carcass_weight_kg'][0]}~{p1['carcass_weight_kg'][1]}kg·"
        f"{p1['backfat_mm'][0]}~{p1['backfat_mm'][1]}mm, 1등급은 {p2['carcass_weight_kg'][0]}~{p2['carcass_weight_kg'][1]}kg·"
        f"{p2['backfat_mm'][0]}~{p2['backfat_mm'][1]}mm 안. 2차로 외관·육질(마블링·육색 등)·결함을 보고, "
        "둘 중 낮은 쪽이 최종 등급이에요. 돼지고기는 매장 등급 표시가 의무가 아니라 상품명에 없는 경우가 많아요 — "
        "포장의 축산물 이력번호로 조회해 보세요."
    )


@lru_cache(maxsize=1)
def _parsers():
    from app.services.food.knowledge.meat.beef.parser import get_default_beef_parser
    from app.services.food.knowledge.meat.goat.parser import GoatParser
    from app.services.food.knowledge.meat.lamb.parser import LambParser

    return get_default_beef_parser(), LambParser(), GoatParser()


# 2026-12-17 운영 확인: '++1등급 꽃등심 … 투뿔'(거꾸로 쓴 1++)을 1등급으로 답했다. '1+1'(하나 더)은 건드리지 않는다
_REV_PP = re.compile(r"(?<![\d+])\+\s*\+\s*1(?![\d+])\s*(?=등급|[\s(\[]|$)")
_REV_P = re.compile(r"(?<![\d+])(?<!\d\s)\+\s*1\s*(?=등급)")


def _upright(text: str | None) -> str:
    """거꾸로 쓴 등급 표기를 바로 — '++1등급' → '1++등급', '+1등급' → '1+등급'."""
    return _REV_P.sub("1+", _REV_PP.sub("1++", text or ""))


def marbling(text: str) -> dict | None:
    """{'exact': '9'} · {'range': ('7','9')} · None."""
    t = _upright(text)
    if m := _MARB_RANGE.search(t):
        return {"range": (m.group(1), m.group(2))}
    if m := _MARB.search(t):
        return {"exact": m.group(1) or m.group(2) or m.group(3)}
    return None


def describe(title: str) -> dict:
    """상품명 표기 → {'kind','grade','grade_system','marbling','cut','breed','origin','age','goat_type','processed','notes'}."""
    t = _upright(title)
    out: dict = {
        "kind": None,
        "grade": None,
        "grade_system": None,
        "marbling": marbling(t),
        "cut": None,
        "breed": None,
        "origin": None,
        "age": None,
        "goat_type": None,
        "processed": bool(_PROCESSED.search(t)),
        "notes": [],
    }
    beef, lamb, goat = _parsers()
    if re.search(r"한돈", t) and re.search(r"한우|소고기|쇠고기", t):
        out.update(kind="섞음", processed=True)
        out["notes"].append("돼지고기와 소고기를 섞은 상품이에요")
        return out
    if _GOAT.search(t):
        r = goat.parse(t)
        out.update(kind="염소", cut=r.cut, breed=r.breed, goat_type=r.goat_type)
    elif _LAMB.search(t):
        r = lamb.parse(t)
        out.update(kind="양", cut=r.cut, breed=r.breed, age=r.age)
    elif _PORK.search(t):
        out["kind"] = "돼지"
        if c := _PORK_CUT.search(t):
            out["cut"] = {"목심": "목살"}.get(c.group(0), c.group(0))
        if _PORK_1PP.search(t):
            out["notes"].append("돼지고기에는 1++ 등급이 없어요 (1+가 최상위) — 판매자 표기를 확인해 주세요")
        elif m := _PORK_GRADE.search(t):
            g = "등외" if m.group(0) == "등외" else "1+" if "+" in m.group(0) else f"{m.group(1) or '1'}등급"
            out.update(grade=g, grade_system="돼지 도체등급(국내)")
            if desc := pork_grade_desc(g):
                out["notes"].append(desc)
    else:
        r = beef.parse(t)
        # 2026-12-07 GPT 검토: 딸기 '…500g 1kg 2kg' 를 소고기 '2등급'으로 읽어 비교 표에 원육·2등급이 나왔다 —
        # 고기 낱말(또는 부위·품종)이 있을 때만 소고기로, 등급은 등급 표기(○등급·1+·투뿔·Prime 등)가 있을 때만
        fish = _FISH_WORD.search(t) and not _BEEF_SURE.search(t)
        if not fish and (r.cut or r.breed or _BEEF_WORD.search(t)):
            out.update(kind="소", cut=r.cut, breed=r.breed, origin=(r.metadata or {}).get("country_code"))
            if r.grade_match and _GRADE_MARK.search(t):
                g = r.grade_match.grade
                out["grade"] = (
                    _KR_GRADE_NAME.get(g.canonical_grade, g.canonical_grade)
                    if g.country_code == "KR"
                    else g.canonical_grade
                )
                out["grade_system"] = {
                    "KR": "국내 육질등급",
                    "US": "미국 USDA 등급",
                    "AU": "호주 등급",
                    "JP": "일본 등급",
                }.get(g.country_code, g.system)
    return out


def grade_line(i: int, title: str) -> str:
    """앞서 보여 준 상품 한 줄 — 상품명 표기만, 없는 것은 '표기 없음'."""
    d = describe(title)
    head = f"{_circled(i)} {title[:40]}"
    bits = []
    if d["grade"]:
        g = f"상품명에 **{d['grade']}** 표기"
        if d["grade_system"] and d["grade_system"] != "국내 육질등급":
            g += (
                f" ({d['grade_system']} — 국내 등급과 같은 기준이 아니에요)"
                if d["kind"] == "소"
                else f" ({d['grade_system']})"
            )
        bits.append(g)
        if d["grade"] == "1++":
            m = d["marbling"]
            bits.append(
                f"근내지방도 **{m['exact']}** 표기"
                if m and m.get("exact")
                else f"근내지방도 {m['range'][0]}~{m['range'][1]} 범위 표기 — 어느 번호인지는 미확인"
                if m
                else "근내지방도(7·8·9) 표기 없음"
            )
    else:
        bits.append("등급 표기 없음")
    if d["kind"] == "양" and d["age"]:
        bits.append(f"연령 분류 {d['age']} 표기")
    if d["kind"] == "염소" and d["goat_type"]:
        bits.append(f"{d['goat_type']} 표기")
    if d["cut"]:
        bits.append(f"부위 {d['cut']}")
    bits += d["notes"]
    if d["processed"]:
        bits.append("양념·조리된 상품이라 원료육 등급과 따로 봐야 해요")
    return f"- {head} — " + " · ".join(bits)


def _circled(i: int) -> str:
    return chr(0x2460 + i - 1) if 1 <= i <= 20 else f"{i}."


GRADE_NOTE = (
    "상품명에 적힌 표기만 읽었어요 (판매자 표기 · 저희가 등급판정서를 확인하지 않았어요). 실제 등급은 상품 상세의 "
    "등급판정 내용이나 축산물 이력번호로 확인해 주세요."
)
MARB_NOTE = "국내 쇠고기 1++ 등급은 근내지방도 7·8·9로 나뉘어요. '1++ 9'는 그중 근내지방도 9를 뜻해요 (따로 '9등급'이 있는 것은 아니에요)."


def parse(text: str, has_items: bool) -> dict | None:
    """{'previous': bool, 'more': {...}|None, 'explain_marbling': bool} 또는 None (평소 경로)."""
    t = " ".join((text or "").split())
    if not t or not _GRADE_WORD.search(t):
        return None
    # '9번이 확인된 상품만 보여줘' — 앞서 보여 준 상품 중 상품명에 근내지방도 9가 적힌 것만
    if (
        has_items
        and re.search(r"(?:[789]\s*번|넘버\s*[789]|근내지방도\s*[789]|1\s*\+\s*\+\s*\(?\s*[789])", t)
        and re.search(r"확인된|적힌|표기된|만\s*(?:보여|골라|추려|남겨)", t)
    ):
        n = re.search(r"([789])", re.sub(r"1\s*\+\s*\+", "", t))
        return {
            "previous": False,
            "more": None,
            "explain_marbling": False,
            "filter": {"grade": "1++", "marbling": n.group(1) if n else "9", "cut": None},
        }
    # '1++면 전부 9번이야?' · '넘버9가 뭐야' — 근내지방도 설명만
    if (
        re.search(r"1\s*\+\s*\+|투\s*뿔", t)
        and re.search(r"[789]\s*번|넘버|근내|마블링\s*[789]|9\s*(?:등급|번)", t)
        and _ASK.search(t)
        and not re.search(r"추천|보여|찾아|골라", t)
    ):
        return {"previous": False, "more": None, "explain_marbling": True}
    previous = bool(has_items and _REF.search(t) and _ASK.search(t) and re.search(r"등급|마블링|근내", t))
    more = None
    m = _MORE.search(t)
    rest = m.group(1) if m else (t if not previous else None)
    if rest:
        want = request_conditions(rest)
        if want and (want["grade"] or want["marbling"]) and (want["cut"] or want["kind"]):
            more = want
    if not previous and not (more and more["marbling"]):
        return None  # 근내지방도까지 묻는 새 검색이 아니면 평소 쇼핑 경로가 맡는다
    return {"previous": previous, "more": more, "explain_marbling": bool(more and more["marbling"])}


def request_conditions(text: str) -> dict | None:
    """'1++ 9 등급 살치살 스테이크 고기도 추천해 주세요' → {'grade':'1++','marbling':'9','cut':'살치살','breed':None,'kind':'소','query':...}."""
    t = text or ""
    d = describe(t)
    m = marbling(t)
    if not m and (mm := re.search(r"1\s*\+\s*\+\s*([789])(?!\d)", t)):
        m = {"exact": mm.group(1)}
    grade = d["grade"]
    if not (grade or m or d["cut"]):
        return None
    if m and not grade:
        grade = "1++"
    words = [
        w
        for w in (
            d["breed"] if d["breed"] == "한우" else None,
            grade if d["kind"] in (None, "소") else None,
            d["cut"] or ("소고기" if d["kind"] in (None, "소") else None),
        )
        if w
    ]
    if d["kind"] == "돼지":
        words = [w for w in ("한돈" if re.search(r"한돈|국내산", t) else "돼지고기", grade, d["cut"]) if w]
        if d["cut"]:
            words = [w for w in words if w != "돼지고기"]
    if re.search(r"스테이크", t) and d["cut"]:
        words.append("스테이크")
    return {
        "grade": grade,
        "marbling": (m or {}).get("exact"),
        "cut": d["cut"],
        "breed": d["breed"],
        "kind": d["kind"] or "소",
        "query": " ".join(words),
    }


def check(title: str, want: dict) -> str:
    """'ok' 조건 확인 · 'unknown' 근내지방도 미확인 · 'range' 9 보장 아님 · 'no' 조건 다름."""
    d = describe(title)
    if want.get("cut") and d["cut"] and d["cut"] != want["cut"]:
        return "no"
    if want.get("grade") and d["grade"] != want["grade"]:
        return "no" if d["grade"] else "unknown"
    if want.get("cut") and not d["cut"]:
        return "unknown"
    if want.get("marbling"):
        m = d["marbling"]
        if not m:
            return "unknown"
        if m.get("exact"):
            return "ok" if m["exact"] == want["marbling"] else "no"
        return "range"
    return "ok"


STATUS = {
    "ok": "조건 확인",
    "unknown": "일부 미확인",
    "range": "근내지방도 범위 표기(번호 보장 아님)",
    "no": "조건 다름",
}


def condition_summary(items: list[dict], want: dict, picked: set | None = None) -> str | None:
    """상품 목록(번호·제목) → 조건별로 나눈 안내 한 덩어리. picked: 추천 자리에 든 번호 (없으면 따지지 않음)."""
    if not items:
        return None
    groups: dict[str, list[str]] = {k: [] for k in STATUS}
    for it in items:
        groups[check(it.get("title") or "", want)].append(_circled(int(it.get("rank") or 0)) if it.get("rank") else "·")
    cond = " · ".join(
        x
        for x in (
            f"{want['grade']}" if want.get("grade") else "",
            f"근내지방도 {want['marbling']}" if want.get("marbling") else "",
            want.get("cut") or "",
        )
        if x
    )
    lines = [f"**말씀하신 조건({cond})과 상품명 표기 맞춰 보기**"]
    for k, label in STATUS.items():
        if groups[k]:
            lines.append(f"- {label}: {' '.join(groups[k])}")
    oks = [it for it in items if check(it.get("title") or "", want) == "ok"]
    if picked is not None and oks and not any(int(it.get("rank") or 0) in picked for it in oks):
        lines.append("- 조건이 확인된 상품은 예산·추천 기준에서 밀려 아래 접어 둔 목록에 있어요 — 가격을 확인해 보세요.")
    if not groups["ok"]:
        lines.append(
            "- 상품명에 조건이 모두 적힌 상품은 찾지 못했어요. 근내지방도 표기가 없는 상품은 판매처 상세의 등급판정 내용을 확인해 주세요."
        )
    return "\n".join(lines)
