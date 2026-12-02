"""기념품 공고 사전 (2026-11-30, GPT 사전 설계 1·2·4·5·7절) — data/gift_lexicon.json.

상품 품목 사전(gift_keywords)과 일부러 나눈 축:
  ① 공고 수집어 · 기념품 신호 강도 · 분리할 문맥(인쇄 홍보물·행사 용역·기념시설·판매점 임대·결과 공고) · 부정 표현
  ② 행사·지급 목적 · 지급 대상
  ④ 계약·운영 방식 (구매·제작·계약 구조·수행·지급·배송·정산·운영 업무)
  ⑤ 수량 단위의 역할 — '상담원 2명'(인력)·'상품 800개'(상품 수량)·'배송 800건'(배송 건수)·'연간 6회'(횟수)를 서로 바꾸지 않는다
모두 낱말 규칙이다 (AI 판단 아님). 앱 설정을 읽지 않으므로 어디서나 가져다 쓸 수 있다.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).parent / "data" / "gift_lexicon.json"
GIFT_CORE = re.compile(r"기념품|판촉물|판촉용품|홍보물품|홍보용품|사은품|증정품|답례품|선물|굿즈|웰컴\s*키트|기념\s*키트|기념물품|상품권|"
                       r"복지\s*몰|폐쇄\s*몰|통합\s*구매|구매\s*대행")      # 관련 서비스(몰 운영·구매 대행)도 근거


@lru_cache(maxsize=1)
def lexicon() -> dict:
    return json.loads(PATH.read_text(encoding="utf-8"))


def _has(text: str, word: str) -> bool:
    return word in text


# ── ① 공고 수집어 ──────────────────────────────────────────────
def search_terms() -> list[str]:
    """나라장터 공고명 검색어. 공고명 검색은 부분일치라 다른 검색어를 품는 말('홍보 기념품' ⊃ '기념품')은 뺀다
    — 같은 공고를 두 번 부르지 않고 API 호출 수를 줄인다."""
    d = lexicon()
    words = [w for ws in d["notice_terms"].values() for w in ws] + list(d.get("notice_extra_search") or [])
    words = list(dict.fromkeys(words))
    # 띄어쓰기만 다른 말('선물세트'·'선물 세트')은 공고명에서 서로 다른 글자라 둘 다 둔다
    return [w for w in words if not any(o != w and o in w for o in words)]


def notice_terms_in(text: str) -> dict[str, list[str]]:
    t = text or ""
    return {k: [w for w in ws if _has(t, w)] for k, ws in lexicon()["notice_terms"].items() if any(_has(t, w) for w in ws)}


def gift_signal(title: str, text: str = "") -> dict:
    """기념품 구매 공고로 볼 근거의 세기. 본문에 '기념품'이 한 번 나온다고 기념품 구매 공고로 확정하지 않는다.
    strong = 공고명에 기념품·선물 계열 말 / medium = 본문에 2번 이상 / weak = 본문 1번 / none."""
    tt, bt = title or "", text or ""
    tm = GIFT_CORE.findall(tt)
    if tm:
        return {"level": "strong", "label": "공고명에 기념품·선물 말", "words": list(dict.fromkeys(tm))}
    bm = GIFT_CORE.findall(bt)
    if len(bm) >= 2:
        return {"level": "medium", "label": f"본문에 {len(bm)}번", "words": list(dict.fromkeys(bm))[:5]}
    if bm:
        return {"level": "weak", "label": "본문에 1번뿐 — 기념품 구매 공고인지 확인", "words": bm}
    return {"level": "none", "label": "기념품·선물 말 없음", "words": []}


def contexts(title: str, text: str = "") -> list[dict]:
    """제외하지 않고 나눠 보여 줄 문맥 [{label, note, word}]."""
    tt, bt = title or "", text or ""
    out = []
    for c in lexicon()["contexts"]:
        where = tt if c.get("where") == "title" else f"{tt}\n{bt}"
        m = re.search(c["rx"], where)
        if not m:
            continue
        if c.get("unless") and re.search(c["unless"], tt):
            continue                     # 공고명에 기념품 말이 같이 있으면 기념품 공고로 둔다
        if c.get("needs") and not re.search(c["needs"], bt if c.get("needs_where") == "text" else where):
            continue
        out.append({"label": c["label"], "note": c["note"], "word": m.group(0)})
    return out


def negatives(text: str) -> list[str]:
    """'공동수급 불허'·'샘플 불필요'·'분할납품 가능' 같은 허용·금지 표현을 그대로 (뒤집어 읽지 않게)."""
    rx = lexicon()["negatives"]["rx"]
    out = []
    for m in re.finditer(rx, text or ""):
        s = re.sub(r"\s+", " ", m.group(0)).strip()
        if s not in out:
            out.append(s)
    return out[:12]


# ── ② 행사·지급 목적 · 지급 대상 ─────────────────────────────────
def purposes(title: str, text: str = "") -> list[dict]:
    """[{purpose, word, where}] — 공고명에서 찾은 것이 먼저. '설'은 낱말 하나로만 찾지 않는다 ('설치·시설·설계' 제외)."""
    out, seen = [], set()
    for where, t in (("공고명", title or ""), ("본문", text or "")):
        for p, spec in lexicon()["purposes"].items():
            if p in seen:
                continue
            clean = t
            for bad in spec.get("not") or []:
                clean = clean.replace(bad, " ")
            hit = next((w for w in spec.get("words") or [] if w in clean), None)
            if not hit and spec.get("rx"):
                m = re.search(spec["rx"], clean)
                hit = m.group(0) if m else None
            if hit:
                seen.add(p)
                out.append({"purpose": p, "word": hit, "where": where})
    return out


def targets(title: str, text: str = "") -> list[dict]:
    out, seen = [], set()
    for where, t in (("공고명", title or ""), ("본문", text or "")):
        for k, ws in lexicon()["targets"].items():
            if k in seen:
                continue
            hit = next((w for w in ws if w in t), None)
            if hit:
                seen.add(k)
                out.append({"target": k, "word": hit, "where": where})
    return out


def methods(title: str, text: str = "") -> dict[str, list[str]]:
    """계약·운영 방식 (상품 품목과 별도 필드)."""
    t = f"{title or ''}\n{text or ''}"
    out = {}
    for k, ws in lexicon()["methods"].items():
        hit = [w for w in ws if w in t]
        if hit:
            out[k] = list(dict.fromkeys(hit))[:4]
    return out


# ── ⑤ 수량 단위의 역할 ──────────────────────────────────────────
NUM = r"(\d[\d,]*(?:\.\d+)?)"
ROLE_NAME = {"staff": "인력·위원", "recipients": "지급 인원", "people": "인원 (용도 확인)", "goods": "상품 수량",
             "deliveries": "배송 건수", "orders": "주문 건수", "cases": "건수", "times": "횟수", "places": "배송지·장소 수"}


def person_role(text: str, start: int, end: int) -> str:
    """'n명' 앞뒤 말로 역할: staff(상담원·평가위원 등 운영 인력) / recipients(지급 대상) / people(모름)."""
    d = lexicon()
    before = re.split(r"[.,;\n·]", text[max(0, start - 12):start])[-1]
    after = text[end:end + 10]
    if re.search(d["staff_words"], before) or re.search(r"^\s*(?:이상|이내)\s*(?:으로|의|을|를|배치|상주|구성|투입)", after):
        return "staff"
    if re.search(d["recipient_words"], text[max(0, start - 16):start]) or re.search(r"^\s*(?:분|에게|대상|내외)", after) or \
            re.search(r"^\s*(?:의\s*)?(?:" + d["recipient_words"] + ")", after):
        return "recipients"
    return "people"


def quantities(text: str, limit: int = 30) -> list[dict]:
    """[{n, unit, role, role_name, quote}] — 단위마다 역할을 따로 (서로 바꾸지 않는다). 금액(원)·날짜·%는 뺀다."""
    t = text or ""
    u = lexicon()["units"]
    rx = re.compile(NUM + r"\s*(" + "|".join(f"(?:{u[k]})" for k in ("places", "people", "goods", "cases", "times")) + r")"
                    r"(?:(?![가-힣A-Za-z])|(?=에게|씩|분|으로|로|와|과|까지|이상|이내|내외|규모|정도|이|을|를|의|은|는|가|중|내))")
    out = []
    for m in rx.finditer(t):
        raw, unit = m.group(1), re.sub(r"\s+", "", m.group(2))
        n = float(raw.replace(",", ""))
        n = int(n) if n.is_integer() else n
        before, after = t[max(0, m.start() - 14):m.start()], t[m.end():m.end() + 6]
        if unit == "매" and re.match(r"\s*(?:월|년|일|회|분기|주|해)", after):
            continue                                   # '매 월'(매월)·'매 분기'는 수량이 아니다
        if re.fullmatch(u["places"].replace("\\s*", ""), unit):
            role = "places"
        elif re.fullmatch(u["people"], unit):
            role = person_role(t, m.start(), m.end())
        elif unit == "건":
            role = "deliveries" if re.search(r"배송|발송|택배|배달", before + after) else "orders" if "주문" in before else "cases"
        elif re.fullmatch(u["times"], unit):
            role = "times"
        else:
            role = "goods"
        a, b = max(0, m.start() - 10), min(len(t), m.end() + 6)
        out.append({"n": n, "unit": unit, "role": role, "role_name": ROLE_NAME[role], "quote": t[a:b].replace("\n", " ").strip()})
        if len(out) >= limit:
            break
    return out


def summary(title: str, text: str = "") -> dict:
    """공고 한 건의 사전 판정 묶음 (화면·콘솔용)."""
    qs = quantities(f"{title or ''}\n{text or ''}")
    by: dict[str, list] = {}
    for q in qs:
        by.setdefault(q["role"], []).append(q)
    return {"gift_signal": gift_signal(title, text), "contexts": contexts(title, text),
            "purposes": purposes(title, text), "targets": targets(title, text), "methods": methods(title, text),
            "negatives": negatives(text), "quantities": {ROLE_NAME[k]: v[:4] for k, v in by.items()}}
