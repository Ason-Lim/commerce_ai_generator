"""레시피 모으기 (2026-12-03) — 사용자가 마음에 든 레시피를 '레시피 적는 양식'대로 적어 저장한다.

* 저장: var/recipe_drafts/drafts.json (RECIPE_DRAFTS_DIR 로 바꿈). git 에 올리지 않는다 — 운영 맥에만 있고,
  Claude 가 이 파일을 받아 '우리 레시피 원칙'대로 다듬어 app/services/recipe_chat/reference_recipes.json
  (house_dessert 같은 자체 출처)에 넣는다. 이 화면에서 바로 채팅에 쓰이지 않는다.
* 상태: draft(적는 중) · ready(넣어 주세요) · added(반영됨 — Claude 가 참고 레시피에 넣은 것).
* 점검(check): 우리 레시피 원칙 중 기계로 볼 수 있는 것만 — 빈 칸, 가열 단계의 시간·온도, 브랜드·효능 말,
  생크림·생과일 보관 안내, 직접 만들어 봤는지. 막지 않고 알려만 준다(저장은 된다).
* 양식 붙여넣기(parse_form): 문서 '우리 레시피 원칙 · 레시피 적는 양식'의 마크다운 양식을 통째로 붙이면 칸을 채운다.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path

_LOCK = threading.Lock()
STATUSES = ("draft", "ready", "added")
CATEGORIES = ("밥", "국·찌개", "반찬", "면", "디저트", "음료", "간식", "기타")
LEVELS = ("쉬움", "보통", "어려움")
MAX_TEXT = 4000


def drafts_file() -> Path:
    return Path(os.getenv("RECIPE_DRAFTS_DIR", "var/recipe_drafts")) / "drafts.json"


def _read() -> list[dict]:
    try:
        data = json.loads(drafts_file().read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _write(rows: list[dict]) -> None:
    p = drafts_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _s(v, limit: int = 300) -> str:
    return re.sub(r"[ \t]+", " ", str(v or "")).strip()[:limit]


def _lines(v) -> list[str]:
    if isinstance(v, list):
        items = v
    else:
        items = str(v or "").splitlines()
    out = []
    for x in items:
        x = re.sub(r"^\s*(?:\d+[.)]|[-•·*])\s*", "", str(x)).strip()
        if x:
            out.append(x[:400])
    return out


# ── 재료 묶음: '[찹쌀 반죽]' 줄 아래 '재료 — 분량' ─────────────────────────
_GROUP = re.compile(r"^\s*\[(.+?)\]")
_SPLIT = re.compile(r"\s+[—–-]{1,2}\s+|\s*[:：]\s+|\t")
# 2026-12-05 — '강력분 582g'처럼 구분 기호 없이 띄어 쓴 분량도 알아본다 (뒤·앞 어느 쪽이든)
_UNIT = (r"(?:kg|g|mg|ml|mL|L|l|cc|oz|lb|cm|%|개|큰술|작은술|숟가락|스푼|컵|Ts?|ts?|장|쪽|알|줌|꼬집|모|대|마리"
         r"|봉지?|팩|캔|조각|송이|줄기|포기|뿌리|톨|공기|인분)")
_NUM = r"(?:약\s*)?(?:\d+\s+\d+/\d+|\d[\d,]*(?:\.\d+)?(?:/\d+)?|[½⅓⅔¼¾])"
_AMT = (rf"(?:{_NUM}\s*{_UNIT}?(?:\s*[~～-]\s*{_NUM}\s*{_UNIT}?)?(?:\s*\([^)]*\))?"
        r"|약간|적당량|조금|소량|한\s*(?:줌|꼬집|컵|큰술|작은술)|기호에\s*맞게|넉넉히|취향껏)")
_AMT_END = re.compile(rf"^(.+?)\s+({_AMT})$")
_AMT_START = re.compile(rf"^({_AMT})\s+(.+)$")
# 재료가 아닌 설명 줄 — '수분율 76%', '강력분 : 박력분 = 7 : 3', '총 반죽량 1,500g' → 묶음의 notes
_NOTE = re.compile(r"^※|=|\d\s*:\s*\d|수분율|가수율|비율|^총\s*(?:반죽|중량|무게|양|분량)|합계")
# 괄호 없이 쓴 묶음 이름 — 빈 줄 다음의 '샌드위치 속재료'('…재료'로 끝남), '소스:'('…:'로 끝남) 같은 줄
_HEADER = re.compile(r"재료\s*[:：]?$|\S\s*[:：]$")


def _split_amount(line: str) -> tuple[str, str]:
    parts = _SPLIT.split(line, maxsplit=1)
    if len(parts) == 2 and parts[0].strip():
        return parts[0].strip(), parts[1].strip()
    if m := _AMT_END.match(line):
        return m.group(1).strip(), m.group(2).strip()
    if m := _AMT_START.match(line):
        return m.group(2).strip(), m.group(1).strip()
    return line, ""


def parse_ingredients(text) -> list[dict]:
    """'[반죽]\\n- 찹쌀가루 — 150g' → [{"name": "반죽", "items": [{"name": "찹쌀가루", "amount": "150g"}]}].

    '강력분 582g'(띄어쓰기만), '[묶음]' 없이 빈 줄 다음에 쓴 '샌드위치 속재료', 재료가 아닌 설명 줄
    ('수분율 76%', '강력분 : 박력분 = 7 : 3')도 알아본다 — 설명 줄은 묶음의 notes 에 둔다.
    """
    if isinstance(text, list):
        return [g for g in text if isinstance(g, dict) and (g.get("items") or g.get("notes"))]
    groups: list[dict] = []
    cur = None
    after_blank = True

    def group(name: str) -> dict:
        g = {"name": name, "items": []}
        groups.append(g)
        return g

    for raw in str(text or "").splitlines():
        if not raw.strip():
            after_blank = True
            continue
        blank_before, after_blank = after_blank, False
        m = _GROUP.match(raw)
        if m:
            cur = group(m.group(1).strip())
            continue
        line = re.sub(r"^\s*[-•·*]\s*", "", raw).strip()
        if not line:
            continue
        if _NOTE.search(line):
            if cur is None:
                cur = group("재료")
            cur.setdefault("notes", []).append(re.sub(r"^※\s*", "", line)[:120])
            continue
        name, amount = _split_amount(line)
        if not amount and blank_before and _HEADER.search(name) and not re.search(r"\d", name):
            cur = group(re.sub(r"\s*[:：]$", "", name))
            continue
        if not name:
            continue
        if cur is None:
            cur = group("재료")
        cur["items"].append({"name": name[:80], "amount": amount[:40]})
    return [g for g in groups if g["items"] or g.get("notes")]


def ingredients_text(groups: list[dict]) -> str:
    out = []
    for g in groups or []:
        out.append(f"[{g.get('name') or '재료'}]")
        out += [f"- {i['name']} — {i.get('amount') or ''}".rstrip(" —") for i in g.get("items") or []]
        out += [f"※ {n}" for n in g.get("notes") or []]
    return "\n".join(out)


# ── 점검 — 우리 레시피 원칙 중 기계로 볼 수 있는 것 ─────────────────────
_HEAT = re.compile(r"굽|구워|볶|(?<!모)찌|쪄|끓|삶|튀기|튀겨|전자레인지|오븐|에어프라이어|데우|익히|익혀")   # 12-13 '모찌'는 찌기 아님
_TIME = re.compile(r"\d+\s*(?:초|분|시간)")
_TEMP = re.compile(r"\d+\s*(?:℃|도|W|와트)|약불|중불|센불|강불|약한 불|중간 불|센 불")
_BRAND = re.compile(r"누텔라|백설|청정원|오뚜기|CJ|씨제이|풀무원|동원|대상|해표|미원|다시다|몽고|샘표|이금기|하인즈|허쉬|네슬레|큐원|삼양|농심")
_CLAIM = re.compile(r"효능|효과가|치료|예방|면역|다이어트|혈압|혈당|당뇨|디톡스|항암")
_FRESH = re.compile(r"생크림|휘핑|크림치즈|마스카르포네|생과일|딸기|키위|샤인머스캣|망고|요거트")
_STORE = re.compile(r"냉장|냉동|보관|그날|당일|바로 드")


def check(d: dict) -> list[dict]:
    """[{level: 'need'|'tip', msg}] — need: 넣기 전에 꼭 채울 것, tip: 원칙에 맞추면 좋은 것."""
    out = []

    def add(level, msg):
        out.append({"level": level, "msg": msg})

    if not d.get("title"):
        add("need", "요리 이름을 적어 주세요.")
    items = [i for g in d.get("ingredients") or [] for i in g.get("items") or []]
    if not items:
        add("need", "재료와 분량을 한 줄에 하나씩 적어 주세요 (예: 찹쌀가루 — 150g).")
    elif no_amount := [i["name"] for i in items if not i.get("amount")]:
        add("tip", f"분량이 없는 재료: {', '.join(no_amount[:5])} — '적당량'은 소금·덧가루·장식에만 써요.")
    if not d.get("steps"):
        add("need", "만드는 순서를 한 줄에 한 단계씩 적어 주세요.")
    for n, st in enumerate(d.get("steps") or [], 1):
        if _HEAT.search(st) and not (_TIME.search(st) or _TEMP.search(st)):
            add("tip", f"{n}단계는 불·전자레인지·오븐을 쓰는데 시간이나 온도(W)가 없어요.")
    body = " ".join([d.get("title", ""), " ".join(d.get("steps") or []), " ".join(d.get("tips") or []),
                     " ".join(i["name"] for i in items)])
    if m := _BRAND.search(body):
        add("tip", f"브랜드 이름 '{m.group(0)}'은 일반 이름으로 바꿔요 (예: 누텔라 → 초코 스프레드).")
    if m := _CLAIM.search(body):
        add("tip", f"건강 효능 말('{m.group(0)}')은 쓰지 않아요.")
    if _FRESH.search(" ".join(i["name"] for i in items)) and not _STORE.search(d.get("storage") or ""):
        add("tip", "생크림·생과일이 들어가요 — 보관 칸에 냉장 보관과 먹을 기한을 적어 주세요.")
    if not d.get("servings"):
        add("tip", "몇 인분(또는 몇 개)인지 적어 주세요. 기본은 2인분이에요.")
    if not d.get("twist"):
        add("tip", "'이렇게도 해 보세요' 한 가지를 넣으면 우리 레시피다운 개성이 생겨요.")
    if d.get("tried") != "yes":
        add("tip", "아직 직접 만들어 보지 않았어요 — '검수 전'으로 넣고, 만들어 본 뒤 고친 점을 적어 주세요.")
    return out


# ── 양식 붙여넣기 ───────────────────────────────────────────────────
_HEAD = re.compile(r"^#{2,4}\s*(.+?)\s*$")
_FIELD = re.compile(r"^\s*-\s*([^:：]+?)\s*[:：]\s*(.*)$")


def parse_form(text: str) -> dict:
    """문서의 마크다운 양식(### 요리 이름: … / #### 재료와 분량 / #### 만드는 순서 …)을 칸으로."""
    d: dict = {}
    sec = None
    buf: dict[str, list[str]] = {}
    for raw in str(text or "").replace("```markdown", "").replace("```", "").splitlines():
        line = raw.rstrip()
        m = _HEAD.match(line)
        if m:
            head = m.group(1)
            if head.startswith("요리 이름"):
                d["title"] = _s(head.split(":", 1)[1] if ":" in head else "", 80)
                sec = "meta"
            elif "재료" in head:
                sec = "ing"
            elif "순서" in head:
                sec = "steps"
            elif head.startswith("팁"):
                sec = "tips"
            elif head.startswith("보관"):
                sec = "storage"
            elif "참고" in head:
                sec = "refs"
            elif "만들어" in head:
                sec = "tried"
            else:
                sec = None
            continue
        if sec == "tried" and line.strip():
            t = re.sub(r"^\s*-\s*", "", line).strip()
            if "고친" in t:
                v = re.split(r"[:：]", t, maxsplit=1)[1].strip() if re.search(r"[:：]", t) else ""
                d["tried_fix"] = "" if v in ("—", "-") else v
            else:
                head = re.sub(r"^\(예\s*/\s*아니요\)\s*", "", t)
                if head.startswith("예"):
                    d["tried"] = "yes"
                elif head.startswith("아니"):
                    d["tried"] = "no"
                if dm := re.search(r"\d{4}-\d{2}-\d{2}", t):
                    d["tried_on"] = dm.group(0)
            continue
        if sec in ("meta", "tips", "storage") and (f := _FIELD.match(line)):
            key, val = f.group(1).strip(), f.group(2).strip()
            if sec == "meta":
                if "다른 이름" in key:
                    d["aliases"] = [a.strip() for a in re.split(r"[,，、]", val) if a.strip()]
                elif key.startswith("분류"):
                    d["category"] = next((c for c in CATEGORIES if c.split("·")[0] in val), val)
                elif "인분" in key or "개" in key:
                    d["servings"] = val
                elif "시간" in key:
                    d["time"] = val
                elif "난이도" in key:
                    d["level"] = next((lv for lv in LEVELS if lv in val), val)
                elif "도구" in key:
                    d["tools"] = val
            elif sec == "tips":
                if "실패" in key:
                    d.setdefault("tips", []).append(val) if val else None
                elif "해 보세요" in key or "변형" in key:
                    d["twist"] = val
                elif "제철" in key or "품종" in key:
                    d["season_note"] = val
                elif val:
                    d.setdefault("tips", []).append(val)
            elif sec == "storage":
                d["storage"] = (d.get("storage", "") + " " + val).strip()
            continue
        if sec and line.strip():
            buf.setdefault(sec, []).append(line)
    if "ing" in buf:
        d["ingredients"] = parse_ingredients("\n".join(buf["ing"]))
    if "steps" in buf:
        d["steps"] = _lines(buf["steps"])
    if "storage" in buf:
        d["storage"] = (d.get("storage", "") + " " + " ".join(_lines(buf["storage"]))).strip()
    if "refs" in buf:
        d["refs"] = "\n".join(x for x in _lines(buf["refs"]) if not re.search(r"[:：]\s*$", x))   # 빈 양식 줄은 빼고
    if "tips" in buf:
        d.setdefault("tips", []).extend(_lines(buf["tips"]))
    return d


# ── 저장 ───────────────────────────────────────────────────────────
def clean(body: dict) -> dict:
    d = {
        "title": _s(body.get("title"), 80),
        "aliases": [_s(a, 40) for a in (body.get("aliases") if isinstance(body.get("aliases"), list)
                                         else re.split(r"[,，、]", str(body.get("aliases") or ""))) if _s(a, 40)][:8],
        "category": _s(body.get("category"), 20),
        "servings": _s(body.get("servings"), 30),
        "time": _s(body.get("time"), 30),
        "level": _s(body.get("level"), 10),
        "tools": _s(body.get("tools"), 200),
        "ingredients": parse_ingredients(body.get("ingredients")),
        "steps": _lines(body.get("steps"))[:30],
        "tips": _lines(body.get("tips"))[:10],
        "twist": _s(body.get("twist"), 300),
        "season_note": _s(body.get("season_note"), 300),
        "storage": _s(body.get("storage"), 300),
        "refs": str(body.get("refs") or "")[:MAX_TEXT].strip(),
        "tried": body.get("tried") if body.get("tried") in ("yes", "no") else "no",
        "tried_on": _s(body.get("tried_on"), 10) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(body.get("tried_on") or "")) else "",
        "tried_fix": _s(body.get("tried_fix"), 500),
        "memo": str(body.get("memo") or "")[:MAX_TEXT].strip(),
        "status": body.get("status") if body.get("status") in STATUSES else "draft",
    }
    return d


def list_all() -> list[dict]:
    rows = _read()
    for r in rows:
        r["checks"] = check(r)
    return sorted(rows, key=lambda r: r.get("updated_at") or "", reverse=True)


def save(body: dict, did: int | None = None) -> dict:
    d = clean(body)
    if not d["title"]:
        raise ValueError("요리 이름을 적어 주세요.")
    with _LOCK:
        rows = _read()
        if did is None:
            did = max([r["id"] for r in rows] or [0]) + 1
            d.update(id=did, created_at=_now(), updated_at=_now())
            rows.append(d)
        else:
            cur = next((r for r in rows if r["id"] == did), None)
            if cur is None:
                raise KeyError(did)
            same = all(cur.get(k) == v for k, v in d.items() if k != "status")
            if cur.get("status") == "added" and d["status"] == "added" and not same:
                d["status"] = "ready"   # 반영된 레시피를 고치면 다시 '넣어 주세요' — Claude 가 다시 반영
            cur.update(d, updated_at=_now())
            d = cur
        _write(rows)
    return dict(d, checks=check(d))


def delete(did: int) -> bool:
    with _LOCK:
        rows = _read()
        left = [r for r in rows if r["id"] != did]
        if len(left) == len(rows):
            return False
        _write(left)
    shutil.rmtree(images_dir(did), ignore_errors=True)
    return True


# ── 참고 사진 (2026-12-03 사용자: 화면·레시피에는 쓰지 않지만, Claude 가 반영할 때 이해하도록) ─────────────
# var/recipe_drafts/images/<레시피 번호>/01.jpg … — 레시피마다 최대 MAX_IMAGES 장, 한 장 MAX_IMAGE_BYTES 까지.
# 파일 내용(앞 바이트)으로 종류를 확인하고 이름은 우리가 정한다 (올린 파일 이름은 기록용 메모로만).
MAX_IMAGES = 6
MAX_IMAGE_BYTES = 5 * 1024 * 1024
_MAGIC = ((b"\xff\xd8\xff", ".jpg"), (b"\x89PNG\r\n\x1a\n", ".png"), (b"GIF87a", ".gif"), (b"GIF89a", ".gif"))
_NAME = re.compile(r"^\d{2}\.(?:jpg|png|gif|webp)$")
MEDIA = {".jpg": "image/jpeg", ".png": "image/png", ".gif": "image/gif", ".webp": "image/webp"}


def images_dir(did: int) -> Path:
    return drafts_file().parent / "images" / str(int(did))


def _kind(data: bytes) -> str | None:
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return next((ext for magic, ext in _MAGIC if data.startswith(magic)), None)


def add_image(did: int, data: bytes, original: str = "", note: str = "") -> dict:
    ext = _kind(data or b"")
    if not ext:
        raise ValueError("사진 파일(JPG·PNG·GIF·WEBP)만 올릴 수 있어요.")
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError(f"사진 한 장은 {MAX_IMAGE_BYTES // 1024 // 1024}MB 까지예요.")
    with _LOCK:
        rows = _read()
        cur = next((r for r in rows if r["id"] == did), None)
        if cur is None:
            raise KeyError(did)
        imgs = cur.setdefault("images", [])
        if len(imgs) >= MAX_IMAGES:
            raise ValueError(f"참고 사진은 레시피마다 {MAX_IMAGES}장까지예요. 하나를 지우고 올려 주세요.")
        n = max([int(i["name"][:2]) for i in imgs] or [0]) + 1
        name = f"{n:02d}{ext}"
        d = images_dir(did)
        d.mkdir(parents=True, exist_ok=True)
        (d / name).write_bytes(data)
        img = {"name": name, "original": _s(Path(original or "").name, 120), "note": _s(note, 200), "added_at": _now()}
        imgs.append(img)
        cur["updated_at"] = _now()
        _write(rows)
    return img


def image_path(did: int, name: str) -> Path | None:
    if not _NAME.match(name or ""):
        return None
    p = images_dir(did) / name
    return p if p.is_file() else None


def delete_image(did: int, name: str) -> bool:
    with _LOCK:
        rows = _read()
        cur = next((r for r in rows if r["id"] == did), None)
        if cur is None or not any(i["name"] == name for i in cur.get("images") or []):
            return False
        cur["images"] = [i for i in cur["images"] if i["name"] != name]
        cur["updated_at"] = _now()
        _write(rows)
    p = image_path(did, name)
    if p:
        p.unlink(missing_ok=True)
    return True
