"""식품정보24(한국식품산업클러스터진흥원) 오픈 API 점검 (2026-12-20) — 어디서 막혔고 무엇을 하면 되는지 알려 준다.

    uv run python scripts/check_food24_api.py

키: .env 의 FOOD24_API_KEY (넣기: uv run python scripts/set_api_key.py 식품정보24). 키는 화면에 쓰지 않는다.
공공데이터포털(data.go.kr)이 아니라 foodpolis.kr 이 직접 운영한다 — 활용신청도 거기서, **API 마다 따로** 한다.

2026-12-20 확인:
- 키 검사(30)가 서비스 검사(12)보다 먼저다. getGfBaseRaw 는 틀린 키면 30, 우리 키면 12
  → 키는 통과했고 서버가 일반식품 서비스를 닫아 둔 것. 주소는 공식 상세 페이지(opapiSn=9)와 같다.
- 일반식품 원재료는 식품안전나라 C002 로 받는다 (scripts/fetch_food_ingredients.py). 여기서 함께 점검한다.
"""

from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import fetch_food_ingredients  # noqa: E402
from fetch_food_nutrition import env_values  # noqa: E402

BASE = "https://www.foodpolis.kr/food24/co/api/apVhdService"
PAGE = "https://www.foodpolis.kr/food24/fo/io/api/apiData/view.do?opapiSn="
CHECKS = [  # 이름, 오퍼레이션, 공식 상세 페이지 번호
    ("일반식품_기본", "getGfBaseRaw", 9),
    ("건강기능식품_기본", "getFfBaseRaw", 10),
    ("교육지원서비스_목록", "getEnsEdu", 4),
    ("일반사업공고_목록", "getEnsSprtPbanc", 5),
]
ADVICE = {
    "10": "요청 값이 잘못됐어요 — 상세 페이지의 요청변수를 확인해 주세요",
    "12": "키는 통과했지만 서버가 이 서비스를 닫아 두었어요 — 진흥원 시스템 기술문의 1551-0511",
    "30": "이 키가 이 API 에 등록돼 있지 않아요 — 상세 페이지에서 [API 활용신청]을 해 주세요",
    "31": "키 기한이 끝났어요 — 다시 활용신청해 주세요",
}


def call(key: str, op: str) -> dict:
    q = urllib.parse.urlencode({"opapiAtkeyCn": key, "type": "json", "numOfRows": 1, "pageNo": 1})
    req = urllib.request.Request(
        f"{BASE}/{op}?{q}", headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read())
    if not isinstance(data, dict):
        raise ValueError("응답이 객체가 아니에요")
    return data


def judge(data: dict) -> tuple[bool, str]:
    """응답 → (정상인지, 한 줄 설명)."""
    code = str(data.get("resultCode") or "")
    if code == "00" and isinstance(data.get("recordset"), list):
        return True, f"정상 (전체 {data.get('totalCount')}건)"
    if code in ADVICE:
        return False, f"{code} {data.get('resultMsg') or ''} — {ADVICE[code]}"
    return False, f"결과코드 {code or '없음'} {data.get('resultMsg') or ''} — 알 수 없는 응답이에요"


def main() -> int:
    env = env_values()
    key = (env.get("FOOD24_API_KEY") or "").strip()
    bad = 0
    if not key:
        bad += 1
        print(".env 의 FOOD24_API_KEY= 가 비어 있어요. 넣기: uv run python scripts/set_api_key.py 식품정보24")
    for name, op, sn in CHECKS if key else []:
        try:
            ok, text = judge(call(key, op))
        except (OSError, ValueError) as e:
            ok, text = False, f"연결 실패 {type(e).__name__}: {e}"
        bad += not ok
        print(f"[{name}] {op}: {text.replace(key, '<KEY>')}" + ("" if ok else f"\n    {PAGE}{sn}"))

    key = (env.get("FOODSAFETY_API_KEY") or "").strip()
    try:
        if not key:
            raise ValueError(".env 의 FOODSAFETY_API_KEY= 가 비어 있어요")
        total, rows = fetch_food_ingredients.page(key, "신라면", 1)
        ok, text = bool(rows), f"정상 ('신라면' {total}건)" if rows else "받은 줄이 없어요"
    except (OSError, ValueError) as e:
        ok, text = False, f"{type(e).__name__}: {e}"
    bad += not ok
    print(f"[일반식품 대체 — 식품안전나라 원재료] C002: {text.replace(key, '<KEY>') if key else text}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
