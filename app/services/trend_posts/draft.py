"""급상승 리포트 항목 → 트렌드 글 초안 (2026-11-20 프레임 0.4: 고지 → 질문과 조건부 답 → 트렌드 이유 → 선택 기준 →
구매 전 제약·결제 전 확인 → 근거 붙은 상품 → 레시피 → 가격 참고).

* 이유 문장은 리포트에 있는 데이터 사실만 쓴다(배수·시작일·순위·블로그 글 수).  원인은 AI 가 블로그 제목으로
  추정한 것이라 '추정'으로 적고, 공개 불가로 표시된 원인·'불명'은 쓰지 않는다 (surge.blog_draft 와 같은 기준).
* 외부 블로그·영상 글은 본문을 옮기지 않는다 — 초안에는 글 수만 쓰고 링크를 넣지 않는다.
* 상품은 공통 검색(search_products) 결과의 순서 그대로, 쿠팡 https 링크만 최대 4개.  가격은 확인 시각과 함께
  상품 칸에만 둔다(실시간 조회 가격은 조회한 시각).  제휴 여부로 고르거나 순서를 바꾸지 않는다.
* 레시피는 공공 레시피(source_level=source)이고 이름이 그 주제로 끝날 때만 붙인다 (1단계 '같은 요리만' 규칙).
"""
from __future__ import annotations

import re

from datetime import datetime, timezone

from app.services.commerce.nonfood import is_non_food_item
from app.services.trend_posts import frame, policy
from app.services.trend_posts.model import (HistoryEntry, Post, PostProduct, PostRecipe, PostSection, PostSource,
                                            kind_products, now_iso, post_id)

MAX_PRODUCTS = 5   # 2026-12-07 사용자: 2개뿐이면 고를 정보가 적다 — 다른 후보까지 5개, 다른 점을 함께
SOURCE_LABEL = {"naver_datalab": ("네이버 데이터랩 검색어 트렌드", "https://datalab.naver.com/"),
                "naver_food_rank": ("네이버 식품 검색어 순위", None),
                "naver_blog": ("네이버 블로그 검색 (글 제목·날짜만)", None),
                "youtube": ("유튜브 영상 제목·게시일", None)}


NO_CAUSE = {"site": "왜 늘었는지는 아직 확인되지 않았어요.", "blog": "- 왜 늘었는지는 아직 확인되지 않았어요."}


def cause_of(post: Post) -> str:
    """글의 '계기(추정)' 문장 (보류 글의 선물 변형 판단용). 없으면 ''."""
    return next((w for w in post.why if w.startswith("계기(추정)")), "")


def _md(day: str | None) -> str:
    return f"{int(day[5:7])}월 {int(day[8:10])}일" if day and len(day) >= 10 else ""


def why_lines(item: dict, data_until: str | None) -> list[str]:
    from app.services.trends.surge import _public

    kw = item["keyword"]
    until = f"{_md(data_until)}까지 " if data_until else ""
    lines = []
    if item.get("status") == "surging" and item.get("ratio_recent"):
        lines.append(f"{until}'{kw}' 네이버 검색량이 평소의 약 {item['ratio_recent']:.1f}배예요.")
    else:
        lines.append(f"'{kw}'{frame._j(kw, '은', '는')} 전에는 거의 검색되지 않다가 최근 검색되기 시작했어요.")
    if item.get("onset"):
        lines.append(f"검색이 늘기 시작한 때는 {_md(item['onset'])} 무렵이에요.")
    rank = item.get("rank_trend") or {}
    if rank.get("status") == "ok" and rank.get("first") and rank.get("last"):
        lines.append(frame.rank_sentence(_md(rank['first']['date']), rank['first']['rank'],
                                          _md(rank['last']['date']), rank['last']['rank']))
    blog = item.get("blog") or {}
    if blog.get("status") == "ok" and blog.get("last7"):
        lines.append(f"최근 이 단어가 들어간 블로그 글이 {blog['last7']}건 있었어요.")
    cause = item.get("cause")
    guess = frame.soften_guess(cause.get("cause")) if cause else None   # 2026-12-01: 판매 단정 빼고 '후기'→'블로그 글'
    if cause and cause.get("kind") != "불명" and _public(cause) and guess:
        lines.append(f"계기(추정): {guess} — 블로그 제목을 바탕으로 한 추정이라 확정된 사실은 아니에요.")
    else:                                     # 2026-11-20 v1.3: 계기가 없으면 없다고 (빈칸으로 두지 않음)
        lines.append(NO_CAUSE["site"])
    lines.append("숫자는 그 단어의 평소 검색량과 비교한 배수이고, 다른 단어와 검색량 크기를 비교한 값은 아니에요.")
    return lines


def products_from_result(result: dict | None, now: datetime | None = None, keyword: str | None = None,
                         limit: int = MAX_PRODUCTS) -> list[PostProduct]:
    checked = now_iso(now)
    out = []
    items = [it for it in (result or {}).get("items") or [] if it.get("section") == "picks"] + \
        [it for it in (result or {}).get("items") or [] if it.get("section") == "others"]
    metrics: list[dict] = []
    for it in items:
        offer, prod = it.get("offer") or {}, it.get("product") or {}
        url = offer.get("product_url")
        if not url or not policy.coupang_url(url):
            continue
        if is_non_food_item(prod.get("title"), prod.get("category")):   # 2026-11-21 씨앗·모종 등 재배용 제외
            continue
        out.append(PostProduct(
            title=prod.get("title") or "", url=url, platform=offer.get("platform") or "쿠팡",
            link_type=offer.get("link_type") or "direct", affiliate_program=offer.get("affiliate_program"),
            price_krw=offer.get("price_krw"), price_checked_at=offer.get("seen_at") or checked,
            rocket=offer.get("rocket"), keyword=keyword,
            free_shipping=offer.get("free_shipping") if isinstance(offer.get("free_shipping"), bool) else None,
            shipping_krw=offer.get("shipping_krw") if isinstance(offer.get("shipping_krw"), int) and offer["shipping_krw"] > 0
            else None,
            image_url=prod.get("image_url") if policy.coupang_image(prod.get("image_url")) else None,
            facts=frame.product_facts(prod.get("title") or "", offer.get("rocket"))))
        if len(out) > limit * 2:
            out.pop()
            break
        metrics.append({"per100": offer.get("per100g_krw"), "weight": prod.get("weight_g"), "title": prod.get("title") or ""})
    # 2026-12-07 사용자(해각포): 순살(깐 것)과 껍질째, 형태가 나뉘면 형태마다 대표를 앞에 두고 왜 그렇게 골랐는지 밝힌다
    order = form_first([form_of(m["title"]) for m in metrics])
    out, metrics = [out[i] for i in order][:limit], [metrics[i] for i in order][:limit]
    forms = [form_of(m["title"]) for m in metrics]
    kinds = list(dict.fromkeys(f for f in forms if f))
    for i, f in enumerate(forms):
        if f and len(kinds) >= 2:
            first = forms.index(f) == i
            out[i].facts = list(out[i].facts) + [
                f"손질 형태: {FORM_TEXT[f]}" + (f" — 손질 형태({'·'.join(FORM_SHORT[k] for k in kinds)})가 달라 형태마다 골랐어요"
                                              if first else "")]
        if m := _COUNT_NOTE.search(metrics[i]["title"]):
            out[i].facts = list(out[i].facts) + [
                f"수량 표기: '{m.group(0).strip()}' — 무엇을 세는 말인지(원물 마릿수·살 조각 수)는 판매자 확인이 필요해요"]
    # 2026-12-08: 다른 종류(머랭롤 글의 머랭쿠키)는 '다른 점'(가장 싸요·가장 커요) 비교에서 뺀다 — 본 상품끼리만
    from app.services.chat import explain

    fm = explain.asked_form(keyword or "")
    same = [i for i, m in enumerate(metrics) if not (fm and explain.form_mismatch(m["title"], *fm))]
    notes = compare_notes([metrics[i] for i in same], [forms[i] for i in same])
    for i, note in zip(same, notes):
        if note:
            out[i].facts = list(out[i].facts) + [f"다른 점: {note}"]
    return kind_split(out, keyword)


ALT_KIND = "다른 종류"     # pairing 이름 앞말 — '다른 종류 — 머랭쿠키'


def kind_split(products: list[PostProduct], keyword: str | None) -> list[PostProduct]:
    """2026-12-08 GPT 검토(머랭롤 리포트): '머랭롤' 글의 대표 사진·추천·비교가 머랭쿠키 중심이었다.
    키워드가 재료+형태(머랭+롤)이고 상품명이 같은 재료의 다른 형태(머랭쿠키)면 본 상품에서 빼 '다른 종류' 묶음으로 —
    같은 순위·단가 비교에 넣지 않고, 대표 사진·본문 사실에도 쓰지 않는다. 맞는 상품이 하나뿐이면 하나만 본 상품."""
    from app.services.chat import explain

    fm = explain.asked_form(keyword or "")
    if not fm:
        return products
    mains, alts = [], []
    for p in products:
        if p.pairing:
            mains.append(p)
            continue
        other = explain.form_mismatch(p.title, *fm)
        if other:
            alts.append(p.model_copy(update={
                "pairing": f"{ALT_KIND} — {other}",
                "pairing_why": f"'{keyword}'로 찾다 함께 나온 상품이에요. {keyword}{explain.wa(keyword)} 다른 종류라 위 후보와 "
                               "같은 순위·단가로 견주지 않았어요 — 이 종류를 찾으시는 분만 참고하세요."}))
        else:
            mains.append(p)
    return mains + alts


# 껍질이 있는 수산물·건어물 — 상품명 표기로 '깐 것·순살' / '껍질째' 를 나눈다.
# 2026-12-07 GPT 검토: 표기가 없으면 껍질째가 아니라 '손질 상태 미확인' ('말린 홍게다리'만으로 껍질 포함 여부를 정하지 않음).
_PEELED = re.compile(r"깐\s*거|깐\s*것|깐\s*살|순살|탈각|살만|발라\s*낸|다리\s*살|게살")
_SHELL = re.compile(r"껍질\s*째|껍데기\s*째|껍질\s*포함|통\s*다리|통째")
_SHELLFISH = re.compile(r"게\s*다리|해각포|홍게|대게|꽃게|킹크랩|새우|랍스터|가재")
FORM_TEXT = {"peeled": "상품명에 깐 것·순살 표기",
             "shell": "상품명에 껍질째·통다리 표기 (껍질 무게가 중량에 들어가요)",
             "unknown": "손질 상태 미확인 (상품명에 깐 것·껍질째 표기 없음 — 상세 사진·옵션 확인)"}
FORM_SHORT = {"peeled": "깐 것", "shell": "껍질째", "unknown": "미확인"}
# '원물 30~45미내외' — 무엇을 세는 말인지(원물 마릿수·살 조각 수) 판매자 확인 전에는 해석하지 않는다
_COUNT_NOTE = re.compile(r"(?:원물\s*)?\d+\s*[~\-]\s*\d+\s*미\s*(?:내외)?|\d+\s*미\s*내외")


def form_of(title: str) -> str | None:
    t = title or ""
    if _PEELED.search(t):
        return "peeled"
    if _SHELL.search(t):
        return "shell"
    if _SHELLFISH.search(t):
        return "unknown"
    return None


def form_first(forms: list[str | None]) -> list[int]:
    """형태가 둘 이상이면 형태마다 첫 상품을 앞으로 (나머지는 원래 순서)."""
    kinds = list(dict.fromkeys(f for f in forms if f))
    if len(kinds) < 2:
        return list(range(len(forms)))
    heads = [forms.index(k) for k in kinds]
    return heads + [i for i in range(len(forms)) if i not in heads]


_ORIGIN = re.compile(r"(국내산|국산|중국산|러시아산|미국산|캐나다산|노르웨이산|칠레산|베트남산|태국산|인도네시아산|페루산|"
                     r"호주산|뉴질랜드산|일본산|스페인산|수입)")


def compare_notes(rows: list[dict], forms: list[str | None] | None = None) -> list[str | None]:
    """2026-12-07 사용자: 왜 앞 상품보다 뒤인지 — '1번보다 100g당 …원 비싸요' · '양이 적어요' · '국내산이 아니에요'.
    상품명 표기·검색 결과 값만 쓴다 (확인 안 된 것은 말하지 않음). 1번은 기준이라 비워 둔다."""
    notes: list[str | None] = [None] * len(rows)
    if len(rows) < 2:
        return notes
    weights = sorted(r["weight"] for r in rows if r.get("weight"))
    mid = weights[len(weights) // 2] if weights else None
    domestic_any = any(_origin(r["title"]) == "국내산" for r in rows)
    forms = forms or [None] * len(rows)
    for i, r in enumerate(rows[1:], start=1):
        bits = []
        # 형태가 다르면(살만 vs 껍질째) 그 형태의 첫 상품과 견준다 — 껍질 무게 때문에 100g당 값을 그대로 견줄 수 없다
        same_kind = forms[0] == forms[i] and forms[i] != "unknown"
        base_i = 0 if not forms[i] or same_kind else (forms.index(forms[i]) if forms[i] != "unknown" else i)
        if base_i == i:
            if r.get("per100") and rows[0].get("per100"):
                bits.append("1번과 손질 형태가 다르거나 확인되지 않아 100g당 값을 그대로 견주지 않았어요 (손질 형태가 같은 상품끼리 견줘요)")
            o = _origin(r["title"])
            if domestic_any and o and o != "국내산":
                bits.append(f"국내산이 아니에요 ({o} 표기)")
            notes[i] = " · ".join(bits) or None
            continue
        base = rows[base_i]
        n = base_i + 1
        if r.get("per100") and base.get("per100") and r["per100"] > base["per100"] * 1.1:
            bits.append(f"{n}번보다 100g당 {r['per100'] - base['per100']:,}원 비싸요")
        elif not r.get("per100") and base.get("per100"):
            bits.append("상품명에 중량이 없어 100g당 값을 견주지 못했어요")
        if r.get("weight") and mid and r["weight"] < mid * 0.5:
            bits.append(f"양이 적은 편이에요 ({int(r['weight']):,}g)")
        o = _origin(r["title"])
        if domestic_any and o and o != "국내산":
            bits.append(f"국내산이 아니에요 ({o} 표기)")
        notes[i] = " · ".join(bits) or None
    return notes


def _origin(title: str) -> str | None:
    m = _ORIGIN.search(title or "")
    if not m:
        return None
    return "국내산" if m.group(1) in ("국내산", "국산") else m.group(1)


def recipe_from_result(result: dict | None, topic: str) -> PostRecipe | None:
    for it in (result or {}).get("items") or []:
        if "recipe_id" not in it or it.get("source_level") != "source":
            continue
        name = (it.get("title") or "").strip()
        if not name.replace(" ", "").endswith(topic.replace(" ", "")):
            continue
        return PostRecipe(name=name, source_label=it.get("source_name") or it.get("provider") or "",
                          recipe_id=it.get("recipe_id"),
                          ingredients=[i.get("name") for i in it.get("ingredients") or [] if i.get("name")][:12],
                          step_count=len(it.get("steps") or []))
    return None


def frame04_summary(topic: str, recipe, has_products: bool) -> str:
    """프레임 0.4 도입 — 본문에 실제로 있는 것만 예고 (2026-12-01: 레시피가 없는데 '함께 볼 레시피'라고 썼다 — 외부 검토)."""
    what = "레시피와 상품" if recipe and has_products else "레시피" if recipe else "상품" if has_products else None
    return (f"'{topic}' 검색이 왜 늘었는지 데이터로 보고, 함께 볼 {what}{frame._j(what, '을', '를')} 정리했어요." if what
            else f"'{topic}' 검색이 왜 늘었는지 데이터로 봤어요.")


def apply_conclusion(post: Post, conclusion: str) -> Post:
    """2026-11-20 결론을 바꾸면 글 틀 칸을 다시 만든다. hold = 구매를 이끄는 요소(상품 비교 안내·옵션/결제 확인·
    구매 전 제약·상품 절)를 모두 빼고 보류 결론 · buy = 상품 기준으로 원래 틀. [광고]·고지는 service.update 가 맞춘다.
    (질문·답·절·제약을 사람이 고쳤다면 결론을 바꿀 때 다시 써진다 — 기록에 남긴다.)"""
    from app.services.trend_posts import templates
    if post.format == "report":                  # 2026-11-21 보고서형은 데이터 절을 두고 기준·결론 칸만
        from app.services.trend_posts import report
        return report.apply_conclusion(post, conclusion)
    status = "new" if post.topic_kind == "viral" else None
    if conclusion == "hold":
        ch = templates.hold(post.topic, status=status, channel="site", cause=cause_of(post))
        return post.model_copy(update={
            "conclusion": "hold", "title": ch.title, "template": ch.id, "topic_kind": ch.kind,
            "summary": f"'{post.topic}' 검색이 왜 늘었는지 데이터로 보고, 지금 꼭 사야 하는지 정리했어요.",
            "question": ch.question, "answer": ch.answer, "criteria": ch.criteria,
            "constraints": [], "checklist": None,
            "sections": [PostSection(heading=h, items=lines) for h, lines in ch.sections]})
    prods = kind_products(post.products)       # 2026-12-08: 다른 종류(머랭롤 글의 머랭쿠키)는 글 틀·제목 근거에서 뺀다
    ch = templates.choose(post.topic, status=status, recipe=post.recipe, channel="site",
                          products=[{"title": p.title, "rocket": p.rocket} for p in prods])
    return post.model_copy(update={
        "conclusion": "buy", "title": ch.title, "template": ch.id, "topic_kind": ch.kind,
        "summary": frame04_summary(post.topic, post.recipe, bool(prods)),
        "question": frame.question(post.topic, "site", ch.kind), "criteria": frame.criteria(post.topic, "site", ch.kind),
        "answer": frame.answer(post.topic, bool(prods), any(p.rocket for p in prods), "site", ch.kind),
        "constraints": frame.constraints(post.topic, "site", ch.kind),
        "checklist": frame.checklist(post.topic, "site") if prods else None,
        "sections": [PostSection(heading=h, items=lines) for h, lines in ch.sections]})


def build(item: dict, data_until: str | None, *, products: list[PostProduct] = (), recipe: PostRecipe | None = None,
          now: datetime | None = None, sources: dict | None = None, template: str | None = None,
          format: str | None = None, recent_types: list[str] | None = None) -> Post:
    """format: 'report'(보고서형 v1.0, 기본) · 'frame04'(프레임 0.4). 기본값은 report.default_format() (.env).
    recent_types: 최근 게시 글들의 유형(최근 순) — 2026-12-01 같은 유형이 이어지지 않게."""
    now = now or datetime.now(timezone.utc)
    topic = item["keyword"]
    day = (data_until or now.date().isoformat())[:10]
    products = [] if policy.is_alcohol(topic) else list(products)
    affiliate = any(p.link_type == "affiliate" for p in products)
    from app.services.trend_posts import templates
    same = kind_products(products)      # 2026-12-24: 다른 종류(머랭롤 글의 머랭쿠키)가 '두 상품의 차이'·'양'에 섞였다
    chosen = templates.choose(topic, status=item.get("status"), recipe=recipe, override=template, channel="site",
                              products=[{"title": p.title, "rocket": p.rocket} for p in same])
    kind = chosen.kind
    title = chosen.title
    used = [k for k in SOURCE_LABEL if k == "naver_datalab" or (sources or {}).get(k)]
    stamp = now_iso(now)
    from app.services.trend_posts import report
    fmt = format or report.default_format()
    if fmt == report.FORMAT:
        # 2026-12-01 글 유형: 근거에 맞는 것 중 최근 2편과 다른 것 먼저. 상품 비교형이면 글 틀도 06(두 상품 비교)으로.
        ptype = report.pick_type(report.qualifying_types(item, products, report.events_of(item), report.reading_lines(item),
                                                         recipe), recent_types)
        if ptype == "compare" and chosen.id != "06" and not template:
            chosen = templates.choose(topic, status=item.get("status"), recipe=recipe, override="06", channel="site",
                                      products=[{"title": p.title, "rocket": p.rocket} for p in same])
        rf = report.fields(item, data_until, products, kind, template=chosen.id, recipe=recipe, sections=chosen.sections,
                           post_type=ptype)
        rtitle = rf.pop("title")
        return Post(
            id=post_id(day, topic), topic=topic, data_until=data_until, tags=[topic],   # 12-04 해시태그 기본은 주제 (편집에서 더함)
            title=(policy.AD_PREFIX + " " + rtitle) if affiliate else rtitle,
            why=why_lines(item, data_until), recipe=recipe, products=products,
            sources=[PostSource(kind="data", label=SOURCE_LABEL[k][0], url=SOURCE_LABEL[k][1]) for k in used],
            disclosure=policy.disclosure_text() if affiliate else None, experience="data",
            topic_kind=kind, created_at=stamp, updated_at=stamp, **rf,
            history=[HistoryEntry(at=stamp, action="create",
                                  note=f"급상승 리포트 {data_until or ''} · 보고서형 {report.RULES_VERSION}"
                                       f" · {report.type_label(ptype, report.type_mode(ptype, products))}")])
    return Post(
        id=post_id(day, topic), topic=topic, data_until=data_until,
        title=(policy.AD_PREFIX + " " + title) if affiliate else title,
        summary=frame04_summary(topic, recipe, bool(products)),
        why=why_lines(item, data_until), recipe=recipe, products=products,
        sources=[PostSource(kind="data", label=SOURCE_LABEL[k][0], url=SOURCE_LABEL[k][1]) for k in used],
        disclosure=policy.disclosure_text() if affiliate else None,
        experience="data", question=frame.question(topic, "site", kind),
        answer=frame.answer(topic, bool(products), any(p.rocket for p in products), "site", kind),
        criteria=frame.criteria(topic, "site", kind), constraints=frame.constraints(topic, "site", kind),
        checklist=frame.checklist(topic, "site") if products else None,
        template=chosen.id, topic_kind=kind, format="frame04",
        sections=[PostSection(heading=h, items=lines) for h, lines in chosen.sections],
        created_at=stamp, updated_at=stamp,
        history=[HistoryEntry(at=stamp, action="create",
                              note=f"급상승 리포트 {data_until or ''} · 글 틀 {chosen.id} {chosen.name}"
                                   + (f" · {chosen.note}" if chosen.note else ""))])
