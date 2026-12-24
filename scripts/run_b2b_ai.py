"""도매 AI 밀린 일 처리 (2026-12-24) — 받은 견적 요청에 답하고, 답이 모인 공고의 견적을 제안서 후보로 넘긴다.

보내는 것은 B2B_AI_MODE=on 일 때만이다. 기본(shadow)에서는 판단만 적는다. 규칙은 app/services/seller/wholesale_ai.py.
  uv run python scripts/run_b2b_ai.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    from app.admin.routes import b2b_ai_tick

    print(json.dumps(b2b_ai_tick(), ensure_ascii=False))


if __name__ == "__main__":
    main()
