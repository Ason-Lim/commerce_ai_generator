"""'냉동 보관해도 돼?' — 앞에서 보던 음식을 얼려 둬도 되는지, 어떻게 얼리는지 (2026-12-26 사용자 '고쳐 주세요').

이름 없이 물으면 못 알아듣거나, 먹어도 되는지(eat_safe)로 답했다. 보관하려는 말에는 보관법으로 답한다.
- 오래된 것·녹았던 것·상한 것을 얼리려는 말은 그대로 eat_safe 가 맡는다.
- 다른 음식 이름을 댄 말은 받지 않는다 (식품 지식 답이 더 자세하다). AI 호출과 상품 검색 없음.
- 며칠까지 두어도 되는지는 재료와 냉동고마다 달라 숫자로 말하지 않는다.

근거 (2026-12-26 확인)
- 미국 농무부 'Freezing and Food Safety'(노스캐롤라이나 농무부 게시본): 거의 모든 음식을 얼릴 수 있다. 통조림째·껍데기째 달걀은 예외.
  마요네즈·크림소스·상추는 잘 얼지 않는다. 냉장고·찬물·전자레인지로 녹이고 실온에서 녹이지 않는다.
- 오리건주립대 SP 50-766: 생채소(배추류·오이·무)는 물러지고 물이 나온다. 삶은 감자는 푸석해지고, 우유 소스는 분리되고,
  익힌 면과 밥은 무르고, 튀김은 눅눅해진다.
- 식약처(2022-11-04 정책브리핑): 해동한 냉동식품은 다시 얼리지 않는 것이 원칙, 나눠 얼려 두고 쓰는 편이 낫다.
"""

from __future__ import annotations

import re

STAGE = "freeze_talk"

_VERB = r"냉동(?:실|고)?(?:에|로|에서)?\s*(?:보관\s*)?(?:해|시켜|넣어|둬|두어)?\s*(?:놔|둬|두어|놓아)?"
_ASK = re.compile(
    rf"{_VERB}\s*도\s*(?:돼|되|될|괜찮)\S*|(?:얼려|얼리어)\s*(?:서\s*)?(?:보관해|놔|둬|두어|놓아)?\s*도\s*(?:돼|되|될|괜찮)\S*"
    r"|냉동\s*(?:보관\s*)?(?:이\s*)?(?:가능|할\s*수\s*있|돼|되나|될까)\S*(?:\s*\S{1,3}\?)?|얼릴\s*수\s*있\S*|얼리면\s*(?:안\s*)?(?:돼|되|괜찮)\S*"
    r"|(?:냉동\s*보관(?:은|법은|법|\s*방법은|\s*방법)?|얼려서?\s*보관은|냉동은)\s*(?:어떻게\s*(?:해|하)\S*|알려\s*\S+|\?)|어떻게\s*(?:얼려|얼리|냉동)\S*"
)
_BUY = re.compile(r"추천|찾아|골라|보여|살까|사고|상품|제품")
_FILL = re.compile(
    r"^(?:이|그|저)?(?:거|것|건|걸)(?:은|는|도|를)?$|^(?:이|그|저|다|좀|혹시|그럼|그러면|근데|그런데|그리고|참|아|만약|만들고|만들어서?|만든|해|먹고|먹다가?|요리하고|끓이고|끓인|남은|남으면|남는|남긴|나머지|나머지는|많이|미리|한꺼번에|한번에|한|번에|집에서|바로|음식|요리|국물도|통째로|그대로|네|응|어)(?:은|는|도)?$"
)

_RAW_VEG = re.compile(
    r"배추|상추|깻잎|오이|(?:^|\s)무$|양배추|숙주|콩나물|샐러드|쑥갓|미나리|청경채|봄동|셀러리|겉절이"
)
_POTATO = re.compile(r"감자")
_CREAM = re.compile(r"생크림|크림|우유|마요네즈|사워크림")
_NOODLE = re.compile(r"국수|면$|당면|파스타|스파게티|수제비|칼국수|라면|우동|(?:^|\s)밥$")
_FRIED = re.compile(r"튀김|돈가스|돈까스|부침개|전$|탕수육")
_EGG = re.compile(r"달걀|계란")
_CAN = re.compile(r"통조림|캔$")


def asked(text: str | None, names: list[str]) -> str | None:
    """이 말이 얼려 보관하는 것을 물으면 무엇을 물었는지: '' (이름 없음) · 지금 이야기하는 이름 하나. 아니면 None."""
    from app.services.chat import eat_safe

    t = " ".join((text or "").split())
    if not 4 <= len(t) <= 50 or _BUY.search(t) or eat_safe.read(t) or not (m := _ASK.search(t)):
        return None
    rest = [w for w in re.findall(r"[가-힣A-Za-z0-9]+", t[: m.start()] + " " + t[m.end() :]) if not _FILL.match(w)]
    word = re.sub(r"(?:은|는|이|가|도|를|을|만)$", "", " ".join(rest)) if rest else ""
    if not word:
        return ""
    flat = re.sub(r"\s+", "", word)
    return next(
        (n for n in names if len(flat) >= 2 and re.sub(r"\([^)]*\)|\s+", "", n).endswith(flat)),
        None,
    )


def _eun(word: str) -> str:
    return word + ("은" if "가" <= word[-1] <= "힣" and (ord(word[-1]) - 0xAC00) % 28 else "는")


def answer(food: str, parts: list[str] | None = None, bought: bool = False) -> str:
    """food 를 얼려 두는 법. parts: 연 레시피의 재료 이름 — 얼리면 달라지는 것을 짚는다."""
    look = [re.sub(r"\([^)]*\)", "", p).strip() for p in (parts or [food])]

    def hit(rx: re.Pattern) -> str:
        return "·".join(dict.fromkeys(p for p in look if rx.search(p)))

    weak = []
    if w := hit(_RAW_VEG):
        weak.append(f"- **{w}**: 얼렸다 녹이면 물러지고 물이 나와요.")
    if w := hit(_POTATO):
        weak.append(f"- **{w}**: 익힌 것을 얼리면 푸석해질 수 있어요.")
    if w := hit(_CREAM):
        weak.append(f"- **{w}**: 소스에 들어간 것은 녹으면서 분리될 수 있어요. 데울 때 잘 저어 주세요.")
    if w := hit(_NOODLE) or (food if _NOODLE.search(food) else ""):
        weak.append(f"- **{w}**: 익힌 뒤에 얼리면 퍼지고 물러져요. 드실 때 새로 넣는 편이 나아요.")
    if _FRIED.search(food):
        weak.append("- **바삭함**: 녹으면 눅눅해져요. 다시 데울 때는 전자레인지보다 팬이나 오븐이 나아요.")
    if w := hit(_EGG):
        weak.append(f"- **{w}**: 껍데기째 얼리지 마세요.")
    if w := hit(_CAN):
        weak.append(f"- **{w}**: 캔째 얼리지 말고 다른 그릇에 옮겨 주세요.")
    how = [
        "- **나누기**: 한 번 먹을 만큼씩 나눠 담아 주세요. 익힌 음식은 식힌 뒤에 넣어 주세요.",
        "- **밀봉**: 공기를 빼고 꼭 닫은 뒤 얼린 날짜를 적어 두세요.",
        "- **녹이기**: 실온에 두지 말고 냉장실에서 천천히 녹여 주세요. 한 번 녹인 것은 다시 얼리지 않는 것이 좋아요.",
    ]
    head = f"**네, {_eun(food)} 얼려서 보관할 수 있어요.**" + (" 다만 맛과 식감은 달라질 수 있어요." if weak else "")
    if bought:
        head += " 사신 상품이라면 **포장에 적힌 보관 방법이 먼저**예요. 냉장 상품이나 '해동 후 재냉동 금지'라고 적힌 상품은 그 안내를 따라 주세요."
    return (
        head
        + "\n\n"
        + ("**얼리면 달라지는 것**\n" + "\n".join(weak) + "\n\n" if weak else "")
        + "**얼리는 법**\n"
        + "\n".join(how)
    )
