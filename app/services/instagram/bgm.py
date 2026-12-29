"""말로 부탁하는 배경음악 (2026-12-29) — 손님 말 → 곡 설정(spec) → music.compose.

사용자: 'bgm도 고객이 프롬프트 방식으로 자유롭게 … 제한하지 마세요. 고객이 요청을 대화해서 bgm을 만들 수 있게'.

* 지금은 코드로 계산하는 곡이라 빠르기·느낌·악기·드럼·가락을 알아듣는다. 못 하는 것(노래, 장르 소리)은 못 한다고 답한다.
* '더 빠르게'처럼 고치는 말이면 같은 가락을 두고 그 부분만 바꾼다. '다른 곡'이면 가락부터 새로 만든다.
* 맥미니에 ACE-Step 1.5 를 설치하면 이 대화 글을 그대로 곡 설명으로 넘긴다. 외부 AI 로 보내지 않는다.
"""

from __future__ import annotations

import re
import secrets

from app.services.instagram import music

TONES = {"bell": "종소리", "keys": "전자 피아노", "pluck": "기타", "strings": "현악"}
MOODS = {"cozy": "포근한", "bright": "밝은", "upbeat": "신나는"}
LOW, HIGH = 50, 170
_MOOD = [
    ("upbeat", r"신나|신나는|댄스|파티|강렬|힘찬|힘 ?있|역동|에너지|활기|흥겨|클럽"),
    ("bright", r"밝|경쾌|발랄|상큼|귀여|산뜻|명랑|상쾌|행복|즐거"),
    ("cozy", r"포근|따뜻|따듯|잔잔|차분|감성|편안|아늑|부드러|조용|고요|은은|잔잔|평화|슬프|슬픈|쓸쓸|그리운|아련"),
]
_MINOR = r"슬프|슬픈|쓸쓸|아련|어두|어둡|진지|신비|비장|긴장|무거|그리운|몽환"
_TONE = [("keys", r"피아노|건반|키보드"), ("pluck", r"기타|우쿨렐레|하프|가야금"), ("bell", r"종소리|오르골|벨|실로폰|마림바|방울"), ("strings", r"바이올린|첼로|현악|스트링|오케스트라")]  # fmt: skip
_CANT = [
    (r"보컬|가사|목소리|노래(?:를|가|도)? ?(?:불러|부르)|가수|랩|허밍|합창", "노래하는 목소리"),
    (r"트로트|재즈|국악|록|락 ?음악|힙합|클래식|발라드|케이팝|k-?pop|edm|레게|보사노바|블루스", "장르 그대로의 소리"),
    (r"색소폰|플루트|트럼펫|해금|장구|꽹과리|아코디언|하모니카", "그 악기 소리"),
]
_OFF = r"(?:은|는|을|를|이|가|도|소리|소리는|소리를)? ?(?:좀 ?)?(?:빼|없|말고|싫|제거|지워)"


def clean(raw) -> dict | None:
    """저장하거나 만들기 전에 값의 범위를 맞춘다"""
    if not isinstance(raw, dict) or raw.get("mood") not in music.KINDS:
        return None

    def num(k: str, low: int, high: int, default: int) -> int:
        v = raw.get(k)
        return min(high, max(low, int(v))) if isinstance(v, int | float) and v == v and abs(v) < 1e12 else default

    return {
        "mood": raw["mood"],
        "bpm": num("bpm", LOW, HIGH, music.KINDS[raw["mood"]][1]),
        "minor": raw.get("minor") is True,
        "tone": raw.get("tone") if raw.get("tone") in TONES else "",
        "drums": raw.get("drums") is True,
        "tune": raw.get("tune") is not False,
        "seed": num("seed", 1, music.MAX_SEED, 1),
    }


def words(s: dict) -> str:
    return " · ".join(
        [f"{'쓸쓸한' if s['minor'] and s['mood'] == 'cozy' else MOODS[s['mood']]} 느낌", f"빠르기 {s['bpm']}", TONES.get(s["tone"], "악기는 자동"),
         "드럼 있음" if s["drums"] else "드럼 없음", *([] if s["tune"] else ["가락 없이"])]
    )  # fmt: skip


def new_seed() -> int:
    return 1 + secrets.randbelow(music.MAX_SEED - 1)


def fresh(mood: str = "cozy") -> dict:
    return {"mood": mood, "bpm": music.KINDS[mood][1], "minor": False, "tone": "", "drums": mood == "upbeat", "tune": True, "seed": new_seed()}  # fmt: skip


def _no(rx: str, t: str) -> bool:
    return re.search(rf"(?:{rx})(?:{_OFF}|\w{{0,2}}지 ?(?:않|말))", t) is not None


def ask(text: str, now=None) -> dict:
    """{글, 지금 곡} → {spec, reply, heard}. heard: 알아들은 말이 있었나"""
    t = re.sub(r"\s+", " ", str(text or "")).strip().lower()[:300]
    old = clean(now)
    s = dict(old or fresh())
    done: list[str] = []
    more, bit = re.search(r"더|좀|조금|약간|살짝", t) is not None, re.search(r"조금|약간|살짝", t) is not None

    for mood, rx in _MOOD:
        if re.search(rx, t) and not _no(rx, t):
            s.update(mood=mood, bpm=music.KINDS[mood][1], drums=mood == "upbeat", minor=False)
            done.append(f"{MOODS[mood]} 느낌으로")
            break
    if re.search(_MINOR, t) and not _no(_MINOR, t):
        s["minor"] = True
        done.append("조금 쓸쓸하고 깊은 소리로")

    if m := re.search(r"(\d{2,3}) ?(?:bpm|비피엠)|빠르기(?:는|를)? ?(\d{2,3})", t):
        s["bpm"] = min(HIGH, max(LOW, int(m.group(1) or m.group(2))))
        done.append(f"빠르기를 {s['bpm']}(으)로")
    else:
        fast = re.search(r"빠르|빨리|빠른|템포를? ?(?:올|높)", t) is not None
        slow = re.search(r"느리|느린|느긋|천천|템포를? ?(?:내|낮|줄)", t) is not None
        if fast and _no("빠르", t):
            fast, slow = False, True
        elif slow and _no("느리", t):
            fast, slow = True, False
        if fast != slow:
            step = 1.07 if bit else 1.18
            s["bpm"] = min(HIGH, max(LOW, round(s["bpm"] * (step if fast else 1 / step))))
            done.append(f"{'더 ' if old and more else ''}{'빠르게' if fast else '느리게'}")

    for tone, rx in _TONE:
        if re.search(rx, t) and _no(rx, t):
            if s["tone"] == tone or not s["tone"]:
                s["tone"] = next(k for k in ("keys", "bell") if k != tone)
                done.append(f"{TONES[tone]} 소리를 빼고")
    for tone, rx in _TONE:
        if re.search(rx, t) and not _no(rx, t):
            s["tone"] = tone
            done.append(f"{TONES[tone]} 느낌의 소리로")
            break
    drum = r"드럼|비트|타악|북소리|박자"
    if re.search(drum, t):
        s["drums"] = not _no(drum, t)
        done.append("드럼을 넣어서" if s["drums"] else "드럼 없이")
    tune = r"가락|멜로디"
    if re.search(tune, t):
        s["tune"] = not _no(tune, t)
        done.append("가락을 넣어서" if s["tune"] else "가락 없이 반주만")

    again = re.search(r"다른 ?(?:곡|음악|걸|거|느낌)|새로|새로운|다시|바꿔|또", t) is not None
    if again and (not done or re.search(r"다른|새로|또", t)):
        s["seed"] = new_seed()
        done.append("가락부터 새로")

    cant = [name for rx, name in _CANT if re.search(rx, t) and not _no(rx, t)]
    reply = ", ".join(done) + " 만들었어요." if done else ""
    if cant:
        reply += f" {'·'.join(dict.fromkeys(cant))}는 아직 못 만들어요. 맥미니에 음악 AI(ACE-Step)를 설치한 뒤에 할 수 있어요."
    if not done:
        reply += " 빠르기, 느낌, 악기, 드럼, 가락을 말해 주시면 바꿔 드려요. 예: ‘잔잔한 피아노, 조금 느리게’"
    return {"spec": s, "reply": reply.strip(), "words": words(s), "heard": bool(done)}
