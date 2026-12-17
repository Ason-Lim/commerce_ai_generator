"""식품영양성분DB정보(식품의약품안전처 · 공공데이터포털 15127578) 연결 점검 — 2026-12-17.

    uv run python scripts/check_food_nutrition.py            # '단백질바'로 확인
    uv run python scripts/check_food_nutrition.py 그릭요거트

.env 의 MFDS_NUTRITION_API_KEY 만 쓴다. 키 값은 화면에 쓰지 않는다 (오류 문구에 섞여 와도 가린다).
받은 항목 이름을 모두 보여 준다 — 당류·단백질이 어느 항목인지 확인한 뒤에 추천에 연결한다.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEY = "MFDS_NUTRITION_API_KEY"
BASE = "https://apis.data.go.kr/1471000/FoodNtrCpntDbInfo03"
HELP = {
    "401": "키가 아직 등록되지 않았거나 잘못 붙여 넣은 경우예요. 방금 신청했다면 한두 시간 뒤에 다시 해 보세요.",
    "403": "이 자료의 활용신청이 승인됐는지 마이페이지에서 확인해 주세요.",
    "429": "하루 조회 한도를 넘었어요. 내일 다시 해 보세요.",
}


def ask(key: str, base: str, food: str) -> tuple[int, str]:
    key = urllib.parse.unquote(key)  # 'Encoding' 키와 'Decoding' 키 어느 쪽을 넣어도 되게
    query = urllib.parse.urlencode({"serviceKey": key, "pageNo": 1, "numOfRows": 3, "type": "json", "FOOD_NM_KR": food})
    try:
        with urllib.request.urlopen(f"{base.rstrip('/')}/getFoodNtrCpntDbInq03?{query}", timeout=20) as r:
            code, body = r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        code, body = e.code, e.read().decode("utf-8", "replace")
    for secret in (key, urllib.parse.quote(key, safe=""), urllib.parse.quote_plus(key)):
        body = body.replace(secret, "(키 가림)")
    return code, body


def main() -> int:
    from dotenv import dotenv_values

    env = dotenv_values(ROOT / ".env")
    key = (env.get(KEY) or "").strip()
    if not key:
        print(f".env 의 {KEY}= 뒤가 비어 있어요. 키를 붙여 넣고 저장한 뒤 다시 실행해 주세요.")
        return 1
    food = sys.argv[1] if len(sys.argv) > 1 else "단백질바"
    try:
        code, body = ask(key, (env.get("MFDS_NUTRITION_API_BASE_URL") or BASE).strip(), food)
    except OSError as e:
        print(f"연결하지 못했어요 ({type(e).__name__}). 인터넷 연결을 확인하고 다시 해 주세요.")
        return 1
    try:
        data = json.loads(body)
    except ValueError:
        print(f"자료를 받지 못했어요 (응답 {code}). {HELP.get(str(code), '')}\n받은 내용: {body[:300]}")
        return 1
    data = data.get("response", data) if isinstance(data, dict) else {}
    head, inner = data.get("header") or {}, data.get("body") or {}
    items = inner.get("items") or []
    items = items.get("item", []) if isinstance(items, dict) else items
    items = [items] if isinstance(items, dict) else items
    if str(head.get("resultCode", "00")) not in ("00", "0"):
        print(f"자료를 받지 못했어요: {head.get('resultCode')} {head.get('resultMsg')}")
        return 1
    print(f"연결됐어요. '{food}' 전체 {inner.get('totalCount', '?')}건 중 {len(items)}건을 받았어요.")
    if not items:
        print("이 이름으로는 자료가 없어요. 다른 식품 이름으로 한 번 더 해 보세요.")
        return 0
    print("\n첫 번째 자료의 항목과 값 (빈 항목은 뺐어요)")
    for name, value in items[0].items():
        if value not in (None, ""):
            print(f"  {name} = {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
