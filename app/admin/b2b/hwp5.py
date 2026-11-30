"""한글 HWP(5.x, 구형 바이너리) → 글자 (2026-11-29 사용자: 나라장터 첨부 제안요청서·과업지시서가 .hwp).

OLE 파일 안 BodyText/Section* 스트림(압축이면 zlib raw)을 레코드 단위로 읽어 문단 글자(HWPTAG_PARA_TEXT)만 꺼낸다.
표 안 글자도 문단 레코드라 함께 나온다 (칸은 줄바꿈으로). 배포용(암호) 문서는 읽지 못한다.
"""
from __future__ import annotations

import io
import re
import struct
import zlib

TAG_PARA_TEXT = 67          # HWPTAG_BEGIN(16) + 51
# 제어 문자: 1~31 중 '확장/인라인 컨트롤'은 뒤 7글자(14바이트)를 더 차지한다
_EXT = {1, 2, 3, 11, 12, 14, 15, 16, 17, 18, 21, 22, 23}
_INLINE = {4, 5, 6, 7, 8, 9, 19, 20}


class HwpError(ValueError):
    pass


def _para_text(data: bytes) -> str:
    out, i, n = [], 0, len(data) // 2
    while i < n:
        ch = struct.unpack_from("<H", data, i * 2)[0]
        if ch < 32:
            if ch in _EXT or ch in _INLINE:
                i += 8
                if ch == 9:
                    out.append("\t")
                continue
            if ch in (10, 13):
                out.append("\n")
            elif ch == 24:
                out.append("-")
            elif ch in (30, 31):
                out.append(" ")
            i += 1
            continue
        out.append(chr(ch))
        i += 1
    return "".join(out)


def _records(buf: bytes):
    i, n = 0, len(buf)
    while i + 4 <= n:
        h = struct.unpack_from("<I", buf, i)[0]
        tag, size = h & 0x3FF, (h >> 20) & 0xFFF
        i += 4
        if size == 0xFFF:
            if i + 4 > n:
                break
            size = struct.unpack_from("<I", buf, i)[0]
            i += 4
        yield tag, buf[i:i + size]
        i += size


def to_text(content: bytes) -> str:
    try:
        import olefile
    except ImportError as e:  # pragma: no cover
        raise HwpError("HWP 를 읽으려면 olefile 이 필요해요 (uv sync)") from e
    if not olefile.isOleFile(io.BytesIO(content)):
        raise HwpError("HWP(5.x) 파일이 아니에요")
    ole = olefile.OleFileIO(io.BytesIO(content))
    try:
        head = ole.openstream("FileHeader").read()
        flags = struct.unpack_from("<I", head, 36)[0]
        compressed, encrypted, distributed = bool(flags & 1), bool(flags & 2), bool(flags & 4)
        if encrypted:
            raise HwpError("암호가 걸린 HWP 는 읽을 수 없어요")
        root = "ViewText" if distributed else "BodyText"
        if distributed:
            raise HwpError("배포용 HWP 는 읽을 수 없어요. 한글에서 PDF·HWPX 로 저장해 올려 주세요")
        secs = sorted((e for e in ole.listdir() if len(e) == 2 and e[0] == root and e[1].startswith("Section")),
                      key=lambda e: int(re.sub(r"\D", "", e[1]) or 0))
        parts = []
        for e in secs:
            raw = ole.openstream(e).read()
            if compressed:
                raw = zlib.decompress(raw, -15)
            for tag, data in _records(raw):
                if tag == TAG_PARA_TEXT:
                    t = _para_text(data).strip("\n")
                    if t.strip():
                        parts.append(t)
        return re.sub(r"\n{3,}", "\n\n", "\n".join(parts)).strip()
    finally:
        ole.close()
