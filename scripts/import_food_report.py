"""식품 전문가 리포트를 DB 표 food_report 에 넣는다 (2026-12-26).

    python -m scripts.import_food_report --topic mushroom            # 무엇이 바뀌는지만 본다 (아무것도 쓰지 않음)
    python -m scripts.import_food_report --topic mushroom --apply

data/food_reports/<주제>/ 의 facts.yaml 과 *.md 를 읽는다. 한 트랜잭션으로 넣고 다시 읽어 확인하며, 다르면 모두 되돌린다.
같은 내용은 건너뛰고, 파일에서 없어진 행은 지우지 않고 active=false 로 둔다.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.services import food_report

ROOT = Path(__file__).resolve().parents[1]


def plan(rows: list[dict], existing: dict[tuple[str, str], tuple[str, bool]]) -> dict:
    """existing: {(kind, name): (content_hash, active)}"""
    keys = {(r["kind"], r["name"]) for r in rows}
    if len(keys) != len(rows):
        raise ValueError("파일에 이름이 겹치는 항목이 있습니다")
    write = [r for r in rows if existing.get((r["kind"], r["name"])) != (r["content_hash"], True)]
    return {
        "insert": [r for r in write if (r["kind"], r["name"]) not in existing],
        "update": [r for r in write if (r["kind"], r["name"]) in existing],
        "same": len(rows) - len(write),
        "retire": sorted(k for k, (_h, active) in existing.items() if active and k not in keys),
    }


def _statements() -> list[str]:
    ddl = (ROOT / "sql" / "food_report.sql").read_text(encoding="utf-8")
    body = "\n".join(line.split("--")[0] for line in ddl.splitlines())
    return [s.strip() for s in body.split(";") if s.strip()]


def run(topic: str, database_url: str | None = None, apply: bool = False, out=print) -> int:
    from sqlalchemy import create_engine, text
    from sqlalchemy.exc import SQLAlchemyError

    if not database_url:
        from app.core.config import resolve_database_url

        database_url = resolve_database_url()
    rows = food_report.rows_of(topic)
    read = text("SELECT kind, name, content_hash, active FROM food_report WHERE topic = :t")
    try:
        with create_engine(database_url).begin() as conn:
            exists = conn.execute(text("SELECT to_regclass('public.food_report') IS NOT NULL")).scalar()
            if apply:
                for s in _statements():
                    conn.execute(text(s))
            old = {(r[0], r[1]): (r[2], r[3]) for r in conn.execute(read, {"t": topic})} if exists or apply else {}
            p = plan(rows, old)
            report = {
                "topic": topic, "table_exists": bool(exists), "file_rows": len(rows), "insert": len(p["insert"]),
                "update": len(p["update"]), "same": p["same"], "retire": [" / ".join(k) for k in p["retire"]],
            }  # fmt: skip
            if apply:
                for r in p["insert"] + p["update"]:
                    conn.execute(
                        text(
                            "INSERT INTO food_report (topic, kind, name, ord, payload, content_hash) "
                            "VALUES (:topic, :kind, :name, :ord, CAST(:payload AS JSONB), :content_hash) "
                            "ON CONFLICT (topic, kind, name) DO UPDATE SET ord = EXCLUDED.ord, payload = EXCLUDED.payload, "
                            "content_hash = EXCLUDED.content_hash, active = TRUE, updated_at = CURRENT_TIMESTAMP"
                        ),
                        dict(r, payload=json.dumps(r["payload"], ensure_ascii=False)),
                    )
                for kind, name in p["retire"]:
                    conn.execute(
                        text(
                            "UPDATE food_report SET active = FALSE, updated_at = CURRENT_TIMESTAMP "
                            "WHERE topic = :t AND kind = :k AND name = :n"
                        ),
                        {"t": topic, "k": kind, "n": name},
                    )
                back = conn.execute(
                    text("SELECT kind, name, ord, payload::text FROM food_report WHERE topic = :t AND active"),
                    {"t": topic},
                )
                got = {(k, n): (o, json.loads(v)) for k, n, o, v in back}
                if got != {(r["kind"], r["name"]): (r["ord"], r["payload"]) for r in rows}:
                    raise RuntimeError("넣은 뒤 다시 읽은 내용이 파일과 다릅니다")
                report["active_after"] = len(got)
    except (SQLAlchemyError, RuntimeError) as exc:
        out(f"오류로 모두 되돌렸습니다 (DB 변경 없음): {type(exc).__name__}: {str(exc).splitlines()[0][:300]}")
        return 1
    out(json.dumps(report, ensure_ascii=False, indent=2))
    if not apply:
        out("확인만 했습니다. 넣으려면 --apply 를 붙이세요.")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="식품 전문가 리포트를 food_report 표에 넣기")
    ap.add_argument("--topic", default="mushroom")
    ap.add_argument("--database-url")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    return run(a.topic, a.database_url, apply=a.apply)


if __name__ == "__main__":
    raise SystemExit(main())
