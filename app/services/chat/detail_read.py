"""상세 이미지 글자 읽기 — 대화용 (2026-12-10 사용자 결정 · claude/dialog_algorithm_design_2026-12-10.md 9-3).

결정(14:05·14:10): OCR 을 도입한다 — ① 고객이 올린 사진 ② 이용을 허락한 자료(업체 허락 기록부 'OCR=허용')
③ 쿠팡 파트너스 상품 상세(손님이 그 상품 상세를 물을 때만)를 읽어 **그 차례 화면에만 보여 주고 저장하지 않는다**.
추출값 아래에는 늘 "상세 내용은 원본 페이지에서 확인해 주세요."

지키는 것
- 저장 없음: 사진·페이지·읽은 글·추출값을 디스크·DB·대화 상태에 남기지 않는다 (Tesseract 가 파일을 요구해 잘라 읽는
  조각만 임시 폴더에 두고 바로 지운다 — app/services/image_ocr). 기록에는 개수만.
- 엔진: commerce_ai_local_ocr (이 서버의 Tesseract, 외부 AI·외부 OCR 전송 없음 — API_CALLS=0). 도구는 app/services/image_ocr.py (셀러 영역과 분리).
- 추출값은 '사진에서 읽은 값'(판매자 표기를 글자로 읽은 것)일 뿐 — 확인된 사실로 쓰지 않고, 순위·거르기에 쓰지 않는다.
  읽지 못한 값은 '없음'이 아니라 '확인 필요'.
- 쿠팡: **기본은 꺼 둔다**(14:29 결정 — 기능만 보유, 손님이 묻지 않으면 드러내지 않음). 손님이 쿠팡 상품 상세를 물으면 먼저
  "쿠팡 승인 없이 자동접근은 되지 않습니다." 라고 알리고 원본 페이지로 안내. 쿠팡 승인 뒤 `OCR_COUPANG_DETAIL=on` 으로 켠다.
  켜도 제휴 링크(/go·link.coupang.com)는 서버가 열지 않는다(가짜 클릭 방지) — 상품 번호로 만든 일반 상품 주소만. 쿠팡 약관(자동 접근 제한)·11-23 파트너스 회신(복제·저장 불가)의 위험은 설계 문서에 기록.
- 주소는 https·공인 IP 만, 크기·이미지 수 제한, 리다이렉트는 매번 같은 검사.
"""

from __future__ import annotations

import logging
import os
import re
from urllib.parse import urljoin

from app.services.chat import blocks as B
from app.services import image_ocr as detail_ocr

log = logging.getLogger(__name__)

NOTE = "상세 내용은 원본 페이지에서 확인해 주세요."
MAX_PAGE = 3 * 1024 * 1024
MAX_IMAGES = 5
MAX_HOPS = 3
SOURCE_LABEL = {
    "upload": "올려 주신 사진",
    "partner": "업체 상세 이미지(이용 허락)",
    "coupang": "쿠팡 상품 상세 이미지",
}

# 칸 이름 (image_ocr LABELS 키 → 화면 이름)
FIELD_LABEL = {
    "product_name": "제품명",
    "item_name": "품명",
    "food_type": "식품 유형",
    "volume": "내용량",
    "composition": "구성",
    "origin": "원산지",
    "ingredients": "원재료",
    "producer": "제조·생산",
    "dates": "기한",
    "storage": "보관",
}
_PACK = re.compile(r"(\d+(?:\.\d+)?)\s*(kg|g|KG|Kg)\s*[x×X\*]\s*(\d{1,3})\s*(?:개|봉|팩|입|ea|EA)?")
_SHELL_ON = re.compile(r"껍데기\s*포함|패각\s*포함|각굴|석화|껍질\s*포함|하프\s*쉘")
_SHUCKED = re.compile(r"깐\s*굴|알\s*굴|탈각|껍데기\s*(?:를|없이|제거)")
_ALLERGY = re.compile(r"알레르기|알러지|함유|같은\s*제조\s*시설|혼입|may\s*contain", re.I)
_COOK = re.compile(
    r"(에어\s*프라이어|오븐|전자\s*레인지|프라이팬|찜기)[^\n]{0,30}?\d{2,3}\s*(?:℃|도|°C)?[^\n]{0,20}?\d{1,2}\s*분"
)
_DETAIL_HINT = re.compile(r"vendor_inventory|retail/images|detail|desc|content", re.I)
_SKIP_IMG = re.compile(r"logo|icon|sprite|badge|banner|btn|button|arrow|blank|loading|pixel|1x1", re.I)
_IMG = re.compile(
    r"""(?:src|data-src|data-original|data-img-src)\s*=\s*["']([^"']+\.(?:jpe?g|png|webp)(?:\?[^"']*)?)["']""", re.I
)
_NEEDS = re.compile(
    r"상세|상세\s*페이지|상세\s*정보|상세\s*이미지|원산지|원재료|성분|알레르기|내용량|중량|보관|조리\s*방법"
)

# '2번 상세 확인해 줘' · '이 상품 상세페이지 읽어 줘' · '첫 번째 상품 원재료 확인해 줘'
_ASK = re.compile(
    r"^\s*(?:(?P<num>\d{1,2})\s*번(?:\s*째)?|(?P<ko>첫|두|세|네|다섯)\s*번\s*째|이|그|이거|그거|방금)?\s*(?:상품|거|것|제품)?\s*(?:의)?\s*"
    r"(?P<what>상세\s*(?:페이지|정보|이미지)?|원산지|원재료|성분|알레르기\s*(?:표시|정보)?|내용량|중량|보관\s*방법|조리\s*방법)"
    r"\s*(?:를|을|도|좀)?\s*(?:확인|읽어|보여|알려|봐|체크)"
)
_KO = {"첫": 1, "두": 2, "세": 3, "네": 4, "다섯": 5}


class ReadError(Exception):
    pass


COUPANG_BLOCKED = "쿠팡 승인 없이 자동접근은 되지 않습니다."


def coupang_on() -> bool:
    """2026-12-10 14:29 사용자 결정: 기능은 갖고 있되 기본은 끔 — 쿠팡 승인을 받은 뒤 `OCR_COUPANG_DETAIL=on` 으로 켠다."""
    return (os.getenv("OCR_COUPANG_DETAIL") or "off").strip().lower() in ("1", "on", "true", "yes")


def is_coupang(item: dict) -> bool:
    return "coupang" in (item.get("url") or "") or (item.get("mall") or "").strip() in ("쿠팡", "coupang")


def coupang_blocked(go: str | None = None) -> list[dict]:
    """쿠팡 상세를 물었는데 승인 전(스위치 끔) — 먼저 자동 접근이 안 된다고 알리고 원본 페이지로."""
    out = [B.notice(COUPANG_BLOCKED), B.text(NOTE)]
    if go:
        out.append(B.text(f"[원본 페이지에서 보기]({go})"))
    return out


def ask(text: str | None) -> dict | None:
    """{'n': 번호 또는 None, 'what': 물은 칸} — 보여 준 상품의 상세를 묻는 말만."""
    m = _ASK.search(text or "")
    if not m or len(text or "") > 40:
        return None
    n = int(m["num"]) if m["num"] else _KO.get(m["ko"] or "")
    return {"n": n, "what": re.sub(r"\s+", "", m["what"])}


def source_of(item: dict) -> str | None:
    """'coupang' · 'partner'(허락 기록부 OCR=허용) · None(읽지 않음)."""
    mall = (item.get("mall") or "").strip()
    if is_coupang(item):
        return "coupang" if coupang_on() else None
    if not mall:
        return None
    from app.services.commerce import ocr_evidence

    ok, _ = ocr_evidence.ocr_permission(mall, used_external_ai=False)  # 상태='허락' 이고 OCR='허용' 일 때만
    return "partner" if ok else None


def page_url(item: dict, source: str) -> str | None:
    """서버가 읽을 주소 — 쿠팡은 상품 번호로 만든 일반 상품 주소만(제휴 링크 금지), 업체는 상품 주소."""
    if source == "coupang":
        pid = str(item.get("pid") or "")
        if not pid.isdigit():
            return None
        from app.services.coupang_api import coupang_product_page

        return coupang_product_page(pid)
    url = item.get("url") or ""
    return url if url.startswith("https://") else None


def _fetch(url: str, http, limit: int) -> tuple[str, bytes]:
    """리다이렉트를 직접 따라가며 hop 마다 https·공인 IP 검사."""
    for _ in range(MAX_HOPS + 1):
        if not detail_ocr._public_https(url):
            raise ReadError("공개 https 주소만 읽어요")
        r = http.get(
            url,
            timeout=15,
            stream=True,
            allow_redirects=False,
            headers={"User-Agent": "Mozilla/5.0 (compatible; trendguide-detail/1)", "Accept-Language": "ko-KR"},
        )
        if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("Location"):
            nxt = urljoin(url, r.headers["Location"])
            if "link.coupang.com" in nxt:
                raise ReadError("제휴 링크는 열지 않아요")
            url = nxt
            continue
        if r.status_code != 200:
            raise ReadError(f"페이지를 받지 못했어요 ({r.status_code})")
        buf = b""
        for chunk in r.iter_content(64 * 1024):
            buf += chunk
            if len(buf) > limit:
                raise ReadError("너무 커요")
        return url, buf
    raise ReadError("이동이 너무 많아요")


def image_urls(html: str, base: str) -> list[str]:
    """상세 이미지로 보이는 주소 — 설명·상세 경로 먼저, 아이콘·로고는 뺌, 최대 5개."""
    seen, hinted, rest = set(), [], []
    for raw in _IMG.findall(html or ""):
        u = urljoin(base, raw.strip())
        if u.startswith("//"):
            u = "https:" + u
        if not u.startswith("https://") or u in seen or _SKIP_IMG.search(u):
            continue
        seen.add(u)
        (hinted if _DETAIL_HINT.search(u) else rest).append(u)
    return (hinted + rest)[:MAX_IMAGES]


def _ocr():
    ocr = detail_ocr._default_ocr()
    if ocr is None:
        raise ReadError("이 서버에 글자 읽기(Tesseract 한국어)가 설치되지 않았어요")
    return ocr


def read_text(raws: list[bytes], ocr=None) -> str:
    ocr = ocr or _ocr()
    texts = []
    for raw in raws[:MAX_IMAGES]:
        try:
            texts.append(detail_ocr._ocr_bytes(raw, ocr))
        except detail_ocr.OcrError as e:
            log.info("detail image skipped: %s", e)
    return "\n".join(texts)


def extract(text: str) -> list[tuple[str, str]]:
    """읽은 글 → [(칸 이름, 값)] — 이름표 칸 + 포장 수량·껍데기·알레르기·조리 안내. 값은 읽은 그대로(고치지 않음)."""
    out: list[tuple[str, str]] = []
    for key, v in detail_ocr.parse(text).items():
        if key in FIELD_LABEL:
            out.append((FIELD_LABEL[key], v["value"][:80]))
    flat = detail_ocr.tidy(text or "")
    if m := _PACK.search(flat):
        each, unit, cnt = float(m.group(1)), m.group(2).lower(), int(m.group(3))
        total = each * cnt
        tot = f"{total:g}{unit}" if unit == "g" and total < 1000 else f"{(total / 1000 if unit == 'g' else total):g}kg"
        out.append(("포장", f"{m.group(0).strip()} → 모두 {tot} (읽은 값으로 계산)"))
    if _SHELL_ON.search(flat):
        out.append(("손질 형태", "껍데기 포함 표기가 있어요"))
    elif _SHUCKED.search(flat):
        out.append(("손질 형태", "깐 굴(알맹이) 표기가 있어요"))
    for ln in [detail_ocr.tidy(x) for x in (text or "").splitlines()]:
        if _ALLERGY.search(ln):
            out.append(("알레르기 표시", ln.strip()[:100]))
            break
    if m := _COOK.search(flat):
        out.append(("조리 안내", m.group(0).strip()[:80]))
    from app.services.chat import heat_label

    if h := heat_label.say(heat_label.read(flat)):         # 2026-12-19: GHU·SHU·'N단계 맵기' 판매자 표기
        out.append(("맵기 표시", h.replace("**", "")))
    return out


def render(found: list[tuple[str, str]], source: str, *, title: str | None = None, go: str | None = None) -> list[dict]:
    head = f"**{SOURCE_LABEL[source]}에서 읽은 값**" + (f" — {title[:40]}" if title else "")
    if found:
        lines = "\n".join(f"- {k}: {v}" for k, v in found)
        md = (
            f"{head} (사진 속 글자를 읽은 것이라 틀릴 수 있어요 · 판매자 표기 · 저장하지 않아요)\n\n{lines}\n\n"
            "읽지 못한 칸은 없다는 뜻이 아니라 확인이 필요하다는 뜻이에요."
        )
    else:
        md = f"{head}: 상세 이미지에서 확인할 값을 읽지 못했어요 — 없다는 뜻은 아니에요. 글자가 작거나 사진이 흐리면 읽지 못해요."
    out = [B.text(md), B.notice(NOTE)]
    if go:
        out.append(B.text(f"[원본 페이지에서 보기]({go})"))
    return out


def read_item(item: dict, *, http=None, ocr=None) -> tuple[str, list[tuple[str, str]]]:
    """보여 준 상품 하나의 상세 페이지 → (출처, 추출값). 읽지 못하면 ReadError."""
    source = source_of(item)
    if source is None:
        raise ReadError("이 판매처 상세는 읽지 않아요")
    url = page_url(item, source)
    if not url:
        raise ReadError("상세 페이지 주소를 알 수 없어요")
    if http is None:
        import requests

        http = requests
    final, html = _fetch(url, http, MAX_PAGE)
    imgs = image_urls(html.decode("utf-8", "ignore"), final)
    if not imgs:
        raise ReadError("상세 이미지를 찾지 못했어요")
    raws = []
    for u in imgs:
        try:
            raws.append(_fetch(u, http, detail_ocr.MAX_BYTES)[1])
        except ReadError as e:
            log.info("detail image fetch skipped: %s", e)
    if not raws:
        raise ReadError("상세 이미지를 받지 못했어요")
    text = read_text(raws, ocr)
    log.info("detail_read source=%s images=%d chars=%d", source, len(raws), len(text))  # 개수만 — 글은 남기지 않음
    return source, extract(text)


def read_upload(raw: bytes, *, ocr=None) -> list[tuple[str, str]]:
    if not raw or len(raw) > detail_ocr.MAX_BYTES:
        raise ReadError("사진은 10MB 까지 읽어요")
    text = read_text([raw], ocr)
    log.info("detail_read source=upload chars=%d", len(text))
    return extract(text)
