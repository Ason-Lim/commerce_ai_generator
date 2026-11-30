"""장마다 본문 — 미리보기 · AI 로 다른 본문 만들기 · 담당자가 고친 본문(PPTX) 올리기 (2026-11-29 사용자:
'제안 담당자에 따라 GPT 본문, 클로드 본문이 어떤 건지 모를 수 있어요. 각 본문마다 미리보기 기능과, ppt 스킬을 이용한 다른 본문 재생성,
담당자가 수정한 본문을 올려서 만들 수 있도록').

본문 종류 (목차 한 장의 body):
- claude : 시스템 본문 (공고·견적·고른 상품으로 쓴 본문, 도형·표 자동 배치)
- gpt    : GPT 가 준 trendguide 본문 디자인
- both   : GPT 본문 뒤에 시스템 본문
- ai     : 'AI 로 다른 본문' — 제안서 디자인 규칙(b2b-proposal-design-assets 스킬: 도형 고르기·가독성)에 맞는 요소로 AI 가 새로 씀.
           장의 'ai' 에 요소 목록을 담는다. 공고·작업에 없는 숫자는 '[확인 필요: …]'로 바꾼다.
- upload : 담당자가 고친 PPTX — 도형·표·글자·사진 위치 그대로 읽어 그 장의 본문으로. 장의 'up' 에 'up:<token>:<n>' 목록.
"""
from __future__ import annotations

import io
import json
import re
import secrets
from pathlib import Path

from app.admin.b2b.proposal import Element

KINDS_GUIDE = """요소 종류 (JSON):
- {"kind":"para","text":"한두 문장"} — 장의 핵심을 여는 문장
- {"kind":"bullets","items":["머리말: 설명", …]} — 2·5·6개면 번호 카드, 4개면 2×2 아이콘 카드, 3개(짧게)면 원형 아이콘 3개, 그 밖은 체크 목록
- {"kind":"table","headers":["일정","내용"],"rows":[[…]]} — 4개 이하 타임라인, 5개 이상 굽이치는 타임라인
- {"kind":"table","headers":["단계","내용"],"rows":[[…]]} — 3개면 원형 3단계, 그 밖은 흐름도
- {"kind":"table","headers":["리스크","대응"],"rows":[[…]]} — 리스크 카드
- {"kind":"table","headers":["항목","내용"],"rows":[[…]]} — 항목·내용 표
- {"kind":"table","headers":[…자유…],"rows":[[…]]} — 일반 표 (열 4개 이하)
- {"kind":"callout","text":"강조 한 문장","tone":"info|warn"}"""

SYSTEM = """너는 공공기관 임직원 선물·기념품 입찰 제안서를 쓰는 B2B 공급사의 제안 담당이다. 제안서의 '한 장(章)' 본문을 새로 쓴다.
한국어. 근거는 [공고·작업 정보]뿐이다.
- 공고·작업 정보에 없는 숫자(예산·인원·단가·기한·실적·배점)는 쓰지 말고 '[확인 필요: 무엇]'으로 쓴다. 실적·인증을 지어내지 않는다.
- [지금 본문]과 다른 구성·관점으로 쓴다 (같은 문장 반복 금지). [요청]이 있으면 따른다.
- 슬라이드 디자인 규칙: 한 장에 요소 2~4개. 첫 요소는 para 한두 문장. 목록 항목은 '머리말: 설명' 꼴, 설명은 60자 안팎.
  글이 넘치지 않게 항목 수를 지킨다 (목록 6개·표 6줄 이하). 같은 모양을 연달아 쓰지 말고 카드·타임라인·표를 섞는다.
""" + KINDS_GUIDE + """
JSON 하나만 출력: {"elements": [ … ], "note": "이번 본문의 구성 한 줄 설명"}"""

LAST_ERROR = ""
_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?\s*(?:만\s*)?(?:원|명|개|%|일|건|년|개월|시간|점|곳|종|회)")


def guard_numbers(text: str, context: str) -> str:
    """맥락에 없는 숫자(단위가 붙은 것)는 '[확인 필요: …]'로 — AI 가 지어낸 수치를 막는다."""
    ctx = re.sub(r"[\s,]", "", context or "")

    def rep(m: re.Match) -> str:
        raw = m.group(0)
        key = re.sub(r"[\s,]", "", raw)
        return raw if key in ctx else f"[확인 필요: {raw}]"

    return _NUM.sub(rep, text or "")


def _clean_el(d: dict, context: str) -> Element | None:
    if not isinstance(d, dict) or d.get("kind") not in ("para", "bullets", "table", "callout"):
        return None
    g = lambda s: guard_numbers(str(s)[:400], context)  # noqa: E731
    kind = d["kind"]
    if kind in ("para", "callout"):
        t = g(d.get("text") or "")
        return Element(kind=kind, text=t, tone="warn" if d.get("tone") == "warn" else "info") if t.strip() else None
    if kind == "bullets":
        items = [g(x) for x in (d.get("items") or []) if str(x).strip()][:7]
        return Element(kind="bullets", items=items) if items else None
    heads = [str(h)[:20] for h in (d.get("headers") or [])][:4]
    rows = [[g(c) for c in (r or [])][: len(heads)] for r in (d.get("rows") or []) if isinstance(r, list)][:8]
    rows = [r + [""] * (len(heads) - len(r)) for r in rows if any(x.strip() for x in r)]
    return Element(kind="table", headers=heads, rows=rows) if heads and rows else None


def regenerate(chapter: dict, context: str, current: list[Element] | None = None, request: str = "", *,
               call=None) -> tuple[list[Element], str]:
    """AI 로 이 장의 다른 본문 — (요소, 구성 설명). AI 를 못 쓰면 ([], '') 이고 이유는 LAST_ERROR."""
    global LAST_ERROR
    cur = "\n".join(f"- {e.kind}: {e.text or ' / '.join(e.items[:6]) or ' / '.join(' | '.join(r) for r in e.rows[:4])}"[:300]
                    for e in (current or []))
    user = (f"[공고·작업 정보]\n{context[:6000]}\n\n[이 장]\n제목: {chapter.get('title', '')}\n설명: {chapter.get('desc', '')}\n\n"
            f"[지금 본문]\n{cur or '(없음)'}\n\n[요청]\n{request or '지금 본문과 다른 구성으로'}")
    try:
        if call is None:
            from app.admin.b2b import bid_qa

            data = bid_qa._talk_model(SYSTEM, user)
        else:
            data = call(SYSTEM, user)
    except Exception as e:  # noqa: BLE001
        from app.admin.b2b import bid_qa

        LAST_ERROR = bid_qa._why(e)
        return [], ""
    if not data:
        LAST_ERROR = "AI 설정 없음 (ANTHROPIC_API_KEY 또는 LLM_PROVIDER)"
        return [], ""
    els = [x for x in (_clean_el(d, context) for d in (data.get("elements") or [])) if x][:5]
    if not els:
        LAST_ERROR = "AI 응답에 본문 요소가 없음"
        return [], ""
    LAST_ERROR = ""
    return els, str(data.get("note") or "")[:200]


# ── 올린 PPTX ───────────────────────────────────────────────
def store_dir() -> Path:
    from app.admin.shared.config import data_dir

    d = data_dir() / "b2b_bodies"
    d.mkdir(parents=True, exist_ok=True)
    return d


TOKEN_RE = re.compile(r"[a-f0-9]{16}")
REF_RE = re.compile(r"up:([a-f0-9]{16}):(\d{1,2})")
MAX_SLIDES = 12


def extract_pptx(data: bytes, token: str) -> list[dict]:
    """PPTX → 슬라이드 구조 (trendguide 본문과 같은 꼴, 1280×720). 사진은 파일로 꺼내 'src' 로."""
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    prs = Presentation(io.BytesIO(data))
    kx, ky = 1280 / prs.slide_width, 720 / prs.slide_height
    out = []
    for no, sl in enumerate(prs.slides, 1):
        if no > MAX_SLIDES:
            break
        shapes = []
        for sh in sl.shapes:
            try:
                d = _shape(sh, kx, ky)
            except Exception:  # noqa: BLE001 — 읽을 수 없는 도형 하나는 건너뛴다
                continue
            if d and d.get("type") == "pic" and sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
                try:
                    img = sh.image
                    ext = (img.ext or "png").lower()
                    if ext in ("png", "jpg", "jpeg", "gif"):
                        p = store_dir() / f"{token}_{no}_{len(shapes)}.{ext}"
                        p.write_bytes(img.blob)
                        d["src"] = str(p)
                except Exception:  # noqa: BLE001
                    pass
            if d:
                shapes.append(d)
        texts = [s for s in shapes if s.get("paras")]
        title = ""
        for s in sorted(texts, key=lambda s: (s["y"], s["x"])):
            t = "".join(r["t"] for p in s["paras"] for r in p["runs"]).strip()
            if t and s["y"] >= 50:
                title = t[:60]
                break
        bg = None
        try:
            bg = "#" + str(sl.background.fill.fore_color.rgb)
        except Exception:  # noqa: BLE001
            pass
        out.append({"no": no, "title": title, "bg": bg, "shapes": shapes})
    return out


def _shape(sh, kx: float, ky: float) -> dict | None:
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    from pptx.oxml.ns import qn

    def X(v):
        return round((v or 0) * kx, 1)

    def Y(v):
        return round((v or 0) * ky, 1)

    def col(fill):
        try:
            if fill.type == 1:
                return "#" + str(fill.fore_color.rgb)
        except Exception:  # noqa: BLE001
            pass
        return None

    def runs(tf):
        paras = []
        for p in tf.paragraphs:
            rs = []
            for r in p.runs:
                c = None
                try:
                    if r.font.color and r.font.color.type is not None:
                        c = "#" + str(r.font.color.rgb)
                except Exception:  # noqa: BLE001
                    pass
                rs.append({"t": r.text, "size": r.font.size.pt if r.font.size else None, "bold": bool(r.font.bold), "color": c})
            al = {1: "left", 2: "center", 3: "right"}.get(int(p.alignment) if p.alignment is not None else 1, "left")
            paras.append({"runs": rs, "align": al})
        return paras

    base = {"x": X(sh.left), "y": Y(sh.top), "w": X(sh.width), "h": Y(sh.height)}
    if getattr(sh, "has_table", False) and sh.has_table:
        rows = []
        for r in sh.table.rows:
            cells = []
            for c in r.cells:
                ps = runs(c.text_frame)
                r0 = next((x for pp in ps for x in pp["runs"]), {})
                cells.append({"t": c.text_frame.text, "fill": col(c.fill), "size": r0.get("size"), "bold": r0.get("bold"),
                              "color": r0.get("color"), "align": ps[0]["align"] if ps else "left"})
            rows.append({"h": Y(r.height), "cells": cells})
        return {**base, "type": "table", "cols": [X(c.width) for c in sh.table.columns], "rows": rows}
    if getattr(sh, "has_chart", False) and sh.has_chart:
        return {**base, "type": "chart", "kind": "bar", "categories": [], "series": []}
    if sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
        return {**base, "type": "pic"}
    if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
        return None
    if sh.shape_type == MSO_SHAPE_TYPE.LINE or sh._element.tag.endswith("cxnSp"):
        return {"type": "line", "x1": base["x"], "y1": base["y"], "x2": base["x"] + base["w"], "y2": base["y"] + base["h"],
                "color": "#999999", "width": 1, "arrow": False}
    line_c, lw = None, 0
    try:
        if sh.line.fill.type == 1:
            line_c, lw = "#" + str(sh.line.color.rgb), round((sh.line.width or 12700) / 12700, 2)
    except Exception:  # noqa: BLE001
        pass
    g = sh._element.find(".//" + qn("a:prstGeom"))
    out = {**base, "type": "box", "geom": g.get("prst") if g is not None else "rect",
           "fill": col(sh.fill) if hasattr(sh, "fill") else None, "line": line_c, "lw": lw}
    if getattr(sh, "has_text_frame", False) and sh.has_text_frame and sh.text_frame.text.strip():
        tf = sh.text_frame
        try:
            a = tf._txBody.find(qn("a:bodyPr")).get("anchor")
        except Exception:  # noqa: BLE001
            a = None

        def m(v):
            return X(v) if v is not None else 7.0
        out.update(paras=runs(tf), anchor={"ctr": "middle", "b": "bottom"}.get(a, "top"),
                   pad=[m(tf.margin_left), m(tf.margin_top), m(tf.margin_right), m(tf.margin_bottom)])
    if not out["fill"] and not out["line"] and not out.get("paras"):
        return None
    return out


def save_upload(data: bytes, name: str = "") -> tuple[str, list[dict]]:
    """올린 PPTX 를 읽어 저장 → (token, 슬라이드). 슬라이드가 없으면 ValueError."""
    if not data or len(data) > 30 * 1024 * 1024:
        raise ValueError("PPTX 파일이 비었거나 30MB 를 넘어요.")
    token = secrets.token_hex(8)
    try:
        slides = extract_pptx(data, token)
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"PPTX 를 읽지 못했어요 ({type(e).__name__}). 파워포인트에서 .pptx 로 다시 저장해 올려 주세요.") from e
    if not slides:
        raise ValueError("PPTX 에 슬라이드가 없어요.")
    (store_dir() / f"{token}.json").write_text(json.dumps({"name": name[:120], "slides": slides}, ensure_ascii=False),
                                              encoding="utf-8")
    return token, slides


def load_upload(token: str) -> dict | None:
    if not TOKEN_RE.fullmatch(token or ""):
        return None
    try:
        return json.loads((store_dir() / f"{token}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def upload_slide(ref: str) -> dict | None:
    m = REF_RE.fullmatch(ref or "")
    if not m:
        return None
    d = load_upload(m.group(1))
    sl = (d or {}).get("slides") or []
    n = int(m.group(2))
    return sl[n - 1] if 1 <= n <= len(sl) else None
