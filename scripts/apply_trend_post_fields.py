"""Claude 와 함께 다듬은 트렌드 글 문장을 초안에 넣기 (2026-12-03).

    uv run python scripts/apply_trend_post_fields.py 2026-12-02-파라타 var/trend_post_edits/2026-12-02-파라타.json        # 바뀔 칸 보기
    uv run python scripts/apply_trend_post_fields.py 2026-12-02-파라타 var/trend_post_edits/2026-12-02-파라타.json --apply

* JSON 은 {칸: 값} — 고칠 수 있는 칸(service.EDIT_FIELDS)만. 넣은 뒤에도 승인 때 정책 검사(가격 숫자·과장·출처)를 다시 거친다.
* 초안·반려 글에만 — 게시된 글은 관리자 화면에서 '내리기' → '다시 초안으로' 뒤에.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv: list[str] | None = None) -> int:
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    from app.services.trend_posts.service import EDIT_FIELDS, TrendPosts

    ap = argparse.ArgumentParser(description="트렌드 글 칸 넣기")
    ap.add_argument("post_id")
    ap.add_argument("json_file")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    fields = json.loads(Path(a.json_file).read_text(encoding="utf-8"))
    bad = set(fields) - EDIT_FIELDS
    if bad:
        print("고칠 수 없는 칸:", ", ".join(sorted(bad)))
        return 1
    svc = TrendPosts()
    post = svc.get(a.post_id)
    cur = post.model_dump(mode="json")
    for k, v in fields.items():
        if cur.get(k) != v:
            print(f"· {k}\n  지금: {json.dumps(cur.get(k), ensure_ascii=False)[:300]}\n  바뀜: {json.dumps(v, ensure_ascii=False)[:300]}")
    if not a.apply:
        print("\n보기만 했어요 — --apply 로 넣어요.")
        return 0
    post = svc.update(post.id, fields)
    issues = svc.check(post)
    print("\n넣었어요." + (" 정책 검사 통과." if not issues else " 정책 검사에 걸린 칸:"))
    for i in issues:
        print(f"  - {i['message']} ({i.get('where', '')})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
