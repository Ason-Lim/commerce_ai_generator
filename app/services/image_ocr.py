"""이미지 글자 읽기 공용 도구 (2026-12-10) — 대화의 상세 읽기(app/services/chat/detail_read.py)가 쓴다.

셀러 영역(app/services/seller)은 고객 대화·추천 경로와 떨어져 있어야 해서(tests/admin/test_seller_products_2026_11_25.py)
셀러 상세 OCR(seller/detail_ocr.py, 2026-11-26)의 일반 부분 — 글자 붙이기·이름표 줄 찾기·공개 https 검사·긴 이미지 자르기·
Tesseract 읽기 — 을 셀러 데이터 없이 여기 따로 둔다. 셀러 쪽은 그대로(품목별 고시 칸·셀러 오류 종류).
이미지와 읽은 글은 남기지 않는다: 잘라 읽는 조각만 임시 폴더에 두고 바로 지운다. 외부 AI·외부 OCR 전송 없음.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import tempfile
from pathlib import Path
from urllib.parse import urlparse

MAX_BYTES = 10 * 1024 * 1024
TILE_H = 2400  # 상세 이미지는 세로로 길다 — 잘라서 읽는다
MAX_TILES = 12

# 고시 칸 → 이미지에 흔히 쓰는 이름표 (긴 것 먼저)
LABELS: dict[str, tuple[str, ...]] = {
    "origin": ("원산지",),
    "ingredients": ("원재료명 및 함량", "원재료명및함량", "원재료명", "원재료"),
    "producer": ("생산자 및 소재지", "제조원 및 소재지", "생산자", "제조원", "제조사", "제조업소", "생산자명"),
    "dates": ("소비기한", "유통기한", "품질유지기한", "제조연월일", "제조일자", "제조일", "포장일", "생산연도"),
    "volume": ("내용량", "중량", "용량", "포장단위", "수량"),
    "storage": ("보관방법", "보관 방법", "취급방법", "보관"),
    "food_type": ("식품의 유형", "식품유형"),
    "product_name": ("제품명",),
    "item_name": ("품목", "품명", "명칭", "제품명", "상품명"),
    "composition": ("상품구성", "상품 구성", "구성"),
    "cs_phone": ("소비자상담", "소비자 상담", "고객센터", "상담전화", "상담 전화", "문의전화"),
    "caution": ("주의사항", "알레르기", "알레르기 유발물질"),
    "nutrition": ("영양성분", "영양정보"),
    "gmo": ("유전자변형",),
    "gmo_gi": ("유전자변형", "지리적표시", "지리적 표시"),
    "grade": ("등급",),
}
PHONE = re.compile(r"0\d{1,2}[-\s.)]?\d{3,4}[-\s.]?\d{4}|1[568]\d{2}[-\s.]?\d{4}")
IMPORT_SENT = re.compile(r"수입신고를필함")
SEP = re.compile(r"^\s*[:：|\-ㆍ·]\s*")


class OcrError(Exception):
    pass


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s)


HANGUL = re.compile(r"[가-힣]")


def tidy(s: str) -> str:
    """Tesseract 한국어가 글자마다 띄운 것을 붙인다 — '한 라 농장' → '한라 농장', '2026 년' → '2026년'."""
    out: list[str] = []
    run = False  # 바로 앞 낱말이 한 글자 한글로 이어 붙인 덩어리인가
    for t in s.split():
        one = len(t) == 1 and bool(HANGUL.match(t))
        if out and one and ((HANGUL.match(out[-1][-1]) and (len(out[-1]) == 1 or run)) or out[-1][-1].isdigit()):
            out[-1] += t
            run = True
            continue
        run = one
        out.append(t)
    return re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", " ".join(out)))


def parse(text: str, fields: list[str] | None = None) -> dict[str, dict]:
    """읽은 글 → {칸: {value, line}}. 칸마다 이름표 순서대로 처음 찾은 줄."""
    fields = list(fields or LABELS)
    lines = [tidy(ln) for ln in (text or "").splitlines() if ln.strip()]
    out: dict[str, dict] = {}
    for key in fields:
        if key == "cs_phone":
            for i, ln in enumerate(lines):
                nxt = lines[i + 1] if i + 1 < len(lines) else ""
                if any(_norm(x) in _norm(ln) for x in LABELS["cs_phone"]) and (m := PHONE.search(ln + " " + nxt)):
                    out[key] = {"value": m.group(0), "line": ln[:120]}
                    break
            continue
        if key in ("import_notice", "imported"):
            for ln in lines:
                if IMPORT_SENT.search(_norm(ln)):
                    out[key] = {"value": "수입식품안전관리 특별법에 따른 수입신고를 필함", "line": ln[:120]}
                    break
            continue
        for lab in LABELS.get(key, ()):
            for i, ln in enumerate(lines):
                flat = _norm(ln)
                pos = flat.find(_norm(lab))
                if pos < 0 or flat[:pos].strip("·-•※*[]()■□▶◆"):
                    continue
                rest = _after_label(ln, lab)
                if not rest and i + 1 < len(lines) and not _is_label(lines[i + 1]):
                    rest = lines[i + 1]
                rest = rest.strip(" :：|-")[:120]
                if rest and not _is_label(rest):
                    out[key] = {"value": rest, "line": ln[:120]}
                    break
            if key in out:
                break
    return out


def _after_label(line: str, label: str) -> str:
    pat = r"\s*".join(map(re.escape, _norm(label)))
    m = re.search(pat, line)
    return SEP.sub("", line[m.end() :]) if m else ""


def _is_label(s: str) -> bool:
    flat = _norm(s)
    return any(flat.startswith(_norm(lab)) for labs in LABELS.values() for lab in labs)


def _public_https(url: str) -> bool:
    try:
        u = urlparse(url)
    except ValueError:
        return False
    if u.scheme != "https" or not u.hostname:
        return False
    try:
        infos = socket.getaddrinfo(u.hostname, 443, proto=socket.IPPROTO_TCP)
    except OSError:
        return False
    return all(ipaddress.ip_address(x[4][0]).is_global for x in infos)


def _get(url: str, http) -> bytes:
    if not _public_https(url):
        raise OcrError("https 공개 사진 주소만 읽을 수 있어요")
    r = http.get(url, timeout=20, stream=True, allow_redirects=False, headers={"User-Agent": "trendguide-ocr/1"})
    if r.status_code != 200:
        raise OcrError(f"사진을 받지 못했어요 ({r.status_code})")
    buf = b""
    for chunk in r.iter_content(64 * 1024):
        buf += chunk
        if len(buf) > MAX_BYTES:
            raise OcrError("사진이 10MB 를 넘어요")
    return buf


def _tiles(raw: bytes) -> list[bytes]:
    """세로로 긴 상세 이미지를 잘라 PNG 로 — 너무 작으면 키운다."""
    import io

    from PIL import Image

    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
    except Exception as e:  # noqa: BLE001
        raise OcrError("그림 파일을 열지 못했어요 (JPG·PNG·WEBP)") from e
    im = im.convert("RGB")
    if im.width < 900:
        r = 900 / im.width
        im = im.resize((900, int(im.height * r)))
    out = []
    for top in range(0, im.height, TILE_H - 100):
        if len(out) >= MAX_TILES:
            break
        b = io.BytesIO()
        im.crop((0, top, im.width, min(top + TILE_H, im.height))).save(b, "PNG")
        out.append(b.getvalue())
    return out


def _ocr_bytes(raw: bytes, ocr) -> str:
    texts = []
    with tempfile.TemporaryDirectory() as tmp:
        for n, tile in enumerate(_tiles(raw)):
            p = Path(tmp) / f"t{n}.png"
            p.write_bytes(tile)
            got = ocr(p)
            texts.append((got or {}).get("text") or "")
    return "\n".join(texts)


def _default_ocr():
    try:
        from commerce_ai_local_ocr import engine
    except ImportError:
        return None
    try:
        engine.check_installation("kor+eng")
    except Exception:  # noqa: BLE001 — Tesseract·한국어 데이터 없음
        return None
    return lambda p: engine.read_image(p, language="kor+eng", psm=4)
