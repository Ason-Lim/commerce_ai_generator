"""기념품 상품 키워드 학습 (2026-11-30 사용자 승인 — 제안 순서 ①~⑥).

① 키워드 사전   data/gift_keywords.json (시드) + data_dir()/gift_keywords/custom.json (사람이 승인한 추가 키워드·제외어)
② 수요 점수     네이버 데이터랩 쇼핑인사이트(분야별 키워드 클릭 추이) — 최근 8주 · 지난해 기념일 전 4주(설날·근로자의날·추석)
③ 채택 기록     콘솔 작업(고른 상품)에서 키워드별 채택 수
④ 상품명 분류   규칙(사전·GROUP_RULES)으로 못 나눈 이름만 AI(Claude)가 상품군·기념품 여부를 판정 → class_cache.json 에 저장해 다시 묻지 않음
⑤ 정확도 점검   사람이 단 정답(labels.json)과 분류 결과를 견줘 맞는 비율
⑥ 검색어 만들기 상품군마다 (수요 점수 + 채택) 상위 키워드로 검색어 — 박문각·장작 같은 엉뚱한 검색을 줄인다

새 키워드·제외어는 자동으로 넣지 않는다 — '키워드 추가 제안'으로 보여 주고 사람이 '키워드 추가: X > 상품군'으로 승인한다.
"""
from __future__ import annotations

import json
import logging
import os
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

log = logging.getLogger(__name__)
SEED = Path(__file__).parent / "data" / "gift_keywords.json"
DATALAB = "https://openapi.naver.com/v1/datalab/shopping/category/keywords"
# 지난해 기념일 (수요 점수의 '시기' 창 — 그 날 전 4주). 공고의 기념일 이름으로 고른다.
OCCASION_DAYS = {"설날": "2026-02-17", "설": "2026-02-17", "근로자의날": "2026-05-01", "추석": "2026-09-25"}


def _dir() -> Path:
    from app.admin.shared.config import data_dir

    d = data_dir() / "gift_keywords"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _load(name: str, default):
    p = _dir() / name
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default
    except ValueError:
        return default


def _save(name: str, data) -> None:
    (_dir() / name).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


# ── ① 키워드 사전 ────────────────────────────────────────────
_MEMO: dict = {"key": None, "val": None}


def dictionary() -> dict:
    """시드 + 사람이 승인한 추가 (custom.json: {'add': [{group, kw, syn}], 'exclude': [...]}). 파일이 바뀔 때만 다시 읽는다."""
    cp = _dir() / "custom.json"
    key = (SEED.stat().st_mtime, cp.stat().st_mtime if cp.exists() else 0, str(cp))
    if _MEMO["key"] == key:
        return json.loads(json.dumps(_MEMO["val"]))
    d = json.loads(SEED.read_text(encoding="utf-8"))
    cu = _load("custom.json", {"add": [], "exclude": []})
    for a in cu.get("add") or []:
        lst = d["groups"].setdefault(a["group"], [])
        if not any(x["kw"] == a["kw"] for x in lst):
            lst.append({"kw": a["kw"], "syn": a.get("syn") or [], "q": a.get("q") or "{kw}", "custom": True})
    d["exclude"] = list(dict.fromkeys(d["exclude"] + (cu.get("exclude") or [])))
    _MEMO.update(key=key, val=d)
    return json.loads(json.dumps(d))


def _word_rx(w: str) -> str:
    w = re.escape(w).replace(r"\ ", r"\s*")
    return rf"(?<![가-힣]){w}(?![가-힣])" if len(w) <= 1 else w     # '배'·'김'·'차'는 낱말 하나로만


def group_by_words(name: str | None) -> str | None:
    """사전 낱말로 상품군 (못 정하면 None). 2026-11-30 ④: 예외 규칙 → 머리 명사(마지막 상품 낱말) 순으로 정한다."""
    return resolve(name)["group"]


# ── ④ 오분류 예외 (2026-11-30, GPT 사전 설계 6절) ──────────────────
# 한국어 상품명은 머리 명사가 뒤에 온다 ('비타민 볼펜' = 볼펜, '텀블러 모양 가습기' = 가습기). 그래서
#   1) overrides(긴 복합어 예외)가 맞으면 그것,
#   2) 아니면 이름 속 상품 낱말 가운데 가장 뒤의 것 — 단 '모양·향·증정·포함' 앞의 낱말과 '보냉백' 같은 구성 말은 보조로 뺀다.
# 홍삼·비타민 낱말만으로 건강기능식품을 확정하지 않는다 → 건강식품이면 check 에 '표시 확인'을 남긴다.
HEALTH_CHECK = "건강 관련 식품 — 건강기능식품 여부는 상품 상세의 표시(인증 마크·신고번호)로 확인"


def _matches(t: str, extra: list[tuple[str, list[str]]] | None = None) -> list[dict]:
    """이름 속 상품 낱말 위치 [{g, kw, sub, a, b}] — 사전(낱말 경계) + extra(evidence.GROUP_RULES 같은 부분일치 말)."""
    out = []
    for g, items in dictionary()["groups"].items():
        for it in items:
            for w in [it["kw"], *it.get("syn", [])]:
                rx = _strict_rx(w) if it.get("strict") else _word_rx(w)
                out += [{"g": g, "kw": it["kw"], "sub": it.get("sub"), "a": m.start(), "b": m.end()} for m in re.finditer(rx, t)]
    for g, words in extra or []:
        for w in words:
            ww = w.strip()
            if not ww:
                continue
            for m in re.finditer(re.escape(ww), t):
                if w.endswith(" ") and t[m.end():m.end() + 1] not in ("", " "):
                    continue                                   # '배 '·'차 ' 처럼 낱말 하나로만 쓰는 말
                out.append({"g": g, "kw": ww, "sub": None, "a": m.start(), "b": m.end()})
    return out


def resolve(name: str | None, extra: list[tuple[str, list[str]]] | None = None) -> dict:
    """{group, sub, kw, why, check} — group 이 None 이면 못 정했거나(낱말 없음) 사람이 확인할 상품."""
    t = name or ""
    d = dictionary()
    for o in d.get("overrides") or []:
        if re.search(o["re"], t):
            return {"group": o.get("group"), "sub": o.get("sub"), "kw": o.get("kw"), "why": o.get("why") or "예외 규칙",
                    "check": o.get("check")}
    ms = _matches(t, extra)
    if not ms:
        return {"group": None, "sub": None, "kw": None, "why": None, "check": None}
    # 긴 낱말이 짧은 낱말을 품으면 긴 것만 ('보온병' 안의 '병', '호텔수건' 안의 '수건'은 같은 자리)
    ms = [m for m in ms if not any(o is not m and o["a"] <= m["a"] and m["b"] <= o["b"] and (o["b"] - o["a"]) > (m["b"] - m["a"])
                                   for o in ms)]
    aux = tuple(d.get("aux_after") or ())
    acc = set(d.get("accessory") or ())

    def is_aux(m: dict) -> bool:
        rest = t[m["b"]:].lstrip()
        return any(rest.startswith(w) for w in aux)

    main = [m for m in ms if not is_aux(m)] or ms
    heads = [m for m in main if m["kw"] not in acc and t[m["a"]:m["b"]] not in acc] or main
    h = max(heads, key=lambda m: (m["a"], m["b"] - m["a"]))
    why = None
    if len({m["g"] for m in ms}) > 1:
        why = f"머리 명사 '{t[h['a']:h['b']]}' 기준 (다른 낱말은 성분·모양·구성으로 봄)"
    return {"group": h["g"], "sub": h["sub"], "kw": h["kw"], "why": why,
            "check": HEALTH_CHECK if h["g"] == "건강식품" else None}


def _strict_rx(w: str) -> str:
    """'용과'·'리치'처럼 다른 낱말 안에 잘 들어가는 말 ('사용과', '리치한') — 앞뒤가 한글이 아닐 때만."""
    return rf"(?<![가-힣]){re.escape(w)}(?![가-힣])"


def modifiers_in(name: str | None) -> dict:
    """상품 이름의 꾸밈말 (제작·행사·재질·포장·등급·브랜드·트렌드) — 후보 표시·검색어 조합용."""
    t = name or ""
    return {k: [w for w in ws if w in t] for k, ws in (dictionary().get("modifiers") or {}).items() if any(w in t for w in ws)}


def excluded(name: str | None) -> bool:
    return any(w in (name or "") for w in dictionary()["exclude"])


def add_keyword(kw: str, group: str, syn: list[str] | None = None) -> dict:
    d = dictionary()
    if group not in d["groups"]:
        raise ValueError(f"상품군 이름을 확인해 주세요: {', '.join(d['groups'])}")
    cu = _load("custom.json", {"add": [], "exclude": []})
    cu["add"] = [a for a in cu.get("add") or [] if a["kw"] != kw] + [{"group": group, "kw": kw.strip()[:30], "syn": syn or []}]
    _save("custom.json", cu)
    return {"group": group, "kw": kw}


def add_exclude(word: str) -> None:
    cu = _load("custom.json", {"add": [], "exclude": []})
    cu["exclude"] = list(dict.fromkeys((cu.get("exclude") or []) + [word.strip()[:20]]))
    _save("custom.json", cu)


# ── ② 수요 점수 (네이버 데이터랩 쇼핑인사이트) ────────────────
def _post(body: dict) -> dict:
    import urllib.request

    cid, sec = os.getenv("NAVER_CLIENT_ID", "").strip(), os.getenv("NAVER_CLIENT_SECRET", "").strip()
    if not cid or not sec:
        raise RuntimeError("NAVER_CLIENT_ID·SECRET 이 .env 에 없어요")
    req = urllib.request.Request(DATALAB, data=json.dumps(body).encode(), method="POST", headers={
        "X-Naver-Client-Id": cid, "X-Naver-Client-Secret": sec, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:      # noqa: S310 — 고정된 https 주소
        return json.loads(r.read().decode("utf-8"))


def _windows(series: list[tuple[str, float]], today: date) -> dict:
    """주간 값 → 최근 8주 평균 · 기념일마다 그 날 전 4주 평균."""
    def mean(a, b):
        xs = [v for d, v in series if a <= d <= b]
        return round(sum(xs) / len(xs), 2) if xs else None
    out = {"recent": mean((today - timedelta(weeks=8)).isoformat(), today.isoformat())}
    for occ, d in OCCASION_DAYS.items():
        end = date.fromisoformat(d)
        out[occ] = mean((end - timedelta(weeks=4)).isoformat(), end.isoformat())
    return out


def refresh_demand(today: date | None = None, *, post=None, groups: list[str] | None = None) -> dict:
    """상품군마다 키워드 수요를 받아 demand.json 에 저장. 데이터랩은 한 번에 5개까지 · 값은 그 요청 안의 상대값이라
    상품군의 첫 키워드(기준)를 요청마다 넣어 기준이 같아지게 맞춘다 (상품군 안에서만 견준다)."""
    today = today or date.today()
    post = post or _post
    d = dictionary()
    out = _load("demand.json", {})
    calls, errors, sent = 0, [], []
    for g, items in d["groups"].items():
        if groups and g not in groups:
            continue
        gcid = d["datalab_cid"].get(g)
        if not gcid or not items:
            continue
        parts: dict[str, list] = {}                        # 2026-11-30 품목마다 네이버 쇼핑 분야가 다를 수 있다 (샴푸 = 화장품/미용)
        for it in items:
            parts.setdefault(it.get("cid") or gcid, []).append(it)
        res_g = {}
        for cid, its in parts.items():
            n_before = len(sent)
            res_g.update(_demand_part(its, cid, today, post, errors, g, sent))
            calls += len(sent) - n_before
        if res_g:
            out[g] = {"updated": today.isoformat(), "cid": gcid, "kw": res_g}
    _save("demand.json", out)
    return {"groups": len([g for g in out if not groups or g in groups]), "calls": calls, "errors": errors}


def _demand_part(items: list, cid: str, today: date, post, errors: list, g: str, sent: list) -> dict:
    """한 분야 안 키워드 — 첫 키워드를 요청마다 넣어 기준을 맞춘다 (분야가 다르면 서로 견주지 않음)."""
    anchor, rest = items[0], items[1:]
    base = None
    res_g: dict = {}
    for i in range(0, max(len(rest), 1), 4):
        batch = [anchor] + rest[i:i + 4]
        body = {"startDate": (today - timedelta(days=400)).isoformat(), "endDate": today.isoformat(), "timeUnit": "week",
                "category": cid, "keyword": [{"name": x["kw"], "param": [x["kw"]]} for x in batch]}   # 분야별 키워드는 검색어 1개씩만 받는다
        try:
            data = post(body)
            sent.append(cid)
        except Exception as e:  # noqa: BLE001
            log.info("데이터랩 %s 실패: %s", g, e)
            errors.append(f"{g}({cid}): {type(e).__name__} {str(e)[:60]}")
            break
        got = {r["title"]: [(p["period"], float(p["ratio"])) for p in r.get("data") or []] for r in data.get("results") or []}
        w = {k: _windows(v, today) for k, v in got.items()}
        a = (w.get(anchor["kw"]) or {}).get("recent") or 0
        if base is None:
            base = a or 1
        scale = (base / a) if a else 1.0
        for k, v in w.items():
            res_g[k] = {kk: (round(vv * scale, 2) if vv is not None else None) for kk, vv in v.items()}
    return res_g


def demand() -> dict:
    return _load("demand.json", {})


# ── ③ 채택 기록 ─────────────────────────────────────────────
def adoption() -> Counter:
    """저장된 작업(proposal_review 작업 파일)에서 고른 상품 이름 → 키워드별 채택 수."""
    from app.admin.b2b import evidence, proposal_review

    names = {}
    try:
        names = {c.candidate_id: c.name for c in evidence.all_candidates()}
    except Exception:  # noqa: BLE001
        pass
    cnt: Counter = Counter()
    d = dictionary()
    try:
        files = list(proposal_review.ws_dir().glob("*.json"))
    except Exception:  # noqa: BLE001
        files = []
    for f in files:
        try:
            ws = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        man = {m.get("candidate_id"): m.get("name") for m in ws.get("manual") or [] if isinstance(m, dict)}
        for cid in ws.get("picked") or []:
            nm = names.get(cid) or man.get(cid) or ""
            for items in d["groups"].values():
                for it in items:
                    if any(re.search(_word_rx(w), nm) for w in [it["kw"], *it.get("syn", [])]):
                        cnt[it["kw"]] += 1
    return cnt


# ── ⑥ 검색어 만들기 ──────────────────────────────────────────
def occasion_from(req=None, text: str = "") -> str | None:
    """수요 점수의 '시기' 창을 고를 기념일 (설날·추석·근로자의날). 2026-11-30 ②: 기념품 공고 사전의 행사·목적으로 판정
    ('설'은 '설 명절·설 선물·설맞이'처럼 문맥이 있을 때만 — '설치·시설·설계' 제외)."""
    from app.admin.b2b import gift_lexicon

    names = {"설": "설날", "추석": "추석", "근로자의 날": "근로자의날"}
    for p in gift_lexicon.purposes(text or ""):
        if p["purpose"] in names:
            return names[p["purpose"]]
    return None


def ranked(group: str, occasion: str | None = None) -> list[dict]:
    """상품군 안 키워드 순위 — 수요(시기 창이 있으면 그것, 없으면 최근 8주) + 채택 1건당 +10. 수요가 없으면 사전 순서."""
    items = dictionary()["groups"].get(group) or []
    dm = (demand().get(group) or {}).get("kw") or {}
    ad = adoption() if items else Counter()
    rows = []
    for i, it in enumerate(items):
        w = dm.get(it["kw"]) or {}
        dem = w.get(occasion) if occasion and w.get(occasion) is not None else w.get("recent")
        score = (dem or 0) + 10 * ad.get(it["kw"], 0) - i * 0.01          # 동점이면 사전 순서
        rows.append({**it, "sub": it.get("sub"), "demand": dem, "season": w.get(occasion) if occasion else None, "recent": w.get("recent"),
                     "adopted": ad.get(it["kw"], 0), "score": round(score, 2), "query": it.get("q", "{kw}").format(kw=it["kw"])})
    return sorted(rows, key=lambda r: -r["score"])


def queries(groups: list[str], occasion: str | None = None, per_group: int = 1) -> list[str]:
    out = []
    for g in groups:
        out += [r["query"] for r in ranked(g, occasion)[:per_group]]
    return list(dict.fromkeys(out))


# ── ④ 상품명 분류 (규칙 → AI, 저장) ──────────────────────────
CLASS_SYSTEM = """너는 기업 임직원 기념품·선물 상품 분류 담당이다. 상품명마다 상품군 하나와 기념품 적합 여부를 판정한다.
상품군: 신선식품, 가공식품, 건강식품, 생활용품, 주방용품, 가전제품, 레포츠용품, 기타.
기념품으로 맞지 않는 것(gift=false): 시험 문제집·교재, 연료(장작·숯), 차량 부품·교체용 소모품, 사료·농약, 업소용 대량 원료, 중고·렌탈.
JSON 하나만: {"items": [{"n": 1, "group": "주방용품", "gift": true}]}"""


def class_cache() -> dict:
    return _load("class_cache.json", {})


def ai_enabled() -> bool:
    return (os.getenv("B2B_AI_CLASSIFY") or "1").strip() != "0"


def classify(names: list[str], *, call=None, limit: int = 40) -> dict:
    """규칙으로 못 나눈 이름만 AI 에 묻고 저장. 반환 {이름: {group, gift, by}}. AI 를 못 쓰면 묻지 않는다."""
    cache = class_cache()
    if call is None and not ai_enabled():
        return {n: cache[n] for n in names if n in cache}
    todo = [n for n in dict.fromkeys(names) if n and n not in cache][:limit]
    if not todo:
        return {n: cache[n] for n in names if n in cache}
    user = "\n".join(f"{i}. {n[:80]}" for i, n in enumerate(todo, 1))
    try:
        if call is None:
            from app.admin.b2b import bid_qa

            data = bid_qa._talk_model(CLASS_SYSTEM, user)
        else:
            data = call(CLASS_SYSTEM, user)
    except Exception as e:  # noqa: BLE001
        log.info("상품명 분류 AI 실패: %s", e)
        data = None
    groups = set(dictionary()["groups"])
    for x in (data or {}).get("items") or []:
        try:
            n = todo[int(x["n"]) - 1]
        except (KeyError, ValueError, IndexError, TypeError):
            continue
        g = x.get("group") if x.get("group") in groups else None
        cache[n] = {"group": g, "gift": bool(x.get("gift", True)), "by": "ai"}
    _save("class_cache.json", cache)
    return {n: cache[n] for n in names if n in cache}


def group_cached(name: str | None) -> str | None:
    return (class_cache().get(name or "") or {}).get("group")


def not_gift_cached(name: str | None) -> bool:
    v = class_cache().get(name or "")
    return bool(v) and v.get("gift") is False


# ── ⑤ 정확도 ────────────────────────────────────────────────
def add_label(name: str, group: str | None, gift: bool = True) -> None:
    lab = _load("labels.json", [])
    lab = [x for x in lab if x["name"] != name] + [{"name": name[:120], "group": group, "gift": gift, "at": date.today().isoformat()}]
    _save("labels.json", lab)


def accuracy() -> dict:
    """정답(labels.json)과 지금 분류(규칙 → 저장된 AI 판정)를 견준다."""
    from app.admin.b2b.evidence import group_of
    from app.admin.b2b.sourcing_chat import NOT_GIFT

    lab = _load("labels.json", [])
    if not lab:
        return {"n": 0}
    g_ok = g_n = gift_ok = 0
    wrong = []
    for x in lab:
        pred_gift = not (NOT_GIFT.search(x["name"]) or excluded(x["name"]) or not_gift_cached(x["name"]))
        gift_ok += pred_gift == x["gift"]
        if x.get("group"):
            g_n += 1
            pg = group_of(x["name"])
            g_ok += pg == x["group"]
            if pg != x["group"]:
                wrong.append({"name": x["name"], "label": x["group"], "pred": pg})
    return {"n": len(lab), "gift_acc": round(gift_ok / len(lab), 3), "group_n": g_n,
            "group_acc": round(g_ok / g_n, 3) if g_n else None, "wrong": wrong[:10]}


# ── 추가 제안 (사람 승인 전) ──────────────────────────────────
STOP = re.compile(r"^(?:\d+[a-zA-Z가-힣]*|세트|선물|선물세트|기념품|증정|특가|무료배송|국내산|대용량|고급|프리미엄|[a-zA-Z]{1,2}|[가-힣])$")


def suggestions(limit: int = 15) -> dict:
    """모아 둔 후보 이름에서 사전에 없는 자주 나온 낱말 → 상품군별 추가 후보 · 기념품이 아니라 뺀 이름의 낱말 → 제외어 후보."""
    from app.admin.b2b import evidence
    from app.admin.b2b.evidence import group_of
    from app.admin.b2b.sourcing_chat import NOT_GIFT

    d = dictionary()
    known = ({w for items in d["groups"].values() for it in items for w in [it["kw"], *it.get("syn", [])]} | set(d["exclude"])
             | {w for ws in (d.get("modifiers") or {}).values() for w in ws})
    try:
        cands = evidence.all_candidates()
    except Exception:  # noqa: BLE001
        cands = []
    by_group: dict[str, Counter] = {}
    bad: Counter = Counter()
    cache = class_cache()
    for c in cands:
        toks = [t for t in re.split(r"[^\w가-힣]+", c.name or "") if len(t) >= 2 and not STOP.match(t) and t not in known]
        if NOT_GIFT.search(c.name or "") or (cache.get(c.name) or {}).get("gift") is False:
            bad.update(toks)
            continue
        g = group_of(c.name, c.category)
        if g:
            by_group.setdefault(g, Counter()).update(toks)
    return {"add": {g: [w for w, n in cnt.most_common(limit) if n >= 2][:8] for g, cnt in by_group.items()},
            "exclude": [w for w, n in bad.most_common(limit) if n >= 2][:10]}
