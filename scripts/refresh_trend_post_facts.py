"""트렌드 글에 저장된 문장을 2026-12-01 규칙으로 다시 계산 (외부 검토 1·2단계 — claude/trend_post_quality_plan_2026-12-01.md).

저장된 글의 '함께 움직인 신호'·AI 추정 문장·도입·글 틀 절은 만들 때 정해져서, 규칙을 고쳐도 저절로 바뀌지 않는다.
이 스크립트는 그 칸들을 지금 규칙으로 다시 계산해 **바뀌는 부분만 보여 준다**(기본: 보기만).

    uv run python scripts/refresh_trend_post_facts.py            # 모든 글 — 바뀔 내용 보기만
    uv run python scripts/refresh_trend_post_facts.py --apply    # 초안·반려 글에만 적용 (검토 기록에 남음)
    uv run python scripts/refresh_trend_post_facts.py --apply --with-title   # 유형에 맞춘 새 제목까지 적용

* 게시된 글은 고치지 않는다 — 관리자 화면에서 '내리기' → 이 스크립트 --apply → '검토 요청' → 승인 (정책 검사를 다시 거침).
* 보고서형 글의 데이터 문장은 그 글을 만들 때의 급상승 리포트(var/trends/surge_*.json, 같은 data_until)에서 다시 만든다.
  리포트 파일이 없으면 그 칸은 건너뛴다. 제목은 바꾸지 않는다(사람이 정함).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

EDITABLE = ("draft", "rejected")


def _surge_item(surge_dir: Path, data_until: str | None, keyword: str) -> dict | None:
    if not data_until:
        return None
    for p in sorted(surge_dir.glob("surge_????-??-??.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("data_until") == data_until:
            it = next((x for x in d.get("items") or [] if x.get("keyword") == keyword), None)
            if it:
                return it
    return None


def proposed(post, surge_dir: Path) -> dict:
    """바뀌는 칸만 {칸: 새 값}."""
    from app.services.trend_posts import purchase, report, templates
    from app.services.trend_posts.draft import frame04_summary

    from app.services.trend_posts.model import main_products

    mains = main_products(post.products)                    # 2026-12-03 함께 볼 재료는 비교·기준 계산에서 뺀다
    prods = [{"title": p.title, "rocket": p.rocket} for p in mains]
    new: dict = {}
    if post.format == "report":
        item = _surge_item(surge_dir, post.data_until, post.topic)
        if item:
            events = list(post.data_events)                      # 사람이 채운 행사·보도는 그대로
            # 2026-12-03 함께 확인한 원인 출처(data/keyword_events.csv) 중 글에 아직 없는 것을 더한다
            from app.services.trend_posts import keyword_events
            added = [x for x in report.events_of({"events": keyword_events.for_keyword(post.topic)})
                     if not any(x.split(" (출처: ")[-1] in e for e in events)]
            if added:
                events += added
                new["data_events"] = events
            reading = report.reading_lines(item)
            # 2026-12-01 3·4단계: 글 유형 · 검색량 흐름 · 품목 기준 (유형은 근거에 맞는 첫 번째 — 예전 글은 반복 막기 안 함)
            # 2026-12-03: 저장된 유형이 지금 규칙으로 더는 맞지 않으면(예: 같은 상품 1개·6개를 '두 상품 비교') 다시 고른다
            #             원인 출처가 새로 붙으면 원인 탐색형부터 다시 고른다
            q = report.qualifying_types(item, mains, events, reading, post.recipe)
            ptype = post.post_type if post.post_type in q and not added else report.pick_type(q)
            new["post_type"] = ptype
            new["trend_angle"] = report.trend_angle(item, events, reading)
            pur = purchase.section(ptype, post.topic, mains, post.recipe)
            new["purpose"] = pur.model_dump(mode="json") if pur else None
            if ptype != "compare" and post.template == "06":   # 비교가 아니게 되면 글 틀도 기본으로
                new["template"] = templates.choose(post.topic, status=item.get("status"), recipe=post.recipe,
                                                   products=prods).id
            new["data_change"] = report.change_lines(item, post.data_until)
            new["data_reading"] = reading
            new["data_unknown"] = report.unknown_lines(item, events, reading)
            new["summary_lines"] = report.summary_lines(item, post.data_until, events, reading, new["trend_angle"])
            new["search_series"] = [[x.get("date"), x.get("value")] for x in (item.get("series") or [])
                                    if isinstance(x, dict)][-60:]
            new["search_onset"] = item.get("onset")
            if ptype == "compare" and post.template != "06":      # 상품 비교형이면 글 틀도 06 (제목·비교 절이 맞게)
                new["template"] = "06"
            if post.conclusion != "hold":
                new["criteria"] = report.look_for(post.topic, post.topic_kind or "general", mains)
                ratio = f"{item['ratio_recent']:.1f}" if item.get("ratio_recent") else None
                t = report.title(post.topic, hold=False, has_events=bool(events), template=new.get("template", post.template),
                                 kind=post.topic_kind or "general", recipe=post.recipe, post_type=ptype,
                                 products=mains, ratio=ratio)
                new["title"] = f"[광고] {t}" if post.title.startswith("[광고]") else t
    elif post.conclusion != "hold":
        new["summary"] = frame04_summary(post.topic, post.recipe, bool(post.products))
    tid = new.get("template", post.template)
    if post.conclusion != "hold" and tid and tid not in templates.HOLD_NAMES:
        secs = templates.sections(tid, post.topic, post.topic_kind or "general", prods, post.recipe, "site")
        new["sections"] = [{"heading": h, "items": list(ls)} for h, ls in secs if ls]
    if post.intro:     # 2026-12-03 도입 문단이 있는 글 = 사람·Claude 가 다듬은 글 — 문장 칸은 두고 데이터 칸만 다시 계산
        for k in ("title", "criteria", "purpose", "summary_lines", "summary", "sections", "template", "data_unknown", "post_type"):
            new.pop(k, None)
    cur = post.model_dump(mode="json")
    return {k: v for k, v in new.items() if cur.get(k) != v}


def _show(v) -> str:
    if isinstance(v, list):
        return "\n".join("      " + (f"[{x['heading']}] " + " / ".join(x["items"]) if isinstance(x, dict) else str(x))
                         for x in v) or "      (없음)"
    return "      " + str(v)


def main(argv: list[str] | None = None) -> int:
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    from app.services.trend_posts.service import TrendPosts

    ap = argparse.ArgumentParser(description="트렌드 글 저장 문장 다시 계산 (12-01 규칙)")
    ap.add_argument("--apply", action="store_true", help="초안·반려 글에 적용")
    ap.add_argument("--with-title", action="store_true", help="유형에 맞춘 새 제목도 적용 (기본은 보기만)")
    args = ap.parse_args(argv)
    surge_dir = Path(os.environ.get("TREND_SURGE_DIR") or ROOT / "var" / "trends")
    svc = TrendPosts()
    changed = applied = 0
    for post in sorted(svc.store.all(), key=lambda p: p.id):
        diff = proposed(post, surge_dir)
        if not diff:
            continue
        changed += 1
        print(f"\n== {post.id} ({post.status}) {post.title}")
        cur = post.model_dump(mode="json")
        for k, v in diff.items():
            print(f"  · {k}\n    지금:\n{_show(cur.get(k))}\n    바뀜:\n{_show(v)}")
        if not args.apply:
            continue
        if post.status not in EDITABLE:
            print("  → 게시·대기 중인 글이라 적용하지 않았어요. 관리자 화면에서 '내리기' 뒤 다시 --apply 해 주세요.")
            continue
        if not args.with_title:
            diff.pop("title", None)
        if diff:
            svc.update(post.id, diff)
        applied += 1
        print("  → 적용했어요 (검토 요청·승인은 관리자 화면에서).")
    print(f"\n바뀔 글 {changed}개" + (f" · 적용 {applied}개" if args.apply else " — 보기만 했어요 (--apply 로 초안·반려 글에 적용)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
