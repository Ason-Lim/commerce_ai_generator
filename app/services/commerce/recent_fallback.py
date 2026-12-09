"""최근 본 상품의 이동 주소가 사라졌을 때 갈 곳 (2026-12-09 사용자 요청).

'최근 본 상품'은 브라우저에 7일 남지만, 대화 카드 주소(/go/{세션}/k/{키})는 그 대화의 최근 검색 5번,
'이번 주 주목' 주소(/home/hgo/{키})는 서버 메모리 10분만 상품을 기억한다. 그 뒤에 누르면 홈('/')으로 돌아와
손님에게는 '눌렀는데 첫 페이지로 돌아온다'로 보였다.

최근 본 상품 링크는 브라우저에 있는 상품명(``?t=``)과 쿠팡 상품 번호(``?p=``, 쿠팡 상품만)를 붙여 보낸다.
서버가 상품을 못 찾으면:
1. 상품 번호가 있으면 그 상품 상세로 가는 **쿠팡 파트너스 링크**(딥링크 API) — 2026-12-09 사용자 요청
   ('검색 화면 말고 상세페이지로, 파트너스 링크로'). 딥링크를 못 받으면 상품 상세 일반 주소.
2. 번호가 없으면(다른 판매처) 상품명으로 쿠팡 검색.
상품명·번호는 이동 주소를 만드는 데만 쓰고 저장·기록하지 않는다(쿠팡 약관 제5조 ③).
"""

from __future__ import annotations

import re
from urllib.parse import quote

MAX_LEN = 60
_CTRL = re.compile(r"[\x00-\x1f\x7f]")


def search_url(title: str | None) -> str | None:
    """상품명 → 쿠팡 검색 주소. 쓸 이름이 없으면 None."""
    t = _CTRL.sub(" ", title or "")
    t = re.sub(r"\s+", " ", t).strip()[:MAX_LEN].strip()
    if not t:
        return None
    return "https://www.coupang.com/np/search?q=" + quote(t)


def product_id(raw: str | None) -> str | None:
    p = (raw or "").strip()
    return p if p.isdigit() and len(p) <= 20 else None


def target(title: str | None, pid: str | None, deeplink=None) -> str | None:
    """서버가 잊은 최근 본 상품의 갈 곳. 쓸 정보가 없으면 None(예전처럼 홈)."""
    pid = product_id(pid)
    if pid:
        if deeplink is None:
            from app.services.coupang_api import product_deeplink as deeplink
        from app.services.coupang_api import coupang_product_page

        return deeplink(pid) or coupang_product_page(pid)
    return search_url(title)


__all__ = ["search_url", "product_id", "target", "MAX_LEN"]
