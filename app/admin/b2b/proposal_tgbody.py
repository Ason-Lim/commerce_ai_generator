"""GPT 본문 (trendguide 본문 템플릿) — 2026-11-28 사용자 요청: '목차의 장마다 GPT·Claude 가 제공한 본문을 고를 수 있게'.

- 자료: 사용자가 준 'trendguide 12종 본문 템플릿과 마무리 84장' 중 본문 72장(템플릿마다 6장)을 도형·표·선·글자 위치 그대로
  읽어 둔 data/trendguide_body.json (scripts 로 추출, 1280×720 좌표 · 글자 크기 pt).
- HTML 슬라이드와 PPTX 가 같은 자료로 그린다.
- 정직 규칙: 자료의 '[대상 인원]' 같은 칸은 공고 값으로 채우고, 모르는 값은 '[확인 필요: …]'. 자료의 예시 그래프 숫자는 쓰지 않는다
  (막대는 회색 자리 표시 + '[확인 필요]'). 머리 줄은 '장 번호  템플릿 이름', 꼬리 줄은 회사·사업명, 쪽 번호는 실제 쪽.
- 장 ↔ 본문 연결(MAP): 템플릿 목차의 몇 번째 장에 어느 본문(1~6)이 들어가는지.
"""

from __future__ import annotations

import html
import json
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data" / "trendguide_body.json"

# 템플릿 목차 장 번호(1부터) → GPT 본문 번호들 (자료 순서 1~6)
MAP: dict[str, dict[int, list[int]]] = {
    "seollal": {1: [1], 2: [2], 3: [3], 4: [4], 5: [5], 6: [6]},
    "chuseok": {1: [1], 2: [2], 3: [3], 4: [4], 5: [5], 6: [6]},
    "general": {1: [1], 2: [2], 3: [3], 4: [4], 6: [5], 8: [6]},
    "anniversary": {1: [1], 2: [2], 3: [3], 4: [4], 5: [5], 6: [6]},
    "retirement": {1: [1], 2: [2], 3: [3], 4: [4], 5: [5], 6: [6]},
    "birthday": {1: [1], 2: [2], 3: [4], 4: [3], 5: [5], 6: [6]},
    "newcomer": {1: [1], 2: [2], 3: [3], 5: [4, 5], 6: [6]},
    "promo": {1: [1], 2: [2, 3], 3: [4], 4: [5], 7: [6]},
    "longservice": {1: [1], 2: [2, 3], 3: [4], 5: [5], 6: [6]},
    "award": {1: [1], 2: [2], 3: [3], 4: [4], 5: [5], 6: [6]},
    "client": {1: [1], 2: [2], 3: [3], 4: [4], 5: [5], 6: [6]},
    "sustainable": {1: [1], 2: [2], 3: [3], 4: [4], 5: [5], 6: [6]},
}
PT = 1280 / (13.333 * 72)           # pt → 1280 좌표 px


@lru_cache(maxsize=1)
def _data() -> dict:
    try:
        return json.loads(DATA.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def refs_for(oid: str | None, chapter_no: int) -> list[str]:
    """템플릿 목차 n번째 장에 들어갈 GPT 본문 — ['seollal:3', …] (없으면 [])."""
    if not oid or oid not in MAP or oid not in _data():
        return []
    return [f"{oid}:{k}" for k in MAP[oid].get(chapter_no, [])]


def get(ref: str) -> dict | None:
    if ref.startswith("up:"):                       # 2026-11-29 담당자가 올린 PPTX 슬라이드
        from app.admin.b2b import proposal_chapter_body

        return proposal_chapter_body.upload_slide(ref)
    oid, _, k = ref.partition(":")
    sl = _data().get(oid) or []
    return next((s for s in sl if str(s["no"]) == k), None)


def title_of(ref: str) -> str:
    s = get(ref)
    return s["title"] if s else ""


# ── 칸 채우기 ───────────────────────────────────────────────
def _won(v) -> str:
    return f"{int(v):,}원"


def fill(text: str, facts: dict) -> str:
    """'[대상 인원] · [1인 예산]' → 공고 값, 모르면 '[확인 필요: 대상 인원]'. 자료의 '가상 예시 …' 설명은 바꾼다."""
    if not text:
        return text
    if "가상 예시" in text:
        return "수량·단가는 견적·확약 자료로 채웁니다 [확인 필요: 실제 수량·단가]"
    hc, bpp, tot = facts.get("headcount"), facts.get("budget_per_person"), facts.get("total")
    cats = facts.get("categories") or []
    known = {
        "대상 인원": f"{hc:,}명" if hc else None, "인원": f"{hc:,}명" if hc else None, "지급 인원": f"{hc:,}명" if hc else None,
        "1인 예산": _won(bpp) if bpp else None, "예산": _won(tot) if tot else None,
        "상품 수": " · ".join(f"{c['name']} {c['count']}종" for c in cats) if cats else None,
        "대상·예산": (f"{hc:,}명 · 1인 {_won(bpp)}" if hc and bpp else None),
        "납기": f"{facts['delivery_days']}영업일 이내" if facts.get("delivery_days") else None,
    }

    def rep(m):
        k = m.group(1).strip()
        v = known.get(k)
        return v if v else f"[확인 필요: {k}]"
    return re.sub(r"\[\s*([^\]\[]+?)\s*\]", rep, text)


def _is_head(sh: dict) -> str | None:
    """머리·꼬리 글 (자료 위치로 판단): eyebrow · footer · page."""
    if sh.get("type") != "box" or not sh.get("paras"):
        return None
    t = "".join(r["t"] for p in sh["paras"] for r in p["runs"])
    if sh["y"] < 60 and re.match(r"\d{2}\s", t):
        return "eyebrow"
    if sh["y"] > 650 and "공용 본문 템플릿" in t:
        return "footer"
    if sh["y"] > 650 and re.fullmatch(r"\d{2}", t.strip()):
        return "page"
    return None


# ── HTML ───────────────────────────────────────────────────
def html_slide(ref: str, ctx: dict) -> str:
    """ctx: facts · eyebrow · page · total · footer · logo(data uri) · art(data uri)·art_pos"""
    s = get(ref)
    if not s:
        return ""
    facts = ctx.get("facts") or {}
    out = []
    for sh in s["shapes"]:
        kind = sh["type"]
        if kind == "pic":
            if sh.get("src") and Path(sh["src"]).exists():         # 올린 PPTX 의 사진은 그대로
                from app.admin.b2b import design_assets

                out.append(f'<img class="tgp" alt="" src="{design_assets.data_uri(sh["src"], 900)}" style="left:{sh["x"]}px;top:{sh["y"]}px;'
                           f'width:{sh["w"]}px;height:{sh["h"]}px;object-fit:cover">')
                continue
            if sh["w"] > 250 and ctx.get("art"):          # 본문 1쪽 사진 → 템플릿 표지 그림의 사물 쪽
                out.append(f'<div class="tgp" style="left:{sh["x"]}px;top:{sh["y"]}px;width:{sh["w"]}px;height:{sh["h"]}px;'
                           f'background-image:url({ctx["art"]});background-position:{ctx.get("art_pos", "center")}"></div>')
            elif sh["w"] <= 250 and ctx.get("logo"):
                out.append(f'<img class="tgl" src="{ctx["logo"]}" alt="" style="right:{1280 - sh["x"] - sh["w"]}px;top:{sh["y"] + 2}px;height:36px">')
            continue
        if kind == "line":
            out.append(_svg_line(sh))
            continue
        if kind == "table":
            out.append(_html_table(sh, facts))
            continue
        if kind == "chart":
            out.append(_html_chart(sh))
            continue
        role = _is_head(sh)
        paras = sh.get("paras") or []
        if role == "eyebrow":
            paras = [{"align": "left", "runs": [dict(paras[0]["runs"][0], t=ctx.get("eyebrow", ""))]}]
        elif role == "footer":
            paras = [{"align": "left", "runs": [dict(paras[0]["runs"][0], t=ctx.get("footer", ""))]}]
        elif role == "page":
            r0 = paras[0]["runs"][0]
            paras = [{"align": paras[0]["align"], "runs": [dict(r0, t=f"{ctx.get('page', 0):02d}")]}]
        st = (f'left:{sh["x"]}px;top:{sh["y"]}px;width:{sh["w"]}px;height:{sh["h"]}px;'
              + (f'background:{sh["fill"]};' if sh.get("fill") else "")
              + (f'border:{max(1, sh.get("lw") or 1):.1f}px solid {sh["line"]};' if sh.get("line") else "")
              + (f'justify-content:{ {"middle": "center", "bottom": "flex-end"}.get(sh.get("anchor"), "flex-start") };'))
        pad = sh.get("pad") or [7, 4, 7, 4]
        st += f'padding:{pad[1]}px {pad[2]}px {pad[3]}px {pad[0]}px;'
        body = "".join(_html_para(p, facts) for p in paras)
        out.append(f'<div class="tgb-s" style="{st}">{body}</div>')
    return f'<div class="tgb" style="background:{s.get("bg") or "#FFFFFF"}">{"".join(out)}</div>'


def _html_para(p: dict, facts: dict) -> str:
    runs = "".join(f'<span style="font-size:{(r.get("size") or 14) * PT:.1f}px;{"font-weight:700;" if r.get("bold") else ""}'
                   f'{"color:" + r["color"] + ";" if r.get("color") else ""}">{_mark(fill(r["t"], facts))}</span>'
                   for r in p["runs"])
    return f'<p style="text-align:{p.get("align", "left")}">{runs or "&nbsp;"}</p>'


def _mark(t: str) -> str:
    return re.sub(r"(\[확인 필요[^\]]*\])", r'<b class="todo">\1</b>', html.escape(t))


def _svg_line(sh: dict) -> str:
    x1, y1, x2, y2 = sh["x1"], sh["y1"], sh["x2"], sh["y2"]
    x0, y0 = min(x1, x2) - 8, min(y1, y2) - 8
    w, h = abs(x2 - x1) + 16, abs(y2 - y1) + 16
    c = sh.get("color") or "#999"
    mk = (f'<defs><marker id="a{int(x1)}{int(y1)}" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto">'
          f'<path d="M0,0 L8,4 L0,8 z" fill="{c}"/></marker></defs>') if sh.get("arrow") else ""
    end = f' marker-end="url(#a{int(x1)}{int(y1)})"' if sh.get("arrow") else ""
    return (f'<svg class="tgln" style="left:{x0}px;top:{y0}px" width="{w}" height="{h}">{mk}'
            f'<line x1="{x1 - x0}" y1="{y1 - y0}" x2="{x2 - x0}" y2="{y2 - y0}" stroke="{c}" stroke-width="{sh.get("width", 1.5) * PT:.1f}"{end}/></svg>')


def _html_table(sh: dict, facts: dict) -> str:
    cols = "".join(f'<col style="width:{w}px">' for w in sh["cols"])
    rows = []
    for r in sh["rows"]:
        tds = "".join(f'<td style="height:{r["h"]}px;{"background:" + c["fill"] + ";" if c.get("fill") else ""}'
                      f'{"color:" + c["color"] + ";" if c.get("color") else ""}font-size:{(c.get("size") or 14) * PT:.1f}px;'
                      f'{"font-weight:700;" if c.get("bold") else ""}text-align:{c.get("align", "left")}">{_mark(fill(c["t"], facts))}</td>'
                      for c in r["cells"])
        rows.append(f"<tr>{tds}</tr>")
    return (f'<table class="tgt" style="left:{sh["x"]}px;top:{sh["y"]}px;width:{sh["w"]}px">'
            f'<colgroup>{cols}</colgroup>{"".join(rows)}</table>')


def _chart_geo(sh: dict) -> dict:
    cats = sh.get("categories") or []
    n = max(1, len(cats))
    horiz = sh.get("kind", "").startswith("BAR")
    return {"cats": cats, "n": n, "horiz": horiz, "color": next((s.get("color") for s in sh.get("series") or [] if s.get("color")), "#999999")}


def _html_chart(sh: dict) -> str:
    g = _chart_geo(sh)
    x, y, w, h = sh["x"], sh["y"], sh["w"], sh["h"]
    parts = []
    if g["horiz"]:
        bh = (h - 40) / g["n"]
        for i, c in enumerate(g["cats"]):
            yy = y + 10 + i * bh
            parts.append(f'<div class="tgc-l" style="left:{x}px;top:{yy}px;width:140px;height:{bh}px">{html.escape(c)}</div>'
                         f'<div class="tgc-b" style="left:{x + 150}px;top:{yy + bh * 0.25}px;width:{(w - 170) * 0.6}px;height:{bh * 0.5}px;border-color:{g["color"]}"></div>')
    else:
        bw = (w - 40) / g["n"]
        for i, c in enumerate(g["cats"]):
            xx = x + 20 + i * bw
            parts.append(f'<div class="tgc-b" style="left:{xx + bw * 0.25}px;top:{y + h * 0.35}px;width:{bw * 0.5}px;height:{h * 0.5}px;border-color:{g["color"]}"></div>'
                         f'<div class="tgc-l" style="left:{xx}px;top:{y + h * 0.87}px;width:{bw}px;height:24px;text-align:center">{html.escape(c)}</div>')
    parts.append(f'<div class="tgc-n" style="left:{x}px;top:{y + h * 0.42 if not g["horiz"] else y + h / 2 - 16}px;width:{w}px">'
                 f'<b class="todo">[확인 필요: 견적·확약 수치로 그래프 작성]</b></div>')
    return "".join(parts)


CSS = """
.tgb{position:absolute;inset:0;font-family:var(--font);word-break:keep-all}
.tgb-s{position:absolute;display:flex;flex-direction:column;box-sizing:border-box;overflow:hidden}
.tgb-s p{margin:0;line-height:1.28}
.tgp{position:absolute;background-size:cover;border-radius:4px}.tgl{position:absolute}
.tgln{position:absolute;overflow:visible}
.tgt{position:absolute;border-collapse:collapse;table-layout:fixed}.tgt td{border:1px solid rgba(0,0,0,.12);padding:4px 10px;vertical-align:middle;line-height:1.25}
.tgc-b{position:absolute;border:2px dashed;border-radius:3px;background:rgba(0,0,0,.04)}
.tgc-l{position:absolute;display:flex;align-items:center;font-size:15px;color:#3B4A44}
.tgc-n{position:absolute;text-align:center;font-size:15px}
.tgb .todo{color:#C2410C;font-weight:700}
"""


# ── PPTX ───────────────────────────────────────────────────
def to_pptx(x, s, ref: str, ctx: dict) -> None:
    """x: proposal_export 의 그리기 도구(X·Y·text·box·_logo). s: 슬라이드."""
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_CONNECTOR
    from pptx.oxml.ns import qn
    from pptx.util import Pt

    spec = get(ref)
    if not spec:
        return
    facts = ctx.get("facts") or {}
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = RGBColor.from_string((spec.get("bg") or "#FFFFFF").lstrip("#"))
    for sh in spec["shapes"]:
        kind = sh["type"]
        if kind == "pic":
            if sh.get("src") and Path(sh["src"]).exists():
                s.shapes.add_picture(sh["src"], x.X(sh["x"]), x.Y(sh["y"]), x.X(sh["w"]), x.Y(sh["h"]))
                continue
            if sh["w"] > 250 and ctx.get("art_path"):
                _crop_pic(x, s, ctx["art_path"], sh, ctx.get("art_pos", "center"))
            elif sh["w"] <= 250:
                x._logo(s, False, None)
            continue
        if kind == "line":
            ln = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, x.X(sh["x1"]), x.Y(sh["y1"]), x.X(sh["x2"]), x.Y(sh["y2"]))
            ln.line.color.rgb = RGBColor.from_string((sh.get("color") or "#999999").lstrip("#"))
            ln.line.width = Pt(sh.get("width") or 1.5)
            if sh.get("arrow"):
                lnx = ln.line._get_or_add_ln()
                lnx.append(lnx.makeelement(qn("a:tailEnd"), {"type": "triangle"}))
            continue
        if kind == "table":
            _pptx_table(x, s, sh, facts)
            continue
        if kind == "chart":
            g = _chart_geo(sh)
            for i, c in enumerate(g["cats"]):
                if g["horiz"]:
                    bh = (sh["h"] - 40) / g["n"]
                    yy = sh["y"] + 10 + i * bh
                    x.text(s, sh["x"], yy, 140, bh, c, 11, False, "#3B4A44", anchor="middle")
                    x.box(s, sh["x"] + 150, yy + bh * 0.25, (sh["w"] - 170) * 0.6, bh * 0.5, "#F1F1F1", g["color"], rounded=False)
                else:
                    bw = (sh["w"] - 40) / g["n"]
                    xx = sh["x"] + 20 + i * bw
                    x.box(s, xx + bw * 0.25, sh["y"] + sh["h"] * 0.35, bw * 0.5, sh["h"] * 0.5, "#F1F1F1", g["color"], rounded=False)
                    x.text(s, xx, sh["y"] + sh["h"] * 0.87, bw, 24, c, 11, False, "#3B4A44", align="center")
            x.text(s, sh["x"], sh["y"] + sh["h"] / 2 - 14, sh["w"], 28, "[확인 필요: 견적·확약 수치로 그래프 작성]", 11, True, None, align="center")
            continue
        role = _is_head(sh)
        paras = sh.get("paras") or []
        if role == "eyebrow":
            paras = [{"align": "left", "runs": [dict(paras[0]["runs"][0], t=ctx.get("eyebrow", ""))]}]
        elif role == "footer":
            paras = [{"align": "left", "runs": [dict(paras[0]["runs"][0], t=ctx.get("footer", ""))]}]
        elif role == "page":
            paras = [{"align": paras[0]["align"], "runs": [dict(paras[0]["runs"][0], t=f"{ctx.get('page', 0):02d}")]}]
        if sh.get("fill") or sh.get("line"):
            x.box(s, sh["x"], sh["y"], sh["w"], sh["h"], sh.get("fill"), sh.get("line"), rounded=False)
        if paras:
            pad = sh.get("pad") or [7, 4, 7, 4]
            lines = [tuple((fill(r["t"], facts), r.get("size") or 14, bool(r.get("bold")), r.get("color")) for r in p["runs"]) or ((" ", 12, False, None),)
                     for p in paras]
            al = {"left": None, "center": "center", "right": "right"}.get(paras[0].get("align", "left"))
            x.text(s, sh["x"] + pad[0], sh["y"] + pad[1], max(10, sh["w"] - pad[0] - pad[2]), max(10, sh["h"] - pad[1] - pad[3]),
                   lines, align=al, anchor={"middle": "middle", "bottom": "bottom"}.get(sh.get("anchor")), spacing=1.1)


def _pptx_table(x, s, sh: dict, facts: dict) -> None:
    from pptx.dml.color import RGBColor
    from pptx.util import Pt

    rows, cols = len(sh["rows"]), len(sh["cols"])
    gt = s.shapes.add_table(rows, cols, x.X(sh["x"]), x.Y(sh["y"]), x.X(sum(sh["cols"])), x.Y(sum(r["h"] for r in sh["rows"]))).table
    for j, w in enumerate(sh["cols"]):
        gt.columns[j].width = x.X(w)
    for i, r in enumerate(sh["rows"]):
        gt.rows[i].height = x.Y(r["h"])
        for j, c in enumerate(r["cells"][:cols]):
            cell = gt.cell(i, j)
            if c.get("fill"):
                cell.fill.solid()
                cell.fill.fore_color.rgb = RGBColor.from_string(c["fill"].lstrip("#"))
            tf = cell.text_frame
            tf.paragraphs[0].text = ""
            x.runs(tf.paragraphs[0], fill(c["t"], facts), c.get("size") or 12, bool(c.get("bold")), c.get("color"))
            for run in tf.paragraphs[0].runs:
                run.font.size = Pt(c.get("size") or 12)


def _crop_pic(x, s, path: str, sh: dict, pos: str) -> None:
    import tempfile

    from PIL import Image

    with Image.open(path) as im:
        im = im.convert("RGB")
        W, H = im.size
        want = sh["w"] / sh["h"]
        cw = min(W, int(H * want))
        left = {"right": W - cw, "left": 0}.get(pos.split()[0], (W - cw) // 2)
        crop = im.crop((left, 0, left + cw, H))
        tmp = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
        crop.save(tmp.name, "JPEG", quality=88)
    s.shapes.add_picture(tmp.name, x.X(sh["x"]), x.Y(sh["y"]), width=x.X(sh["w"]), height=x.Y(sh["h"]))


def art_pos(occ_facts: dict) -> str:
    """표지 그림에서 사물이 있는 쪽 (글자 반대쪽)."""
    al = ((occ_facts or {}).get("gpt") or {}).get("align", "left")
    return {"left": "right center", "right": "left center"}.get(al, "center center")
