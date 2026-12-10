"""축산물 이력번호 조회 (2026-12-10 사용자 요청) — 고객이 이력·묶음번호를 넣고 물으면 공공 이력 기록으로 답한다.

처리 순서: 번호 찾기(형식 확인) → 기록 조회(축종별 필요한 옵션만, 하루 캐시) → 개인 정보 빼고 정리 → 질문 초점대로 답.
* 원칙: 기록을 옮길 뿐 품질·안전을 보증하지 않는다 · 농장 경영자·소유주·사업자번호·농장번호는 보여 주지 않고
  사육지는 시·군·구까지만 · '횡성산이야?'는 '기록상 마지막 사육지'로 답하고 지역 이름 표시(횡성한우 등) 자격은 판단하지 않는다 ·
  조회가 안 되면(인증 전·장애) 그렇다고 말하고 축산물이력제 누리집을 안내한다 (고객 메시지에 'API'라는 말을 쓰지 않음).
* 데이터: data/livestock_trace.yaml (질문 경우·번호 형식·숨길 항목·안내 문구).
"""

from __future__ import annotations

import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

URL = "http://data.ekape.or.kr/openapi-data/service/user/animalTrace/traceNoSearch"
PATH = Path(__file__).resolve().parents[3] / "data" / "livestock_trace.yaml"
KEY_ENVS = ("MTRACE_SERVICE_KEY", "DATA_GO_KR_SERVICE_KEY", "KAT_REALTIME_API_KEY")  # 공공데이터포털 인증키(계정 하나)
_TTL = 24 * 3600


@lru_cache(maxsize=1)
def conf() -> dict:
    import yaml

    try:
        return yaml.safe_load(PATH.read_text(encoding="utf-8")) or {}
    except OSError:
        return {}


# ── 번호 찾기 ──────────────────────────────────────────────────────────────────
_LOT = re.compile(r"(?<![A-Za-z0-9])[Ll]\s*-?\s*((?:\d[\s-]?){13}\d)(?!\d)")
_NUM = re.compile(r"(?<!\d)((?:\d[\s-]?){11,14}\d)(?!\d)")
_EGG = re.compile(r"(?<![A-Za-z0-9])(\d{4}\s?[A-Za-z0-9]{5}\s?[1-4])(?![A-Za-z0-9])")
_CTX = re.compile(
    r"이력|묶음|계란|달걀|난각|한우|육우|소고기|쇠고기|돼지|한돈|고기|축산|등급|도축|사육|농장|정육|포장지|라벨"
)
_NOT = re.compile(r"주문|송장|운송장|배송|택배|전화|연락|계좌|카드|쿠폰|회원|사업자")
_ASK = re.compile(r"이력\s*(?:번호|정보|조회|확인)|묶음\s*번호|축산물\s*이력")


@dataclass
class Number:
    no: str  # 정리한 번호 (L+14 · 12자리)
    kind: str  # 묶음 · 소 · 돼지 · 닭 · 오리 · 계란 · 모름
    note: str = ""


def find_number(text: str | None, *, expecting: bool = False) -> Number | None:
    """이력·묶음번호 — 번호만 보냈거나(앞 턴에서 번호를 물었거나) 고기·이력 이야기와 함께일 때만
    ('주문번호 123456789012'·전화번호를 이력번호로 보지 않는다)."""
    t = text or ""
    rest = re.sub(r"[Ll]?[\d\s-]{11,}", "", t).strip(" ?.!~")
    if _NOT.search(t) and not re.search(r"이력|묶음", t):
        return None
    if not (expecting or len(rest) <= 3 or _CTX.search(t) or re.search(r"\?|야|어\s*$|돼|뭐|어디|언제|맞|산이", rest)):
        return None
    if m := _LOT.search(t):
        return Number("L" + re.sub(r"\D", "", m[1]), "묶음")
    for m in _NUM.finditer(t):
        digits = re.sub(r"\D", "", m[1])
        if len(digits) == 15 and digits.startswith("410"):  # 소 개체번호(국가코드 410 + 12자리)
            digits = digits[3:]
        if len(digits) == 12:
            return Number(digits, conf().get("first_digit", {}).get(digits[0], "모름"))
        if re.search(r"이력|번호", t):
            return Number(digits, "형식 오류", f"{len(digits)}자리")
    if _EGG.search(t) and re.search(r"계란|달걀|난각|껍데기", t):
        return Number(re.sub(r"\s", "", _EGG.search(t)[1]), "계란 껍데기")
    return None


def asks_trace(text: str | None) -> bool:
    """번호 없이 '이력번호로 조회해 줘' · '한우 이력 확인하고 싶어'."""
    return bool(_ASK.search(text or ""))


# ── 기록 조회 ──────────────────────────────────────────────────────────────────
class TraceUnavailable(Exception):
    """조회할 수 없음 (인증키 없음·미승인·연결 실패) — 고객에게는 '지금은 불러올 수 없어요'."""


def service_key(env=None) -> str:
    src = os.environ if env is None else env
    for k in KEY_ENVS:
        if v := (src.get(k) or "").strip().strip('"').strip("'"):
            return v
    return ""


def _items(xml: bytes | str) -> list[dict]:
    root = ET.fromstring(xml)
    auth = root.findtext(".//returnAuthMsg")
    code = (root.findtext(".//resultCode") or "").strip()
    msg = (root.findtext(".//resultMsg") or "").strip()
    if auth or (code and code not in ("00", "0", "000")):
        if code in ("03",) or "NODATA" in (msg + (auth or "")).upper() or "데이터 없" in msg:
            return []
        raise TraceUnavailable(auth or f"{code} {msg}")
    out = []
    for it in root.iter("item"):
        out.append({c.tag: (c.text or "").strip() for c in it if (c.text or "").strip()})
    return out


_CACHE: dict[tuple[str, int], tuple[float, list[dict]]] = {}


def _call(no: str, option: int, *, fetch=None, env=None) -> list[dict]:
    from app.services import public_usage

    if (hit := _CACHE.get((no, option))) and time.time() - hit[0] < _TTL:
        if fetch is None:
            public_usage.record("mtrace", "cache_hit")
        return hit[1]
    if fetch is None:
        key = service_key(env)
        if not key:
            raise TraceUnavailable("인증키 없음")
        if public_usage.over_limit("mtrace"):  # 하루 한도에 닿았으면 부르지 않음 (거절될 호출)
            raise TraceUnavailable("하루 한도")
        public_usage.record("mtrace", "call")
        import requests

        q = (
            "serviceKey="
            + urllib.parse.quote(key, safe="")
            + "&"
            + urllib.parse.urlencode({"traceNo": no, "optionNo": option})
        )
        try:
            r = requests.get(f"{URL}?{q}", timeout=8, headers={"User-Agent": "trendguide/1"})
        except Exception as e:  # noqa: BLE001
            public_usage.record("mtrace", "failure")
            raise TraceUnavailable(type(e).__name__) from e
        if r.status_code != 200:
            public_usage.record("mtrace", "failure")
            raise TraceUnavailable(f"HTTP {r.status_code}")
        body = r.content
    else:
        body = fetch(no, option)
    try:
        rows = _items(body)
    except (ET.ParseError, TraceUnavailable) as e:
        if fetch is None:
            public_usage.record("mtrace", "failure")
        if isinstance(e, TraceUnavailable):
            raise
        raise TraceUnavailable("응답 형식") from e
    rows = [
        {k: v for k, v in r.items() if k not in set(conf().get("private_fields") or [])} for r in rows
    ]  # 받자마자 뺀다
    _CACHE[(no, option)] = (time.time(), rows)
    return rows


def _addr(a: str | None) -> str | None:
    if not a:
        return None
    parts = a.split()
    return " ".join(parts[: int(conf().get("address_depth") or 2)]) or None


def _ymd(s: str | None) -> str | None:
    d = re.sub(r"\D", "", s or "")
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}" if len(d) >= 8 else (s or None)


@dataclass
class Record:
    no: str
    kind: str  # 소 · 돼지 · 닭 · 오리 · 묶음
    found: bool = True
    breed: str | None = None  # 한우 · 육우 · 젖소 (소)
    sex: str | None = None
    birth: str | None = None
    farms: list[tuple[str, str | None, str | None]] = field(default_factory=list)  # (신고 구분, 날짜, 시·군·구)
    last_farm: str | None = None
    butchery: str | None = None  # 도축일
    butchery_place: str | None = None  # 도축장 (업체 이름 — 공개 기록)
    inspect: str | None = None  # 도축검사·위생검사 결과
    grade: str | None = None
    marbling: str | None = None
    weight: str | None = None
    process: str | None = None  # 포장처리일
    process_place: str | None = None
    nation: str | None = None  # 수입 국가 (수입 소)
    import_months: str | None = None
    vaccine: str | None = None
    brucella: str | None = None
    members: list[str] = field(default_factory=list)  # 묶음 구성 이력번호
    member_records: list["Record"] = field(default_factory=list)


def _first(rows: list[dict], *keys: str) -> str | None:
    for r in rows:
        for k in keys:
            if r.get(k):
                return r[k]
    return None


def lookup(num: Number, *, safety: bool = False, fetch=None, env=None) -> Record:
    """번호 → 정리된 기록. 조회 불가면 TraceUnavailable."""
    o = conf().get("options") or {}
    kind = num.kind if num.kind in ("소", "돼지", "닭", "오리", "묶음") else "소"
    if kind == "묶음":
        base = _call(num.no, 8, fetch=fetch, env=env)
        comp = _call(num.no, 9, fetch=fetch, env=env)
        if not base and not comp:
            return Record(num.no, "묶음", found=False)
        # 묶음 구성(9)에 개체마다 종류·사육지·도축·등급이 함께 온다 (2026-12-10 실제 응답 확인) — 개체별로 다시 부르지 않음
        by: dict[str, list[dict]] = {}
        for r in comp:
            m = r.get("histNo") or r.get("cattleNo") or r.get("pigNo")
            if m:
                m = m[3:] if len(m) == 15 and m.startswith("410") else m
                by.setdefault(m, []).append(r)
        subs = []
        for m, rs in by.items():
            sk = "돼지" if "PIG" in (_first(rs, "traceNoType") or "") or m.startswith("1") else "소"
            subs.append(
                Record(
                    m,
                    sk,
                    breed=_first(rs, "lsTypeNm"),
                    last_farm=_addr(_first(rs, "farmAddr")),
                    butchery=_ymd(_first(rs, "butcheryYmd")),
                    butchery_place=_first(rs, "butcheryPlaceNm"),
                    grade=_first(rs, "gradeNm"),
                )
            )
        return Record(
            num.no,
            "묶음",
            members=list(by),
            member_records=subs,
            process=_ymd(_first(base, "processYmd") or _first(comp, "processYmd")),
            process_place=_first(base, "processPlaceNm") or _first(comp, "processPlaceNm"),
        )
    rows = {op: _call(num.no, op, fetch=fetch, env=env) for op in (o.get(kind) or [1, 3, 4])}
    if safety and kind == "소":
        rows |= {op: _call(num.no, op, fetch=fetch, env=env) for op in o.get("소_안전") or []}
    if not any(rows.values()):
        return Record(num.no, kind, found=False)
    allr = [r for rs in rows.values() for r in rs]
    tn = (_first(allr, "traceNoType") or "").upper()  # 'CATTLE|CATTLE_NO' · 'PIG|PIG_NO'
    if "PIG" in tn or "돼지" in tn:
        kind = "돼지"
    elif "CATTLE" in tn or "소" in tn:
        kind = "소"
    farms = [
        (r.get("regType") or "", _ymd(r.get("regYmd")), _addr(r.get("farmAddr")))
        for r in rows.get(2, [])
        if r.get("farmAddr")
    ]
    farms.sort(key=lambda x: x[1] or "")
    last = (farms[-1][2] if farms else None) or _addr(_first(rows.get(1, []), "farmAddr"))
    return Record(
        num.no,
        kind,
        breed=_first(allr, "lsTypeNm"),
        sex=_first(allr, "sexNm"),
        birth=_ymd(_first(allr, "birthYmd")),
        farms=farms,
        last_farm=last,
        butchery=_ymd(_first(rows.get(3, []), "butcheryYmd", "rceptDt")),
        butchery_place=_first(rows.get(3, []), "butcheryPlaceNm", "abattNm"),
        inspect={"Y": "합격", "N": "불합격"}.get(
            v := _first(rows.get(3, []), "inspectPassYn", "psexmYn") or "", v or None
        ),
        grade=_first(rows.get(3, []), "gradeNm"),
        marbling=_first(rows.get(3, []), "insfat"),
        weight=_first(rows.get(3, []), "weight")
        if kind == "소"
        else None,  # 돼지 응답의 중량은 단위가 불분명 — 쓰지 않음
        process=_ymd(_first(rows.get(4, []), "processYmd")),
        process_place=_first(rows.get(4, []), "processPlaceNm"),
        nation=_first(allr, "nationNm"),
        import_months=_first(allr, "monthDiff"),
        vaccine=(
            f"{_first(rows.get(5, []), 'vaccineorder').rstrip('차')}차 ({_ymd(_first(rows.get(5, []), 'injectionYmd'))})"
            if _first(rows.get(5, []), "vaccineorder")
            else None
        ),
        brucella=(
            f"{_ymd(_first(rows.get(7, []), 'inspectDt'))} · {_first(rows.get(7, []), 'inspectDesc', 'inspectYn') or ''}".strip(
                " ·"
            )
            if rows.get(7)
            else None
        ),
    )


def summary(rec: Record) -> dict:
    """대화 상태에 남길 요약 (개인 정보 없음) — 이어지는 질문('등급은?')에 다시 조회하지 않고 답한다."""
    from dataclasses import asdict

    d = asdict(rec)
    d["member_records"] = [asdict(m) for m in rec.member_records]
    return d


def from_summary(d: dict) -> Record:
    d = dict(d)
    subs = [from_summary(m) for m in d.pop("member_records", []) or []]
    d["farms"] = [tuple(f) for f in d.get("farms") or []]
    return Record(**d, member_records=subs)


# ── 답 ─────────────────────────────────────────────────────────────────────────
def intents(text: str | None) -> set[str]:
    return {k for k, pat in (conf().get("intents") or {}).items() if re.search(pat, text or "")}


def _months(a: str | None, b: str | None) -> int | None:
    try:
        y1, m1 = int(a[:4]), int(a[5:7])
        y2, m2 = int(b[:4]), int(b[5:7])
    except TypeError, ValueError:
        return None
    return (y2 - y1) * 12 + (m2 - m1)


def _region_line(rec: Record, text: str) -> str | None:
    from app.services.region import engine

    ms = [m for m in engine.find(text) if m.places]
    if not ms:
        return None
    m = ms[0]
    if not rec.last_farm:
        return f"기록에 사육지가 없어 {m.word}에서 기른 것인지 확인할 수 없어요."
    words = {w for p in m.places for w in engine.accept_words(p, m.word)}
    ok = any(w in rec.last_farm for w in words)
    if ok:
        return (
            f"네, 기록상 마지막 사육지가 **{rec.last_farm}**{'이에요' if _bat(rec.last_farm) else '예요'} — {m.word}에서 기른 {rec.kind}로 기록돼 있어요. "
            f"다만 '{m.word}' 같은 지역 이름 표시(지리적 표시·지역 상표)를 쓸 수 있는지는 이 기록만으로 판단하지 않아요."
        )
    return (
        f"아니요, 기록상 마지막 사육지는 **{rec.last_farm}**{'이에요' if _bat(rec.last_farm) else '예요'} — "
        f"{m.word}{'이' if _bat(m.word) else '가'} 아니에요."
    )


def _bat(w: str) -> bool:
    c = ord((w or " ")[-1]) - 0xAC00
    return 0 <= c < 11172 and c % 28 != 0


def _grade(g: str) -> str:
    m = re.fullmatch(r"(1\+\+|1\+|1|2|3)(?:\((\d)\))?", g.strip())
    return f"**{m[1]}등급**" + (f"(근내지방도 {m[2]})" if m[2] else "") if m else f"등급 **{g}**"


def _detail_lines(rec: Record, focus: set[str], text: str) -> list[str]:
    lines = []
    show_all = not focus or focus <= {"lot"}
    if rec.kind == "소" and ("kind" in focus or show_all):
        if rec.breed:
            yes = "한우" in rec.breed
            q = re.search(r"한우", text) and "kind" in focus
            lines.append(
                (("네, " if yes else "아니요, ") if q else "")
                + f"**{rec.breed}**"
                + (f"({rec.sex})" if rec.sex else "")
                + ("으로" if _bat(rec.breed) and not rec.breed.endswith("ㄹ") else "로")
                + " 기록돼 있어요."
            )
        elif "kind" in focus:
            lines.append("기록에 소의 종류가 없어요.")
    if "region" in focus and (rl := _region_line(rec, text)):
        lines.append(rl)
    elif show_all or "region" in focus:
        if rec.last_farm:
            moves = [f for f in rec.farms if f[2]]
            lines.append(
                f"사육지: **{rec.last_farm}**"
                + (f" (기록된 이동 {len(moves)}건 — 마지막 곳 기준)" if len(moves) > 1 else "")
            )
    if "import" in focus or (show_all and rec.nation):
        if rec.nation:
            lines.append(
                f"수입국 **{rec.nation}**으로 기록된 개체예요"
                + (f" (수입 후 {rec.import_months}개월)" if rec.import_months else "")
                + " — 원산지 표시는 판매처 표시를 함께 확인해 주세요."
            )
        elif "import" in focus:
            lines.append("수입 기록이 없는 국내 이력 개체예요.")
    if "dates" in focus or show_all:
        bits = []
        if rec.birth:
            bits.append(f"출생 {rec.birth}")
        if rec.butchery:
            age = _months(rec.birth, rec.butchery)
            bits.append(f"도축 {rec.butchery}" + (f" ({age}개월령)" if age else ""))
        if rec.process:
            bits.append(f"포장 {rec.process}")
        if bits:
            lines.append(" · ".join(bits))
        elif "dates" in focus:
            lines.append("기록에 날짜가 없어요.")
        if "dates" in focus and re.search(r"신선|오래", text):
            lines.append("도축·포장일은 기록이고, 지금 신선한지는 포장지의 소비기한과 보관 상태로 확인해 주세요.")
    if "grade" in focus or show_all:
        if rec.grade:
            lines.append(
                _grade(rec.grade)
                + (f" · 근내지방도 {rec.marbling}" if rec.marbling and "근내지방도" not in _grade(rec.grade) else "")
                + (f" · 도체중 {rec.weight}kg" if rec.weight else "")
            )
        elif "grade" in focus:
            lines.append("기록에 등급이 없어요 (등급판정을 받지 않았거나 아직 반영되지 않았을 수 있어요).")
    if "safety" in focus:
        bits = [
            x
            for x in (
                f"도축검사 {rec.inspect}" if rec.inspect else None,
                f"구제역 백신 {rec.vaccine}" if rec.vaccine else None,
                f"브루셀라 검사 {rec.brucella}" if rec.brucella else None,
            )
            if x
        ]
        lines.append(("기록된 검사: " + " · ".join(bits)) if bits else "기록에 검사 항목이 없어요.")
        lines.append("검사 기록이 있다는 뜻이고, 지금 상품의 안전·품질을 보증하는 건 아니에요.")
    if show_all and rec.butchery_place:
        lines.append(f"도축장: {rec.butchery_place}" + (f" · 포장: {rec.process_place}" if rec.process_place else ""))
    return lines


def answer(rec: Record, text: str) -> str:
    c = conf().get("messages") or {}
    if not rec.found:
        return c.get("not_found", "")
    focus = intents(text)
    if rec.kind == "묶음":
        head = f"**묶음번호 {rec.no}** — 여러 개체의 고기를 함께 포장할 때 쓰는 번호예요."
        lines = [head]
        if rec.members:
            lines.append(
                f"이 묶음에는 **{len(rec.members)}개 개체**의 고기가 들어 있어요"
                + (f" (포장 {rec.process})" if rec.process else "")
                + "."
            )
        for sub in rec.member_records:
            sl = _detail_lines(sub, focus - {"lot"}, text)
            lines.append(f"- {sub.no}: " + " / ".join(x.replace("**", "") for x in sl[:4]))
        if len(rec.members) > len(rec.member_records):
            lines.append(
                f"나머지 {len(rec.members) - len(rec.member_records)}개 개체는 번호로 따로 물어봐 주세요: "
                + ", ".join(rec.members[len(rec.member_records) :][:5])
            )
        if "region" in focus and rec.member_records:
            okl = [_region_line(s, text) or "" for s in rec.member_records]
            if okl and all(x.startswith("네") for x in okl):
                lines.append("조회한 개체는 모두 말씀하신 지역에서 기른 것으로 기록돼 있어요.")
            elif any(x.startswith("아니요") for x in okl):
                lines.append(
                    "조회한 개체 중 말씀하신 지역이 아닌 곳에서 기른 것이 있어요 — 묶음 전체를 그 지역산으로 볼 수 없어요."
                )
        lines.append(c.get("record_only", ""))
        return "\n".join(lines)
    head = f"**{rec.kind} 이력번호 {rec.no}** 기록이에요."
    tail = [] if "safety" in focus else [c.get("record_only", "")]  # 검사 질문에는 같은 말을 이미 했다
    return "\n".join([head, *[f"- {x}" for x in _detail_lines(rec, focus, text)], *tail])


def chips(rec: Record, text: str) -> list[str]:
    if not rec.found:
        return []
    focus = intents(text)
    out = []
    if "grade" not in focus and rec.grade:
        out.append("등급은 어떻게 돼?")
    if "safety" not in focus and rec.kind == "소":
        out.append("검사 기록도 알려줘")
    if "dates" not in focus:
        out.append("언제 도축했어?")
    return out[:3]


def handle(
    text: str, *, prev: dict | None = None, expecting: bool = False, question: str | None = None, fetch=None, env=None
) -> dict | None:
    """채팅 한 턴 — {md, chips, record(요약|None), kind} · 이력 이야기가 아니면 None.
    prev: 앞 턴에 조회한 기록 요약 ('등급은?'처럼 번호 없이 이어 묻는 말)."""
    c = conf().get("messages") or {}
    num = find_number(text, expecting=expecting)
    if num is None:
        if prev and intents(text) and len(text) <= 25 and not re.search(r"추천|찾아|사고|살래|살게|보여|주문", text):
            rec = from_summary(prev)
            return {"md": answer(rec, text), "chips": chips(rec, text), "record": prev, "kind": "followup"}
        if asks_trace(text):
            return {"md": c.get("ask_number", ""), "chips": [], "record": None, "kind": "ask", "question": text}
        return None
    if num.kind == "계란 껍데기":
        return {"md": c.get("egg_shell", ""), "chips": [], "record": None, "kind": "egg"}
    if num.kind == "형식 오류":
        return {
            "md": f"말씀하신 번호는 {num.note}예요. " + c.get("ask_number", ""),
            "chips": [],
            "record": None,
            "kind": "ask",
        }
    if question and len(re.sub(r"[Ll]?[\d\s-]{11,}", "", text).strip()) <= 3:
        text = f"{question} {text}"  # 앞 턴 질문('한우 맞아?') + 이번 턴 번호
    try:
        rec = lookup(num, safety="safety" in intents(text), fetch=fetch, env=env)
    except TraceUnavailable:
        return {"md": c.get("unavailable", ""), "chips": [], "record": None, "kind": "unavailable"}
    return {
        "md": answer(rec, text),
        "chips": chips(rec, text),
        "record": summary(rec) if rec.found else None,
        "kind": "found" if rec.found else "not_found",
    }


def farm_region(no: str, *, fetch=None, env=None) -> str | None:
    """업체 상품의 이력번호 → 기록상 마지막 사육지 (지역 조건 확인용). 조회 불가면 None."""
    num = find_number(no)
    if not num or num.kind in ("계란 껍데기", "형식 오류"):
        return None
    try:
        rec = lookup(num, fetch=fetch, env=env)
    except TraceUnavailable:
        return None
    if rec.kind == "묶음":
        regs = {s.last_farm for s in rec.member_records}
        return (
            regs.pop() if len(regs) == 1 and None not in regs and len(rec.member_records) == len(rec.members) else None
        )
    return rec.last_farm if rec.found else None
