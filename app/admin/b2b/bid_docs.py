"""나라장터 첨부 읽기 · 공고 사실 뽑기 (2026-11-29 사용자 — 한전KDN 천일염 3종 세트 공고에서:
'제한입찰인데 경쟁입찰로 표시', '첨부파일을 콘솔에서 확인', '부가세 포함·미포함·1인당 단가가 표기 안 됨', '천일염인데 건강식품이 검색',
'케이스·스티커·제비용 포함 → 포장·스티커 업체도 검색', '제안서 평가기준도 나타내기').

- read_documents(bid): 공고의 첨부(나라장터 규격서 링크)를 내려받아 HWP·HWPX·PDF·DOCX·ZIP 안 문서까지 글자로 읽어 붙인다.
- facts(bid): 공고 정보 + 첨부 글자에서 계약방법·낙찰방법·계약구분·금액(VAT 기준)·수량·단가·품목·포함 비용·평가기준 등을 뽑는다.
  모든 값에 어디서 읽었는지(출처 문서)를 붙이고, 못 찾은 값은 비워 둔다 (지어내지 않음).
- apply(req, facts): 단가계약이면 수량 → 인원 칸, 단가 → 1인 예산 칸(VAT 기준 함께), 추정가격 → 총예산.
"""
from __future__ import annotations

import io
import re
import zipfile

NUM = r"(\d[\d,]*)"
DOC_EXT = (".hwp", ".hwpx", ".pdf", ".docx", ".txt", ".xlsx", ".xlsm", ".xls", ".csv")
MAX_BYTES = 40 * 1024 * 1024
_ITEM_SKIP = re.compile(r"수의|시담|재공고|긴급|정정|변경|추가|제한|일반|경쟁|입찰|\d+\s*차|협상|단가|총액")


def item_from_title(title: str | None) -> str | None:
    """공고명 괄호 안 품목 — '…단가계약(천일염 3종 세트)' → '천일염 3종 세트'. 입찰 방식 괄호는 건너뜀."""
    for m in re.finditer(r"[(（]([^()（）]{2,40})[)）]", title or ""):
        t = m.group(1).strip()
        if not _ITEM_SKIP.search(t):
            return t
    return None


def search_words(title: str | None, facts_item: str | None = None) -> list[str]:
    """상품 검색어 — 품목 그대로 → 숫자·'종' 뺀 것 + '선물세트' ('천일염 3종 세트' → ['천일염 3종 세트', '천일염 선물세트'])."""
    item = facts_item or item_from_title(title)
    if not item:
        return []
    core = re.sub(r"\d+\s*(?:종|개|입|구|p|P)|세트|선물|구성", " ", item)
    core = " ".join(core.split())
    out = [item]
    if core and core != item:
        out.append(f"{core} 선물세트")
    return list(dict.fromkeys(out))


# ── 첨부 읽기 ───────────────────────────────────────────────
def doc_text(name: str, content: bytes) -> list[tuple[str, str]]:
    """파일 하나 → [(이름, 글자)]. ZIP 은 안의 문서마다. 읽을 수 없는 파일은 ValueError."""
    from app.admin.b2b.gift_monitor.collectors import extract_text

    low = name.lower()
    if low.endswith(".zip"):
        out = []
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            for info in z.infolist()[:30]:
                inner = _zip_name(info)
                if info.is_dir() or not inner.lower().endswith(DOC_EXT) or info.file_size > MAX_BYTES:
                    continue
                try:
                    t = extract_text(inner, z.read(info)).strip()
                except Exception:  # noqa: BLE001 — 한 파일이 안 읽혀도 나머지
                    continue
                if t:
                    out.append((f"{name} › {inner}", t))
        return out
    return [(name, extract_text(name, content).strip())]


def _zip_name(info: zipfile.ZipInfo) -> str:
    n = info.filename
    if not info.flag_bits & 0x800:                 # 한글 이름이 cp949 로 들어 있는 zip (나라장터 첨부)
        try:
            n = n.encode("cp437").decode("cp949")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return n.rsplit("/", 1)[-1]


def read_documents(bid_id: str, *, http=None, names: list[str] | None = None) -> list[dict]:
    """공고 첨부(나라장터 링크)를 내려받아 읽고 공고에 붙인다. 이미 붙인 파일은 건너뜀. 반환: 파일별 결과."""
    from app.admin.b2b import bids as store

    n = store.get(bid_id)
    if not n:
        raise KeyError(bid_id)
    http = http or _session()
    done = {a.get("name") for a in n.attachments}
    out = []
    for d in n.documents:
        name, url = d.get("name") or "", d.get("url") or ""
        if names and name not in names:
            continue
        if name in done or any(str(x).startswith(name + " › ") for x in done):
            out.append({"name": name, "ok": True, "skipped": True})
            continue
        if not name.lower().endswith(DOC_EXT + (".zip",)):
            out.append({"name": name, "ok": False, "error": "읽을 수 없는 형식 (HWP·HWPX·PDF·DOCX·XLSX·XLS·ZIP 만)"})
            continue
        try:
            r = http.get(url, timeout=40, stream=True)
            r.raise_for_status()
            buf = io.BytesIO()
            for chunk in r.iter_content(65536):
                buf.write(chunk)
                if buf.tell() > MAX_BYTES:
                    raise ValueError("40MB 를 넘는 파일")
            parts = doc_text(name, buf.getvalue())
        except Exception as e:  # noqa: BLE001
            out.append({"name": name, "ok": False, "error": _why(e)})
            continue
        n = attach_texts(bid_id, parts)
        out.append({"name": name, "ok": True, "chars": sum(len(t) for _, t in parts), "files": [p for p, _ in parts]})
    return out


def attach_texts(bid_id: str, parts: list[tuple[str, str]]):
    """읽은 글자를 공고에 붙이고 조건을 다시 읽는다 (같은 이름은 한 번만)."""
    from datetime import date

    from app.admin.b2b import bids as store

    n = store.get(bid_id)
    have = {a.get("name") for a in n.attachments}
    for name, text in parts:
        if not text or name in have:
            continue
        n.summary = (n.summary + "\n\n" if n.summary else "") + f"【첨부: {name}】\n" + text[:80000]
        n.attachments.append({"name": name, "chars": len(text), "added": date.today().isoformat()})
    store.reparse(n)
    store.save(n)
    return n


def _session():
    import requests

    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (commerce_ai b2b console)"
    return s


def _why(e: Exception) -> str:
    s = str(e)
    if "403" in s or "401" in s:
        return "나라장터가 내려받기를 막았어요 (로그인 필요) — 파일을 직접 올려 주세요"
    if "timed out" in s.lower() or "timeout" in s.lower():
        return "내려받기 시간이 지났어요 — 잠시 뒤 다시 하거나 파일을 직접 올려 주세요"
    return f"{type(e).__name__}: {s[:120]}"


# ── 사실 뽑기 ───────────────────────────────────────────────
def _blocks(summary: str) -> list[tuple[str, str]]:
    """공고 글자를 [(출처 이름, 글자)] 로 — 첨부 앞은 '나라장터 공고 정보'."""
    parts = re.split(r"\n*【첨부: ([^】]+)】\n", summary or "")
    out = [("나라장터 공고 정보", parts[0])]
    for i in range(1, len(parts) - 1, 2):
        out.append((parts[i], parts[i + 1]))
    return out


def _won(s: str) -> int:
    return int(s.replace(",", ""))


def _vat(s: str) -> str | None:
    if re.search(r"(?:VAT|부가세|부가가치세)\s*(?:별도|미포함|제외)", s, re.I):
        return "별도"
    if re.search(r"(?:VAT|부가세|부가가치세)\s*포함", s, re.I):
        return "포함"
    return None


def _money_table(text: str) -> dict:
    """'품목 | 추정 단가(VAT 별도) | 추정 수량 | 추정 가격(VAT 별도)' 표 (한 칸이 한 줄로 풀린 글자)."""
    lines = [x.strip() for x in text.splitlines()]
    for i, line in enumerate(lines):
        if not re.search(r"단\s*가", line) or len(line) > 40:
            continue
        heads, j = [], i - 1
        while (j >= 0 and len(heads) < 2 and lines[j] and len(lines[j]) <= 20 and not re.search(r"\d{3}", lines[j])
               and not re.match(r"(?:\d+|[가-하]|[①-⑳])[.)]\s", lines[j])):      # '3. 대상 품목 및 예산' 같은 장 제목은 머리가 아니다
            heads.insert(0, lines[j])
            j -= 1
        heads.append(line)
        k = i + 1
        while k < len(lines) and len(heads) < 9 and lines[k] and not re.fullmatch(r"[\d,.\-]+", lines[k]) and len(lines[k]) <= 24:
            if re.fullmatch(r"[(（].*[)）]", lines[k]) and heads:
                heads[-1] += " " + lines[k]                   # '(VAT 별도)' 가 다음 줄로 떨어진 머리
            else:
                heads.append(lines[k])
            k += 1
        kinds = []
        for h in heads:
            if re.search(r"단\s*가", h):
                kinds.append(("unit", _vat(h)))
            elif re.search(r"수\s*량", h):
                kinds.append(("qty", None))
            elif re.search(r"가\s*격|금\s*액|예\s*산", h):
                kinds.append(("price", _vat(h)))
            elif re.search(r"품\s*목|품\s*명", h):
                kinds.append(("item", None))
            else:
                kinds.append(("other", None))
        if not any(kd == "unit" for kd, _ in kinds) or k >= len(lines):
            continue
        row = lines[k:k + len(kinds) + 2]
        out, vi = {}, 0
        for kd, vat in kinds:
            if vi >= len(row):
                break
            cell = row[vi]
            if kd == "item":
                if re.fullmatch(r"[\d,.\-]+", cell):
                    continue
                out["item"] = cell
            elif kd in ("unit", "qty", "price"):
                m = re.fullmatch(r"(\d[\d,]*)\s*(?:원|개|세트|EA|ea)?", cell)
                if not m:
                    break
                out[kd] = _won(m.group(1))
                if vat:
                    out[kd + "_vat"] = vat
            vi += 1
        if "unit" in out:
            return out
    return {}


# ── 발주처 산출내역서 (2026-11-29) ─────────────────────────
PRICE_DOC = re.compile(r"산출\s*내역|단가\s*내역|원가\s*계산|내역서|기초\s*금액|설계\s*내역")
COST_WORD = re.compile(r"재료비|물품|상품|제품|구입|구매|단가|관리비|이윤|이익|운송|배송|택배|포장|인건비|노무비|경비|"
                       r"수수료|부가가치세|부가세|VAT|합\s*계|소\s*계|총\s*(?:액|계|금액)|공급가")


def _money(cell: str) -> int | None:
    c = cell.replace(",", "").replace("원", "").strip()
    return int(float(c)) if re.fullmatch(r"-?\d+(?:\.\d+)?", c) and abs(float(c)) >= 1 else None


def _rate(cell: str) -> float | None:
    c = cell.replace(" ", "")
    if m := re.fullmatch(r"(\d+(?:\.\d+)?)%", c):
        return float(m.group(1)) / 100
    if re.fullmatch(r"0\.\d+", c) and 0 < float(c) < 0.5:
        return float(c)
    return None


def price_breakdown(blocks) -> tuple[list[dict], str | None]:
    """산출내역서·단가내역서(엑셀은 '칸 | 칸' 줄, PDF·HWP 는 줄 글자)에서 비용 항목 줄 — [{label, amount, rate, line}].
    이 표는 **발주처가 예정가격을 정한 근거**이지 우리 원가가 아니다 (참고로만)."""
    for src, text in blocks:
        if not PRICE_DOC.search(src or "") and not re.search(r"산출\s*내역|단가\s*내역", text[:400]):
            continue
        rows = []
        for raw in text.splitlines():
            cells = [c.strip() for c in (raw.split(" | ") if " | " in raw else re.split(r"\s{2,}|\t", raw)) if c.strip()]
            if len(cells) < 2:
                continue
            label = next((c for c in cells if re.search(r"[가-힣A-Za-z]", c) and _money(c) is None and _rate(c) is None), None)
            if not label or len(label) > 30 or not COST_WORD.search(label):
                continue
            nums = [m for c in cells if (m := _money(c)) is not None]
            rate = next((r for c in cells if (r := _rate(c)) is not None), None)
            if not nums and rate is None:
                continue
            rows.append({"label": label, "amount": nums[-1] if nums else None, "rate": rate, "line": " · ".join(cells)[:120]})
        if rows:
            return rows[:30], src
    return [], None


def price_table(blocks) -> tuple[dict | None, str | None]:
    """'기념일 | 지급인원 | 예정단가 | 제안단가 | 제안금액' 같은 **항목별 예정단가 표** (공영홈쇼핑 산출내역서 꼴).
    → {'rows': [{label, qty, unit, amount}], 'total', 'vat', 'notes'} — 제안·입력 칸(제안단가·제안금액)은 쓰지 않는다."""
    for src, text in blocks:
        if not PRICE_DOC.search(src or "") and not re.search(r"예정\s*단가|추정\s*단가|예산\s*단가", text[:3000]):
            continue
        lines = text.splitlines()
        for i, raw in enumerate(lines):
            if " | " not in raw:
                continue
            head = [c.strip() for c in raw.split(" | ")]
            qi = next((k for k, c in enumerate(head) if re.search(r"인원|수량", c) and len(c) <= 12), None)
            ui = next((k for k, c in enumerate(head) if re.search(r"(?:예정|추정|예산|기초)\s*단가", c)), None)
            if ui is None:
                ui = next((k for k, c in enumerate(head) if re.search(r"단가", c) and "제안" not in c and len(c) <= 12), None)
            if qi is None or ui is None:
                continue
            ai = next((k for k, c in enumerate(head) if re.search(r"금액|가격", c) and "제안" not in c and len(c) <= 12), None)
            rows, total = [], None
            for raw2 in lines[i + 1:]:
                if raw2.lstrip().startswith(("※", "-", "[시트")) or " | " not in raw2:
                    break
                cells = [c.strip() for c in raw2.split(" | ")]
                label = cells[0]
                qty = _money(cells[qi]) if qi < len(cells) else None
                unit = _money(cells[ui]) if ui < len(cells) else None
                amount = _money(cells[ai]) if ai is not None and ai < len(cells) else (qty * unit if qty and unit else None)
                if re.search(r"총\s*액|합\s*계|^계$|총\s*계", label):
                    total = {"label": re.sub(r"\d+\)$", "", label), "qty": qty,
                             "amount": next((m for c in reversed(cells[1:]) if (m := _money(c))), None)}
                    break
                if unit or qty:
                    rows.append({"label": label[:30], "qty": qty, "unit": unit, "amount": amount})
            if not rows:
                continue
            around = "\n".join(lines[max(0, i - 3):i])
            vat = "포함" if re.search(r"VAT\s*포함|부가세\s*포함", around) else "별도" if re.search(r"VAT\s*별도|부가세\s*별도", around) else None
            notes = [n.strip() for n in re.split(r"※", "\n".join(lines[i + 1:i + 40])) if re.search(r"포함|초과|정산|변동", n)]
            notes = [re.sub(r"\s+", " ", n)[:120] for n in notes if len(n.strip()) > 6][:6]
            if vat is None and any(re.search(r"부가세|VAT", n) and "포함" in n for n in notes):
                vat = "포함"
            return {"rows": rows[:20], "total": total, "vat": vat, "notes": notes}, src
    for src, text in blocks:                       # 2026-11-30 제안요청서 본문 표 — 칸이 한 줄씩 풀린 꼴 ('100/인', 단위 천원)
        pt = _vertical_price_table(text)
        if pt:
            return pt, src
    return None, None


def _vertical_price_table(text: str) -> dict | None:
    """'<인원: 명/ 단위 : 천원/ VAT 포함>' 아래 '기념일 · 지급인원 (명) · 예정단가/인 · 소요예산 · 지급시기' 머리와
    칸마다 한 줄인 행 ('설날 · 800 · 100/인 · 80,000 · 1~2월'). 예정단가 칸만 단가로 쓴다 (소요예산을 단가로 읽지 않는다)."""
    lines = [x.strip() for x in text.splitlines()]
    for i, line in enumerate(lines):
        mu = re.search(r"단위\s*[:：]\s*(천원|만원|원)", line)
        if not mu or not re.search(r"인원|수량", line + " ".join(lines[i + 1:i + 4])):
            continue
        mult = {"천원": 1000, "만원": 10000, "원": 1}[mu.group(1)]
        vat = "포함" if re.search(r"VAT\s*포함|부가세\s*포함", line) else "별도" if re.search(r"VAT\s*별도|부가세\s*별도", line) else None
        toks = []
        for x in lines[i + 1:i + 120]:
            if not x:
                continue
            if x.startswith(("※", "○", "◦")):
                break
            if re.fullmatch(r"[(（][^)）]{1,6}[)）]", x) and toks and not re.search(r"\d", x):
                toks[-1] += " " + x                  # '지급인원' + '(명)'
            else:
                toks.append(x)
        num = re.compile(r"[\d,]+(?:\s*/\s*인)?|-")
        h = next((k for k in range(len(toks) - 1) if num.fullmatch(toks[k + 1]) and not num.fullmatch(toks[k])), None)
        if not h or h < 3:
            continue
        head = toks[:h]
        qi = next((k for k, c in enumerate(head) if re.search(r"인원|수량", c)), None)
        ui = next((k for k, c in enumerate(head) if re.search(r"단가", c) and "제안" not in c), None)
        ai = next((k for k, c in enumerate(head) if re.search(r"예산|금액", c) and "제안" not in c), None)
        if qi is None or ui is None:
            continue

        def val(c, m=1):
            mm = re.match(r"([\d,]+)", c or "")
            return int(mm.group(1).replace(",", "")) * m if mm else None

        rows, total, k = [], None, h
        while k + 1 < len(toks):
            label = toks[k]
            if re.search(r"합\s*계|총\s*계|총\s*액", label):
                cells = toks[k:k + h]
                total = {"label": label, "qty": val(cells[qi]) if qi < len(cells) else None,
                         "amount": val(cells[ai], mult) if ai is not None and ai < len(cells) else None}
                break
            cells = toks[k:k + h]
            if len(cells) < h or not num.fullmatch(cells[qi]):
                break
            unit = val(cells[ui], mult)
            rows.append({"label": label[:30], "qty": val(cells[qi]), "unit": unit,
                         "amount": val(cells[ai], mult) if ai is not None else None})
            k += h
            if k < len(toks) and re.fullmatch(r"[(（].*[)）]", toks[k]):   # '(단가/인원은 변동가능)' 같은 덧붙임 칸
                k += 1
        if len(rows) >= 2:
            unit_txt = {1000: "천원", 10000: "만원"}.get(mult)
            notes = [f"문서 단위 {unit_txt} → 원으로 환산"] if unit_txt else []
            return {"rows": rows[:20], "total": total, "vat": vat, "notes": notes}
    return None


def _breakdown_rates(rows: list[dict]) -> dict:
    """일반관리비율·이윤율 — 표에 % 가 있으면 그것, 없으면 금액끼리 (관리비 ÷ 그 앞 소계, 이윤 ÷ (소계+관리비))."""
    out = {}
    base = None
    for r in rows:
        if re.search(r"소\s*계|재료비|물품|상품|제품|구입|구매", r["label"]) and r["amount"] and "admin" not in out:
            base = r["amount"] if base is None or re.search(r"소\s*계", r["label"]) else base
        if re.search(r"관리비", r["label"]):
            out["admin"] = r["rate"] if r["rate"] is not None else (round(r["amount"] / base, 4) if base and r["amount"] else None)
            out["admin_amount"] = r["amount"]
        if re.search(r"이윤|이익", r["label"]):
            denom = (base or 0) + (out.get("admin_amount") or 0)
            out["profit"] = r["rate"] if r["rate"] is not None else (round(r["amount"] / denom, 4) if denom and r["amount"] else None)
    return {k: v for k, v in out.items() if k in ("admin", "profit") and v is not None and 0 < v < 0.5}


def _find(blocks, pattern, flags=0):
    for src, text in blocks:
        m = re.search(pattern, text, flags)
        if m:
            return m, src
    return None, None


def _clip(s: str, n: int = 160) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def facts(bid) -> dict:
    """공고 사실 — 값마다 {'value', 'source'}. 없으면 그 키가 없다."""
    blocks = _blocks(bid.summary or "")
    att = [b for b in blocks[1:]]
    f: dict = {}

    def put(key, value, src):
        if value not in (None, "", [], {}):
            f[key] = {"value": value, "source": src}

    m = re.match(r"\s*\[([^\]]{2,12})\]", bid.title or "")
    if m:
        put("title_kind", m.group(1), "공고명")
    # 계약방법 — 제안요청서 문구가 먼저, 없으면 나라장터 공고 정보
    m, src = _find(att, r"계약\s*방\s*법\s*[:：]?\s*(제한\s*경쟁\s*입?찰?|일반\s*경쟁\s*입?찰?|지명\s*경쟁\s*입?찰?|수의\s*계약|협상에\s*의한\s*계약)")
    if not m:
        m, src = _find(blocks[:1], r"(제한경쟁|일반경쟁|지명경쟁|수의계약|수의\(소액\)|수의\(시담\))")
    if m:
        put("contract_method", re.sub(r"\s+", "", m.group(1)).replace("입찰", ""), src)
    m, src = _find(att, r"낙찰자?\s*결정\s*방법\s*[:：]?\s*([^\n]{4,60})")
    if not m:
        m, src = _find(blocks[:1], r"(규격가격동시입찰|규격·가격\s*동시|2단계\s*경쟁|협상에\s*의한\s*계약|적격심사|최저가\s*낙찰|제한적최저가)")
    if m:
        put("award_method", _clip(m.group(1), 60), src)
    m, src = _find(blocks, r"(예정가격\s*이하로\s*입찰한\s*자\s*(?:중|가운데)\s*최저가격?\s*입찰자를?\s*낙찰자)")
    if m:
        put("award_rule", "적격자 중 예정가격 이하 최저가 입찰자 낙찰", src)
    m, src = _find(blocks, r"(일반\s*단가\s*계약|단가\s*계약|총액\s*계약)")
    if m:
        put("contract_type", re.sub(r"\s+", "", m.group(1)), src)
    else:
        mt = re.search(r"(단가\s*계약|총액\s*계약)", bid.title or "")
        if mt:
            put("contract_type", re.sub(r"\s+", "", mt.group(1)), "공고명")

    # 금액·수량·단가 (VAT 기준)
    for src, text in att:
        t = _money_table(text)
        if t:
            if t.get("item"):
                put("item", t["item"], src)
            if t.get("unit"):
                put("unit_price", t["unit"], src)
                put("unit_vat", t.get("unit_vat"), src)
            if t.get("qty"):
                put("quantity", t["qty"], src)
            if t.get("price"):
                put("est_price", t["price"], src)
                put("est_vat", t.get("price_vat"), src)
            break
    if "est_price" not in f:
        m, src = _find(blocks, r"추정\s*가격\s*(?:\(([^)]*)\))?\s*[:：]?\s*" + NUM + r"\s*원")
        if m:
            put("est_price", _won(m.group(2)), src)
            put("est_vat", _vat(m.group(1) or "") or "별도", src)    # 추정가격은 법령상 부가세 제외 금액
    if bid.budget:
        put("budget", bid.budget, "나라장터 공고 정보")
        est = (f.get("est_price") or {}).get("value")
        if est and abs(bid.budget - round(est * 1.1)) <= 10:
            put("budget_vat", "포함", "추정가격 × 1.1 = 배정예산")
        elif est and bid.budget == est:
            put("budget_vat", "별도", "추정가격 = 배정예산")
    if "unit_price" in f and "unit_vat" in f and f["unit_vat"]["value"] == "별도":
        put("unit_price_vat_in", round(f["unit_price"]["value"] * 1.1), "단가 × 1.1")
    if "item" not in f:
        it = item_from_title(bid.title)
        if it:
            put("item", it, "공고명")

    # 투찰 방식 (2026-11-29: 천일염 공고문 '총액투찰 — 단가 × 수량 합산금액(부가세 포함)으로 투찰')
    m, src = _find(blocks, r"총액\s*투찰[^\n]{0,10}\n?[^\n]{0,80}")
    if m:
        vat = "포함" if re.search(r"부가세\s*포함|VAT\s*포함", m.group(0)) else "별도" if re.search(r"부가세\s*별도|VAT\s*별도", m.group(0)) else None
        put("bid_format", "총액투찰 — 단가 × 수량 합산금액" + (f" (부가세 {vat})" if vat else ""), src)
        if vat:
            put("bid_format_vat", vat, src)

    # 납품범위 — 공급가격에 포함되는 비용
    m, src = _find(blocks, r"공급\s*가격에는\s*([^\n]+?)(?:을|를)\s*포함")
    if not m:     # 2026-11-30 통합구매: '본 사업예산은 부가세(VAT), 인터넷 전용 폐쇄몰 … CS 대응 비용 등 … 일체의 제반 비용을 포함함'
        m, src = _find(blocks, r"사업\s*예산은\s*([^\n]+?)\s*등\s*[^\n]{0,30}?(?:일체의\s*)?(?:제반\s*)?비용을\s*포함")
    if m:
        items = [x.strip(" .") for x in re.split(r",|，|、", m.group(1)) if x.strip() and not re.search(r"부가\s*세|VAT", x)]
        put("inclusions", items, src)
    # 배송 방식 · 상담원 (2026-11-30 GPT 검토: 개별 배송 공고가 '사무실 한 곳'으로, 상담원 2명 이상이 '0명'으로)
    m, src = _find(att, r"[^\n]{0,40}(?:개별\s*(?:배송|택배|발송|직배송)|주소지로\s*개별|배송지\s*별)[^\n]{0,40}")
    if m:
        put("delivery_each", _clip(m.group(0).strip(" ◦·-"), 90), src)
    m, src = _find(att, r"상담원\s*(\d+)\s*명\s*이상")
    if m:
        put("staff_required", int(m.group(1)), src)
    for key, pat in (("period", r"계약\s*기간\s*[:：]\s*([^\n]{3,60})"), ("order_way", r"발주\s*방식\s*[:：]\s*([^\n]{3,90})"),
                     ("warranty", r"품질\s*보증\s*기간은\s*([^\n]{3,40})"), ("defect_rate", r"하자\s*보증금율은\s*([\d.]+\s*%)"),
                     ("shelf_life", r"소비\s*기한\s*[:：]\s*([^\n]{3,60})"), ("delivery_place", r"배송지\s*[:：]\s*([^\n]{3,60})"),
                     ("sample", r"제출\s*대상\s*[:：]\s*(견본품[^\n]{0,60})"), ("documents_required", r"제출\s*서류\s*[:：]\s*([^\n]{3,80})")):
        m, src = _find(att, pat)
        if m:
            put(key, _clip(m.group(1), 90), src)
    # 참가자격 · 공동수급
    quals = []
    for src, text in att:
        for mm in re.finditer(r"(소기업\s*또는\s*소상공인[^\n]{0,40}|중소기업자간\s*경쟁[^\n]{0,30}|직접생산[^\n]{0,30}|공동수급[^\n]{0,30}불허|하도급[^\n]{0,20}불허)", text):
            q = _clip(mm.group(1), 70)
            if q not in quals:
                quals.append(q)
        if quals:
            put("qualifications", quals[:5], src)
            break
    # 품목 규격 — 규격서의 숫자 조건
    specs = []
    for src, text in att:
        for line in text.splitlines():
            line = line.strip(" -○▪·")
            if 6 <= len(line) <= 80 and re.search(r"\d+\s*(?:g|kg|ml|종|개월|cm|mm)\s*(?:이상|이하|이내)|국내산|원산지\s*[:：]|KC\s*인증", line) \
                    and line not in specs:
                specs.append(line)
        if len(specs) >= 2:
            put("specs", specs[:8], src)
            break
    ev = evaluation(att)
    if ev:
        put("evaluation", ev["rows"], ev["source"])
        if ev.get("method"):
            put("evaluation_method", ev["method"], ev["source"])
    # 상품군 (2026-11-30 통합구매: '상품군 : ①신선식품 ②가공식품 … ⑧기타' · '상품군별 최소 5개 이상품목 … 40개 이상 상품제안')
    m, src = _find(att, r"상품\s*군\s*[:：]\s*((?:[①-⑳]\s*[^①-⑳\n]+){3,})")
    if m:
        groups = [g.strip(" ,·") for g in re.findall(r"[①-⑳]\s*([^①-⑳\n]+)", m.group(1)) if g.strip(" ,·")]
        mm, _ = _find(att, r"상품\s*군\s*별\s*최소\s*(\d+)\s*개")
        tt, _ = _find(att, r"(\d+)\s*개\s*이상\s*(?:의\s*)?상품\s*제안")
        put("product_groups", {"groups": groups[:12], "min_each": int(mm.group(1)) if mm else None,
                               "total": int(tt.group(1)) if tt else None}, src)
    pt, pt_src = price_table(att)
    if pt:
        put("price_table", pt, pt_src)
        if len(pt["rows"]) >= 2 and "unit_price" in f and f["unit_price"]["source"] == pt_src:
            for k in ("unit_price", "unit_vat", "quantity", "unit_price_vat_in"):   # 같은 표를 한 칸씩 잘못 읽은 값 (소요예산을 단가로 등)
                f.pop(k, None)
        if "inclusions" not in f:                 # '예정단가는 부가세, 인터넷 폐쇄몰 구축비, 개별배송료 등을 모두 포함'
            for n in pt.get("notes") or []:
                if m := re.search(r"단가\S*\s+(.+?)\s*등을?\s*(?:모두\s*)?포함", n):
                    inc = [x.strip() for x in re.split(r"[,·、]", m.group(1)) if x.strip() and not re.search(r"부가\s*세|VAT", x)]
                    put("inclusions", inc, pt_src)
                    break
    pb, pb_src = price_breakdown(att)
    if pb and pt and pb_src == pt_src:            # 같은 표를 비용 항목표로 또 읽지 않는다
        pb = []
    if pb:
        put("price_breakdown", pb, pb_src)
        rates = _breakdown_rates(pb)
        put("agency_admin_rate", rates.get("admin"), pb_src)
        put("agency_profit_rate", rates.get("profit"), pb_src)
    # 읽지 못한 산출내역 문서 — 가격 분석의 '미확인 근거'로 알린다 (GPT 검토)
    read = {str(a.get("name")) for a in getattr(bid, "attachments", []) or []}
    unread = [d.get("name") for d in getattr(bid, "documents", []) or [] if PRICE_DOC.search(str(d.get("name") or ""))
              and d.get("name") not in read and not any(x.startswith(str(d.get("name")) + " › ") for x in read)]
    put("price_docs_unread", unread, "나라장터 첨부 목록")
    return f


def evaluation(att: list[tuple[str, str]]) -> dict | None:
    """'평가 항목 및 심사 기준' 표 — 적격/부적격형([항목, 기준, 적격□부적격□]) 또는 점수형([항목, 기준, 점수])."""
    for src, text in att:
        m = re.search(r"평가\s*항목\s*및\s*(?:심사|평가)\s*기준|평가\s*기준\s*표|규격입찰서\s*평가표|제안서\s*평가\s*(?:항목|기준)", text)
        if not m:
            continue
        lines = [x.strip() for x in text[m.end():].splitlines() if x.strip()][:160]
        rows = []
        for i, line in enumerate(lines):
            if re.match(r"(?:결\s*과|합\s*계|\d+\.\s|[가-하]\.\s|\[첨부)", line) and rows:
                break
            if "적격□" in line.replace(" ", "") or re.fullmatch(r"적격\s*□\s*부적격\s*□", line):
                crit = lines[i - 1] if i >= 1 else ""
                item = lines[i - 2] if i >= 2 else ""
                if re.search(r"평\s*가|구\s*분|기\s*준$", item) and len(item) <= 8:
                    item = ""
                rows.append({"item": item.lstrip("■ "), "criterion": crit.lstrip("■ "), "kind": "적격/부적격"})
            elif (sm := re.fullmatch(r"(\d{1,3})\s*점?", line)) and i >= 2 and int(sm.group(1)) <= 100 and not re.fullmatch(r"[\d,]+", lines[i - 1]):
                rows.append({"item": lines[i - 2], "criterion": lines[i - 1], "kind": "점수", "score": int(sm.group(1))})
        rows = [r for r in rows if r["criterion"] and len(r["criterion"]) <= 120]
        if rows:
            method = None
            if all(r["kind"] == "적격/부적격" for r in rows):
                method = "필수규격 적격/부적격 심사 — 모든 항목 적격이어야 가격 개찰"
            elif any(r["kind"] == "점수" for r in rows):
                method = f"점수 평가 (합계 {sum(r.get('score', 0) for r in rows)}점)"
            return {"rows": rows[:15], "method": method, "source": src}
    return _evaluation_scored(att)


def _evaluation_scored(att: list[tuple[str, str]]) -> dict | None:
    """2026-11-30 협상에 의한 계약 '평가항목 및 배점' 표 (칸이 한 줄씩 풀린 꼴) — '상품구성 역량 (A) / - 요소 … / 25'.
    공영홈쇼핑: 경영상태 5 · 사업수행실적 15 · 상품구성 역량 25 · 가격적정성 20 · 전용시스템 10 · 운영 10 · 개인정보 5 · 입찰가격 10."""
    for src, text in att:
        m = re.search(r"평가\s*항목\s*및\s*배점", text)
        if not m:
            continue
        lines = [x.strip() for x in text[m.end():].splitlines() if x.strip()][:140]
        rows, name, elems, pend = [], [], [], None
        for line in lines:
            if re.match(r"합\s*계", line):
                break
            if (sm := re.fullmatch(r"(\d{1,2})", line)) and (pend or name):
                label = pend or " ".join(name)
                if not re.fullmatch(r"(?:분야|구분|평가항목|평가요소|배점|기술|능력|평가|계량|비계량)", label):
                    rows.append({"item": label, "criterion": " · ".join(elems)[:120] or label, "kind": "점수", "score": int(sm.group(1))})
                name, elems, pend = [], [], None
                continue
            if re.fullmatch(r"[(（]\d{1,3}[)）]|분야|구분|평가항목|평가요소|배점|기술|능력|평가|계량|비계량", line):
                continue
            if line.startswith("-"):
                el = line.lstrip("- ").strip()
                if name:
                    elems.append(el)
                else:
                    pend = el                         # 계량 항목은 '- 경영상태(신용등급)' 다음 줄이 점수
                continue
            if re.search(r"[(（][A-E][)）]\s*$", line):
                name.append(line)
                pend = " ".join(name)
                continue
            if re.fullmatch(r"[가-힣A-Za-z ·/]{2,30}", line):
                if pend:                              # 앞 항목이 점수 없이 끝났으면 새 항목 이름으로
                    name, pend = [line], None
                else:
                    name.append(line)
        rows = [r for r in rows if r["score"] <= 50]
        if len(rows) >= 3:
            total = sum(r["score"] for r in rows)
            mm = re.search(r"평가\s*방법\s*[:：]\s*([^\n]{5,60})", text)
            return {"rows": rows[:15], "method": (mm.group(1).strip() if mm else "점수 평가") + f" (합계 {total}점)", "source": src}
    return None


def apply(req, f: dict):
    """뽑은 사실을 입찰 조건에 — 단가계약: 수량 → 인원 칸, 단가 → 1인 예산 칸 (VAT 기준 함께). 값이 이미 있으면 덮지 않는다."""
    from app.admin.b2b.evidence import infer_category
    from app.admin.b2b.models import CategoryNeed, Provenance

    def v(k):
        return (f.get(k) or {}).get("value")

    def prov(field, value, key):
        req.provenance.append(Provenance(field=field, value=value, quote=f[key]["source"], source="bid_document"))

    if v("quantity"):                      # 문서 표의 수량이 '평가위원 2명' 같은 낱말 추출보다 정확하다
        req.headcount = v("quantity")
        prov("headcount", v("quantity"), "quantity")
    if v("unit_price"):
        req.budget_per_person = v("unit_price")
        prov("budget_per_person", v("unit_price"), "unit_price")
        if v("unit_vat"):
            req.vat_included = v("unit_vat") == "포함"
            prov("vat_included", req.vat_included, "unit_vat")
    pt = v("price_table")
    if pt and not v("unit_price"):                 # 2026-11-29 항목별 예정단가 표 — 가장 많은 항목의 단가·인원을 대표로
        units = [r["unit"] for r in pt["rows"] if r.get("unit")]
        if units:
            common = max(set(units), key=units.count)
            req.budget_per_person = common
            prov("budget_per_person", common, "price_table")
            if pt.get("vat"):
                req.vat_included = pt["vat"] == "포함"
                prov("vat_included", req.vat_included, "price_table")
            qtys = [r["qty"] for r in pt["rows"] if r.get("unit") == common and r.get("qty")]
            if qtys:
                req.headcount = max(qtys)
                prov("headcount", req.headcount, "price_table")
        if pt.get("total") and pt["total"].get("amount") and not v("est_price"):
            req.total_budget = pt["total"]["amount"]
            prov("total_budget", req.total_budget, "price_table")
    if v("est_price"):
        req.total_budget = v("est_price")
        prov("total_budget", v("est_price"), "est_price")
    pg = v("product_groups")
    if pg and pg.get("groups") and not req.categories:      # 통합구매: 상품군마다 최소 n개
        n = pg.get("min_each") or 1
        req.categories = [CategoryNeed(name=g, count=n) for g in pg["groups"]]
        prov("categories", "·".join(pg["groups"]) + f" 상품군별 최소 {n}개"
             + (f" (기념일마다 {pg['total']}개 이상)" if pg.get("total") else ""), "product_groups")
    item = v("item")
    if item:
        req.item = item
    if item and not req.categories:
        cat = infer_category(item) or "식품"
        req.categories = [CategoryNeed(name=cat, count=1)]
        prov("categories", f"{cat} 1종 ({item})", "item")
    notes = []
    if v("inclusions"):
        notes.append("공급가격 포함: " + ", ".join(v("inclusions")))
    if v("contract_type"):
        notes.append(f"계약구분: {v('contract_type')}")
    req.notes = list(dict.fromkeys(list(req.notes) + notes))
    return req


# 공고 품목 → 후보 이름에 있어야 할 말 (같은 품목을 다르게 부르는 말 포함)
ITEM_SYNONYMS = {
    "천일염": ["천일염", "소금", "토판염", "자염", "죽염", "함초소금", "구운소금", "꽃소금", "가는소금", "굵은소금"],
    "소금": ["소금", "천일염", "토판염", "자염", "죽염"],
    "타올": ["타올", "타월", "수건"], "타월": ["타올", "타월", "수건"], "수건": ["타올", "타월", "수건"],
    "핸드워시": ["핸드워시", "핸드솝", "손세정"],
    "참기름": ["참기름"], "들기름": ["들기름"],
}
_ITEM_STOP = re.compile(r"^(?:\d+\s*(?:종|호|개|입|구)?|세트|선물|선물세트|구성|set|SET|기념품|홍보|단가|계약)$")


def item_keywords(item: str | None) -> list[str]:
    """'천일염 3종 세트' → ['천일염', '소금', '토판염', …] · '차량용 무선청소기' → ['무선청소기'] ('~용' 꾸밈말은 뺀다)."""
    if not item:
        return []
    words = []
    for tok in re.split(r"[\s·,/+&()]+", item):
        tok = re.sub(r"\d+\s*(?:종|호|입|구|개)\s*", "", tok).strip()
        tok = re.sub(r"(?:선물)?세트$", "", tok).strip()
        if len(tok) < 2 or _ITEM_STOP.match(tok) or (tok.endswith("용") and len(tok) <= 4):
            continue
        words.append(tok)
    out = []
    for w in words:
        out += ITEM_SYNONYMS.get(w, [w])
    return list(dict.fromkeys(out))


def item_match(name: str | None, item: str | None) -> bool | None:
    """후보 이름이 공고 품목인가 — 품목 말이 없으면 None (판정 안 함)."""
    keys = item_keywords(item)
    if not keys:
        return None
    flat = re.sub(r"\s+", "", name or "")
    return any(k in flat for k in keys)


def facts_view(f: dict) -> dict:
    """콘솔에 보일 꼴 — 값과 출처만."""
    return {k: {"value": x["value"], "source": x["source"]} for k, x in f.items()}
