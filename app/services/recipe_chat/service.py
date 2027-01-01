"""Recipe turns of the conversation API.

``RecipeChat.handle`` decides whether a message belongs to the recipe flow and,
if so, returns a ``RecipeTurn``: the blocks to show, the new chat state, the
DB writes to run (in one transaction, by the caller) and any product searches
the user *explicitly* asked for.

Rules kept from recipe_session:

* direct remaining amount (``direct_stock``) and container size × remaining
  percentage are different things; only the former is saved from chat
* amounts are compared with Decimal in Python and only when the recipe's own
  unit is the same (g/mL/개); cup amounts are never converted
* a stock amount never changes the customer's sufficiency answer, the
  purchase candidate flag or shopping consent
* cooking questions never trigger a product search
* source quotes and general suggestions are labelled separately
* the recipe card always carries the source as-is; the AI "쉽게 보기" (원문 변형)
  and general tips are separate, validated, labelled layers (easy_view.py)
"""
from __future__ import annotations

import contextvars
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
import logging
import re

from app.services.chat import blocks as B
from app.services.recipe_chat import advice, big_batch, discover as discover_mod, parsing, servings as servings_mod
from app.services.recipe_chat.catalog import RecipeResolver
from app.services.recipe_chat.recipes import ref_word
from app.services.recipe_session import sequence_467, shortage_review
from app.services.recipe_session.direct_stock_chat import UNCLEAR_UNITS, with_said, save_direct, validate_proposal
from app.services.recipe_session.flow import open_state
from app.services.recipe_session.stock_clarify import preview_stock
from app.services.recipe_session.store import RecipeSessionStore, RevisionConflict

SUBSTITUTE_CANDIDATES = ("생크림", "베이컨", "버터", "우유", "양파", "마늘")
MAX_SHORTAGE_SEARCHES = 3
CUP_BASIS_RE = re.compile(r"1\s*컵\s*=?\s*(\d{1,5})\s*m[lL]")
CUP_BASIS_RANGE = (100, 300)


@dataclass
class RecipeTurn:
    blocks: list[dict]
    state: dict
    stage: str
    writes: list[Callable] = field(default_factory=list)
    shopping: list[str] = field(default_factory=list)
    write_success_blocks: list[dict] = field(default_factory=list)
    # 2026-11-01: search word → what the recipe needs (pack_fit compares it with each product's package size)
    shopping_needs: dict = field(default_factory=dict)
    # 2026-11-16: 장보기 칸에 담을 답 — {'ingredient', 'word', 'mode': absent|short}
    panel: dict | None = None
    # 2026-11-23: 검색어 → 제목에 꼭 있어야 하는 말 ('백숙용 오리' 검색에 섞이는 닭 상품을 뺀다)
    shopping_must: dict = field(default_factory=dict)


log = logging.getLogger(__name__)

COMPARE_RE = re.compile(r"^\s*(.{1,30}?)\s*레시피\s*(?:후보|제목·출처|제목\s*출처)\s*비교")
AI_RECIPE_RE = re.compile(r"^\s*(.{1,30}?)\s*AI\s*제안\s*레시피")
# 2026-11-12: 공공 레시피는 참고 — 추천 레시피 아래 '「제목」 공공 레시피 보기' 칩으로만 연다
PUBLIC_VIEW_RE = re.compile(r"^\s*(.{1,40}?)\s*(?P<kind>공공|참고)\s*레시피\s*(?:보기|보여\s*줘|열어\s*줘)\s*$")
# 2026-11-12: 추천 레시피 뒤 "블로그·카페·유튜브·인스타그램 레시피도 소개해 드릴까요?" 에 대한 답
RECOMMENDED_RE = re.compile(r"^\s*(.{1,30}?)\s*추천\s*레시피\s*보기\s*$")
# 2026-11-16 '유자 2kg 기준으로 바꿔 줘' — 분량 답의 줄을 누르거나 직접 말하면 그 재료 무게에 맞춰 레시피 분량을 다시 계산
WEIGHT_SCALE_RE = re.compile(r"^\s*(?P<name>[가-힣A-Za-z ]{1,15}?)\s*(?P<num>\d+(?:\.\d+)?)\s*(?P<unit>kg|g|mL|ml|L|킬로|리터)\s*"
                             r"(?:기준으로|기준|으로|로|에)\s*(?:바꿔|맞춰|계산|다시|만들|담그)")
OTHER_RECIPES_RE = re.compile(r"^\s*(?:네[,\s]*|응[,\s]*)?(.{1,30}?)\s*다른\s*레시피(?:도)?\s*(?:보여\s*줘|보기|소개해\s*줘|알려\s*줘)")
YES_RE = re.compile(r"^\s*(?:네|예|응|어|좋아요?|그래요?|보여\s*줘|소개해\s*줘|부탁해요?)[\s.!~]*$")
# 2026-11-12 실제 화면: 요리 확인 질문 뒤 '가성비 생새우'가 요리 설명으로 읽혀 레시피가 만들어졌다
_SHOPPING_WORDS = re.compile(r"가성비|최저가|싼\s|저렴|가격|할인|무료배송|상품|구매|주문|추천해")
# 2026-11-12: 레시피와 상품을 함께 물으면('김치찌개 레시피와 상품을 추천해 주세요') 레시피 아래에 주재료 상품도 보인다
WANTS_PRODUCTS_RE = re.compile(r"상품|재료\s*(?:도|를|랑)?\s*(?:사|구매|주문|추천|같이|함께)|장보기|사야|구매|주문|살\s*(?:수|게|거)"
                               r"|(?:소스|양념장|양념)\s*(?:를|을|도|랑|는)?\s*(?:추천|사|구매)")
NO_SEARCH_RE = re.compile(r"(?:상품|검색|장보기).{0,8}(?:찾지|보여\s*주지|보여주지|검색하지|하지)\s*(?:마|말아|않)|"
                          r"아직\s*(?:상품\s*(?:은|는)?\s*)?(?:찾지|사지|검색하지|보여\s*주지)\s*(?:마|말아|않)")
def shop_intent_of(text: str | None) -> bool | None:
    """이 말이 구매 탐색을 켜는가(True)·끄는가(False)·말이 없나(None)."""
    from app.services.recipe_chat import shop_first as _shop_first

    if not text:
        return None
    if NO_SEARCH_RE.search(text):
        return False
    if WANTS_PRODUCTS_RE.search(text) or SHORT_SHOP_RE.search(text) or _shop_first.is_shopping_question(text):
        return True
    return None


SHORT_SHOP_RE = re.compile(r"살\s*재료|없는\s*재료.{0,6}(?:찾|보여|사)|부족한\s*재료.{0,6}(?:찾|보여|사)")
# 2026-12-09 ('LA갈비 요리법과 소스를 추천해 주세요'): 소스·양념을 상품으로 찾는 말 — 상품 검색어는 그 말 (표에 있으면 시판 양념으로)
_SAUCE_ASK = re.compile(r"(?:시판\s*)?(소스|양념장|양념)\s*(?:를|을|도|랑|는)?\s*(?:추천|사|구매|알려)")
# 분량을 묻는 말 — 레시피 카드 위에 짧은 답(비율·분량 표)을 먼저 둔다 (2026-11-13 유자청: GPT 답 + 우리 레시피)
AMOUNT_Q_RE = re.compile(r"몇\s*(?:kg|킬로|g|그램|개|근|봉|병|컵|리터|L)|얼마나|분량|비율|몇\s*배")
_SAUCE_ONLY = re.compile(r"(?:시판\s*)?(?:소스|양념(?:장)?|양념\s*소스)")


_LIQUID = re.compile(r"간장|맛술|미림|식초|참기름|들기름|식용유|올리브유|포도씨유|카놀라유|액젓|물엿|올리고당|조청|매실청|청주|소주|"
                     r"우유|생크림|육수|레몬즙|굴소스|요리술")
_SPOON = {"큰술": (15, "계량스푼 1큰술 15mL 기준"), "작은술": (5, "계량스푼 1작은술 5mL 기준"), "컵": (200, "1컵 200mL 기준")}


def _spoon_ml(name: str, amount) -> tuple[int, str] | None:
    """액체 재료의 '6큰술'·'1/2컵' → (mL, 기준). 가루·장류는 부피와 무게가 달라 바꾸지 않는다."""
    if not _LIQUID.search(name or ""):
        return None
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?|\d+/\d+)\s*(큰술|작은술|컵)\s*", str(amount or ""))
    if not m:
        return None
    a, b = (m.group(1).split("/") + ["1"])[:2]
    v = float(a) / float(b) * _SPOON[m.group(2)][0]
    return (int(round(v)), _SPOON[m.group(2)][1]) if v > 0 else None


def _recipe_shop_rule(dish: str) -> dict:
    from app.services.chat import prep_plan

    flat = re.sub(r"\s+", "", dish or "")
    for name, rule in ((prep_plan.rules().get("_recipe_shop") or {}).items()):
        if re.sub(r"\s+", "", name) == flat:
            return rule or {}
    return {}


def _seasoned_seen(state: dict, dish: str) -> str | None:
    """앞서 보여 준 이 요리 상품 중 이미 양념된 제품의 이름 하나 (없으면 None)."""
    flat = re.sub(r"\s+", "", dish or "")
    for s in reversed((state or {}).get("seen") or []):
        if flat and flat in re.sub(r"\s+", "", s.get("query") or ""):
            for c in s.get("cards") or []:
                t = c.get("title") or ""
                if re.search(r"양념\s*" + re.escape(dish), t) or re.search(r"양념" + re.escape(flat), re.sub(r"\s+", "", t)):
                    return re.sub(r"\s*,.*$", "", t)[:40]
    return None


RECIPE_PANTRY = {"물", "소금", "설탕", "후추", "후춧가루", "간장", "국간장", "진간장", "식용유", "참기름", "들기름", "식초",
                 "다진마늘", "마늘", "고춧가루", "깨", "통깨", "맛술", "올리고당", "물엿", "밀가루", "부침가루"}
# 요리 이름 끝이 동사·질문인지 — '오이지'·'바나나' 같은 요리 이름은 걸리지 않게 동사 끝만 (2026-11-12)
_VERBISH = re.compile(r"(해|줘|요|까|봐|래)$")
# 꾸밈말 — 요리 이름이 아니다 (2026-11-12: '맛있게 라면'을 요리 이름으로 읽어 AI 가 모르는 요리라며 되물었다)
_ADVERB = re.compile(r"(?:하게|있게|없게|쉽게|맵게|짜게|르게|롭게|답게|지게)$")
# 낱말 첫머리에서 요리 이름이 끝나는 말 (낱말 중간의 '볶음밥'·'만두'는 자르지 않는다)
_PEOPLE_RE = re.compile(
    r"(?<![가-힣])(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉|열|\d+)\s*(?:명|사람|식구)(?:이서|서|이|가|용|분)?"
    r"(?:\s*(?:이|가)?\s*(?:먹을|먹는|먹))?(?![가-힣])"
)
_MONEY_ONLY = re.compile(r"예산|금액|돈(?:은|이|을)?\s|비용|가격")


def dish_sentence(text: str) -> str:
    """요리를 찾을 말만 — 2026-12-21 밤: '스테이크 두 명 레시피. 이건 예산 아직 안 정했어.'의 뒤 문장이 요리 이름('정했어 요리')이
    됐다. 레시피를 부탁한 문장이 따로 있으면 예산·인원만 말한 문장은 빼고, 인원 말도 뺀다. 재료를 말한 문장은 그대로 둔다."""
    parts = [s.strip() for s in re.split(r"(?<=[.!?~])\s+|\n+", text or "") if s.strip()]
    if len(parts) > 1 and any(parsing.is_recipe_request(s) for s in parts):
        parts = [s for s in parts if parsing.is_recipe_request(s)
                 or not (_MONEY_ONLY.search(s) or not re.sub(r"[\s.!?~]", "", _PEOPLE_RE.sub(" ", s)))]
    out = re.sub(r"(?<![가-힣\d])(?:\d+|[일이삼사오육])\s*인분(?:으로)?(?![가-힣])", " ", _PEOPLE_RE.sub(" ", " ".join(parts)))
    out = re.sub(r"^\s*(?:잠깐만?|그럼|일단)\s+", "", out)
    return " ".join(out.split()) or (text or "")


_CUT_RE = re.compile(r"(?:^|\s)(?:만드|만들|레시피|방법|요리\s*법|조리|끓이는|끓여|볶는|볶아|굽는|구워|부치는|부쳐|무치는|"
                     r"담그|담가|졸이는|몇|얼마|분량|재료|상품|추천|보여|알려|사야|필요|종류|용도|사용\s*용도|차이)")
# 조리 동사 어간 — 낱말 전체가 같을 때만 끊는다 ('삶은계란'·'부추전'은 요리 이름)
_VERB_STEMS = {"부치", "담그", "졸이", "삶", "튀기", "데치", "무치", "끓이", "볶", "굽", "찌", "만들", "만드", "손질하", "보관하"}
# 요리 이름 뒤에 오는 요청 말 — 여기서 끊는다 ('김치찌개 요리 방법과 상품을 보여주세요' → '김치찌개')
_REQUEST_HEAD = re.compile(r"^(?:레시피|요리|만드|만들|방법|조리|상품|재료|추천|보여|알려|장보|구매|주문|부탁|가르쳐|해먹|해\s*먹|끓이|끓여|볶는|볶아|굽는|구워|부치는|부쳐|무치는|담그는|찌는|삶는)")
_TITLE_FEATURES = (
    ("대용량", r"대용량"), ("실패 없는 방법", r"실패\s*없"), ("덜 단 맛", r"달지\s*않|덜\s*달"), ("촉촉", r"촉촉"),
    ("바삭", r"바삭|파삭"), ("쫀득", r"쫀득"), ("간단", r"초간단|간단|쉬운|쉽게"), ("오븐 없이", r"오븐\s*없|노오븐"),
    ("전자레인지", r"전자레인지"), ("에어프라이어", r"에어프라이어"), ("필링", r"필링"), ("비건", r"비건"),
)
_TITLE_INGREDIENTS = r"피스타치오|카다이프|마시멜로|탈지분유|화이트\s*초콜릿|코코아|버터|크림치즈|쌀가루|찹쌀"


def md_label(title: str) -> str:
    """Link text for [text](url): square brackets in a title ('[생방송 다시보기] 굴전…') would end the label early and
    leave the bare URL on screen (2026-11-09) → shown as round brackets."""
    return (title or "").replace("[", "(").replace("]", ")")


_EXCL_GROUP = {"해산물": ["해산물", "새우", "오징어", "문어", "조개", "홍합", "관자", "가리비", "연어", "게살", "크래미", "꼬막", "참치"],
               "고기": ["고기", "소고기", "돼지", "닭", "베이컨", "햄", "차돌"], "치즈": ["치즈", "리코타", "모차렐라", "부라타", "페타"],
               "견과": ["견과", "호두", "아몬드", "땅콩", "피칸", "캐슈"]}
_SRC = [("insta", r"인스타(?:그램)?"), ("video", r"유튜브|영상"), ("cafe", r"카페"), ("blog", r"블로그")]


def _has_batchim(w: str) -> bool:
    c = (w or " ")[-1]
    return "가" <= c <= "힣" and (ord(c) - 0xAC00) % 28 != 0


def external_refine(text: str | None) -> dict | None:
    """보여 준 외부 레시피 목록을 다듬는 말 — {'source'} · {'exclude', 'label'}. 질문('치즈 빼도 괜찮아?')은 아님."""
    t = (text or "").strip()
    if not t or re.search(r"괜찮아|돼\??$|될까|되나|어때\??$", t):
        return None
    m = re.search(r"(?:(?:네이버|블로그|카페|유튜브)\s*말고\s*)?(인스타(?:그램)?|유튜브|영상|카페|블로그)\s*(?:것|거|글|영상)?\s*(?:만|으로|로)"
                  r"(?:\s*(?:보여\s*줘|봐|찾아\s*줘|만\s*보여\s*줘))?\s*[.!~]*$", t)
    if m:
        return {"source": next(k for k, rx in _SRC if re.fullmatch(rx, m[1]))}
    m = re.search(r"(?P<x>[가-힣]{1,6}?)\s*(?:은|는|이|가)?\s*(?:없는|빠진|안\s*들어간|안\s*들어가는|뺀)\s*(?:걸로|거로|것|거|레시피|글)"
                  r"|(?P<y>[가-힣]{1,6}?)\s*(?:은|는)?\s*빼고\s*(?:찾아|보여)", t)
    if m:
        x = m["x"] or m["y"]
        return {"exclude": _EXCL_GROUP.get(x, [x]), "label": x}
    return None


def ai_words(md: str) -> str:
    """An AI-suggested recipe has no source: '원문 2인분' → 'AI 제안 2인분', '(원문 200g)' → '(AI 제안 200g)'."""
    md = md.replace("(원문 아님)", "(레시피 밖 일반 제안)").replace("원문 그대로", "제안 그대로")
    return md.replace("**원문 근거**", "**AI 제안 레시피 기준**").replace("원문", "AI 제안")


def title_features(title: str) -> list[str]:
    """What a title itself says ('대용량 50개', '덜 단 맛', '피스타치오') — nothing from the post body."""
    out = [label for label, rx in _TITLE_FEATURES if re.search(rx, title)]
    count = re.search(r"(\d{1,3})\s*개", title)
    if count:
        out.append(f"{count.group(1)}개 분량")
    out += list(dict.fromkeys(re.sub(r"\s+", "", m) for m in re.findall(_TITLE_INGREDIENTS, title)))
    return out

_FOOD_NAME_ONLY = re.compile(r"[가-힣A-Za-z]{1,12}(?:\s+[가-힣A-Za-z]{1,12}){0,2}")      # 1~3 words, no numbers
_PREDICATE_END = re.compile(r"(요|다|나|까|죠|줘|해|어|아|네|지|래|게|자|고|면|서|는|은|을|를|도|만)$")
_NOT_DISH_WORD = re.compile(r"^(?:거|것|게|뭐|무엇|처음|며칠|어떻게|같이|그리고)$|(?:해|해요|하나요|려면|는데|줘|주세요|까요|나요|던데|하고|두고|없이)$")
# 2026-12-09 사용자 PDF('레드향으로 셀러드를 만들는 방법'): 흔한 오타 · 재료 + 조합 요리
_TYPO_FIX = {"셀러드": "샐러드", "쌜러드": "샐러드", "샐럿": "샐러드", "셀러리드": "샐러드"}
_TYPO = re.compile("|".join(sorted(_TYPO_FIX, key=len, reverse=True)))
_COMBO = re.compile(r"^(?P<ing>[가-힣A-Za-z]{1,10})\s*(?P<kind>샐러드|스무디|주스|에이드|요거트볼|화채)$")
_DISH_KIND = re.compile(r"(찌개|국|탕|전골|구이|찜|볶음|조림|무침|전|부침개|말이|튀김|나물|밥|죽|면|국수|파스타|샐러드|"
                        r"수프|스프|덮밥|비빔밥|김치|장아찌|떡|빵|케이크|요리)$")


KIND_LABEL = {"blog": "블로그", "cafearticle": "카페", "video": "유튜브", "news": "기사"}
SIGNAL_NOTE = ("'새로 등장'은 네이버 데이터랩의 2년치 검색 지수(그 검색어 자신의 최고치 대비 상대값)로 판단했어요 — "
               "1년 전 검색이 최고치의 5% 미만이었던 요리. 검색량 자체(건수)는 아니에요.")


def signal_text(sig: dict | None) -> str:
    """' · 새로 등장 추정(…) · 유튜브 최근 30일 영상 n개 · …' — only what a source answered."""
    if not sig:
        return ""
    parts = []
    hist = sig.get("history") or {}
    when = hist.get("onset", "")[2:7].replace("-", ".")
    peak = hist.get("peak_week", "")[2:7].replace("-", ".")
    phase = hist.get("phase")
    if phase == "hot":
        parts.append(f"새로 등장 · 지금 검색 많음(네이버 검색 {when}경 시작, 1년 전엔 거의 없음)")
    elif phase == "faded":
        parts.append(f"새로 등장했다가 잦아듦(검색 {when}경 시작 · {peak}경 최고 · 지금은 최고치의 {hist['recent_pct']:g}%)")
    elif phase == "rising":
        parts.append("전부터 있던 요리지만 최근 검색이 크게 늘었어요(1년 전의 3배 이상)")
    elif phase == "steady":
        parts.append("전부터 꾸준히 찾던 요리")
    yt = sig.get("youtube") or {}
    if yt.get("error"):
        parts.append("유튜브 확인 실패")
    elif "videos_30d" in yt:
        parts.append(f"유튜브 최근 30일 '{sig['name']} 만들기' 영상 {yt['videos_30d']}개 이상" if yt["videos_30d"] else
                     "유튜브 최근 30일 만들기 영상 없음")
    ig = sig.get("instagram") or {}
    if ig.get("error"):
        parts.append("인스타그램 확인 실패")
    elif "posts_24h" in ig:
        parts.append(f"인스타그램 #{ig['tag']} 최근 24시간 {ig['posts_24h']}{'건 이상' if ig.get('capped') else '건'}")
    dl = sig.get("datalab") or {}
    if dl.get("ratio_recent"):
        parts.append(f"데이터랩 검색량 평소의 {dl['ratio_recent']:g}배" + (f"({dl['onset'][5:].replace('-', '/')}~)" if dl.get("onset") else ""))
    return (" · " + " · ".join(parts)) if parts else ""


class RecipeChat:
    def __init__(self, *, stock_interpreter: Callable | None = None,
                 general_advisor: Callable | None = None, statement_factory=None,
                 catalog_provider=None, easy_views=None, ai_images=None, servings_interpreter: Callable | None = None,
                 supplements=None, discovery=None, ai_recipes=None, consultant=None):
        # stock_interpreter(message, materials) -> proposal dict (DeepSeek); optional
        self.stock_interpreter = stock_interpreter
        # general_advisor(question, recipe_title) -> str ; optional, labelled as AI suggestion
        self.general_advisor = general_advisor
        self.sql = statement_factory
        # catalog_provider.get() -> RecipeCatalog; None = packaged snapshot only
        self.resolver = RecipeResolver(catalog_provider)
        # easy_views: easy_view.EasyViews (cache + background AI edit); None = source view only
        self.easy_views = easy_views
        # supplements: supplement.Supplements — AI-written missing core step (labelled, not source); None = off
        self.supplements = supplements
        # discovery: discover.Discovery — trend / new-dish / link search (NAVER search + DeepSeek reading); None = off
        self.discovery = discovery
        # ai_recipes: ai_recipe.AiRecipes — 'AI 제안 레시피' for dishes outside the public catalogue; None = off
        self.ai_recipes = ai_recipes
        self.resolver.ai = ai_recipes
        if ai_recipes is not None:
            ai_recipes.catalog = self.resolver.catalog     # 직접 정리한 레시피를 AI 추천 레시피의 참고본으로 (2026-12-21)
        # consultant: consult.Consultant — 'which ingredients for this texture?' questions (2026-11-01); None = off
        self.consultant = consultant
        # ai_images: ai_image.AiImages — top image for recipes without a source photo; None = none
        self.ai_images = ai_images
        # servings_interpreter(text) -> {kind, target} (DeepSeek); only for unclear servings messages,
        # and its answer is validated by servings.validated() before anything changes
        self.servings_interpreter = servings_interpreter

    # ── entry ─────────────────────────────────────────────
    def handle(self, text: str | None, answers: dict | None, state: dict, recipe_sid: str,
               db, *, force_recipe: bool = False) -> RecipeTurn | None:
        from app.services.chat import recipe_talk      # 2026-12-24: '파르미지아노로 바꿔서' — 기록은 레시피 이름으로, 답은 바꾼 이름으로

        turn = self._handle(recipe_talk.to_source(text, state), answers, state, recipe_sid, db, force_recipe=force_recipe)
        if turn is not None and text and parsing.is_recipe_request(text):
            turn = self._at_servings(turn, text, db, recipe_sid)
        return self._swapped(self._worded(turn))

    def _worded(self, turn: RecipeTurn | None) -> RecipeTurn | None:
        """낱개 레시피의 '인분'은 '개 분량'으로, AI 제안 레시피의 '원문'은 'AI 제안'으로."""
        entry = self.resolver.get((turn.state or {}).get("recipe_id")) if turn is not None else None
        word = servings_mod.unit(entry.meta) if entry is not None else "인분"
        if word != "인분":
            # 2026-11-01: a recipe made in pieces ('10개 분량') — every '20인분' the turn wrote reads '20개 분량'
            def fix(b):
                return dict(b, data=servings_mod.as_unit(b["data"], word)) if "data" in b else b
            turn.blocks = [fix(b) for b in turn.blocks]
            turn.write_success_blocks = [fix(b) for b in (turn.write_success_blocks or [])]
        # 2026-12-11 GPT 검토: 외부 레시피 목록의 '원문에서 확인해 주세요'까지 'AI 제안에서 확인해 주세요'로 바뀌었다 —
        #   외부 글의 분량은 그 원문에서 본다. 외부 레시피 목록(recipe_other)은 바꾸지 않는다.
        if turn is not None and turn.stage != "recipe_other" and str((turn.state or {}).get("recipe_id") or "").startswith("ai-"):
            for block in list(turn.blocks) + list(turn.write_success_blocks or []):
                data = block.get("data") or {}
                if isinstance(data.get("md"), str):
                    data["md"] = ai_words(data["md"])
        return turn

    @staticmethod
    def _swapped(turn: RecipeTurn | None) -> RecipeTurn | None:
        """손님이 바꾼 재료를 답과 상품 찾기에 비춘다 (recipe_talk.py). 바꾼 것이 없으면 그대로."""
        from app.services.chat import recipe_talk

        turn = _shop_whole(turn)
        if turn is None or not recipe_talk.swaps(turn.state) or turn.stage == "recipe_other":
            return turn
        for name in ("blocks", "write_success_blocks", "shopping", "shopping_needs", "shopping_must", "panel"):
            if value := getattr(turn, name, None):
                setattr(turn, name, recipe_talk.to_shown(value, turn.state))
        if any(b.get("type") == "recipe_card" for b in turn.blocks):
            turn.blocks.append(B.notice(recipe_talk.swap_note(turn.state), "info"))
        return turn

    def _handle(self, text: str | None, answers: dict | None, state: dict, recipe_sid: str,
                db, *, force_recipe: bool = False) -> RecipeTurn | None:
        state = deepcopy(state)
        # 2026-12-09 사용자 PDF '레드향으로 셀러드를 만들는 방법': 흔한 오타는 요리 이름 찾기 전에 고친다
        text = _TYPO.sub(lambda m: _TYPO_FIX[m.group(0)], (text or "").strip())
        # 2026-12-22: '명란젓찌개 레시피 알려줘. 재료 준비부터' — 어디서부터 알려 달라는 말이지 요리 이름이 아니다
        if "레시피" in text or "만드는" in text:
            text = re.sub(r"(?<=[.,!\s])(?:재료\s*)?(?:준비|손질)\s*부터(?:\s*(?:알려\s*줘|해\s*줘))?\s*[.!]*$", "", text).strip()
        # 2026-12-15 GPT 검토: '없어요'는 보유 상태, 상품 찾기는 행동 요청 — 구매 탐색 의도를 따로 기억한다.
        #   장보기·상품·구매를 말했으면 켜고, '아직 상품은 찾지 마'면 끈다. '○○ 없어요'는 의도가 켜져 있을 때만 상품까지
        if text and not answers and (said := shop_intent_of(text)) is not None:
            state["shop_intent"] = said

        if answers and "recipe" in answers:
            return self._answer_recipe_choice(answers["recipe"], state, db, recipe_sid)

        entry = self.resolver.get(state.get("recipe_id"))

        # 2026-10-30: compare the found recipe posts / an AI-suggested recipe (chips after a search)
        pending = state.get("pending") or {}
        if text and pending.get("type") == "ai_recipe_detail" and self.ai_recipes is not None \
                and not COMPARE_RE.match(text) and not parsing.is_recipe_request(text) \
                and not parsing.is_product_request(text) and not _SHOPPING_WORDS.search(text):
            return self._ai_recipe(pending["dish"], state, db, recipe_sid, detail=text)
        # 2026-12-07 GPT 검토: 생딸기를 떡으로 감싸는 인절미 이야기 뒤 '딸기 인절미 만드는 법' 에 딸기잼 반죽 인절미가 나왔다 —
        # 대화에서 정한 형태(생딸기=속재료, 찹쌀 반죽=겉피, 잼은 선택)와 맛 선호를 붙여 따로(생딸기 인절미) 만든다
        wrap = state.get("wrap_dish") or {}
        flat = re.sub(r"\s+", "", text or "")
        if text and wrap and self.ai_recipes is not None and parsing.is_recipe_request(text) \
                and wrap.get("food", "") in flat and wrap.get("use", "") in flat and "잼만" not in flat:
            food, use = wrap["food"], wrap["use"]
            dish = f"생{food} {use}"
            detail = (f"생{food}를 통째로 찹쌀 반죽으로 감싼 디저트예요. 생{food}는 속재료, 찹쌀 반죽은 겉피"
                      + (", 겉에 콩고물을 묻혀요" if use == "인절미" else "") + f". {food}잼은 넣는다면 재료 이름에 '(선택)'을 붙여 선택 재료로만 적어 주세요."
                      + (f" {wrap['taste']}." if wrap.get("taste") else ""))
            turn = self._ai_recipe(dish, state, db, recipe_sid, detail=detail)
            said = f"앞서 말씀하신, **생{food}를 떡으로 감싼 {use}**로 안내할게요." + \
                (f" 맛 선호({wrap['taste']})도 반영했어요." if wrap.get("taste") else "") + f" {food}잼은 선택 재료로만 적어요."
            turn.blocks.insert(0, B.text(said))
            return turn
        # 2026-12-07 GPT 검토: 확인 답('딸기를 감싼 떡 디저트에요')을 보낸 뒤 화면이 시간 초과로 끊기고 같은 답을 다시 보내면,
        # 서버는 이미 만들어 저장한 상태(pending 없음)라 다른 길로 갔다 — 같은 답이면 그 요리로 다시 이어 간다
        last = state.get("ai_detail_answer") or {}
        if text and not pending and last.get("dish") and re.sub(r"\s+", "", text) == re.sub(r"\s+", "", last.get("detail") or "") \
                and self.ai_recipes is not None:
            return self._ai_recipe(last["dish"], state, db, recipe_sid, detail=text)
        if text and self._claude_first():
            m = RECOMMENDED_RE.match(text)
            if m:
                return self._recommended_recipe(m.group(1).strip(), None, state, db, recipe_sid)
        if text:
            m = OTHER_RECIPES_RE.match(text)
            if m:
                return self._other_recipes(m.group(1).strip(), state)
            if pending.get("type") == "other_recipes" and YES_RE.match(text):
                return self._other_recipes(pending["dish"], state)
            # 2026-12-11 GPT 검토 4절: 보여 준 외부 레시피 목록에서 출처만 바꾸기('네이버 말고 유튜브로') · 빼기('해산물 없는 걸로')
            if (state.get("discover") or {}).get("dish") and \
                    (((state.get("turns") or [{}])[-1] or {}).get("stage") == "recipe_other"):
                ref = external_refine(text)
                if ref is not None:
                    return self._other_recipes(state["discover"]["dish"], state, refine=ref)
            m = PUBLIC_VIEW_RE.match(text)
            if m:
                return self._public_view(m.group(1).strip(), state, db, recipe_sid, kind=m.group("kind"))
            m = COMPARE_RE.match(text)
            if m and self.discovery is not None:
                return self._compare_candidates(m.group(1).strip(), state)
            m = AI_RECIPE_RE.match(text)
            if m and self.ai_recipes is not None:
                return self._ai_recipe(m.group(1).strip(), state, db, recipe_sid)

        # 2026-12-09 사용자 PDF·GPT 검토('수제비 반죽 만드는 법'): 좁은 질문에 감자수제비 전체 레시피·장보기 카드를 다시
        #   만들었다 — 반죽(재료·물 조절·휴지·성형)만 답한다. 앞서 연 레시피의 반죽 배합이 있으면 그 배합으로
        from app.services.recipe_chat import dough_guide

        if text and (d_dish := dough_guide.asks(text)):
            state.update(mode="recipe", pending=None)
            other = "칼국수" if d_dish == "수제비" else "수제비"
            return RecipeTurn([B.text(dough_guide.answer(d_dish, entry)),
                               B.chips([f"{d_dish} 만드는 법", f"{other} 반죽 만드는 법"])], state, "recipe_dough")
        if text and dough_guide.asks_difference(text):
            state.update(mode="recipe", pending=None)
            return RecipeTurn([B.text(dough_guide.difference()),
                               B.chips(["수제비 반죽 만드는 법", "칼국수 반죽 만드는 법"])], state, "recipe_dough")
        # 2026-11-06: "굴로 굴전이랑 굴국밥 하려면 몇 kg 사야 해?" — the recipes' amounts and the products, together
        if text and not discover_mod.find_url(text):
            from app.services.recipe_chat import dish_shopping as dish_mod

            asked = dish_mod.parse(text)
            again = state.get("dish_purchase") if re.search(r"\d{1,2}\s*인분씩", text) and not asked else None
            if asked or again:
                return self._dish_purchase(asked or dict(again, servings=int(re.search(r"(\d{1,2})\s*인분씩", text)
                                                                                .group(1))), state)
        # 2026-11-12: "김장용생새우로 4인분 저녁 메뉴 만들려면 뭐 사야 해?" — 요리 이름 없이 재료·인분·끼니만 말한 질문.
        # 열린 레시피보다 먼저 본다 (직전 레시피의 '4인분' 질문으로 읽혀 "원문에 기준 인분이 없어요"로 끝났다)
        if text and not discover_mod.find_url(text):
            from app.services.recipe_chat import menu_plan as menu_mod

            plan = menu_mod.parse(text)
            if plan:
                return self._menu_plan(plan, state, text)
        # 2026-11-01: the answer to the consultation's one question ('샌드위치 속이에요') continues it
        if text and pending.get("type") == "consult_followup" and self.consultant is not None \
                and not parsing.is_recipe_request(text) and not parsing.is_product_request(text) \
                and not discover_mod.find_url(text):
            return self._consult(text, state, answer_to=pending.get("question"))
        # 2026-11-01: "참치 샐러드 식감을 살리는 재료를 조사해 주세요" — a consultation, not a product search
        if self.consultant is not None and text and not discover_mod.find_url(text) \
                and not discover_mod.is_trend_request(text):
            from app.services.recipe_chat import consult as consult_mod

            if consult_mod.is_consult(text, recipe_open=entry is not None):
                return self._consult(text, state)

        # 2026-10-30: a link ("이 영상 요리 만들어 보고 싶어요 https://…") and a trend request come first
        if self.discovery is not None and text:
            url = discover_mod.find_url(text)
            if url:
                return self._discover_link(url, state)
            if discover_mod.is_trend_request(text) and self.resolver.find(text).kind != "card":
                subject = discover_mod.trend_subject(text)
                if subject:
                    return self._popular_dish(subject, state, recipe_sid, db)
                return self._discover_trend(state)

        # 2026-11-12: 문장 뜻은 LLM 이 먼저 읽는다 (규칙이 레시피로 봤거나 조리 단서가 있을 때만 — 상품 문장은 묻지 않음)
        from app.services.recipe_chat import intent as intent_mod

        intent = None
        if text and self._claude_first() and getattr(self, "intent_reader", None) is not None and (
                parsing.is_recipe_request(text) or force_recipe or intent_mod.CUE_RE.search(text)):
            intent = intent_mod.read(self.intent_reader, text)
        llm_recipe = bool(intent and intent["wants_recipe"] and intent["dish"])

        # an explicit recipe request ("…만드는 법", "…요리방법") always wins
        if parsing.is_recipe_request(text) or force_recipe or llm_recipe:
            finding = self.resolver.find(dish_sentence(text))
            serv = servings_mod.interpret(text, count=servings_mod.unit(entry.meta) != "인분") if entry else None
            if serv and serv["kind"] == "question" and not (
                    finding.kind == "card" and finding.recipe.recipe_id != entry.recipe_id
                    and finding.recipe.title.replace(" ", "") in text.replace(" ", "")):
                # "지금 있는 재료로 1인분 만들 수 있을까요?" — about the current recipe, not a new dish
                # (only a dish named in full in the message switches recipes here)
                return self._servings_question(entry, serv, text, state, recipe_sid, db)
            # 2026-11-12: 추천 레시피(Claude 작성 · GPT 검토)가 먼저, 공공 레시피는 아래 참고로만
            dish = ((intent or {}).get("dish") or self._dish_from(text)) if self._claude_first() else None
            # 2026-12-10 사용자 PDF(블루베리 샐러드 → '샐러드'만 남아 생굴 샐러드를 물었다): 종류만 남으면 고객이 말한 기준 재료를
            #   붙이고, 그래도 종류뿐이면 AI에 묻지 않고 재료를 여쭙는다
            from app.services.recipe_chat import dish_ideas

            dish = dish_ideas.with_anchor(dish, text)
            if dish and dish_ideas.is_bare(dish):
                state.update(mode="recipe", pending=None)
                return RecipeTurn([B.text(f"어떤 재료로 만든 **{dish}**를 원하세요? 재료를 알려 주시면 조합을 먼저 보여 드릴게요."),
                                   B.chips([f"블루베리 활용한 {dish} 소개해 줘", f"닭가슴살 {dish} 만드는 법"])], state, "recipe_which_dish")
            named = (intent or {}).get("named_after")
            if dish and named and self.discovery is not None:
                # 2026-11-16 '최강록 라면 레시피' → 기본 라면이 나왔다. 사람·가게 이름이 붙은 레시피는 그대로 옮기지 않고 원문을 보여 준다
                base = (intent or {}).get("base_dish") or re.sub(re.escape(named), "", dish).strip() or dish
                return self._other_recipes(
                    dish, state, base=base, require=named,
                    lead=(f"**{dish}**{_topic(dish)[len(dish):]} {named} 님의 레시피라 그대로 옮기지 않아요. 원문(유튜브·블로그)을 보여 드릴게요 — "
                          f"재료·분량은 원문에서 확인해 주세요. 우리 **{base}** 추천 레시피는 아래 칩으로 볼 수 있어요."))
            if dish:
                # 2026-11-23: 고기 종류가 갈리는 요리('백숙' → 닭백숙/오리백숙)는 레시피를 만들기 전에 먼저 묻는다
                from app.services.recipe_chat import shop_first

                amb = shop_first.ambiguous(dish, text)
                if amb:
                    key, options = amb
                    state.update(mode="recipe", pending=None)
                    ask = RecipeTurn([B.text(f"어떤 **{key}**{shop_first.ro(key)} 할까요? 고르시면 그 재료로 레시피와 장보기를 정리해 드려요."),
                                      B.chips(shop_first.option_texts(text, key, options))], state, "recipe_which_dish")
                    # 2026-11-23 사용자 확인: 짚은 재료(능이버섯)는 어느 쪽을 골라도 필요하니 묻는 자리에서 상품을 먼저 보여 준다
                    # 2026-11-23 사용자 확인: 닭·오리 상품도 나란히 — 고르기 전에 비교해 볼 수 있게
                    named_ing = shop_first.named_ingredient(text)
                    if shop_first.is_shopping_question(text):
                        picks = shop_first.option_products(options)
                        meats = "·".join(w for _, w, _ in picks)
                        ask.blocks.append(B.text(
                            (f"**{named_ing}**{shop_first.eun(named_ing)} 어느 쪽이든 들어가요. {named_ing} 상품과 " if named_ing else "")
                            + f"{key}용 **{meats}** 상품을 함께 보여 드려요. 상품을 보고 골라도 돼요."))
                        ask.shopping = ([named_ing] if named_ing else []) + [q for q, _, _ in picks]
                        ask.shopping_must = {q: rx for q, _, rx in picks}
                    return ask
                # 2026-11-23: '능이버섯으로 닭백숙' → '능이버섯 닭백숙' 레시피 (짚은 재료가 재료 목록·사진에 들어가게)
                dish = shop_first.dish_with(dish, shop_first.named_ingredient(text))
                turn = self._recommended_recipe(dish, finding, state, db, recipe_sid)
                if (intent or {}).get("asks_amount") or AMOUNT_Q_RE.search(text):
                    turn = self._with_amount_answer(turn)
                wants = intent["wants_products"] if intent else bool(WANTS_PRODUCTS_RE.search(text))
                shopping_q = shop_first.is_shopping_question(text)
                # 2026-12-19 시험 PDF 10: '오늘은 안 살래'·'그만 찾아줘' 뒤 '무국 재료는 정리해 줘'에 상품 13개(대파 10kg 포함)를 붙였다 —
                #   보류 중이거나 '상품 말고·재료만'이면 상품을 붙이지 않고 재료부터 보인다 (손님이 상품을 다시 찾으라고 하면 풀린다)
                from app.services.chat import shop_hold

                no_shop = bool(shop_hold.NO_SHOP.search(text or "") or re.search(r"재료\S*\s*(?:는|만)?\s*정리", text or "")
                               or ((state.get("buy_conds") or {}).get("shop_hold") and not shop_hold.ASK_SHOP.search(text or "")))
                if no_shop and (wants or shopping_q):
                    for blk in turn.blocks:
                        if blk.get("type") == "recipe_card":
                            blk["data"]["layout"] = "shopping"
                    turn.blocks.append(B.text("**상품은 찾지 않았어요** — 재료부터 정리했어요. 상품이 필요해지면 "
                                              "'없는 재료만 상품 찾아줘'라고 말씀해 주세요."))
                    return turn
                if wants or shopping_q:
                    # 손님이 '○○으로'라고 짚은 재료(능이버섯)를 상품 맨 앞에 — 말한 상품 검색어가 있으면 그것이 먼저
                    query = (intent or {}).get("product_query") or shop_first.named_ingredient(text) or (
                        m.group(1) if (m := _SAUCE_ASK.search(text)) else None)
                    turn = self._with_ingredient_products(turn, query)
                if shopping_q:
                    # 2026-11-23 (지인 의견·사용자 채택): 장보기 질문이면 재료 먼저 · 만드는 순서는 접어 둔다
                    for blk in turn.blocks:
                        if blk.get("type") == "recipe_card":
                            blk["data"]["layout"] = "shopping"
                return turn
            if self.discovery is not None:
                found = self._discovered_name(text, state)
                if found:
                    same, related = self._catalog_relation(found)
                    if not same:
                        # found by search, no public recipe of the same name: never open a look-alike as if it were it
                        return self._discover_dish(text, [found], state, related=related)
                    # same name → the normal recipe flow below (card, or which kind for 갈비구이)
            if finding.kind == "card":
                return self._show_recipe(finding.recipe, state, finding.alternatives, db, recipe_sid)
            if finding.kind == "choose":
                return self._ask_which_recipe(finding.alternatives, finding.words, state, finding)
            if entry and parsing.is_cooking_question(text, []):
                return self._question(entry, text, state)
            if self.discovery is not None:
                return self._discover_dish(text, finding.words, state)
            return self._unavailable(text, state)

        if entry is None:
            # no recipe selected: a stock sentence still belongs here
            if parsing.amounts(text) and parsing.says_have(re.sub(r"찾고\s*있\S*", " ", text)) and not (state.get("dish_ctx") or {}).get("dish"):
                # 2026-12-13: 준비 중인 요리(dish_ctx)가 있으면 그 요리 재료 기록이 받는다 — '어떤 요리에 쓸 재료인가요?'로 되묻지 않음
                state["mode"] = "recipe"
                return RecipeTurn([B.text("어떤 요리에 쓸 재료인가요? 먼저 만들 요리를 알려 주시면 보유량을 그 레시피에 맞춰 기록할게요."),
                                   B.chips(["크림파스타 만드는 법"])], state, "recipe_needed")
            return None

        # 2026-11-01 (customer check): "카다이프 보유량 얼마로 기록돼 있어요?" — the stored amount first, the requirement apart
        if parsing.is_stock_query(text) and "인분" not in text:
            return self._stock_query(entry, text, state, recipe_sid, db)
        weight = WEIGHT_SCALE_RE.match(text)
        if weight:
            turn = self._weight_scale(entry, weight, state)
            if turn is not None:
                return turn
        basis = CUP_BASIS_RE.search(text)
        if basis and entry.has_cups():
            return self._cup_basis(entry, basis.group(1), state, db, recipe_sid)
        found = servings_mod.interpret(text, count=servings_mod.unit(entry.meta) != "인분")
        if found is not None:
            if found["kind"] == "unclear" and self.servings_interpreter is not None and found.get("mentioned"):
                try:
                    found = servings_mod.validated(self.servings_interpreter(text), found) or found
                except Exception:  # noqa: BLE001 — unclear stays unclear: we ask
                    pass
            if found["kind"] == "change":
                return self._servings(entry, found["target"], state)
            if found["kind"] == "question":
                return self._servings_question(entry, found, text, state, recipe_sid, db)
            return self._servings_unclear(entry, found, state)

        materials = entry.materials()
        named = parsing.mentioned_materials(text, materials)
        # 재료 이름 속 낱말('삶은 문어'의 '삶')을 질문·조리 낱말로 읽지 않는다 — 이름을 지운 문장으로 판단
        qtext = parsing.without_materials(text, materials)

        if parsing.is_shortage_products_request(text):
            return self._shortage_products(entry, state, recipe_sid, db)
        # 2026-11-01: '버터 50g 있어요' with two butters in the recipe → ask which one (never a guess)
        amb = parsing.ambiguous_materials(text, materials) if not named else None
        if amb and (parsing.stock_amounts(text) or parsing.judgement(text) or parsing.is_product_request(text)):
            return self._which_material(entry, text, amb, state)
        # 2026-12-28 사용자 PDF: '전복 내장만 따로 파나요?'에 레시피에서 내장이 나온 줄만 되풀이했다 — 살 수 있는지 묻는 말이다
        from app.services.recipe_chat import whole_food

        if whole_food.sells(text):
            names = [m["name"] for m in materials]
            if part := whole_food.asked_part(text, names):
                whole, what = part
                amount = next((self._need(entry, m, state)["amount"] for m in materials if m["name"] == whole), None)
                state["mode"] = "recipe"
                q = f"{whole_food._whole(whole)} {what}"
                return RecipeTurn([B.text(whole_food.part_md(whole, what, amount))], state, "recipe_products", shopping=[q],
                                  shopping_must={q: what})
            if named:
                return self._products_for(named, state, entry)
        if named and (parsing.is_product_request(text) or _RECOMMEND.search(text)) and not parsing.is_question(qtext):
            # 2026-12-14 GPT 검토: 레시피 재료를 '추천해 줘'(준비 재료 카드의 [상품 보기]도 같은 말)는 상품 찾기다
            return self._products_for(named, state, entry)
        if parsing.is_pack_ratio(text):
            return self._pack_ratio(text, named, state)
        # 2026-10-30: cups / spoons are recorded as said too (no re-entry in g·mL; only the comparison waits)
        found = parsing.stock_amounts(text)
        if found and (named or parsing.is_correction(text)) and not parsing.is_question(qtext):
            return self._stock(entry, text, named, found, state, recipe_sid, db)
        judgement = parsing.judgement(text)
        if named and judgement and not parsing.is_question(qtext):
            return self._judgement(entry, named[0], judgement, state, recipe_sid, db)
        if parsing.is_cooking_question(qtext, named):
            return self._question(entry, text, state)
        finding = self.resolver.find(text)
        if finding.kind == "card":
            return self._show_recipe(finding.recipe, state, finding.alternatives, db, recipe_sid)
        if named and parsing.says_have(text) and _bare_have(text, named[0]["name"]):
            # 2026-12-12 GPT 검토: '부침가루 있어요'(양 없이)는 '집에 있음 · 양 미확인'으로 기록한다 — 충분으로 보지 않는다
            return self._judgement(entry, named[0], "have", state, recipe_sid, db)
        if named and parsing.says_have(text):
            if self.stock_interpreter:
                return self._stock_llm(entry, text, state, recipe_sid, db)
            # 2026-10-30: no interpreter (no key / turned off) — stay in the recipe, never fall into shopping
            name = named[0]["name"]
            return RecipeTurn([B.notice(f"**{name}** 남은 양을 숫자로 알려 주시면 기록할게요. 예: **{name} {_unit_hint(entry, name)} 있어요**. "
                                        "보유량은 바꾸지 않았어요.")], state, "recipe_stock_unclear")
        return None

    def not_understood(self, state: dict, text: str = "") -> RecipeTurn:
        """A recipe is open and the sentence was not understood — stay here; products only on request (2026-11-01:
        '20개 분량으로 바꿔줘' fell into a product search and showed detergent and padded jackets).
        A bare food name ('참치 샌드위치') is a new wish: ask whether to cook it or see products."""
        name = (text or "").strip()
        if _FOOD_NAME_ONLY.fullmatch(name) and not _PREDICATE_END.search(name):
            return RecipeTurn([B.text(f"**{name}** — 만드는 법을 볼까요, 상품을 볼까요?"),
                               B.chips([f"{name} 만드는 법", f"{name} 상품 추천"])],
                              deepcopy(state), "recipe_dish_or_product")
        entry = self.resolver.get(state.get("recipe_id"))
        word = servings_mod.unit(entry.meta) if entry is not None else "인분"
        example = "20개 분량으로 바꿔 줘" if word != "인분" else "3인분으로 바꿔 줘"
        last = ((state.get("turns") or [{}])[-1] or {}).get("stage")
        if last == "recipe_unclear":
            # 2026-12-11 사용자 PDF: 같은 안내를 세 번 되풀이 — 두 번째부터는 짧게, 할 수 있는 일을 버튼으로
            title = ((state.get("dish_ctx") or {}).get("dish")) or "이 요리"
            return RecipeTurn([B.text(f"이번 말도 정확히 알아듣지 못했어요. 상품은 찾지 않았어요. {title} 기준으로 아래에서 고르시거나, "
                                      "'실파 없어요'·'처음부터 눅눅해요'처럼 말씀해 주세요."),
                               B.chips(["지금 조건 정리해 줘", f"{title} 바삭하게 굽는 팁" if "전" in title else f"{title} 조리 팁",
                                        "부족한 재료 상품 보기"])],
                              deepcopy(state), "recipe_unclear")
        return RecipeTurn([B.text("레시피와 관련해 무엇을 원하시는지 잘 모르겠어요. 상품은 찾지 않았어요. "
                                  "인분(분량) 변경, 남은 양 기록(예: 버터 50g 있어요), 부족한 재료 표시를 도와드릴 수 있어요."),
                           B.chips([example, "부족한 재료 상품 보기"])],
                          deepcopy(state), "recipe_unclear")

    # ── recipe selection / guide ──────────────────────────
    def _ask_which_recipe(self, alternatives, words, state, finding=None):
        state.update(mode="recipe", pending={"type": "choose_recipe", "words": words,
                                              "options": [list(a) for a in alternatives or []]})
        # the dish kind is the last word ('된장으로 끓이는 찌개' → '찌개'); other words only narrowed the search
        # 2026-11-04: 서술어·대명사('보관해'·'알려줘'·'거')는 요리 이름이 아니다 ('어떤 보관해 요리를 만들까요?')
        names = [w for w in (words or []) if not _NOT_DISH_WORD.search(w)]
        what = names[-1] if names else "요리"
        if what != "요리" and not _DISH_KIND.search(what):        # '계란 요리 레시피' → the last word is an ingredient: '계란 요리'
            what = f"{what} 요리"
        core = (finding.core if finding else None) or []
        others = (finding.others if finding else None) or []
        if core:
            # 2026-10-30: the customer's core condition names the candidates ('고기 구이'); other kinds stand apart
            what = f"{core[0]} {what}" if core[0] not in what else what
        other_blocks = []
        if others:
            kind = finding.others_kind
            dish = words[-1] if words and _DISH_KIND.search(words[-1]) else "요리"
            label = f"{kind} {dish}"
            titles_o = ", ".join(t for _rid, t in others)
            text_o = (f"참고로 {advice._josa(label, ('은', '는'))} 따로 있어요: {titles_o}" if alternatives else
                      f"{what} 원문 레시피는 아직 없어요. {advice._josa(label, ('은', '는'))} 있어요: {titles_o}")
            other_blocks = [B.text(text_o), B.chips([f"{t} 만드는 법" for _rid, t in others])]
        if not alternatives:
            state["pending"] = None
            return RecipeTurn(other_blocks, state, "recipe_clarify")
        options = [self._recipe_option(rid, title) for rid, title in alternatives]
        options.append({"label": "다른 " + what, "value": "other"})
        titles = ", ".join(o["label"] for o in options[:-1])
        if finding is not None and finding.variants:
            # 2026-10-30: '갈비구이' → LA갈비·돼지갈비·등갈비 … are different recipes; ask before showing one
            lead = (f"{advice._josa(what, ('은', '는'))} 주재료(고기 종류·부위)에 따라 양념과 조리법이 달라요. "
                    f"어떤 {advice._josa(what, ('을', '를'))} 만들까요?")
        else:
            lead = (f"어떤 {advice._josa(what, ('을', '를'))} 만들까요? 지금 원문 레시피가 확보된 "
                    f"{advice._josa(what, ('은', '는'))} **{titles}**{_copula(titles)}.")
        return RecipeTurn([
            B.text(lead),
            B.clarify("recipe", f"어떤 {what}인가요?", options, why="확보된 원문 레시피로만 조리법을 안내해요.",
                      submit="이 레시피 보기", layout="cards"),
            *other_blocks,
        ], state, "recipe_clarify")

    def _recipe_option(self, rid, title) -> dict:
        """One choice row: name, one line from the source summary, servings · time, the source photo if any."""
        label = re.sub(r"L\.+A", "LA", title)
        option = {"label": label, "value": rid, "hint": "원문 레시피 있음"}
        recipe = self.resolver.get(rid)
        if recipe is None:
            return option
        raw = self.resolver.catalog().get(rid) or {}
        summary = recipe.summary or raw.get("summary") or ""      # foodsafety keeps it only in the raw record
        line = next((x.strip() for x in re.split(r"[.!?~\n•]+", summary) if len(x.strip()) >= 6), "")
        if len(line) > 40:
            line = line[:39].rstrip() + "…"
        meta = [m for m in recipe.meta if re.search(r"인분|\d+\s*분|시간", m)][:2] or \
            [m for m in [raw.get("method")] if m]
        option.update(desc=line or None, meta=" · ".join(meta) or None, image=recipe.image or None)
        return option

    def _answer_recipe_choice(self, value, state, db=None, recipe_sid=None):
        entry = self.resolver.get(value)
        state["pending"] = None
        if entry:
            return self._show_recipe(entry, state, [], db, recipe_sid)
        state["mode"] = "recipe"
        return RecipeTurn([
            B.text("다른 메뉴는 아직 원문 레시피를 확보하지 못했어요. 근거 없는 조리법을 만들어 안내하지 않을게요."),
            B.chips(["크림파스타 만드는 법"]),
        ], state, "recipe_unavailable")

    # ── discovery (2026-10-30): trend · new dish · link ──────────────────────────────
    def _remember_discovery(self, state, kind, record):
        """What was searched and found, kept with the session (results only — never acted on)."""
        state["discover"] = {"kind": kind, "searched_at": record.get("searched_at"), "status": record.get("status"),
                             "dish": record.get("dish"), "full_name": record.get("full_name"),
                             "query": record.get("query") or record.get("queries"),
                             "results": [{k: x.get(k) for k in ("name", "title", "link", "date", "source", "kind", "thumb", "similar", "match")}
                                         for x in (record.get("dishes") or []) + (record.get("mentions") or [])
                                         + (record.get("candidates") or [])][:10]}
        log.info("discover %s %s: %s", kind, record.get("status"), state["discover"]["query"])

    def _search_failed(self, state, stage, what):
        state["mode"] = "recipe"
        return RecipeTurn([B.notice(f"지금 외부 검색(네이버)이 응답하지 않아 {what}을 찾지 못했어요. 검색 결과 없이 답하지 않을게요. "
                                    "잠시 후 다시 물어봐 주세요.", "warn")], state, stage)

    def _same_word(self, title: str) -> str:
        """같은 이름의 레시피가 공공 레시피인가 — 직접 정리한 것뿐이면 '참고 레시피'."""
        f = self.resolver.find(title)
        recs = ([f.recipe] if f.recipe else []) + [self.resolver.get(rid) for rid, _t in f.alternatives]
        same = [r for r in recs if r is not None and r.title == title]
        return "참고 레시피" if same and all(ref_word(r) == "참고 레시피" for r in same) else "공공 레시피"

    def _catalog_relation(self, name: str) -> tuple[str | None, list[str]]:
        """(same-dish title, related titles).  Same dish = the public recipe has exactly this name;
        anything else the search finds is only 'related' (it may be another dish) — never linked as the same."""
        flat_name = re.sub(r"\s+", "", name)
        finding = self.resolver.find(name)
        titles = ([finding.recipe.title] if finding.kind == "card" and finding.recipe else []) + \
            [t.removesuffix(" (공공 레시피)") for _rid, t in finding.alternatives]
        if not titles and hasattr(self.resolver, "related"):
            titles = [t for _rid, t in self.resolver.related(name)]     # 2026-11-01: other kinds, shown apart
        same = next((t for t in titles if re.sub(r"\s+", "", t) == flat_name), None)
        related = [t for t in dict.fromkeys(titles) if t != same][:2]
        return same, related

    def _popular_dish(self, subject, state, recipe_sid, db):
        """2026-11-11: '인기 샌드위치 레시피' — 그 요리의 레시피로 답하고, 인기 순위는 재지 않았다고 말한다.
        2026-11-16: '최신 유행 라면 레시피'에 기본 라면 레시피가 나왔다 — 검색이 되면 요즘 화제가 된 글·영상을 먼저 보여 준다."""
        subject = re.sub(r"(?:^|\s)(?:최신|최근|요즘|요새|요즘에|핫한|화제의?|대세)(?=\s|$)", " ", subject).strip() or subject
        if self.discovery is not None:
            turn = self._other_recipes(
                subject, state, trend=True, base=subject,
                lead=(f"요즘 화제가 된 **{subject}** 레시피 글·영상이에요(최근 것부터, 제목 기준). 어느 것이 더 인기인지는 재지 않았어요. "
                      "재료·분량은 원문에서 확인해 주세요."))
            if turn.stage == "recipe_other" and any(b.get("type") == "clarify_form" for b in turn.blocks):
                return turn
        turn = self._handle(f"{subject} 레시피", None, state, recipe_sid, db, force_recipe=True)
        if turn is not None:
            turn.blocks = [B.notice(f"'{subject}' 레시피를 보여 드려요. 어느 레시피가 더 인기 있는지는 따로 재지 않았어요. "
                                    "요즘 유행하는 요리 전체가 궁금하면 '요즘 유행하는 요리 알려줘'라고 물어봐 주세요.")] + list(turn.blocks)
        return turn

    def _discover_trend(self, state):
        state.update(mode="recipe", pending=None)
        r = self.discovery.trend()
        self._remember_discovery(state, "trend", r)
        if r["status"] == "unavailable":
            return RecipeTurn([B.notice("외부 검색이 연결되지 않아 요즘 유행하는 요리를 찾지 못했어요.")], state, "recipe_trend")
        if r["status"] == "search_failed":
            return self._search_failed(state, "recipe_trend", "요즘 유행하는 요리")
        if r["status"] == "no_interpreter":
            return RecipeTurn([B.notice(f"검색은 했지만({r['searched_at']}) 요리 이름을 정리하는 AI 기능이 꺼져 있어 "
                                        "후보를 보여 드리지 못했어요.")], state, "recipe_trend")
        if r["status"] == "interpret_failed":
            return RecipeTurn([B.notice(f"기사 {r.get('hits', 0)}건을 찾았지만 요리 이름을 정리하는 AI가 응답하지 않아 목록을 만들지 "
                                        "못했어요. 잠시 후 다시 물어봐 주세요.", "warn")], state, "recipe_trend")
        if r["status"] == "no_results":
            return RecipeTurn([B.text(f"최근 기사·블로그에서 요리 이름을 찾지 못했어요. (네이버 뉴스·블로그 검색 · {r['searched_at']})")],
                              state, "recipe_trend")
        lines, chips = [], []
        if not r["dishes"] and not r["mentions"]:
            lines.append("최근 기사에서 요리라고 확인할 수 있는 이름을 찾지 못했어요.")
        if r["dishes"]:
            lines.append(f"최근 기사 제목에서 **유행·인기를 언급한 요리** {len(r['dishes'])}개예요. "
                         "기사가 유행을 언급했다는 근거일 뿐, 관심이 실제로 늘었는지는 확인하지 않았어요.")
        for d in r["dishes"]:
            src = d["latest"]
            when = f" {src['date'][5:].replace('-', '/')}" if src.get("date") else ""
            same, related = self._catalog_relation(d["name"])
            link = (f" · {self._same_word(same)} 있음" if same else
                    f" · 관련 공공 레시피: {', '.join(related)}(다른 요리예요)" if related else "")
            words = "·".join(f"'{w}'" for w in d["trend_words"][:2])
            where = "영상" if src.get("kind") == "video" else "기사"
            by = d.get("by_kind") or {}
            count = (f"관련 기사 {d['posts']}건" if set(by) <= {"news"} else
                     " · ".join(f"관련 {KIND_LABEL.get(k, k)} {n}건" for k, n in by.items()))
            lines.append(f"- **{d['name']}** — {where} 제목 속 {words} · {count} · "
                         f"[{src['source']}{when}]({src['link']}){link}{signal_text(d.get('signals'))}")
            d["catalog"] = {"same": same, "related": related}
            chips.append(f"{d['name']} 만드는 법")
        if r.get("unclear"):
            lines.append("요리 이름인지 확인이 필요한 이름(요리 목록에서 뺐어요): " + ", ".join(d["name"] for d in r["unclear"]))
        if r["mentions"]:
            names = ", ".join(d["name"] for d in r["mentions"])
            lines.append(f"{'그 밖에 ' if r['dishes'] else ''}기사에 이름만 나온 요리(유행 근거 아님): {names}")
            for d in r["mentions"]:
                d["catalog"] = dict(zip(("same", "related"), self._catalog_relation(d["name"])))
        used = "네이버 뉴스" + (" · 유튜브" if getattr(self.discovery, "video", None) is not None else "")
        lines.append(f"{used} 검색 · {r['searched_at']} 기준 · 같은 기사의 재게시는 묶었지만, "
                     "서로 독립된 출처인지는 확인하지 않았어요.")
        if any(d.get("signals") for d in r["dishes"]):
            lines.append(SIGNAL_NOTE)
        text = B.text("\n".join(lines))
        text["data"]["trace"] = {**r["trace"], "dishes": r["dishes"], "mentions": r["mentions"],
                                 "unclear": r.get("unclear")}   # dev mode only
        return RecipeTurn([text, B.chips(chips[:4])] if chips else [text], state, "recipe_trend")

    # ── found posts compared by what the search API shows (titles) · AI-suggested recipe ──
    def _compare_candidates(self, dish, state):
        state.update(mode="recipe", pending=None)
        record = state.get("discover") or {}
        posts = [x for x in record.get("results") or [] if x.get("title") and x.get("link")]
        if record.get("kind") != "dish" or not posts:
            return RecipeTurn([B.text(f"비교할 **{dish}** 레시피 후보가 없어요. 먼저 '{dish} 만드는 법'으로 찾아 주세요.")],
                              state, "recipe_compare")
        lines = [f"**{dish} 레시피 제목·출처 비교** — 블로그 **제목·게시일만** 비교했어요. 본문(재료·분량·방법)은 이용 조건을 "
                 "확인하지 못해 가져오지 않았어요."]
        for n, p in enumerate(posts, 1):
            feats = title_features(p["title"])
            when = f" · {p['date'][5:].replace('-', '/')}" if p.get("date") else ""
            label = "" if p.get("kind") in (None, "blog") else KIND_LABEL.get(p["kind"], "") + " "
            # 2026-11-13: '**1. 제목**'은 번호로 시작해 굵은 글씨가 안 먹고 별표가 그대로 보였다 — 번호를 굵은 글씨 밖으로
            lines.append(f"- {n}) **[{md_label(p['title'])}]({p['link']})** — {label}{p.get('source') or '블로그'}{when} · "
                         + (f"제목 속 특징: {', '.join(feats)}" if feats else "제목에 특징 표기 없음"))
        lines.append("재료와 분량을 비교하려면 원문을 열어 보시거나, 'AI 제안 레시피로 만들기'로 재료표를 받아 보세요.")
        chips = [f"{dish} AI 제안 레시피로 만들기"] if self.ai_recipes is not None else []
        return RecipeTurn([B.text("\n".join(lines))] + ([B.chips(chips)] if chips else []), state, "recipe_compare")

    def _dish_purchase(self, asked: dict, state: dict) -> RecipeTurn:
        """How much of one ingredient to buy for one or more dishes, with the products (pack_fit compares sizes)."""
        from decimal import Decimal

        from app.services.recipe_chat import dish_shopping as dish_mod
        from app.services.recipe_chat.catalog_store import requested_kind, same_kind

        ing, dishes = asked["ingredient"], asked["dishes"]
        n = asked.get("servings") or 2
        known = asked.get("per") or {}           # 'N인분씩으로 다시 계산': the same per-serving basis, only multiplied
        state.update(mode="recipe", pending=None)
        rows, missing, refs, public = [], [], {}, {}
        for dish in dishes:
            if dish in known:
                k = known[dish]
                rows.append({"dish": dish, "by": k["by"], "per": Decimal(k["per"]), "unit": k.get("unit", "g"),
                             "note": k.get("note"), "title": k.get("title"), "base": k.get("base"), "ref": k.get("ref"),
                             "src_amount": Decimal(k["src"]) if k.get("src") else None, "basis": k.get("basis")})
                continue
            # 2026-11-12: ① 이미 만든 추천 레시피(Claude) ② AI 추정 ③ 같은 이름 공공 레시피(참고) 순서
            mine = self._stored_ai_recipe(dish)
            got = dish_mod.amount_in(mine, ing, servings_mod.base, parsing.requirement_amount) if mine else None
            if got:
                rows.append({"dish": dish, "by": "claude", "per": got[0] / got[2], "unit": got[1], "src_amount": got[0],
                             "base": got[2], "title": mine.title})
                continue
            found = None
            finding = self.resolver.find(dish)
            pool = ([finding.recipe] if finding.kind == "card" and finding.recipe else []) + \
                [self.resolver.get(rid) for rid, _t in finding.alternatives] + \
                [self.resolver.get(rid) for rid, _t in self.resolver.related(dish, limit=6)]
            kind = requested_kind(dish) or (dish_mod.DISH_END.search(dish).group(1) if dish_mod.DISH_END.search(dish) else None)
            if kind:      # '굴전' → public recipes with 굴 that are a 전 (달래굴파전) — shown as a similar dish
                pool += [self.resolver.get(r["id"]) for r in self.resolver.catalog().search(f"{ing} {kind}", limit=8,
                                                                                             by_kind=False)]
            similar = None
            for rec in [r for r in pool if r is not None]:
                same = re.sub(r"\s+", "", rec.title) == dish
                if not same and not (kind and same_kind(rec.title, kind) and ing in rec.title):
                    continue
                got = dish_mod.amount_in(rec, ing, servings_mod.base, parsing.requirement_amount)
                if got and same:
                    found = {"recipe": rec, "per": got[0] / got[2], "unit": got[1], "src_amount": got[0], "base": got[2]}
                    break
                if got and similar is None:
                    # another dish (달래굴파전 for 굴전) is a reference only — its amount is not this dish's amount
                    similar = f"{ref_word(rec)} {rec.title} {got[2]}인분 {dish_mod.fmt(got[0], got[1])}"
            missing.append(dish)
            if found:
                public[dish] = found
                refs[dish] = f"{ref_word(found['recipe'])} {found['recipe'].title} {found['base']}인분 {dish_mod.fmt(found['src_amount'], found['unit'])}"
            elif similar:
                refs[dish] = f"다른 요리인 {similar}"
        guesses = dish_mod.estimate(getattr(self, "amount_estimator", None), missing, ing, hint=asked.get("hint"))
        for dish, g in (asked.get("fallback_per") or {}).items():
            # 2026-11-12: 메뉴 제안이 함께 준 1인분 양 — 분량 추정이 없을 때만
            if dish in missing and dish not in guesses and g:
                guesses[dish] = {"grams": Decimal(str(g)), "note": "", "basis": asked.get("fallback_basis")}
        for dish in missing:
            g = guesses.get(dish)
            if g:
                rows.append({"dish": dish, "by": "ai", "per": g["grams"], "unit": "g", "note": g["note"],
                             "ref": refs.get(dish), "basis": g.get("basis")})
            elif dish in public:          # 추정도 없을 때만 공공 레시피 분량을 쓴다 (참고라고 밝힌다)
                f = public[dish]
                rows.append({"dish": dish, "by": "same", "per": f["per"], "unit": f["unit"], "src_amount": f["src_amount"],
                             "base": f["base"], "title": f["recipe"].title, "ref": ref_word(f["recipe"])})
            else:
                rows.append({"dish": dish, "by": "none", "ref": refs.get(dish)})
        rows.sort(key=lambda r: dishes.index(r["dish"]))
        state["dish_purchase"] = {"dishes": dishes, "ingredient": ing, "per": {
            r["dish"]: {"by": r["by"], "per": str(r["per"]), "unit": r.get("unit", "g"), "note": r.get("note"),
                        "title": r.get("title"), "base": r.get("base"), "ref": r.get("ref"),
                        "src": str(r["src_amount"]) if r.get("src_amount") is not None else None,
                        "basis": r.get("basis")}
            for r in rows if r["by"] != "none"}}
        lines = [f"**{'·'.join(dishes)}에 쓸 {ing}** — 요리마다 **{n}인분**씩 만들 때 필요한 양이에요."]
        total, unit = Decimal(0), "g"
        for r in rows:
            if r["by"] == "none":
                lines.append(f"- **{r['dish']}**: {ing} 양을 정하지 못했어요."
                             + (f" 참고: {r['ref']}" if r.get("ref") else ""))
                continue
            need = dish_mod.round10(r["per"] * n)
            total += need
            unit = r.get("unit") or "g"
            if r["by"] == "claude":
                why = f"추천 레시피(AI 작성·검토) {r['base']}인분 {dish_mod.fmt(r['src_amount'], unit)} 기준"
            elif r["by"] == "same":
                why = f"참고: {r.get('ref') or '공공 레시피'} '{r['title']}' {r['base']}인분 {dish_mod.fmt(r['src_amount'], unit)} 기준"
            else:
                why = (r.get("basis") or "일반 조리 기준 AI 추정 · 원문 아님") + (f" ({r['note']})" if r.get("note") else "")
                if r.get("ref"):
                    why += f" · 참고: {r['ref']}"
            lines.append(f"- **{r['dish']}**: {ing} **{dish_mod.fmt(need, unit)}** — {why}")
        blocks, shopping, needs = [], [], {}
        if total > 0:
            lines.append(f"**합계 약 {dish_mod.fmt(total, unit)}**" + (f" (레시피 분량은 손질한 {ing} 무게예요. 껍질째 파는 상품은 "
                                                                     "같은 무게라도 먹는 양이 훨씬 적으니 '깐굴·알굴' 표기를 확인하세요)"
                                                                     if ing == "굴" else " (레시피 분량 기준이에요)"))
            shopping = [ing]
            needs = {ing: {"name": ing, "amount": str(total), "unit": unit, "display": dish_mod.fmt(total, unit),
                           "basis": f"{'·'.join(dishes)} 각 {n}인분"}}
            state["dish_purchase"]["need"] = needs[ing]       # p35: '굴 상품 비교'가 같은 필요량으로 견준다
        # 2026-11-12: 레시피는 추천 레시피(Claude 작성 · GPT 검토)가 먼저. 공공 레시피는 있을 때만 참고로 이름을 적는다
        recipe_lines = []
        for r in rows:
            pub = public.get(r["dish"])
            ref = f" · {'참고 공공 레시피' if ref_word(pub['recipe']) == '공공 레시피' else '참고 레시피'} 「{pub['recipe'].title}」" if pub else ""
            if self._claude_first():
                made = "추천 레시피를 볼 수 있어요" if r["by"] == "claude" else "추천 레시피(AI 작성·검토)를 만들어 보여 드려요"
                recipe_lines.append(f"- **{r['dish']}**: '{r['dish']} 만드는 법'에서 {made}{ref}")
            elif pub:
                recipe_lines.append(f"- **{r['dish']}**: '{r['dish']} 만드는 법'에서 {ref_word(pub['recipe'])} 「{pub['recipe'].title}」를 볼 수 있어요")
        if recipe_lines:
            lines.append("**레시피**\n" + "\n".join(recipe_lines))
        if shopping:
            lines.append("상품은 필요량과 포장 용량을 견줘 아래에 정리했어요.")
        blocks.append(B.text("\n".join(lines)))
        chips = [f"{d} 만드는 법" for d in dishes] + [f"{k}인분씩으로 다시 계산" for k in (n * 2,) if n * 2 <= 30]
        blocks.append(B.chips(chips[:4]))
        return RecipeTurn(blocks, state, "recipe_dish_purchase", shopping=shopping, shopping_needs=needs)

    def _menu_ideas(self, plan: dict, state: dict, text: str) -> RecipeTurn | None:
        """메뉴만 물은 말 — 널리 해 먹는 요리를 고르게 한다. 살 것은 하나를 고른 뒤에 (2026-12-28 사용자 PDF)."""
        from app.services.chat.query_norm import ro
        from app.services.recipe_chat import menu_check, menu_plan as menu_mod

        core, label = plan["ingredient"], plan["label"]
        old = state.get("menu_plan") or {}
        shown = list(old.get("shown") or []) if old.get("ingredient") == core and re.search(r"다른|말고|또|더", text) else []
        rows = menu_check.ideas(getattr(self, "menu_ideas", None), core, menu_mod._key(core), getattr(self, "menu_count", None),
                                getattr(self, "menu_reviewer", None), shown, getattr(self, "menu_store", None))
        few = any(d.get("few") for d in rows)      # 2026-12-29: 요리로 잘 해 먹지 않는 재료(레드향·야콘) — 하나라도 보여 주고, 흔하지 않다고 밝힌다
        if len(rows) < (1 if shown or few else 2):
            if not shown:
                return None
            state["menu_plan"] = dict(old, shown=[])
            return RecipeTurn([B.text(f"**{label}**{ro(label)} 흔히 해 먹는 메뉴는 앞에서 보여 드린 것까지예요. 그 가운데 하나를 고르시거나, 만들고 싶은 요리 이름을 말씀해 주세요."),
                               B.chips([f"{d} 만드는 법" for d in shown[-4:]])], state, "recipe_menu_ideas")
        rows = menu_check.varied(rows, menu_check.how_many(text))
        names = [d["dish"] for d in rows]
        state.update(mode="recipe", pending=None, recipe_id=None)
        state["menu_plan"] = {"ingredient": core, "label": label, "meal": None, "dishes": names, "shown": [*shown, *names][-20:],
                              "ingredients": {d: [core] for d in names}}
        lines = "\n".join(f"{i}. **{d['dish']}**" + (f" — {d['why']}" if d.get("why") else "") for i, d in enumerate(rows, 1))
        ask = "**어떤 메뉴로 해 볼까요?** 버튼을 누르거나 '첫 번째 걸로'라고 말씀해 주세요. " if len(names) > 1 else ""
        head = (f"**{label}**{ro(label)} 흔히 해 먹는 메뉴는 많지 않아요. 해 볼 만한 메뉴로는 이런 것이 있어요." if few
                else f"**{label}**{ro(label)} 집에서 흔히 해 먹는 메뉴예요.")
        return RecipeTurn([
            B.text(f"{head} (AI가 고른 일반적인 메뉴)\n\n{lines}"),
            B.text(ask + "고르시면 레시피를 보여 드리고, 집에 없는 재료만 골라 상품을 찾아 드릴게요."),
            B.chips([f"{d} 만드는 법" for d in names[:4]]),
            B.chips([f"{core}{ro(core)} 만들 수 있는 다른 메뉴 추천해 줘", f"{core} 상품 보여줘"])], state, "recipe_menu_ideas")

    def _menu_plan(self, plan: dict, state: dict, text: str = "") -> RecipeTurn:
        """한 끼 조합 → 주재료 필요량·레시피·상품(_dish_purchase) → 함께 살 재료 → 손질 주의."""
        from app.services.recipe_chat import menu_check, menu_plan as menu_mod

        if menu_check.is_ideas(plan) and (turn := self._menu_ideas(plan, state, text)) is not None:
            return turn
        state.update(mode="recipe", pending=None, recipe_id=None)     # 새 주제: 열려 있던 레시피는 닫는다
        core, label = plan["ingredient"], plan["label"]
        n = plan.get("servings") or 2
        dishes, source = menu_mod.pick(getattr(self, "menu_picker", None), plan, getattr(self, "menu_count", None))
        if not dishes:
            from app.services.chat import idea_say

            if known := idea_say.LEFT.get(core):        # 2026-12-28: 메뉴를 물었는데 요리 이름을 되물었다 — 사람이 정리한 흔한 메뉴부터
                rows_ = "\n".join(f"{i}. **{a}** — {b}" for i, (a, b) in enumerate(known, 1))
                return RecipeTurn([B.text(f"**{label}** 메뉴로는 이런 것이 있어요.\n\n{rows_}\n\n하나 고르시면 레시피를 이어 드릴게요."),
                                   B.chips([f"{a} 만드는 법" for a, _ in known])], state, "recipe_menu_ideas")
            return RecipeTurn([B.text(f"**{label}**{'로' if (ord(label[-1]) - 0xAC00) % 28 in (0, 8) else '으로'} 만들 요리를 아직 정하지 못했어요. 만들고 싶은 요리를 알려 주시면 "
                                      f"{n}인분에 필요한 양과 상품을 함께 찾아 드릴게요."),
                               B.chips([f"{core} 상품 보여줘"])], state, "recipe_menu_unknown")
        names = [d["dish"] for d in dishes]
        bought = [d["dish"] for d in dishes if not d.get("reuse")]      # 게딱지볶음밥처럼 앞 요리에서 이어 쓰는 요리는 장보기에서 뺀다
        meal = plan.get("meal") or "한 끼"
        # 2026-11-12: AI 조합은 Claude 가 한 번 더 본다(DeepSeek 작성 → Claude 검토). 생각이 다른 줄만 'Claude 의견'으로 표시
        reviewed = None
        reviewer = getattr(self, "menu_reviewer", None)
        if source == "ai" and reviewer is not None:
            try:
                reviewed = reviewer(*menu_mod.review_items(dishes, plan))
            except Exception:  # noqa: BLE001 — 검토가 안 돼도 제안은 보여 준다 (검토 안 됨으로 표시)
                log.warning("menu review failed")
                reviewed = None
        for d, v in zip(dishes, reviewed or []):
            if not v.get("ok", True) and v.get("note"):
                d["review"] = v["note"]
        why = "\n".join(f"- **{d['dish']}**" + (f" ({d['role']})" if d.get("role") else "")
                        + (f" — {d['why']}" if d.get("why") else "")
                        + (f" · {d['reuse']}에서 남은 것을 이어 써요" if d.get("reuse") else "")
                        + (f"\n  - **검토 AI 의견**: {d['review']}" if d.get("review") else "") for d in dishes)
        if source == "ai":
            basis = "AI 작성·검토" if reviewed else "AI 작성 · 검토 안 됨"
        else:
            basis = "자주 먹는 조합"
        from app.services.chat.query_norm import ro

        head = (f"**{label}**{ro(label)} **{n}인분 {meal}**이면 {len(dishes)}가지로 한 상을 차려 보세요. ({basis})"
                + ("" if plan.get("servings") else f"\n인분을 말씀하지 않아 **{n}인분**으로 계산했어요.") + "\n" + why)
        turn = self._dish_purchase({"ingredient": core, "dishes": bought, "servings": n,
                                    "fallback_per": {d["dish"]: d.get("main_per_serving") for d in dishes},
                                    "fallback_basis": ("AI 메뉴 제안" if source == "ai" else "일반 조리") + " 기준 추정 · 원문 아님",
                                    "hint": menu_mod.HINTS.get(core)}, state)
        state = turn.state
        state["recipe_id"] = None
        state["menu_plan"] = {"ingredient": core, "label": label, "meal": plan.get("meal"), "dishes": names,
                              # 레시피를 만들 때 근거로 쓰는 재료 (메뉴에서 이미 보인 것)
                              "ingredients": {d["dish"]: [core] + [x["name"] for x in d["sides"]] for d in dishes}}
        blocks = [B.text(head)]
        if len(names) > 1:      # 2026-12-28: 권한 메뉴 가운데 하나를 고르게 — '첫 번째 걸로'라고 해도 된다 (ask_first.py)
            blocks += [B.text("**어떤 메뉴로 해 볼까요?** 버튼을 누르거나 '첫 번째 걸로'라고 말씀해 주세요."),
                       B.chips([f"{d} 만드는 법" for d in names[:4]])]
        blocks += [b for b in turn.blocks if b.get("type") != "chips"]
        sides = menu_mod.side_totals(dishes, n)
        if sides:
            rows = "\n".join(f"- {s['name']} 약 **{s['amount']}** ({'·'.join(s['dishes'])})" for s in sides)
            blocks.append(B.text(f"**함께 살 재료** ({n}인분 합계 · 일반 조리 기준 추정, 원문 아님)\n{rows}\n"
                                 "소금·간장·마늘·식용유 같은 기본양념은 집에 있다고 보고 뺐어요."))
        notes = menu_mod.NOTES.get(core)
        if notes:
            blocks.append(B.notice("**손질·간 주의**\n" + "\n".join(f"- {x}" for x in notes)))
        chips = [f"{d} 만드는 법" for d in names] if len(names) == 1 else []
        if sides:
            chips.append(f"{sides[0]['name']} 상품 보여줘")
        if chips:
            blocks.append(B.chips(chips))
        # 상품 검색은 손님이 말한 이름으로 ('김장용 생새우'가 '생새우'보다 김장용 생물 상품을 잘 찾는다)
        shopping, needs = turn.shopping, turn.shopping_needs
        if shopping and label != core:
            need = dict(needs.get(core) or {}, name=label)
            shopping, needs = [label], {label: need}
            state.setdefault("dish_purchase", {})["need"] = need
        return RecipeTurn(blocks, state, "recipe_dish_purchase", shopping=shopping, shopping_needs=needs)

    def _consult(self, text, state, answer_to: str | None = None):
        """Candidates from the model, evidence from the public recipes and blog titles — each labelled."""
        state.update(mode="recipe", pending=None)
        context = dict(state.get("consult") or {})
        if answer_to:
            context.update(question=answer_to, answer=text)
        r = self.consultant.answer(text, context or None)
        if r["status"] != "ok":
            # 2026-12-08 GPT 검토: 내부 처리 설명 대신 무엇이 안 됐는지와 다시 시도할 수단 (대화 조건은 세션에 그대로)
            return RecipeTurn([B.notice("재료를 정리하는 중 응답이 늦어져 이번에는 답하지 못했어요. 상품은 찾지 않았어요. "
                                        "앞서 말씀하신 조건은 그대로 있어요 — 아래 질문을 눌러 다시 시도해 주세요.", "warn"),
                               B.chips([(text or "").strip()[:60]])], state, "recipe_consult_failed")
        rd = r["read"]
        state["consult"] = {"dish": rd["dish"], "goal": rd["goal"], "base": rd["base"]}
        goal = f" · {rd['goal']}" if rd.get("goal") else ""
        scope = f" · 범위: {rd['category']}" if rd.get("category") else ""
        with_base = advice._josa(rd["base"], ("과", "와"))
        lines = [f"**{rd['dish']}**{goal}{scope}",
                 f"AI가 후보 재료를 고르고, 공공 레시피와 네이버 블로그 글 **제목**에서 {with_base} "
                 "함께 실제로 쓰였는지 확인했어요. 식감 설명은 AI의 일반 지식이에요."]
        for row in r["rows"]:
            ev = []
            cat = row.get("catalog") or {}
            if cat.get("n"):
                ev.append(f"{rd['base']}{'가' if not _has_batchim(rd['base']) else '이'} 든 공공 레시피 {cat['n']}건"
                          f"({', '.join(cat['examples'])})")
            web = row.get("web") or {}
            if web.get("titles"):
                ex = web.get("example") or {}
                when = f" {ex['date'][5:].replace('-', '/')}" if ex.get("date") else ""
                ev.append(f"블로그 제목 {web['titles']}건 · 예: [{ex.get('title', '')[:40]}]({ex.get('link')}){when}")
            feel = " · ".join(x for x in (row.get("texture"), row.get("fit")) if x)
            lines.append(f"- **{row['name']}** — {feel} · 근거: {' · '.join(ev)}")
        if not r["rows"]:
            lines.append("- 공공 레시피와 블로그 제목에서 근거를 찾은 후보가 없어요.")
        checked = [c for c in r["unconfirmed"] if c.get("web") is not None or (c.get("catalog") or {}).get("n") == 0]
        unchecked = [c for c in r["unconfirmed"] if c not in checked]
        if checked:
            lines.append("국내 블로그 제목·공공 레시피에서 근거를 찾지 못한 후보(AI 제안만): " + ", ".join(f"{c['name']}({c.get('texture') or '특징 미기재'})"
                                                           for c in checked))
        if unchecked:
            lines.append("검색 수를 줄이려고 확인하지 않은 후보: " + ", ".join(c["name"] for c in unchecked))
        if r["co"]:
            lines.append(f"참고 — 공공 레시피 {r['pool']}건에서 {with_base} 함께 많이 쓰인 재료"
                         f"(AI 없이 센 값): " + " · ".join(f"{w} {n}" for w, n in r["co"][:6]))
        confirmed = {re.sub(r"\s+", "", x["name"]) for x in r["rows"]}
        trial = [i for i in rd["trial"]["items"]
                 if re.sub(r"\s+", "", i["name"]) in confirmed | {re.sub(r"\s+", "", rd["base"])}
                 or re.sub(r"\s+", "", i["name"]) in {"마요네즈", "레몬즙", "소금", "후추", "올리브유"}]
        if len(trial) >= 2:
            base_amt = f" {rd['trial']['base_amount']}" if rd["trial"].get("base_amount") else ""
            lines.append(f"**시험 배합** (AI 제안 · 검증 안 됨) {rd['base']}{base_amt} 기준: "
                         + " · ".join(f"{i['name']} {i['amount']}" for i in trial))
        if rd.get("question"):
            lines.append(rd["question"])
            state["pending"] = {"type": "consult_followup", "question": rd["question"]}
        chips = []
        if r["rows"]:
            top = r["rows"][0]["name"]
            # the name carries both ingredients, so the AI recipe's core check can confirm them from the name itself
            dish_name = rd["dish"] if top in rd["dish"] else f"{top} {rd['dish']}"
            chips += ([f"{dish_name} AI 제안 레시피로 만들기"] if self.ai_recipes is not None else []) + [f"{top} 상품 보여줘"]
            if len(r["rows"]) > 1:
                chips.append(f"{r['rows'][1]['name']} 상품 보여줘")
        text_block = B.text("\n".join(lines))
        text_block["data"]["trace"] = {"read": rd, "rows": r["rows"], "unconfirmed": r["unconfirmed"]}   # dev mode only
        return RecipeTurn([text_block] + ([B.chips(chips)] if chips else []), state, "recipe_consult")

    # ── 2026-11-12: 추천 레시피 먼저 · 공공 레시피는 참고 ─────────────────────────
    def _claude_first(self) -> bool:
        return self.ai_recipes is not None and getattr(self.ai_recipes, "generator", None) is not None

    @staticmethod
    def _dish_from(text: str) -> str | None:
        """'생새우무국 만드는 법' → '생새우무국' · '새우 넣은 크림파스타 레시피' → '새우 넣은 크림파스타'.
        요리 이름으로 읽을 수 없는 문장(동사·질문만 남음)은 None — 기존 흐름이 맡는다."""
        from app.services.recipe_chat.catalog_store import terms

        # 요청·분량 말이 시작되는 곳에서 먼저 자른다 ('유자청 만드는 법 설탕은 얼마나 넣어?' → '유자청') — 2026-11-13
        # '이유는 모르겠으면 됐고 스테이크 레시피' → '스테이크' (2026-12-21: '이유 모르겠으면 됐고 스테이크'가 요리 이름이 됐다)
        text = re.split(r"(?:됐고|됐으니까?|그만하고|넘어가고)[,\s]+", text)[-1]
        # 2026-12-21 저녁: '스테이크 두 명 레시피'·'세 사람 먹을 김치찌개' — 인원 말은 요리 이름이 아니다
        text = _PEOPLE_RE.sub(" ", text)
        text = re.sub(r"^\s*(?:잠깐만?|그럼|일단|아|음)\s+", "", text)     # '잠깐 스테이크 두 명 레시피' → '스테이크
        cut = _CUT_RE.search(text)
        if cut and cut.start() > 0:
            text = text[: cut.start()]
        words = []
        for w in terms(text):
            if re.search(r"\d|인분", w):
                continue
            if _REQUEST_HEAD.match(w) or w in _VERB_STEMS or (words and _VERBISH.search(w)):
                break
            if _ADVERB.search(w) or w in ("직접", "혼자", "한번"):        # '맛있게 라면 끓이는 방법' → '라면' (꽃게·대게는 요리 이름)
                continue
            words.append(w)
        dish = " ".join(words).strip()
        flat = dish.replace(" ", "")
        if not (2 <= len(flat) <= 20) or not re.fullmatch(r"[가-힣A-Za-z ]+", dish) or _VERBISH.search(flat):
            return None
        from app.services.chat import carry_dish

        if carry_dish.nameless(dish):       # 2026-12-26 사용자 PDF: '직접 만들고 싶은데 레시피 …'의 '직접'이 요리 이름이 됐다
            return None
        return dish

    def _public_reference(self, dish: str, finding=None) -> tuple[object | None, list[dict]]:
        """(같은 요리의 공공 레시피 | None, 아래에 붙일 블록).  공공 레시피에 없으면 아무것도 붙이지 않는다."""
        f = finding if finding is not None and finding.kind in ("card", "choose") else self.resolver.find(dish)
        if f.kind == "card" and f.recipe is not None:
            # 직접 정리한 레시피가 먼저면 같은 요리의 공공 레시피는 예비 후보로 함께 적는다
            ours = ref_word(f.recipe) == "참고 레시피"
            recs = [f.recipe] + ([self.resolver.get(rid) for rid, _t in f.alternatives] if ours else [])
        elif f.kind == "choose":
            recs = [self.resolver.get(rid) for rid, _t in f.alternatives[:3]]
        else:
            return None, []
        # 같은 요리(또는 그 요리의 한 종류: '참치김치찌개'는 김치찌개)만 — '도라지 유자청생채'·'유자삼치구이'는 다른 요리 (2026-11-13)
        want = re.sub(r"\s+", "", dish)
        recs = [r for r in recs if r is not None and not str(r.recipe_id).startswith("ai-")
                and getattr(r, "source_level", "") != "ai_suggestion"
                and re.sub(r"\s+(?:만들기|끓이기)$|\s+", "", r.title).endswith(want)
                # 2026-12-24 사용자 PDF: '케익' 아래에 '팬케익'이, 재료가 0개인 레시피가 참고로 붙었다
                and r.ingredients and not (re.match(r"케(?:이크|익)", want) and re.search(r"(?:팬|핫)\s*케(?:이크|익)", r.title))]
        if not recs:
            return None, []
        lines = []
        for r in recs:
            serv = next((m for m in r.meta if "인분" in m), None)
            lines.append(f"- 「{r.title}」 · {r.provider}" + (f" · {serv}" if serv else "") + f" · 재료 {len(r.ingredients)}개")
        blocks = [B.text(f"**참고 · {'공공 레시피' if all(ref_word(r) == '공공 레시피' for r in recs) else '레시피'}**\n" + "\n".join(lines) + "\n위 추천 레시피와 재료·분량·순서가 다를 수 있어요."),
                  B.chips([f"{r.title} {ref_word(r)} 보기" for r in recs])]
        return (recs[0] if f.kind == "card" else None), blocks

    def _recommended_recipe(self, dish, finding, state, db, recipe_sid):
        from app.services.recipe_chat.ai_recipe import recipe_id

        state.update(mode="recipe", pending=None)
        if self.discovery is not None and self.ai_recipes.get(recipe_id(dish)) is None:
            # 레시피 글 제목으로 핵심 재료를 확인하는 근거 (화면에는 목록을 내지 않는다 · '레시피 후보 비교'로 볼 수 있다)
            try:
                found = self.discovery.dish(f"{dish} 만드는 법", dish, with_signals=False,
                                                context=self._search_context(dish, state))
                if found.get("status") not in ("unavailable", "search_failed"):
                    self._remember_discovery(state, "dish", found)
            except Exception:  # noqa: BLE001 — 근거가 없으면 한 번 여쭤본다
                log.warning("recipe title search failed")
        plan = state.get("menu_plan") or {}
        menu = (plan.get("ingredients") or {}).get(re.sub(r"\s+", "", dish))
        turn = self._ai_recipe(dish, state, db, recipe_sid, menu=menu)
        public, ref = self._public_reference(dish, finding)
        if turn.stage == "recipe_ai_failed" and public is not None:
            # 추천 레시피를 만들지 못했을 때만 공공 레시피를 바로 보인다 (참고라고 밝힌다)
            alt = self._show_recipe(public, turn.state, [], db, recipe_sid)
            alt.blocks.insert(0, B.notice(f"**{dish}** 추천 레시피를 지금 만들지 못해, 참고용 {'공공 레시피를' if ref_word(public) == '공공 레시피' else '레시피를'} 대신 보여 드려요.", "warn"))
            return alt
        if any(b["type"] == "recipe_card" for b in turn.blocks):
            turn.blocks.extend(ref)          # 2026-12-10: 레시피를 보여 주지 않은 턴(질문)에 '위 추천 레시피와 …' 참고를 붙이지 않는다
        if any(b["type"] == "recipe_card" for b in turn.blocks) and self.discovery is not None:
            # 레시피 소개가 끝난 뒤 한 번 묻는다 — '네'만 답해도 이어진다
            turn.blocks += [B.text("네이버 블로그·카페·유튜브·인스타그램 레시피도 소개해 드릴까요?"),
                            B.chips([f"네, {dish} 다른 레시피도 보여 줘"])]
            turn.state["pending"] = {"type": "other_recipes", "dish": dish}
        return turn

    @staticmethod
    def _search_context(dish: str, state: dict) -> str | None:
        """검색에 덧붙일 재료 이름 — 메뉴에서 고객이 말한 재료('김장용 생새우'), 또는 김장용 작은 새우 요리 (2026-11-12)."""
        plan = state.get("menu_plan") or {}
        flat_dish = re.sub(r"\s+", "", dish)
        if plan.get("label") and flat_dish in {re.sub(r"\s+", "", d) for d in plan.get("dishes") or []}:
            return plan["label"]
        from app.services.recipe_chat import cook_knowledge

        if "생새우" in flat_dish and cook_knowledge.image_hint(dish):
            return "김장용 생새우"
        return None

    def _other_recipes(self, dish, state, *, trend: bool = False, lead: str | None = None, base: str | None = None,
                       require: str | None = None, refine: dict | None = None):
        """블로그·카페·유튜브에서 찾은 레시피 글 — 제목·링크만 (본문은 가져오지 않는다). 인스타그램은 연결 전.
        trend: 요즘 화제가 된 글부터 · lead: 첫 줄을 바꿈 · base: 우리 추천 레시피로 가는 칩 (2026-11-16)."""
        state.update(mode="recipe", pending=None)
        record = state.get("discover") or {}
        same = not trend and re.sub(r"\s+", "", record.get("dish") or "") == re.sub(r"\s+", "", dish)
        posts = [x for x in record.get("results") or [] if x.get("title") and x.get("link")] if same else []
        failed = False
        if not posts and self.discovery is not None:
            try:
                found = self.discovery.dish(f"{dish} 만드는 법", dish, with_signals=False,
                                                context=self._search_context(dish, state), trend=trend)
                failed = found.get("status") == "search_failed"
                if found.get("status") not in ("unavailable", "search_failed"):
                    self._remember_discovery(state, "dish", found)
                    posts = [x for x in state["discover"]["results"] if x.get("title") and x.get("link")]
            except Exception:  # noqa: BLE001
                log.warning("other recipes search failed")
                failed = True
        if require:
            # 2026-11-16: '최강록 라면'에 '김호윤 셰프님 계란코팅진라면'이 섞였다 — 이름이 붙은 레시피는 제목에 그 이름이 있는 글만
            posts = [p for p in posts if re.sub(r"\s+", "", require) in re.sub(r"\s+", "", p["title"])]
        insta = "인스타그램은 아직 연결되지 않아 이번에는 보여 드리지 못했어요."
        refine_note = ""
        if refine:
            # 새로 검색하지 않고 보여 준 목록 안에서만 — 요리·쓰임은 그대로
            if refine.get("source") == "insta":
                return RecipeTurn([B.text("인스타그램은 아직 연결되지 않아 인스타그램 레시피만 따로 보여 드릴 수 없어요. "
                                          "다른 출처로 몰래 바꾸지 않았어요 — 블로그·카페·유튜브 중에서 고르시면 그 출처만 보여 드릴게요."),
                                   B.chips(["유튜브로만 보여 줘", "블로그로만 보여 줘"])], state, "recipe_other")
            if refine.get("source"):
                kinds = {"blog": ("blog",), "cafe": ("cafearticle",), "video": ("video",)}[refine["source"]]
                kept = [p for p in posts if (p.get("kind") or "blog") in kinds]
                label = {"blog": "블로그", "cafe": "카페", "video": "유튜브"}[refine["source"]]
                if not kept:
                    return RecipeTurn([B.text(f"앞서 찾은 **{dish}** 후보에는 {label} 글이 없어요. 다른 출처로 대신하지 않았어요."),
                                       B.chips([f"네, {dish} 다른 레시피도 보여 줘"])], state, "recipe_other")
                posts, refine_note = kept, f"앞서 찾은 후보 중 **{label}**만 보여 드려요 (요리는 그대로)."
            if refine.get("exclude"):
                words = refine["exclude"]
                out = [p for p in posts if any(w in re.sub(r"\s+", "", p["title"]) for w in words)]
                posts = [dict(p, unverified=True) for p in posts if p not in out]
                refine_note = (refine_note + " " if refine_note else "") + (
                    f"제목에 **{refine['label']}**{'이' if _has_batchim(refine['label']) else '가'} 보이는 {len(out)}개는 뺐어요. "
                    f"남은 글은 제목에 없을 뿐, 본문에 들어가는지는 **원문에서 확인**해 주세요.")
        if not posts and (state.get("discover") or {}).get("status") == "search_failed" or failed:
            return RecipeTurn([B.notice(f"블로그·카페·유튜브 검색이 지금 응답하지 않아 **{dish}** 레시피 글을 가져오지 못했어요. "
                                        "잠시 뒤 다시 눌러 주세요.", "warn"),
                               B.chips([f"네, {dish} 다른 레시피도 보여 줘"])], state, "recipe_other")
        if not posts:
            miss = f"**{dish}** 레시피 글을 블로그·카페·유튜브에서 찾지 못했어요. {insta}"
            return RecipeTurn([B.text(f"{lead} 다만 {miss}" if lead else miss)]
                              + ([B.chips([f"{base} 추천 레시피 보기"])] if base else []), state, "recipe_other")
        # 2026-11-12: 예전처럼 카드로 — 사진·출처·게시일과 '원문 보기' (제목 기준, 본문은 가져오지 않음)
        options = [{"label": p["title"] if len(p["title"]) <= 40 else p["title"][:39] + "…", "value": f"link:{n}",
                    "desc": (f"{KIND_LABEL.get(p.get('kind') or 'blog', '블로그')} · {p.get('source') or ''}".rstrip(" ·")
                             + ({"related": " · 관련 레시피", "similar": " · 다른 조합", "dressing": " · 드레싱 참고"}.get(
                                 p.get("match") or ("similar" if p.get("similar") else ""), ""))
                             + (" · 본문 미확인" if p.get("unverified") else "")),
                    "meta": p.get("date"), "href": p["link"], "image": p.get("thumb"), "source_kind": p.get("kind")}
                   for n, p in enumerate(posts[:8])]
        similar = any(p.get("similar") for p in posts[:8])
        kinds = [KIND_LABEL[k] for k in ("blog", "cafearticle", "video") if k in {p.get("kind") or "blog" for p in posts}]
        when = (state.get("discover") or {}).get("searched_at")
        # 2026-12-11 GPT 검토: 근거 수준을 밝힌다 — 제목·검색 정보로 고른 후보이고, 분량은 각 원문에서. AI 제안과는 별개.
        if refine and not posts:
            return RecipeTurn([B.text(f"{refine_note} 남은 후보가 없어요. 다른 레시피를 새로 찾아볼까요?"),
                               B.chips([f"네, {dish} 다른 레시피도 보여 줘"])], state, "recipe_other")
        ai_open = str(state.get("recipe_id") or "").startswith("ai-")
        head = refine_note or lead or (f"**{dish}** 외부 레시피를 모았어요({'·'.join(kinds) or '블로그'}). 지금은 **제목·검색 정보로 관련성만 확인한** "
                        f"후보예요. 정확한 재료와 분량은 **각 원문에서** 확인해 주세요."
                        + (" 앞서 제안한 AI 레시피와는 별개이고, 그 레시피는 그대로 두었어요." if ai_open else ""))
        return RecipeTurn([
            B.text(head
                   + (" 이름이 똑같은 글이 적어 재료와 요리 종류가 같은 **다른 조합**·**드레싱 참고** 글도 함께 보여 드려요."
                      if similar else "") + f" {insta}"),
            B.clarify("web", f"{dish} 레시피 후보 (제목 기준)", options,
                      why=f"네이버·유튜브 검색" + (f" · {when} 기준" if when else ""), layout="cards"),
            B.chips(([f"{base} 추천 레시피 보기"] if base else []) + [f"{dish} 레시피 제목·출처 비교"]),
        ], state, "recipe_other")

    @staticmethod
    def _with_amount_answer(turn: RecipeTurn) -> RecipeTurn:
        """'몇 kg·얼마나' 질문에는 레시피 카드 위에 짧은 답 — 주재료 대비 무게 비율과 1·2·3배 분량 표.
        숫자는 이 레시피(작성·검토를 거친) 분량에서 계산한다. 다른 AI 답을 옮기지 않는다. 무게로 적힌 재료만 쓴다."""
        from app.services.recipe_chat import dish_shopping as dish_mod

        at = next((i for i, b in enumerate(turn.blocks) if b.get("type") == "recipe_card"), None)
        if at is None:
            return turn
        card = turn.blocks[at]["data"]
        weighed = []
        for ing in card.get("ingredients") or []:
            m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(g|kg|ml|mL|L)\s*", str(ing.get("amount") or ""))
            name = re.sub(r"\(.*?\)", "", str(ing.get("name") or "")).strip()
            if not m or not name or re.sub(r"\s+", "", name) in {"물", "소금"}:
                continue
            v, u = Decimal(m.group(1)), m.group(2)
            v, u = (v * 1000, "g") if u == "kg" else (v * 1000, "mL") if u == "L" else (v, "mL" if u.lower() == "ml" else u)
            weighed.append((name, v, u))
        if len(weighed) < 2:
            return turn
        basis = (card.get("generated") or {}).get("basis") or {}
        core = [re.sub(r"\s+", "", c) for c in basis.get("core") or []]
        main = next((w for w in weighed if any(c and c in re.sub(r"\s+", "", w[0]) for c in core)), weighed[0])
        others = [w for w in weighed if w is not main and w[2] == main[2]][:3]
        if not others:
            return turn

        def ratio(v):
            r = (v / main[1]).quantize(Decimal("0.01"))
            return "같은 무게" if r == 1 else f"{main[0]}의 {r.normalize()}배"
        head = (f"**{main[0]} {dish_mod.fmt(main[1], main[2])}에 " + ", ".join(f"{n} {dish_mod.fmt(v, u)}" for n, v, u in others)
                + "** 비율이에요 (" + ", ".join(f"{n}은 {ratio(v)}" for n, v, _u in others) + ").")
        # 채팅 글에는 표가 그려지지 않는다(2026-11-13 화면에 '|'가 그대로) — 줄 목록으로
        rows = [f"- {main[0]} **{dish_mod.fmt(main[1] * k, main[2])}** + "
                + " + ".join(f"{n} **{dish_mod.fmt(v * k, u)}**" for n, v, u in others) for k in (1, 2, 3)]
        note = ("손질 전 무게로 사면 씨·꼭지·껍질을 빼고 줄어드니 조금 넉넉히 사세요. "
                "아래 레시피는 첫 줄 분량 기준이에요(AI 작성·검토). 다른 분량은 아래 칩을 누르면 재료 전체를 그 무게로 계산해 드려요.")
        turn.blocks.insert(at, B.text(head + "\n" + "\n".join(rows) + "\n" + note))
        # 2026-11-16: 줄을 누르면(칩) 그 무게에 맞춰 레시피 분량을 다시 계산
        turn.blocks.insert(at + 1, B.chips([f"{main[0]} {dish_mod.fmt(main[1] * k, main[2])} 기준으로 바꿔 줘" for k in (2, 3)]))
        return turn

    def _with_ingredient_products(self, turn: RecipeTurn, query: str | None = None, most: int = 3) -> RecipeTurn:
        """레시피 카드의 주재료(기본양념 뺀 앞의 3가지) 상품을 같은 답에 붙인다. 분량이 g·mL 로 적힌 재료는 포장 용량과 견준다."""
        from app.services.recipe_chat import dish_shopping as dish_mod

        card = next((b["data"] for b in turn.blocks if b.get("type") == "recipe_card"), None)
        if not card:
            return turn
        # 손님이 말한 상품 검색어('매운 라면', '맛있는라면')가 먼저 — 꾸밈말은 상품 조건이라 그대로 검색한다
        names, needs = ([query] if query else []), {}
        # 핵심 재료(레시피를 만들 때 확인·짐작한 재료)를 먼저 — 두쫀쿠면 마시멜로·버터보다 카다이프·피스타치오
        basis = (card.get("generated") or {}).get("basis") or {}
        core = [re.sub(r"\s+", "", c) for c in (basis.get("core") or []) + (basis.get("guessed") or [])]
        ings = sorted(card.get("ingredients") or [], key=lambda i: not any(
            c and (c in re.sub(r"\s+", "", str(i.get("name") or "")) or re.sub(r"\s+", "", str(i.get("name") or "")) in c)
            for c in core))
        for ing in ings:
            name = re.sub(r"\(.*?\)", "", str(ing.get("name") or "")).strip()
            flat_name = re.sub(r"\s+", "", name)
            if not name or flat_name in RECIPE_PANTRY or name in names or (
                    query and flat_name in re.sub(r"\s+", "", query)):      # '매운 라면'을 찾으면 재료 '라면'은 겹친다
                continue
            names.append(name)
            m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(g|kg|ml|mL|L)\s*", str(ing.get("amount") or ""))
            if m:
                amount, unit = Decimal(m.group(1)), m.group(2)
                if unit in ("kg", "L"):
                    amount, unit = amount * 1000, "g" if unit == "kg" else "mL"
                unit = "mL" if unit.lower() == "ml" else unit
                serv = card.get("servings") or ""
                needs[name] = {"name": name, "amount": str(amount), "unit": unit,
                               "display": f"{dish_mod.fmt(amount, unit)}", "basis": serv or "레시피"}
            if len(names) == most:
                break
        if not names:
            return turn
        # 재료 이름을 요리에 맞는 검색어로 ('돼지고기' → '찌개용 돼지고기 앞다리살') — 손님이 말한 검색어는 그대로
        from app.services.recipe_chat import intent as intent_mod

        # 2026-12-09 GPT 검토('LA갈비 요리법과 소스'): '소스'를 그대로 찾아 갈릭마요·케첩이 나왔고 주재료는 'LA갈비용 갈비'로 0건 —
        #   사람이 검토하는 표(dish_rules.yaml _recipe_shop)에 있는 요리는 시판 양념·원육 검색어와 상품명 조건을 쓴다
        rule = _recipe_shop_rule(card.get("title") or "")
        must: dict[str, str] = {}
        sauce_mode = bool(query and _SAUCE_ONLY.fullmatch(query))
        fixed: dict[str, str] = {}
        if sauce_mode and rule.get("sauce"):
            sc = rule["sauce"]
            fixed[query] = sc["query"]
            must[sc["query"]] = sc["must"]
            names = [query] + [n for n in names[1:] if rule.get("raw") and n == rule["raw"]["ingredient"]]   # 시판 양념이면 양념 재료는 빼고
        elif sauce_mode:
            fixed[query] = f"{card.get('title') or ''} {query}".strip()     # 표에 없는 요리 — 적어도 요리 이름과 함께
        if rule.get("raw"):
            rw = rule["raw"]
            for n in names:
                if n == rw["ingredient"]:
                    fixed[n] = rw["query"]
                    must[rw["query"]] = rw["must"]
        terms = intent_mod.shop_terms(getattr(self, "shop_terms", None), card.get("title") or "",
                                      [n for n in names if n != query and n not in fixed])
        terms.update(fixed)
        names = [terms.get(n, n) for n in names]
        # 표로 정한 검색어(LA갈비 생갈비)는 재료 이름(LA갈비)으로 상품명을 맞춰 본다
        needs = {terms.get(k, k): dict(v, name=k if k in fixed else terms.get(k, k)) for k, v in needs.items()}
        q2 = terms.get(query, query) if query else None
        rest = [n for n in names if n != q2]
        if sauce_mode and rule.get("sauce"):
            dish = card.get("title") or ""
            turn.blocks.append(B.text(
                f"{dish}를 재울 **시판 양념**(상품명에 갈비 양념이라고 적힌 상품만)"
                + (f"과 **{rule['raw']['label']}**" if rest else "") + " 상품을 보여 드려요. "
                "위 레시피처럼 **직접 양념하실 거면 시판 양념은 필요 없고**, 시판 양념을 쓰시면 레시피의 양념 재료(진간장·배·물엿 등)는 "
                "사지 않아도 돼요 — 둘 중 하나만 준비하세요. 시판 양념의 양은 제품 라벨의 고기 무게별 사용량을 따라 주세요."))
        else:
            lead = (f"찾으신 **{q2}** 상품" + (f"과 레시피 주재료 **{'·'.join(rest)}** 상품도" if rest else "도")
                    if query else f"레시피에 들어가는 주재료 **{'·'.join(names)}** 상품도")
            # 2026-12-09 GPT 검토: '집에 있다고 보고 뺐다'면서 진간장을 '구매 필요'로 보여 줬다 — 고객 표시가 먼저
            turn.blocks.append(B.text(f"{lead} 함께 보여 드려요. 기본양념(소금·간장·식용유 등)은 이 목록에서 뺐어요 — 사셔야 하면 "
                                      "재료 목록에서 '구매해야 돼요'를 눌러 주세요."))
        if rule.get("raw") and (seasoned := _seasoned_seen(turn.state, card.get("title") or "")):
            # 2026-12-09 GPT 검토: 앞 답의 상위 상품이 '양념 LA갈비' — 양념 제품에 생고기용 양념을 다시 하지 않게
            turn.blocks.insert(0, B.notice(
                f"앞서 보신 상품 중 **이미 양념된 제품**이 있어요(예: {seasoned}). 양념 제품은 그 제품의 조리 안내를 따르시고, "
                "아래 레시피는 **양념하지 않은 원육** 기준이에요."))
        turn.shopping_must = must
        turn.shopping = names
        # 검색어마다 한 칸씩(순서대로) — 필요량이 없는 검색어는 그대로 두라는 표시 (다른 재료 머리말이 붙지 않게)
        turn.shopping_needs = ({n: needs.get(n) or {"name": n, "skip": True} for n in names}
                               if any(n in needs for n in names) else None)
        return turn

    def _public_view(self, title, state, db, recipe_sid, kind="공공"):
        f = self.resolver.find(title)
        flat = re.sub(r"\s+", "", title)
        pool = ([f.recipe] if f.kind == "card" and f.recipe else []) + [self.resolver.get(rid) for rid, _t in f.alternatives]
        same = [r for r in pool if r is not None and re.sub(r"\s+", "", r.title) == flat]
        # '떡국 공공 레시피 보기'와 '떡국 참고 레시피 보기'는 이름이 같아도 다른 레시피다
        recipe = next((r for r in same if ref_word(r) == f"{kind} 레시피"), None) or (same[0] if same else None) \
            or (f.recipe if f.kind == "card" else None)
        if recipe is None or str(recipe.recipe_id).startswith("ai-"):
            state["mode"] = "recipe"
            return RecipeTurn([B.text(f"「{title}」 {kind} 레시피를 찾지 못했어요.")], state, "recipe_unavailable")
        turn = self._show_recipe(recipe, state, [], db, recipe_sid)
        turn.blocks.insert(0, B.notice(f"참고용 {'공공 레시피예요' if ref_word(recipe) == '공공 레시피' else '레시피예요'}. 추천 레시피와 재료·분량·순서가 다를 수 있어요."))
        return turn

    def _stored_ai_recipe(self, dish: str):
        """이미 만들어 둔 추천 레시피(Claude) — 장보기 분량의 첫 근거. 새로 만들지는 않는다."""
        if self.ai_recipes is None:
            return None
        from app.services.recipe_chat.ai_recipe import recipe_id

        try:
            record = self.ai_recipes.get(recipe_id(dish))
        except Exception:  # noqa: BLE001
            return None
        return self.resolver.get(record["id"]) if record else None

    def _ai_recipe(self, dish, state, db, recipe_sid, *, detail: str | None = None, menu: list[str] | None = None):
        """2026-11-01 (customer check): the core ingredients and the cooking method must be confirmed before anything
        is generated — by the dish name / search titles, or by the customer's own description after one question.
        The generation follows that basis and is checked for contradictions (ai_recipe.consistency)."""
        state.update(mode="recipe", pending=None)
        if not plausible_dish(dish):
            # 2026-12-14 사용자 PDF: '가루를 바꾸거나 재료를 더 넣고 싶지는 않아'에서 '가루 바꾸거나'가 레시피 제목이 됐다 —
            #   조건·서술 말은 요리 이름으로 받지 않는다 (레시피를 만들지 않고 묻는다)
            state["mode"] = None
            return RecipeTurn([B.text("어떤 요리의 레시피를 찾으시는지 알려 주세요 — 요리 이름으로 말씀해 주시면 돼요 "
                                      "(예: '해물파전 레시피').")], state, "recipe_unclear")
        if detail:
            state["ai_detail_answer"] = {"dish": dish, "detail": detail}
        from app.services.recipe_chat.ai_recipe import recipe_id

        rid = recipe_id(dish)
        record = self.ai_recipes.get(rid)
        # 2026-11-25: 공개 레시피 참고본이 생기기 전에 만든 저장본은 참고본을 넣어 한 번 다시 만든다
        #   2026-12-21: 직접 정리한 레시피도 같다. 다시 만들지 못하면 있던 저장본을 쓴다
        found = state.get("discover") or {}
        same = found.get("kind") == "dish" and re.sub(r"\s+", "", found.get("dish") or "") == re.sub(r"\s+", "", dish)
        hints = {"정식 이름 후보": found.get("full_name") if same else None,
                 "참고 제목": [x["title"] for x in found.get("results") or [] if x.get("title")][:5] if same else None}
        if record is not None and getattr(self.ai_recipes, "needs_refresh", None) and self.ai_recipes.needs_refresh(record):
            record = self.ai_recipes.refresh(record, dish, hints, menu=menu)
        if record is None:
            known = self.ai_recipes.identify(dish, hints, detail, menu=menu)
            if known.get("off"):
                return RecipeTurn([B.notice(f"AI 해석 기능이 꺼져 있어 **{dish}** 추천 레시피를 보여 드리지 못했어요.", "warn")],
                                  state, "recipe_ai_failed")
            # 2026-11-12 (사용자): 결과를 먼저 — AI 가 아는 요리면 묻지 않고 바로 만든다. 제목으로 확인 못 한 재료는
            # 'AI가 짐작한 재료'로 레시피 아래에 밝힌다. AI 도 모르는 요리(또는 고객 설명이 맞지 않을 때)만 묻는다.
            guessed_ok = known.get("known") and not detail and not known.get("confirmed")
            combo = _COMBO.match(re.sub(r"\s+", " ", dish).strip())
            if combo and not detail and not known.get("confirmed") and not guessed_ok:
                # 2026-12-09 사용자 PDF·GPT 검토(레드향 샐러드): 재료 + 샐러드·스무디처럼 조합으로 만드는 요리는 검색 제목에서
                #   다른 재료를 확인하지 못했다고 묻고 멈추지 않는다 — 일반 조리 지식의 **제안**임을 밝히고 바로 만든다
                ing = combo.group("ing")
                basis = dict(known.get("basis") or {})
                basis["core"] = [ing] + [c for c in basis.get("core") or [] if c != ing]
                basis["core_from"] = basis.get("core_from") or "요리 이름"
                basis["guessed"] = [c for c in known.get("core") or [] if c not in basis["core"]]
                basis["combo"] = True
                known = dict(known, basis=basis, what=known.get("what") or f"{ing}을(를) 주재료로 한 {combo.group('kind')}")
                guessed_ok = True
            if guessed_ok and not (known.get("basis") or {}).get("combo"):
                basis = dict(known.get("basis") or {})
                basis["guessed"] = basis.get("unconfirmed") or []
                known = dict(known, basis=basis)
            if not known.get("confirmed") and not guessed_ok:
                state["pending"] = {"type": "ai_recipe_detail", "dish": dish}
                if detail:
                    # the one question was asked already: say what is missing, never generate on a guess
                    return RecipeTurn([B.text(f"알려 주신 설명에서 **{dish}**의 주재료를 확인하지 못해 아직 만들지 않았어요. "
                                              "주재료와 만드는 방식을 함께 알려 주세요. 예: **피스타치오와 카다이프를 넣고 "
                                              "굽지 않고 굳혀서 만드는 쿠키예요**")], state, "recipe_ai_question")
                question = known.get("question") or "어떤 재료로 만들고, 굽나요 아니면 굳혀서 만드나요?"
                # 2026-12-10 사용자 PDF: '블루베리 샐러드'에 '생굴 샐러드인가요, 해산물 샐러드인가요?' — 요리 이름의 재료가
                #   하나도 들어 있지 않은 질문은 이 요청과 관련 없는 질문이라 쓰지 않는다
                from app.services.recipe_chat.dish_ideas import _BARE

                kinds = [w for w in re.split(r"\s+", dish) if w in _BARE]
                others = [q for k in kinds for q in re.findall(rf"([가-힣]{{2,8}})\s*{k}", question)
                          if q not in ("이", "그", "어떤", "무슨") and q not in dish]
                if known.get("question") and others:
                    question = f"**{dish}**에 어떤 재료를 함께 넣고, 어떻게 만들고 싶으세요?"
                # 2026-12-09 GPT 검토: '검색 결과 제목에서 확인된 재료는 …뿐이고, AI가 짐작한 …은 확인되지 않았어요'는
                #   고객이 내부 사정을 해석해야 하는 말이라 뺀다 (질문 하나만)
                note = ""
                return RecipeTurn([B.text(f"**{dish}** AI 제안 레시피를 만들기 전에 하나만 여쭤볼게요. {question}{note}"),
                                   B.notice("알려 주신 설명으로 일반 조리 지식에 맞춰 만들어요. 특정 블로그·유명인의 레시피를 "
                                            "재현하지는 않아요.")], state, "recipe_ai_question")
            record, problems = self.ai_recipes.create(dish, what=known.get("what"), detail=detail, basis=known.get("basis"))
            if record is None:
                reason = "AI 해석 기능이 꺼져 있어" if any("꺼짐" in p for p in problems) else "검증을 통과한 제안을 만들지 못해"
                # 2026-12-10 사용자 PDF('찐빵 만드는 방법' → 이 안내 한 줄로 끝): 확인 못 한 분량은 만들지 않되,
                #   확인된 부분(재료 고르는 기준)과 다음에 할 수 있는 것을 함께 준다
                from app.services.chat import dish_ingredient

                blocks = [B.notice(f"{reason} **{dish}** 추천 레시피를 보여 드리지 못했어요. 확인되지 않은 분량을 짐작해 "
                                   "만들어 드리지는 않아요.", "warn")]
                chips = [f"{dish} 레시피 다시 만들어 줘"]
                if flour := dish_ingredient.flour_for(dish):
                    blocks.append(B.text("대신 지금 확인된 부분이에요 — " + dish_ingredient.answer_md(
                        {"dish": dish, "flour": flour, "ingredient": "밀가루", "mode": "ask"})))
                    chips = [f"{dish} 만드는 밀가루 추천해 줘", f"{dish} 믹스 추천해 줘"] + chips
                blocks.append(B.chips(chips))
                return RecipeTurn(blocks, state, "recipe_ai_failed")
        recipe = self.resolver.get(record["id"])
        turn = self._show_recipe(recipe, state, [], db, recipe_sid)
        review = (record.get("generated") or {}).get("review") or {}
        # 2026-12-11 GPT 검토: '이견 없음'이 실제 조리 검증으로 읽힐 수 있다 — 무엇을 검토했고 무엇은 안 했는지
        checked = {"ok": " 재료·분량·순서가 서로 맞는지 다른 AI로 검토했어요(실제로 만들어 본 것은 아니에요).",
                   "notes": " 다른 AI가 검토했고, 남은 의견은 카드 아래에 적었어요."}.get(review.get("status"),
                                                                                   " 분량·시간은 다른 AI로 검토하지 못했어요.")
        lead = (f"**{dish}** 추천 레시피예요(AI 작성·검토). 일반 조리 지식으로 만든 제안이라 특정 블로그·유명인의 "
                f"레시피가 아니에요.{checked} 집에 있는 재료에 체크하고 '살 재료 상품 보기'를 누르시면 나머지 재료의 상품을 찾아 드려요.")
        basis = (record.get("generated") or {}).get("basis") or {}
        method = (f" · 조리 방식: {basis['method']}{'(' + basis['method_from'] + ')' if basis.get('method_from') and 'AI 판단' not in basis['method_from'] else ''}" if basis.get("method") else "")
        # 2026-11-23 운영: '들기름'처럼 레시피에 없는 짐작 재료·'국물' 같은 재료 아닌 말은 보여 주지 않는다 (레시피 재료에 든 것만)
        from app.services.recipe_chat.ai_recipe import shown_core

        core, guessed, core_from = shown_core(dish, basis, [
            str((i.get("name") if isinstance(i, dict) else getattr(i, "name", "")) or "")
            for i in (getattr(recipe, "ingredients", None) or [])])
        if core:
            lead += (f"\n만들기 전에 확인한 기준 — 핵심 재료: {', '.join(core)}({core_from}){method}. "
                     "재료·도구·단계·팁이 서로 어긋나지 않는지 검사했어요.")
        elif method:
            lead += f"\n기준{method}. 재료·도구·단계·팁이 서로 어긋나지 않는지 검사했어요."
        if basis.get("combo"):
            # 2026-12-09 GPT 검토(레드향 샐러드): 조합 요리는 기본 조합의 제안 — 바꿔도 되는 재료·소스 조절을 쉬운 말로
            lead = (f"**{dish}** 제안 레시피예요(AI 작성 · 일반 조리 지식의 기본 조합).{checked}"
                    + (f"\n기본 조합으로 넣은 재료: {', '.join(guessed[:4])} — 집에 있는 재료로 바꾸거나 빼도 돼요." if guessed else "")
                    + ("\n소스(드레싱)는 카드의 팁을 보세요 — 재료의 단맛·신맛에 따라 꿀·레몬즙을 조절하면 돼요."
                       if _COMBO.match(dish) and _COMBO.match(dish).group("kind") == "샐러드" else "")
                    + "\n집에 있는 채소나 치즈를 알려 주시면 그 재료에 맞춰 드릴게요.")
        elif guessed:
            # 2026-12-07 GPT 검토: 인절미의 찹쌀처럼 핵심 재료를 '짐작'이라 하면 재료가 불확실하게 읽힌다
            # 2026-12-25: 제목을 찾아보지 않은 요리에도 '검색 결과 제목에는 없던 재료'라고 했다 — 어디서 왔는지만 말한다
            lead += f"\n{'그 밖의 ' if core else ''}핵심 재료: {', '.join(guessed[:4])} — 일반 조리 지식으로 골랐어요."
        # 2026-11-25: 참고한 공개 레시피(참고본)는 출처를 밝힌다 — AI 가 가정용 분량·문장으로 다시 편집한 것
        refs = (record.get("generated") or {}).get("references") or []
        if refs:
            # 2026-12-03: 자체 기본 레시피(house_dessert, public=false)는 '공개 레시피'라고 하지 않는다
            kind = "공개 레시피" if all(r.get("public", True) for r in refs[:3]) else "레시피"
            lead += (f"\n참고한 {kind}: " + ", ".join(f"「{r['title']}」({r['source']})" for r in refs[:3])
                     + " — 그대로 옮기지 않고 AI가 가정용 분량·순서로 다시 정리했어요.")
        flat_dish = re.sub(r"\s+", "", dish)
        both = "수제비" in flat_dish and "칼국수" in flat_dish
        if both:
            # 2026-12-09 GPT 검토('수제비 칼국수 만드는 법'): 두 가지를 합친 칼제비로 읽었다고 밝힌다
            lead = ("수제비와 칼국수 면을 **함께 끓이는 칼제비** 기준으로 만들었어요. 하나만 원하시면 아래를 눌러 주세요.\n"
                    + lead)
        # 결과(카드)가 먼저, 설명은 그 아래 (2026-11-12 사용자: 결과를 먼저 보고 싶어 한다)
        at = next((i + 1 for i, b in enumerate(turn.blocks) if b.get("type") == "recipe_card"), 0)
        turn.blocks.insert(at, B.notice(lead))
        if both:
            turn.blocks.insert(at + 1, B.chips(["수제비 만드는 법", "칼국수 만드는 법", "수제비 반죽 만드는 법"]))
        return turn

    @staticmethod
    def _discovered_name(text, state) -> str | None:
        """A dish name from this session's last search result that the message asks for ('버터떡 만드는 법')."""
        record = state.get("discover") or {}
        flat_text = re.sub(r"\s+", "", text)
        names = [x.get("name") for x in record.get("results") or [] if x.get("name")]
        hits = [n for n in names if re.sub(r"\s+", "", n) in flat_text]
        return max(hits, key=len) if hits else None

    def _discover_dish(self, text, words, state, related=None):
        state.update(mode="recipe", pending=None)
        fallback = "".join(words) or text
        r = self.discovery.dish(text, fallback)
        self._remember_discovery(state, "dish", r)
        dish = r["dish"]
        if r["status"] == "unavailable":
            return RecipeTurn([B.text(f"**{dish}**{_ro_eun(dish)} 공공 레시피에 아직 없고, 외부 검색이 연결되지 않아 원문 레시피를 찾지 못했어요. "
                                      "근거 없는 조리법은 만들어 안내하지 않아요.")], state, "recipe_unavailable")
        if r["status"] == "search_failed":
            return self._search_failed(state, "recipe_discover", f"'{dish}' 레시피")
        alias = ""
        if r.get("full_name"):
            alias = (f"'{r['full_name']}'의 줄임말로 쓰여요(검색 결과에서 함께 쓰임). " if r.get("alias_confirmed") else
                     f"'{r['full_name']}'(으)로 보여요(AI 해석 · 검색 결과로 확인하지 못했어요). ")
        if r["status"] == "no_results":
            return RecipeTurn([B.text(f"**{dish}**{_ro_eun(dish)} {alias}공공 레시피에 아직 없고, 네이버 블로그에서도 레시피 글을 찾지 못했어요. "
                                      f"({r['searched_at']} 검색) 요리 이름을 조금 다르게 말씀해 주세요."),
                               *([B.chips([f"{dish} AI 제안 레시피로 만들기"])] if self.ai_recipes is not None else []),
                               *self._related_blocks(related)], state, "recipe_discover")
        options = [{"label": c["title"] if len(c["title"]) <= 40 else c["title"][:39] + "…", "value": f"link:{n}",
                    "desc": f"{KIND_LABEL.get(c.get('kind'), '블로그')} · {c['source']}", "meta": c.get("date"),
                    "href": c["link"], "image": c.get("thumb"), "source_kind": c.get("kind")}
                   for n, c in enumerate(r["candidates"])]
        kinds = [KIND_LABEL[k] for k in ("blog", "cafearticle", "video") if k in {c.get("kind") for c in r["candidates"]}]
        where = "네이버 블로그" if kinds in ([], ["블로그"]) else "·".join(kinds)
        what = "본문·영상" if "유튜브" in kinds else "본문"
        lead = B.text(f"**{dish}**{_ro_eun(dish)} {alias}공공 레시피에는 아직 없어서, {where}에서 찾은 **제목 기준 레시피 후보**를 "
                      f"보여 드려요. {what}은 확인하지 않았으니 재료·분량은 원문에서 확인해 주세요."
                      + (f"\n{signal_text(r.get('signals')).lstrip(' ·')}" if signal_text(r.get("signals")) else ""))
        lead["data"]["trace"] = {**r["trace"], "candidates": r["candidates"], "alias_posts": r.get("alias_posts")}
        return RecipeTurn([
            lead,
            B.clarify("web", f"{dish} 레시피 후보 (제목 기준)", options,
                      why=f"{'네이버 블로그' if where == '네이버 블로그' else where} 검색 · {r['searched_at']} 기준",
                      layout="cards"),
            B.notice("링크만 찾은 레시피라 재료표·인분 변경·보유량 기록은 아직 연결되지 않아요."),
            B.chips(([f"{dish} AI 제안 레시피로 만들기"] if self.ai_recipes is not None else []) + [f"{dish} 레시피 제목·출처 비교"]
                    + ([f"{dish} 관련 상품 추천"] if r.get("signals") is not None else [])),
            *self._related_blocks(related),
        ], state, "recipe_discover")

    @staticmethod
    def _related_blocks(related):
        if not related:
            return []
        return [B.text(f"관련 공공 레시피(다른 요리예요): {', '.join(related)}"), B.chips([f"{t} 만드는 법" for t in related])]

    def _discover_link(self, url, state):
        state.update(mode="recipe", pending=None)
        r = self.discovery.link(url)
        state["discover"] = {"kind": "link", "status": r["status"], "url": url, "title": r.get("title"),
                             "searched_at": r.get("searched_at")}
        if r["status"] == "unsupported":
            return RecipeTurn([B.text(f"이 링크({r['host']})는 아직 내용을 확인할 수 없는 출처예요. 링크 속 내용은 가져오지 않았어요. "
                                      "요리 이름을 알려 주시면 공공 레시피와 검색에서 찾아볼게요.")], state, "recipe_link")
        if r["status"] == "link_failed":
            return RecipeTurn([B.notice("영상 정보를 가져오지 못했어요. 요리 이름을 알려 주시면 찾아볼게요.", "warn")], state, "recipe_link")
        head = (f"영상은 제목·채널만 확인했어요(YouTube 공개 정보). 영상 속 재료·분량은 확인하지 않았어요.\n"
                f"- 제목: {r['title']}\n- 채널: {r['channel']}")
        if not r.get("dish"):
            return RecipeTurn([B.text(head + "\n제목에서 요리 이름을 찾지 못했어요. 요리 이름을 알려 주세요.")], state, "recipe_link")
        dish = r["dish"]
        note = f"\n제목 속 요리 이름: **{dish}**. 아래에서 찾는 레시피는 이 영상의 원문과 다를 수 있어요."
        text = B.text(head + note)
        text["data"]["trace"] = r.get("trace")
        return RecipeTurn([text, B.chips([f"{dish} 만드는 법"])], state, "recipe_link")

    def _unavailable(self, text, state):
        state["mode"] = "recipe"
        title = self.resolver.title("EPIS:467")
        return RecipeTurn([
            B.text("요청하신 요리는 아직 원문 레시피를 확보하지 못했어요. 근거 없는 조리법은 만들어 안내하지 않아요. "
                   f"요리 이름을 조금 다르게 말씀해 주시거나, 예를 들어 **{title}** 레시피를 볼 수 있어요."),
            B.chips([title + " 만드는 법"]),
        ], state, "recipe_unavailable")

    def easy_view(self, recipe, db) -> tuple[str, dict | None]:
        if self.easy_views is None:
            return "unavailable", None
        try:
            return self.easy_views.ensure(recipe, db, self.resolver.catalog().ingredient_vocab())
        except Exception:  # noqa: BLE001 — the source card is always shown
            return "unavailable", None

    def supplement(self, recipe, db, *, start: bool = True) -> tuple[str, dict | None]:
        if self.supplements is None:
            return "unavailable", None
        try:
            if start:
                return self.supplements.ensure(recipe, db, self.resolver.catalog().ingredient_vocab())
            return self.supplements.peek(recipe, db)
        except Exception:  # noqa: BLE001 — the source card is always shown
            return "unavailable", None

    @staticmethod
    def general_tips(recipe, easy: dict | None) -> dict | None:
        if easy and easy.get("tips"):
            return {"kind": "ai", "label": "일반 조리 제안 · AI", "items": easy["tips"]}
        items = advice.card_tips([i["name"] for i in recipe.ingredients], recipe.step_texts(), recipe.title)
        return {"kind": "curated", "label": "일반 조리 제안", "items": items} if items else None

    def hero(self, recipe, db, *, start: bool = True) -> tuple[str, dict | None]:
        """Source photo when allowed, else an AI image (made in the background, labelled)."""
        if recipe.image:
            return "ready", None   # card() uses the source photo
        if self.ai_images is None:
            return "unavailable", None
        try:
            status, url = (self.ai_images.ensure if start else self.ai_images.peek)(recipe, db)
        except Exception:  # noqa: BLE001
            return "unavailable", None
        from app.services.recipe_chat.ai_image import LABEL

        return status, ({"src": url, "kind": "ai", "label": LABEL} if url else None)

    def stock_of(self, recipe, db, recipe_sid) -> dict:
        if not recipe_sid or db is None:
            return {}
        try:
            review = self._read_review(db, recipe_sid, recipe)
        except Exception:  # noqa: BLE001 — the card is shown without recorded answers
            return {}
        return {r["material"]["context"]["ingredient_id"]: r["record"]["state"] for r in review}

    def card_for(self, recipe, db, cup_ml=None, recipe_sid=None, servings=None) -> dict:
        generated = None
        if recipe.source_level == "ai_suggestion":      # already AI text: nothing to edit or supplement
            (status, easy), (supp_status, supp) = [("unavailable", None)] * 2
            # 2026-11-12: 결과물을 미리 그려 볼 수 있게 AI 예시 이미지(백그라운드 생성 · 'AI 생성 예시 이미지' 표시)
            hero_status, hero = self.hero(recipe, db)
            record = self.ai_recipes.get(recipe.recipe_id) if self.ai_recipes is not None else None
            generated = (record or {}).get("generated")
        else:
            status, easy = self.easy_view(recipe, db)
            hero_status, hero = self.hero(recipe, db)
            supp_status, supp = self.supplement(recipe, db)
        card = recipe.card(cup_ml=cup_ml, easy=easy, easy_status=status, general_tips=self.general_tips(recipe, easy),
                           supplement=supp, supplement_status=supp_status,
                           stock=self.stock_of(recipe, db, recipe_sid), hero=hero, hero_status=hero_status,
                           servings_target=servings)
        if recipe.source_level == "ai_suggestion":
            card["generated"] = generated
            # 2026-12-09 GPT 검토(LA갈비): 색·육즙으로 익힘 판정 금지 · 담금·재움은 냉장 — AI 단계에만 (원문은 그대로)
            from app.services.recipe_chat import food_safety

            card = food_safety.apply(card)
        return card

    def _show_recipe(self, recipe, state, alternatives, db=None, recipe_sid=None, *, stage="recipe_guide"):
        changed = state.get("recipe_id") != recipe.recipe_id
        state.update(mode="recipe", recipe_id=recipe.recipe_id, pending=None)
        if changed:
            state["last_stock_ingredient_id"] = None
            state["cup_ml"] = None
            state["servings"] = None
        cup_ml = state.get("cup_ml")
        card = self.card_for(recipe, db, cup_ml, recipe_sid, state.get("servings"))
        # 2026-10-30: follow-ups are 2–3 questions about *this* answer (no similar-recipe list / long hints)
        blocks = [B.recipe_card(card)]
        if more := big_batch.guide(card, servings_mod.base(recipe.meta), state.get("servings")):
            blocks.append(B.text(more))
        chips = self._follow_ups(recipe, card)
        if chips:
            blocks.append(B.chips(chips))
        return RecipeTurn(blocks, state, stage)

    def _at_servings(self, turn: RecipeTurn, text: str, db, recipe_sid) -> RecipeTurn:
        """'김치찌개 30인분 만드는 법' — 연 레시피를 말한 인원으로 맞춘다. 말한 인원이 없거나 이미 그 인원이면 그대로."""
        entry = self.resolver.get(turn.state.get("recipe_id"))
        at = next((k for k, b in enumerate(turn.blocks) if b["type"] == "recipe_card"), None)
        if entry is None or at is None:
            return turn
        n, base = servings_mod.wanted(text, count=servings_mod.unit(entry.meta) != "인분"), servings_mod.base(entry.meta)
        if n is None or n == self._current_servings(entry, turn.state)[0]:
            return turn
        if base is None or not 1 <= n <= servings_mod.MAX_SERVINGS:
            turn.blocks.insert(at, B.notice(
                "이 레시피는 원문에 기준 인분이 없어 분량을 바꾸지 못했어요. 원문 분량 그대로예요." if base is None else
                f"{n}인분은 한 번에 계산하지 못해요. 1~{servings_mod.MAX_SERVINGS}인분까지 바꿔 드려요. 아래는 {self._current_servings(entry, turn.state)[0]}인분 분량이에요."))
            return turn
        turn.state["servings"] = None if n == base else n
        shown = self._show_recipe(entry, turn.state, [], db, recipe_sid)
        # 카드에 딸린 안내와 버튼은 바꾼 인원의 것으로 갈아 끼운다
        rest = [b for b in turn.blocks[at + 1:] if big_batch.TITLE not in str(b["data"].get("md") or "")
                and not (b["type"] == "chips" and re.match(r"\d+(?:인분|개 분량)으로 바꿔 줘", (b["data"].get("items") or [""])[0]))]
        lead = [] if n == base else [B.text(f"**{n}인분**으로 계산했어요. 원문 {base}인분 분량의 {_times(Fraction(n, base))}예요.")]
        turn.blocks = [*turn.blocks[:at], *lead, *shown.blocks, *rest]
        return turn

    def again(self, entry, text: str, state: dict, db, recipe_sid) -> RecipeTurn:
        """연 레시피를 이름 없이 다시 부탁한 말('30인분 만드는 방법'). 인원을 말했으면 그 인원으로 보인다."""
        return self._worded(self._at_servings(self._show_recipe(entry, state, [], db, recipe_sid), text, db, recipe_sid))

    @staticmethod
    def _follow_ups(recipe, card) -> list[str]:
        chips = []
        base = servings_mod.base(recipe.meta)
        if base:
            now = int(card["servings"].rstrip("인분")) if card.get("servings_scaled") else base
            chips.append(f"{base}인분으로 바꿔 줘" if big_batch.is_many(base, now) else "1인분으로 바꿔 줘" if now != 1 else f"{base if base != 1 else 2}인분으로 바꿔 줘")
        names = {m["name"] for m in recipe.materials()}
        sub = next((n for n in SUBSTITUTE_CANDIDATES if n in names), None)
        if sub:
            chips.append(f"{sub} 대신 쓸 수 있는 재료는?")
        if card.get("shortage"):
            chips.append("부족한 재료 상품 보여줘")
        return chips[:3]

    def _weight_scale(self, recipe, m, state):
        """'유자 2kg 기준으로 바꿔 줘' — 그 재료의 레시피 무게(원문 분량) 대비 배수로 모든 재료를 다시 계산해 짧은 목록으로.
        카드와 남은 양 기록은 원문 분량 그대로(인분 바꾸기와 같은 방식). 레시피에 그 재료가 무게로 없으면 None(다른 처리로)."""
        from fractions import Fraction

        from app.services.recipe_chat import dish_shopping as dish_mod
        from app.services.recipe_chat.recipes import display_amount

        want_name = re.sub(r"\s+", "", m.group("name"))
        unit = {"킬로": "kg", "리터": "L", "ml": "mL"}.get(m.group("unit"), m.group("unit"))
        try:
            target = Fraction(m.group("num")) * (1000 if unit in ("kg", "L") else 1)
        except (ValueError, ZeroDivisionError):
            return None
        base_unit = "g" if unit in ("kg", "g") else "mL"
        main = None
        for i in recipe.ingredients:
            name = re.sub(r"\(.*?\)", "", i["name"]).strip()
            got = re.fullmatch(r"\s*(?:약\s*)?(\d+(?:\.\d+)?)\s*(g|kg|ml|mL|L)\s*", str(i["amount"] or ""))
            if not got or not name or re.sub(r"\s+", "", name) not in want_name and want_name not in re.sub(r"\s+", "", name):
                continue
            v, u = Fraction(got.group(1)), got.group(2)
            v, u = (v * 1000, "g") if u == "kg" else (v * 1000, "mL") if u == "L" else (v, "mL" if u.lower() == "ml" else u)
            if u == base_unit and v > 0:
                main = (name, v)
                break
        if main is None or target <= 0:
            return None
        factor = target / main[1]
        if factor == 1:
            head = f"**{main[0]} {dish_mod.fmt(Decimal(main[1].numerator) / main[1].denominator, base_unit)}**이면 레시피 분량 그대로예요."
            lines = []
        else:
            shown = dish_mod.fmt(Decimal(target.numerator) / target.denominator, base_unit)
            times = f"{float(factor):g}"
            head = f"**{main[0]} {shown}** 기준 재료예요. 레시피 분량에 **{times}배**를 곱했어요."
            lines = []
            for i in recipe.ingredients:
                scaled = servings_mod.scale(i["amount"], factor)
                lines.append(f"- {i['name']} **{scaled}** (레시피 {display_amount(i['amount'])})" if scaled
                             else f"- {i['name']} {display_amount(i['amount']) or '분량 표기 없음'} (그대로)")
        note = ("'약간'과 숟가락·컵 단위는 그대로 두었어요. 조리 순서는 같고, 양이 많으면 끓이거나 졸이는 시간이 길어질 수 있어요. "
                "레시피 카드와 남은 양 기록은 원래 분량 그대로예요.")
        main_now = dish_mod.fmt(Decimal(main[1].numerator) / main[1].denominator, base_unit)
        chips = [f"{main[0]} {dish_mod.fmt(Decimal(main[1].numerator * k) / main[1].denominator, base_unit)} 기준으로 바꿔 줘"
                 for k in (2, 3) if main[1] * k != target]
        if factor != 1:
            chips = [f"{main[0]} {main_now} 기준으로 바꿔 줘"] + chips
        state["mode"] = "recipe"
        return RecipeTurn([B.text(head + ("\n" + "\n".join(lines) if lines else "") + "\n\n" + note), B.chips(chips[:3])],
                          state, "recipe_weight_scale")

    def _servings(self, recipe, target, state):
        """인분 변경: a compact ingredient list (not the whole recipe again); the card keeps the choice."""
        state["mode"] = "recipe"
        base = servings_mod.base(recipe.meta)
        if base is None:
            # 2026-12-11 사용자 PDF '해물파전 2인분 준비할래': 안내만 하고 끝났다 — 다음에 할 일을 함께
            return RecipeTurn([B.notice("이 레시피는 원문에 기준 인분이 없어 분량을 바꿔 계산할 수 없어요. 원문 분량 그대로 안내할게요."),
                               B.text("집에 있는 재료를 알려 주시면(예: 쪽파 없어, 오징어 200g 있어) 살 재료만 추려 드려요."),
                               B.chips(["부족한 재료만 보여줘", "지금 조건 정리해 줘"])],
                              state, "recipe_servings")
        state["servings"] = None if target == base else target
        card = recipe.card(servings_target=state["servings"])
        lines = []
        for i in card["ingredients"]:
            if i["scaled"]:
                lines.append(f"- {i['name']} **{i['amount']}** (원문 {i['source_amount']})")
            else:
                lines.append(f"- {i['name']} {i['amount'] or '분량 표기 없음'} (원문 그대로)")
        if target == base:
            head = f"원문 기준인 **{base}인분** 분량으로 되돌렸어요."
        else:
            from fractions import Fraction

            head = f"**{target}인분** 기준 재료예요. 원문 {base}인분 분량의 {_times(Fraction(target, base))}예요."
        # 2026-10-30: short — one line of caveats; the card keeps the choice
        note = "'약간'과 컵 단위는 그대로 두었고, 남은 양 기록은 바뀌지 않아요."
        other = [f"{base}인분으로 바꿔 줘" if target != base else "1인분으로 바꿔 줘"]
        more = big_batch.guide(card, base, target)
        if more:
            other.insert(0, f"{target}인분 만드는 순서 보여 줘")
        return RecipeTurn([B.text(head + "\n" + "\n".join(lines) + "\n\n" + note), *([B.text(more)] if more else []), B.chips(other)],
                          state, "recipe_servings")

    @staticmethod
    def _current_servings(recipe, state) -> tuple[int | None, int | None]:
        """(current servings, source servings).  current = source unless the customer changed it."""
        base = servings_mod.base(recipe.meta)
        return (state.get("servings") or base), base

    def _need(self, recipe, material, state) -> dict:
        """The requirement shown in follow-up answers, at the current servings (source amount kept as context)."""
        from fractions import Fraction

        current, base = self._current_servings(recipe, state)
        source = material["quantity"]
        scaled = None
        if material.get("quantity_known") and current and base and current != base:
            scaled = servings_mod.scale(source, Fraction(current, base))
        return {"current": current, "base": base, "source": source, "amount": scaled or source,
                "scaled": bool(scaled)}

    def _need_line(self, recipe, material, state) -> str:
        need = self._need(recipe, material, state)
        look = ""
        if need["scaled"]:
            return (f"현재 {need['current']}인분 기준 {_topic(material['name'])} **{need['amount']}**{_copula(need['amount'])} "
                    f"(원문 {need['base']}인분 {need['source']}).{look}")
        if need["base"] and material.get("quantity_known"):
            return f"원문 {need['base']}인분 기준 {_topic(material['name'])} **{need['source']}**{_copula(need['source'])}.{look}"
        return f"원문 분량: {material['name']} {need['source']}"

    def _servings_question(self, recipe, found, text, state, recipe_sid=None, db=None):
        """A servings question — answered, never changes the state.  Two different questions:
        * 식사량 ("1인분이면 충분할까요?", "혼자 먹기에 양이 적을까요?"): what the current portion is, then one
          short question about who / what it is for — no blanket "tell me per ingredient"
        * 보유 재료 ("지금 있는 재료로 1인분 만들 수 있어요?", "생크림 1인분이면 충분해요?"): the requirement at
          that servings next to the amounts the customer recorded, compared only when the units match"""
        state["mode"] = "recipe"
        current, base = self._current_servings(recipe, state)
        n = found.get("target") or current
        if base is None:
            return RecipeTurn([B.text("이 레시피는 원문에 기준 인분이 없어요. 분량은 원문 그대로 안내하고 있어요.")],
                              state, "recipe_servings_question")
        named = parsing.mentioned_materials(text, recipe.materials())
        if named or servings_mod.asks_about_stock(text):
            return self._servings_stock_question(recipe, n, current, named, state, recipe_sid, db)
        # 식사량: explain the portion of the current recipe; ask one thing
        probe = {**state, "servings": n if n != base else None}
        main = next((m for m in recipe.materials() if m.get("quantity_known") and parsing.requirement_amount(m["quantity"])), None)
        portion = ""
        if main:
            need = self._need(recipe, main, probe)
            portion = f" {n}인분이면 {_topic(main['name'])} {need['amount']}{_copula(need['amount'])}."
        head = (f"이 레시피의 {n}인분은 원문 {base}인분 분량을 {n}/{base}로 나눠 계산한 양이에요.{portion} "
                if n != base else f"원문이 {base}인분 기준이에요.{portion} ")
        head += "원문에 1인분 식사량 기준이 따로 있지 않아, 배가 부를지는 드시는 분에 따라 달라요."
        now = " 인분은 바꾸지 않았어요." if n == current else f" 지금 화면은 {current}인분 기준이고, 인분은 바꾸지 않았어요."
        ask = " 몇 분이 드시나요? 한 끼 식사인지, 곁들여 드실 건지 알려 주시면 인분을 맞춰 드릴게요."
        chips = [f"{n}인분으로 바꿔 줘"] if n != current else []
        chips += [f"{k}인분으로 바꿔 줘" for k in (n + 1,) if k != current and k <= servings_mod.MAX_SERVINGS]
        return RecipeTurn([B.text(head + now + ask)] + ([B.chips(chips[:2])] if chips else []),
                          state, "recipe_servings_question")

    def _servings_stock_question(self, recipe, n, current, named, state, recipe_sid, db):
        probe = {**state, "servings": n}
        try:
            review = self._read_review(db, recipe_sid, recipe) if db is not None and recipe_sid else []
        except Exception:  # noqa: BLE001
            review = []
        stocks = {r["material"]["context"]["ingredient_id"]: r["record"]["state"].get("direct_stock") for r in review}
        from fractions import Fraction

        # without a named ingredient: only those with a number to compare ('약간' cannot be compared)
        targets = named or [m for m in recipe.materials()
                            if m.get("quantity_known") and servings_mod.scale(m["quantity"], Fraction(1))]
        lines, missing = [], []
        for m in targets:
            need = self._need(recipe, m, probe)
            stock = stocks.get(m["context"]["ingredient_id"])
            req = parsing.requirement_amount(need["amount"]) if m.get("quantity_known") else None
            if stock is None:
                missing.append(m["name"])
                if named:
                    lines.append(f"- {m['name']}: {n}인분 필요량 {need['amount']} · 남은 양은 아직 모르겠어요")
                continue
            have = parsing.stock_display(stock)
            if stock["unit"] in UNCLEAR_UNITS:
                size = "컵" if stock["unit"] == "컵" else "숟가락"
                lines.append(f"- {m['name']}: {n}인분 필요량 {need['amount']} · 남은 양 {have} → {size} 크기 기준이 없어 비교는 보류했어요")
            elif req and req[1] == stock["unit"]:
                diff = Decimal(req[0]) - Decimal(stock["amount"])
                cmp = f"{_fmt(diff)}{req[1]} 적어요" if diff > 0 else "필요량 이상이에요"
                lines.append(f"- {m['name']}: {n}인분 필요량 {need['amount']} · 남은 양 {have} → 참고 계산상 {cmp}")
            else:
                lines.append(f"- {m['name']}: {n}인분 필요량 {need['amount']} · 남은 양 {have} → 단위가 달라(컵 기준 없음) 비교하지 않았어요")
        text = f"**{n}인분** 기준으로 남은 재료와 비교해 봤어요 (참고 계산 · 충분·부족 답변은 바꾸지 않았어요)."
        if lines:
            text += "\n" + "\n".join(lines)
        if missing and not named:
            text += f"\n남은 양을 아직 모르는 재료: {', '.join(missing[:6])}" + (" 등" if len(missing) > 6 else "")
            text += f". 예: **{missing[0]} {_unit_hint(recipe, missing[0])} 있어요**처럼 알려 주시면 비교해 드릴게요."
        now = "" if n == current else f"\n지금 화면은 {current}인분 기준이고, 인분은 바꾸지 않았어요."
        return RecipeTurn([B.text(text + now)], state, "recipe_servings_question")

    def _servings_unclear(self, recipe, found, state):
        """Several numbers / a range / no change wording: ask instead of guessing."""
        state["mode"] = "recipe"
        options = [n for n in found.get("mentioned") or [] if n] or []
        current, _base = self._current_servings(recipe, state)
        if len(options) == 1 and options[0] == current:
            # 2026-12-11 사용자 PDF '해물파전 2인분 준비할래' — 이미 2인분인데 '몇 인분으로 바꿀까요?'라고 되물었다
            return RecipeTurn([B.text(f"지금 레시피가 이미 **{current}인분** 기준이에요. 집에 있는 재료를 알려 주시면 "
                                      "살 재료만 추려 드려요 (예: 쪽파 없어, 오징어 200g 있어)."),
                               B.chips(["부족한 재료만 보여줘", "지금 조건 정리해 줘"])], state, "recipe_servings_same")
        if found.get("reason") == "range":
            text = f"인분은 1~{servings_mod.MAX_SERVINGS} 사이의 한 숫자로 알려 주세요. 예: **3인분으로 바꿔 줘**"
        else:
            text = "몇 인분으로 바꿀까요? 아직 바꾸지 않았어요."
        return RecipeTurn([B.text(text)] + ([B.chips([f"{n}인분으로 바꿔 줘" for n in options][:3])] if options else []),
                          state, "recipe_servings_confirm")

    def _cup_basis(self, recipe, value, state, db=None, recipe_sid=None):
        ml = int(value)
        if not CUP_BASIS_RANGE[0] <= ml <= CUP_BASIS_RANGE[1]:
            return RecipeTurn([B.notice(f"컵 기준은 {CUP_BASIS_RANGE[0]}~{CUP_BASIS_RANGE[1]}mL 사이로 알려 주세요.", "warn")],
                              state, "recipe_guide")
        state["cup_ml"] = str(ml)
        turn = self._show_recipe(recipe, state, [], db, recipe_sid)
        turn.blocks.insert(0, B.notice(f"1컵={ml}mL 기준으로 '컵' 분량의 참고값을 함께 보여 드려요. "
                                       "원문이 정한 값이 아니라서 충분·부족 판단에는 쓰지 않아요."))
        return turn

    # ── stock ─────────────────────────────────────────────
    def stock_view(self, state: dict, recipe_sid: str, db) -> dict[str, dict] | None:
        """레시피 재고 기록(DB)을 재료 이름별로 — 준비 재료 카드·조건 정리·부족한 재료가 같은 기록을 보게 한다
        (2026-12-12 '재료 기록 통합'). 열린 레시피가 없거나 읽지 못하면 None.
        {이름: {"status": absent|short|enough|have|None, "stock": '200g'|None, "need": 지금 인분 기준 필요량, "known": bool}}"""
        recipe_id = state.get("recipe_id")
        if not recipe_id or db is None:
            return None
        entry = self.resolver.get(recipe_id)
        if entry is None:
            return None
        try:
            review = self._read_review(db, recipe_sid, entry)
        except Exception:  # noqa: BLE001
            return None
        status_of = {"CUSTOMER_REPORTED_ABSENT": "absent", "CUSTOMER_REPORTED_SHORT": "short",
                     "CUSTOMER_REPORTED_ENOUGH": "enough", "REQUIREMENT_UNRESOLVED": "have", "ASK_SUFFICIENCY": "have"}
        out = {}
        for row in review:
            m, st = row["material"], row["record"]["state"]
            stock = st.get("direct_stock") or {}
            need = self._need(entry, m, state)
            out[m["name"]] = {"status": status_of.get(st.get("status")),
                              "stock": parsing.stock_display(stock) if stock.get("amount") else None,
                              "need": need["amount"] if m.get("quantity_known") else None,
                              "known": bool(m.get("quantity_known"))}
        from app.services.chat import recipe_talk

        return recipe_talk.to_shown(out, state)

    def _read_review(self, db, recipe_sid, entry):
        with db.read() as conn:
            store = RecipeSessionStore(conn, self.sql)
            return [dict(material=m, record=open_state(store, recipe_sid, m["context"])) for m in entry.materials()]

    def _stock(self, entry, text, named, found, state, recipe_sid, db):
        materials = entry.materials()
        found = parsing.drop_negated(text, found)
        if len(named) > 1 or len(found) > 1:
            return RecipeTurn([B.notice("한 번에 재료 하나의 남은 양만 알려 주세요. 예: **생크림 100mL 있어요**")],
                              state, "recipe_stock_unclear")
        amount, unit, said = found[0]
        correction = not named
        if correction:
            target_id = state.get("last_stock_ingredient_id")
            material = next((m for m in materials if m["context"]["ingredient_id"] == target_id), None)
            if material is None:
                return RecipeTurn([B.notice("어떤 재료의 양인지 알려 주세요. 예: **생크림 200mL예요**")],
                                  state, "recipe_stock_unclear")
            message = f"{material['name']} 정정: {text}"
        else:
            material = named[0]
            # '고기 80g 있어요' → 쇠고기: the stored evidence names the recipe ingredient and keeps the words
            message = text if material["name"] in text else f"{material['name']} (입력: {text})"
        try:
            review = self._read_review(db, recipe_sid, entry)
        except Exception:  # noqa: BLE001
            return _storage_failed(state)
        row = next(r for r in review if r["material"]["context"] == material["context"])
        previous = row["record"]["state"].get("direct_stock")
        # 2026-10-30: a correction in another unit ('아니, 1컵이에요' after 30g) replaces the amount — the customer
        # is correcting the same ingredient, so asking again would only be a chore
        try:
            proposal = with_said(validate_proposal(dict(operation="set", ingredient=material["name"], amount=amount, unit=unit),
                                                   materials, message), said)
        except ValueError as exc:
            return RecipeTurn([B.notice(str(exc), "warn")], state, "recipe_stock_unclear")
        return self._stock_write(entry, material, proposal, row["record"]["revision"], previous, state, recipe_sid)

    STATUS_LABEL = {"CUSTOMER_REPORTED_ABSENT": "없음", "CUSTOMER_REPORTED_SHORT": "부족",
                    "CUSTOMER_REPORTED_ENOUGH": "충분"}

    def _which_material(self, entry, text, amb, state, *, query=False):
        """'버터' fits two ingredients: a concrete choice question — each with its use and amount."""
        word, hits = amb
        state["mode"] = "recipe"
        rows = []
        for m in hits[:4]:
            need = self._need(entry, m, state)
            rows.append(f"- **{m['name']}** — 필요량 {need['amount'] or '분량 표기 없음'}")
        if query:
            ask = f"어느 {advice._josa(word, ('을', '를'))} 확인할까요?"
            chips = [f"{m['name']} 보유량 얼마로 기록돼 있어요?" for m in hits[:4]]
        else:
            ask = f"어느 {word}에 대한 말씀인가요? 고르시면 그 재료에 기록할게요. 아직 아무것도 바꾸지 않았어요."
            rest = text
            for m in hits:
                rest = rest.replace(m["name"], "")
            tail = re.sub(rf"^.*?{re.escape(word)}\s*(은|는|이|가|을|를|도)?\s*", "", rest, count=1).strip() or text
            chips = [f"{m['name']} {tail}" for m in hits[:4]]
        lead = f"이 레시피에는 **{word}**{'가' if not _has_batchim(word) else '이'} {len(hits)}가지 있어요.\n" + "\n".join(rows) + f"\n{ask}"
        return RecipeTurn([B.text(lead), B.chips(chips)], state, "recipe_which_material")

    def _stock_query(self, entry, text, state, recipe_sid, db):
        """The recorded amount as stored (the customer's words), then — separately — the current requirement."""
        state["mode"] = "recipe"
        materials = entry.materials()
        named = parsing.mentioned_materials(text, materials)
        if not named:
            amb = parsing.ambiguous_materials(text, materials)
            if amb:
                return self._which_material(entry, text, amb, state, query=True)
        try:
            review = self._read_review(db, recipe_sid, entry) if db is not None and recipe_sid else []
        except Exception:  # noqa: BLE001
            return _storage_failed(state)
        states = {r["material"]["context"]["ingredient_id"]: r["record"]["state"] for r in review}
        targets = named or [m for m in materials if (states.get(m["context"]["ingredient_id"]) or {}).get("direct_stock")
                            or (states.get(m["context"]["ingredient_id"]) or {}).get("status") in self.STATUS_LABEL
                            or _about_amount(state, m["name"], states.get(m["context"]["ingredient_id"]) or {}, None)]
        if not targets:
            return RecipeTurn([B.text("아직 기록된 보유량이 없어요. 예: **" + materials[0]["name"] + " "
                                      + _unit_hint(entry, materials[0]["name"]) + " 있어요**처럼 알려 주시면 기록할게요.")],
                              state, "recipe_stock_query")
        lines, needs = [], []
        for m in targets[:6]:
            st = states.get(m["context"]["ingredient_id"]) or {}
            stock = st.get("direct_stock")
            judged = self.STATUS_LABEL.get(st.get("status"))
            if stock:
                have = parsing.stock_display(stock)
                line = f"**{m['name']}** 보유량은 **{have}**{_ro(have)} 기록돼 있어요."
            elif st.get("status") in _HAVE_STATUS:
                line = f"**{m['name']}**{'은' if _has_batchim(m['name']) else '는'} 집에 있다고 적어 두었어요. 정확한 양은 아직 몰라요."
            else:
                line = f"**{m['name']}** 보유량은 아직 기록돼 있지 않아요."
            if about := _about_amount(state, m["name"], st, stock):
                stock, line = None, f"**{m['name']}** 보유량은 어림으로 **{about}**{_ro(about)} 적어 두었어요."
            if judged:
                line += f" 충분·부족은 '{judged}'으로 답하셨어요."
            lines.append(line)
            need = self._need(entry, m, state)
            if not m.get("quantity_known") or not need["amount"]:
                needs.append(f"- {m['name']}: 레시피에 필요한 양이 적혀 있지 않아요")
                continue
            basis = f"{need['current']}인분" if need["current"] else "레시피"
            cmp = ""
            req = parsing.requirement_amount(need["amount"])
            if stock and req and req[1] == stock["unit"]:
                diff = Decimal(req[0]) - Decimal(stock["amount"])
                cmp = (f" → 기록된 양보다 {_fmt(diff)}{req[1]} 더 필요해요(참고 계산)" if diff > 0 else
                       " → 기록된 양으로 충분한 양이에요(참고 계산)")
            elif stock:
                cmp = (" → 레시피의 컵 용량이 정해져 있지 않아 비교하지 않았어요" if "컵" in need["amount"] else
                       " → 단위가 달라 비교하지 않았어요")
            needs.append(f"- {m['name']}: 현재 {basis} 기준 {need['amount']}{cmp}")
        out = "\n".join(lines) + "\n\n**현재 필요량** (따로 안내 · 기록은 바꾸지 않았어요)\n" + "\n".join(needs)
        return RecipeTurn([B.text(out)], state, "recipe_stock_query")

    def _stock_llm(self, entry, text, state, recipe_sid, db):
        materials = entry.materials()
        try:
            proposal = self.stock_interpreter(text, materials)
        except Exception:  # noqa: BLE001 — 까닭(설정·시간 초과·검사)은 안쪽 말이라 보이지 않는다 (2026-12-26)
            name = next((m["name"] for m in parsing.mentioned_materials(text, materials)), materials[0]["name"])
            return RecipeTurn([B.notice(f"**{name}** 남은 양을 숫자로 알려 주시면 기록할게요. 예: **{name} {_unit_hint(entry, name)} 있어요**. "
                                        "보유량은 바꾸지 않았어요.", "warn")], state, "recipe_stock_unclear")
        material = next(m for m in materials if m["context"]["ingredient_id"] == proposal["ingredient_id"])
        try:
            review = self._read_review(db, recipe_sid, entry)
        except Exception:  # noqa: BLE001
            return _storage_failed(state)
        row = next(r for r in review if r["material"]["context"] == material["context"])
        return self._stock_write(entry, material, proposal, row["record"]["revision"],
                                 row["record"]["state"].get("direct_stock"), state, recipe_sid)

    def _stock_write(self, entry, material, proposal, revision, previous, state, recipe_sid):
        sql = self.sql

        def write(conn):
            save_direct(RecipeSessionStore(conn, sql), recipe_sid, material, proposal, revision)

        state["last_stock_ingredient_id"] = material["context"]["ingredient_id"]
        amount = parsing.stock_display(proposal)
        if previous and (previous["amount"], previous["unit"]) != (proposal["amount"], proposal["unit"]):
            head = (f"**{material['name']}** 보유량을 {parsing.stock_display(previous)}에서 "
                    f"**{amount}**{_ro(amount)} 바꿨어요.")
        else:
            head = f"**{material['name']} {amount}**{_ro(amount)} 기록했어요."
        # 2026-10-30: the requirement is the one at the *current* servings; the stored amount itself is never scaled
        # 2026-10-30 (user decision): short; when no exact comparison is possible, say so and stop —
        # no question back to the customer (충분·부족 is optional, offered as chips only)
        need = self._need(entry, material, state)
        req = parsing.requirement_amount(need["amount"]) if material["quantity_known"] else None
        basis = f"{need['current']}인분" if need["current"] else "원문"
        if proposal["unit"] in UNCLEAR_UNITS:
            # stored as said; the size of the customer's cup / spoon is unknown → no conversion, no 충분·부족
            size = "컵" if proposal["unit"] == "컵" else "숟가락"
            if material["quantity_known"] and need["amount"]:
                tail = f"{basis} 필요량은 {need['amount']}{_copula(need['amount'])}. {size} 크기 기준이 없어 정확한 비교는 보류했어요."
            else:
                tail = f"{size} 크기 기준이 없어 정확한 비교는 보류했어요."
        elif req and req[1] == proposal["unit"]:
            diff = Decimal(req[0]) - Decimal(proposal["amount"])
            if diff > 0:
                tail = f"{basis} 필요량 {need['amount']}보다 {_fmt(diff)}{req[1]} 적어요(참고 계산)."
            elif diff == 0:
                tail = f"{basis} 필요량 {advice._josa(need['amount'], ('과', '와'))} 같아요(참고 계산)."
            else:
                tail = f"{basis} 필요량 {need['amount']}보다 {_fmt(-diff)}{req[1]} 많아요(참고 계산)."
        elif "컵" in need["amount"]:
            tail = "원문 컵 용량이 없어 정확한 비교는 어려워요."
        elif not material["quantity_known"]:
            tail = "원문에 필요한 양이 없어 비교하지 않았어요."
        else:
            tail = f"{basis} 필요량({need['amount']})과 단위가 달라 비교하지 않았어요."
        return RecipeTurn([], state, "recipe_stock_saved", writes=[write],
                          write_success_blocks=[B.notice(f"{head} {tail}"),
                                                B.chips([f"{material['name']} 충분해요", f"{material['name']} 부족해요"])])

    def _pack_ratio(self, text, named, state):
        found = [a for a in parsing.amounts(text) if a[1] == "mL"]
        pct = parsing.percent(text)
        name = named[0]["name"] if named else "재료"
        if len(found) == 1 and pct is not None:
            try:
                value = preview_stock(found[0][0], pct)
            except ValueError as exc:
                return RecipeTurn([B.notice(str(exc), "warn")], state, "recipe_pack_ratio")
            return RecipeTurn([
                B.notice(f"포장 전체 {found[0][0]}mL × 남은 비율 {pct}% = 약 **{value}mL** (참고 계산)\n"
                         "포장 용량·잔량 비율은 직접 확인한 남은 양과 따로 다뤄요. 이 값을 남은 양으로 기록하려면 아래를 눌러 주세요."),
                B.chips([f"{name} {value}mL 있어요"]),
            ], state, "recipe_pack_ratio")
        return RecipeTurn([B.notice("포장 전체 용량(mL)과 남은 비율(%)을 함께 알려 주세요. 예: **생크림 500mL 팩에 40% 남았어요**")],
                          state, "recipe_pack_ratio")

    # ── 여러 재료를 한 문장에 · 스테이크 상담 (2026-12-21 사용자 PDF) ────────────────
    def facts_turn(self, text: str, state: dict, recipe_sid: str, db) -> RecipeTurn | None:
        from app.services.chat import recipe_talk

        return self._swapped(self._facts_turn(recipe_talk.to_source(text, state), state, recipe_sid, db))

    def _facts_turn(self, text: str, state: dict, recipe_sid: str, db) -> RecipeTurn | None:
        """절마다 재료·수량·있음/없음을 나눠 기록하고, 열린 스테이크 레시피의 이어지는 말에 답한다. 아니면 None."""
        from app.services.recipe_chat import ingredient_facts as fx
        from app.services.recipe_chat import meat_plan as mp

        entry = self.resolver.get(state.get("recipe_id"))
        if entry is None or db is None or parsing.is_recipe_request(text):
            return None
        state = deepcopy(state)
        materials = entry.materials()
        if m := _ASK_HAVE.match(text.strip()):
            # 2026-12-21: '소금은 있어?'는 묻는 말이다 — '있음'으로 저장하지 않고 기록을 읽어 답한다
            hit = [x["name"] for x in materials if m["w"] in x["name"]]
            if len(hit) == 1:
                row = (self.stock_view(state, recipe_sid, db) or {}).get(hit[0]) or {}
                said = (f"{row['stock']} 있다고 하셨어요" if row.get("stock") else
                        {"absent": "없다고 하셨어요", "have": "있다고 하셨어요 (양은 아직 몰라요)", "short": "부족하다고 하셨어요",
                         "enough": "충분하다고 하셨어요"}.get(row.get("status"), "집에 있는지 아직 말씀하지 않으셨어요"))
                need = f" 레시피에는 {row['need']} 필요해요." if row.get("need") else ""
                return RecipeTurn([B.text(f"**{hit[0]}**{_eun(hit[0])} {said}.{need}")], state, "recipe_answer")
        kept = state.get("recipe_facts") or {}
        rf = dict(kept) if kept.get("recipe_id") == entry.recipe_id else {"recipe_id": entry.recipe_id}
        facts = fx.read(text, materials)
        steak = mp.read(text) if mp.applies(entry) else None
        fix = fx.piece_fix(text) if not facts and (rf.get("swap") or state.get("last_stock_ingredient_id")) else None
        if not fx.handles(text, facts):
            facts = []
        if not facts and not steak and not fix:
            return None
        if fix:
            return self._piece_fix(entry, text, fix, rf, state, recipe_sid, db)
        blocks, writes, lines, chips = [], [], [], []
        if facts:
            got = self._facts_write(entry, text, facts, rf, state, recipe_sid, db)
            if isinstance(got, RecipeTurn):
                return got
            writes, lines, state = got
        state.update(mode="recipe", pending=None)
        stock = dict(self.stock_view(state, recipe_sid, db) or {})
        if steak:
            md, chips, state = self._steak_say(entry, text, steak, rf, stock, state)
            if md:
                lines = [md] if steak.get("people") else lines + ([""] if lines else []) + [md]
        state["recipe_facts"] = rf
        if lines:
            blocks.append(B.text("\n".join(lines)))
        if chips:
            blocks.append(B.chips(chips))
        if writes:      # 저장이 된 뒤에만 '적었어요'라고 말한다
            return RecipeTurn([], state, "recipe_facts", writes=writes, write_success_blocks=blocks)
        return RecipeTurn(blocks, state, "recipe_facts")

    def _facts_write(self, entry, text, facts, rf, state, recipe_sid, db):
        """읽은 재료마다 재고 기록을 하나씩 — (writes, 답 줄, state). 저장소를 읽지 못하면 RecipeTurn."""
        from app.services.chat import state_log
        from app.services.recipe_chat import ingredient_facts as fx

        try:
            review = self._read_review(db, recipe_sid, entry)
        except Exception:  # noqa: BLE001
            return _storage_failed(state)
        rows = {r["material"]["name"]: r for r in review}
        ctx_id = f"dish:{entry.title}"
        writes, lines = [], ["말씀하신 대로 재료마다 나눠 적었어요."]
        ask_basis = None
        for f in facts:
            row = rows[f["name"]]
            material, before = row["material"], row["record"]["state"]
            was = parsing.stock_display(before["direct_stock"]) if (before.get("direct_stock") or {}).get("amount") else None
            label = f["use"] or f["name"]
            if f["use"] or f["pieces"]:
                old = (rf.get("swap") or {}).get(f["name"]) or {}
                new = dict(old, **{k: f[k] for k in ("use", "pieces", "basis") if f[k]})
                rf["swap"] = dict(rf.get("swap") or {}, **{f["name"]: new})
                state = state_log.record(state, ctx_id, f"{f['name']}.use", old or None, new, f["source"])
            if f["no_buy"]:
                rf["no_buy"] = list(dict.fromkeys([*(rf.get("no_buy") or []), f["name"]]))
                state = state_log.record(state, ctx_id, f"{label}.no_buy", False, True, f["source"])
                lines.append(f"- **{label}**: 사지 않을게요. 있는지 없는지는 바꾸지 않았어요.")
            if f["amount"]:
                value, unit, said = f["amount"]
                if f["basis"] == "each" and f["pieces"]:
                    value = str(Decimal(value) * f["pieces"])
                    said = f"{value}{unit}"
                got = self._stock_one(entry, material, value, unit, said, text, row, state, recipe_sid)
                if isinstance(got, RecipeTurn):
                    return got
                write, tail = got
                writes.append(write)
                state = state_log.record(state, ctx_id, f"{label}.amount", was, said, f["source"])
                pc = f" {f['pieces']}조각" + ("을 합쳐서" if f["basis"] != "each" else " (모두 더한 무게)") if (f["pieces"] or 0) > 1 else ""
                lines.append(f"- **{label} {said}**{pc}: {tail}")
                if f["pieces"] and f["pieces"] > 1 and not f["basis"]:
                    ask_basis = said
            elif f["status"]:
                turn = self._quiet_judgement(entry, material, f["status"], state, recipe_sid, db)
                writes += turn.writes
                state = state_log.record(state, ctx_id, f"{label}.status", before.get("status"), f["status"], f["source"])
                if f["status"] == "absent":
                    at = fx.steps_with(entry.step_texts(), f["name"])
                    lines.append(f"- **{label} 없음**" + (f": 레시피 {'·'.join(map(str, at))}단계에서 빼고 하시면 돼요." if at and _fat_swap(entry, f["name"]) else ""))
                else:
                    lines.append(f"- **{label} 있음** (양은 아직 몰라요)")
            if f["use"]:
                lines.append(f"  레시피의 {f['name']} 자리에 {f['use']}{_ro(f['use'])} 맞췄어요. 부위와 두께가 다르면 굽는 시간도 달라져요.")
        if ask_basis:
            lines.append(f"\n한 조각이 {ask_basis}이라는 뜻이었으면 말씀해 주세요.")
        return writes, lines, state

    def _quiet_judgement(self, entry, material, status, state, recipe_sid, db):
        """있음·없음 기록만 — 상품은 찾지 않는다."""
        token = RECORD_ONLY.set(True)
        try:
            return self._judgement(entry, material, status, dict(state), recipe_sid, db)
        finally:
            RECORD_ONLY.reset(token)

    def _stock_one(self, entry, material, value, unit, said, text, row, state, recipe_sid):
        """양 하나 저장 준비 — (write, 필요량과 견준 말) 또는 다시 말해 달라는 RecipeTurn."""
        try:
            proposal = with_said(validate_proposal(
                dict(operation="set", ingredient=material["name"], amount=value, unit=unit),
                entry.materials(), f"{material['name']} {value}{unit} (입력: {text})"), said)
        except ValueError as exc:
            return RecipeTurn([B.notice(str(exc), "warn")], state, "recipe_stock_unclear")
        turn = self._stock_write(entry, material, proposal, row["record"]["revision"], None, state, recipe_sid)
        note = next((b["data"].get("md") or b["data"].get("text") or "" for b in turn.write_success_blocks
                     if b["type"] == "notice"), "")
        return turn.writes[0], note.split("기록했어요.", 1)[-1].strip()

    def _piece_fix(self, entry, text, fix, rf, state, recipe_sid, db):
        """'한 조각 400g 아니고 두 조각 합쳐서' — 방금 말한 고기의 무게 기준만 고친다."""
        from app.services.chat import state_log
        from app.services.recipe_chat import ingredient_facts as fx

        meat = fx.main_meat(entry.materials())
        if meat is None:
            return None
        material = meat[0]
        try:
            review = self._read_review(db, recipe_sid, entry)
        except Exception:  # noqa: BLE001
            return _storage_failed(state)
        row = next(r for r in review if r["material"]["name"] == material["name"])
        prev = row["record"]["state"].get("direct_stock") or {}
        old = dict((rf.get("swap") or {}).get(material["name"]) or {})
        pieces = fix["pieces"] or old.get("pieces")
        amount = fix["amount"] or ((prev["amount"], prev["unit"], None) if prev.get("amount") else None)
        if amount is None or not (old or prev.get("amount")):
            return None
        value, unit = amount[0], amount[1]
        if fix["basis"] == "each" and pieces:
            value = str(Decimal(value) * pieces)
        new = dict(old, basis="total" if fix["basis"] == "total" else "each", **({"pieces": pieces} if pieces else {}))
        rf["swap"] = dict(rf.get("swap") or {}, **{material["name"]: new})
        label = new.get("use") or material["name"]
        state = state_log.record(state, f"dish:{entry.title}", f"{label}.basis", old.get("basis"), new["basis"], text)
        said = f"{value}{unit}"
        state.update(mode="recipe", pending=None, recipe_facts=rf)
        per = ""
        if pieces and unit == "g":
            per = f" 한 조각은 약 {round(Decimal(value) / pieces)}g으로 볼게요."
        md = (f"네, **{label} {f'{pieces}조각을 ' if pieces else ''}합쳐서 {said}**이에요.{per} 다른 재료 기록은 그대로예요.")
        if (prev.get("amount"), prev.get("unit")) == (value, unit):
            return RecipeTurn([B.text(md)], state, "recipe_facts")
        got = self._stock_one(entry, material, value, unit, said, text, row, state, recipe_sid)
        if isinstance(got, RecipeTurn):
            return got
        return RecipeTurn([], state, "recipe_facts", writes=[got[0]], write_success_blocks=[B.text(md)])

    def _steak_say(self, entry, text, got, rf, stock, state):
        """스테이크 상담 한 차례 — (답, 버튼, state). rf 는 그 자리에서 고친다."""
        from app.services.chat import state_log
        from app.services.recipe_chat import meat_plan as mp

        ctx_id = f"dish:{entry.title}"

        def put(key, value):
            nonlocal state
            state = state_log.record(state, ctx_id, key, rf.get(key), value, text)
            rf[key] = value

        if got.get("eater"):
            put("eaters", [e for e in rf.get("eaters") or [] if e["who"] != got["eater"]["who"]] + [got["eater"]])
        for k in ("mine", "pan", "thick_unknown"):
            if got.get(k):
                put(k, got[k])
        sauce = [w for k, w in (("no_wine", "와인 없이"), ("not_sweet", "달지 않게")) if got.get(k)]
        if sauce:
            put("sauce", list(dict.fromkeys([*(rf.get("sauce") or []), *sauce])))
        if got.get("ask") == "sides":
            put("sides", True)
        if n := got.get("people"):
            base = servings_mod.base(entry.meta)
            state = state_log.record(state, ctx_id, "servings", state.get("servings") or base, n, text)
            state["servings"] = None if n == base else n
        current = self._current_servings(entry, state)[0]
        ask = got.get("ask")
        if got.get("people"):
            return mp.people_md(entry, rf, stock, got["people"]), ["고기는 그대로, 곁들임으로 보완해 줘"], state
        if ask == "plan":
            return mp.plan_md(entry, rf, stock, current), [], state
        if ask == "ask":
            md, chips = mp.ask_md(entry, rf, stock, current)
            return md, chips, state
        if ask == "time":
            return mp.time_md(entry, rf), [], state
        if ask == "sides":
            return mp.sides_md(entry, rf, stock), ["최종 계획으로 정리해 줘"], state
        if got.get("eater") or got.get("mine"):
            return mp.eater_md(entry, rf), (["내 건 미디엄", "내 건 웰던"] if rf.get("mine") == "따로" else []), state
        if sauce:
            return mp.sauce_md(rf), [], state
        if got.get("enough"):
            return mp.enough_md(entry, rf, stock, current), [], state
        if got.get("pan"):
            return mp.pan_md(entry), [], state
        return "두께는 모르시는 것으로 적었어요. 굽는 시간 대신 중심 온도로 확인하면 돼요.", ["시간만 알려 줘"], state

    # ── sufficiency (customer's own judgement) ────────────
    def _judgement(self, entry, material, judgement, state, recipe_sid, db):
        if not material["quantity_known"] and judgement in ("short", "enough"):
            judgement_eff = "have"
        else:
            judgement_eff = judgement
        try:
            review = self._read_review(db, recipe_sid, entry)
        except Exception:  # noqa: BLE001
            return _storage_failed(state)
        row = next(r for r in review if r["material"]["context"] == material["context"])
        record = row["record"]
        target = {"absent": "CUSTOMER_REPORTED_ABSENT", "short": "CUSTOMER_REPORTED_SHORT",
                  "enough": "CUSTOMER_REPORTED_ENOUGH", "have": "REQUIREMENT_UNRESOLVED"}[judgement_eff]
        label = {"absent": "없음", "short": "부족", "enough": "충분", "have": "있음 (필요 분량 미확인)"}[judgement_eff]
        state["last_stock_ingredient_id"] = material["context"]["ingredient_id"]
        need = self._need(entry, material, state)
        msg = [f"**{material['name']}**: 고객 판단 '{label}'으로 기록했어요."]
        if judgement_eff in ("short", "enough") and need["current"]:
            # 충분·부족은 그 답을 한 때의 인분 기준 — 인분을 바꾸면 화면에 '○인분 기준 답변'으로 구분한다
            msg.append(f"{need['current']}인분 기준 필요량({need['amount']})에 대한 답변이에요.")
        if judgement_eff == "have" and material["quantity_known"]:
            msg.append(f"남은 양을 알려 주시면 부족한 양을 계산해요. 예: **{material['name']} {_unit_hint(entry, material['name'])} 있어요**.")
        elif judgement_eff == "have":
            msg.append("이 재료는 원문에 분량이 없어 충분·부족을 정할 수 없어요.")
        # 2026-11-16: '부족해요'·'없어요'를 누른 것 자체가 '이게 필요해요' — 장보기 칸에 그 재료 상품을 바로 담는다
        # (다시 '보여 줘'라고 말하게 하지 않는다). 상품은 필요량 맞음 → 작은 포장 순, 재료마다 3개 + 더 보기.
        # 2026-12-15 사용자 화면 기록: 재료 행 버튼은 기록만(RECORD_ONLY) — 상품은 모든 재료를 정한 뒤 한 번에 찾는다
        shop = judgement_eff in ("absent", "short") and not RECORD_ONLY.get() and bool(state.get("shop_intent"))
        if shop:
            msg.append("부족한 재료 장보기 칸에 상품을 담았어요.")
        success = [B.notice(" ".join(msg))]
        judged = need["current"] if judgement_eff in ("short", "enough") else None

        def done(blocks, writes=None, ok_blocks=None):
            if not shop:
                return RecipeTurn(blocks, state, "recipe_judgement", writes=writes or [], write_success_blocks=ok_blocks or [])
            word, want = self._shop_need(entry, material, state)
            # '부족해요' + 남은 양을 알려 주셨으면 모자란 만큼만 기준으로 ('생크림 200mL 있어요' → 필요 300mL 중 100mL)
            stock = record["state"].get("direct_stock") or {}
            if judgement_eff == "short" and want.get("amount") and stock.get("amount") \
                    and str(stock.get("unit") or "").lower() == str(want.get("unit") or "").lower():
                from app.services.recipe_chat import dish_shopping as dish_mod

                try:
                    gap = Decimal(str(want["amount"])) - Decimal(str(stock["amount"]))
                except Exception:  # noqa: BLE001
                    gap = None
                if gap is not None and gap > 0:
                    want = dict(want, amount=str(gap),
                                display=f"{dish_mod.fmt(gap, want['unit'])} (남은 {parsing.stock_display(stock)} 뺀 양)")
            turn = RecipeTurn(blocks, state, "recipe_shortage_shop", shopping=[word], shopping_needs={word: want},
                              writes=writes or [], write_success_blocks=ok_blocks or [])
            turn.panel = {"ingredient": material["name"], "word": word, "mode": judgement_eff}
            return turn
        if record["state"]["status"] == target and record["state"].get("judged_servings") == judged:
            return done(success)
        sql = self.sql
        revision = record["revision"]
        current = record["state"]["status"]

        def write(conn):
            store = RecipeSessionStore(conn, sql)
            actions = _plan(current, judgement_eff)
            rev = revision
            stock = record["state"].get("direct_stock")
            result = {"state": deepcopy(record["state"]), "revision": rev}
            if record["state"]["status"] != target:
                for action in actions:
                    if action == "have" and not material["quantity_known"]:
                        result = sequence_467.apply(store, recipe_sid, material, "have", rev)
                    else:
                        result = sequence_467.apply(store, recipe_sid, material, action, rev)
                    rev = result["revision"]
            kept = result["state"]
            entry = {}
            if stock and kept.get("direct_stock") != stock:
                # recheck starts a fresh answer; the separately stored direct amount is kept.
                kept["direct_stock"] = stock
                entry = dict(action="keep_direct_stock", stock=stock)
            if kept.get("judged_servings") != judged:
                # the servings this 충분·부족 answer was given at (None for 없음/있음)
                kept["judged_servings"] = judged
                entry = dict(entry or dict(action="judged_servings"), servings=judged)
            if entry:
                kept["history"].append(entry)   # one history entry per save (resume_467 checks it)
                store.save(recipe_sid, material["context"], kept, rev)

        return done([], writes=[write], ok_blocks=success)

    # ── questions ─────────────────────────────────────────
    def _question(self, entry, text, state):
        materials = entry.materials()
        named = parsing.mentioned_materials(text, materials)
        added = advice.when_to_add(text, entry.step_texts(), named)
        if added:
            steps, line = added
            state["mode"] = "recipe"
            text_out = line if len(steps) > 1 or line.startswith("원문") else f"{line} (원문 {steps[0]}단계)"
            return RecipeTurn([B.text(text_out)], state, "recipe_answer")
        cue = advice.timing_answer(text, entry.step_texts(), named)
        if cue:
            # "양파는 언제까지 볶아요?" → only the step that says when (not the whole recipe)
            n, step, phrase = cue
            state["mode"] = "recipe"
            after = advice.next_action(step, phrase)
            text = f"**{phrase}** 다음으로 넘어가요." + (f" 그다음 {after}." if after else "") + f" (원문 {n}단계)"
            return RecipeTurn([B.text(text)], state, "recipe_answer")
        long_ = advice.how_long(text, entry.step_texts(), named)
        if long_:
            n, step, timed = long_
            state["mode"] = "recipe"
            head = "" if timed else "원문에 정확한 시간은 없어요. "
            return RecipeTurn([B.text(f"{head}원문 {n}단계: {step}")], state, "recipe_answer")
        steps = advice.source_steps(text, entry.step_texts(), materials)
        out = []
        source_lines = []
        for m in named:
            need = self._need(entry, m, state)
            if need["scaled"]:
                source_lines.append(f"- 재료표: {m['name']} {need['amount']} ({need['current']}인분 기준 · 원문 {need['base']}인분 {need['source']})")
            else:
                source_lines.append(f"- 재료표: {m['name']} {m['quantity']}" if m["quantity_known"]
                                    else f"- {m['name']}: {m['quantity']}")
        source_lines += [f"- {n}) {t}" for n, t in steps[:2]]     # short: at most two source steps
        if source_lines:
            out.append(B.text("**원문 근거** (" + entry.title + ")\n" + "\n".join(source_lines)))
        else:
            out.append(B.text(f"**원문 근거**: {entry.title} 원문에는 이 질문에 대한 내용이 없어요."))
        tip = advice.general_tip(text)
        if tip:
            out.append(B.notice("**일반 조리 제안** (원문 아님) " + tip))
        elif self.general_advisor is not None:
            try:
                ai = self.general_advisor(text, entry.title)
            except Exception:  # noqa: BLE001
                ai = None
            if ai:
                out.append(B.notice("**일반 조리 제안** (AI 생성 · 원문 아님) " + ai))
        state["mode"] = "recipe"
        return RecipeTurn(out, state, "recipe_answer")

    # ── explicit product requests ─────────────────────────
    def _shop_need(self, entry, material, state) -> tuple[str, dict]:
        """(search word, need) — the word without its note in brackets ('카다이프(면실)' → '카다이프'),
        the need at the current servings when the recipe gives a metric amount."""
        word = re.sub(r"\s*\(.*?\)\s*", "", material["name"]).strip() or material["name"]
        need = self._need(entry, material, state)
        req = parsing.requirement_amount(need["amount"]) if material.get("quantity_known") and need["amount"] else None
        current = need["current"]
        unit_word = servings_mod.unit(entry.meta)
        basis = (f"{current}{unit_word}" if unit_word == "인분" else f"{current}개 분량") if current else None
        if not req and material.get("quantity_known") and (m := re.fullmatch(
                r"\s*(\d+(?:\.\d+)?)\s*(개|알|구|과|마리|장|쪽|톨)\s*", str(need["amount"] or ""))):
            # 2026-12-07 GPT 검토: '생딸기 8개' 는 필요량이 있다 — 무게로 바꾸지 않고 개수 그대로 (pack_fit 이 과수 확인을 안내)
            return word, {"name": material["name"], "amount": m.group(1), "unit": m.group(2),
                          "display": f"{m.group(1)}{m.group(2)}", "basis": basis}
        if not req and material.get("quantity_known") and (ml := _spoon_ml(word, need["amount"])):
            # 2026-12-09 GPT 검토: 진간장 6큰술인데 '필요량이 없어요' — 액체는 계량 기준(1큰술 15mL)으로 mL 로 견준다
            return word, {"name": material["name"], "amount": str(ml[0]), "unit": "mL",
                          "display": f"{need['amount']}(약 {ml[0]}mL · {ml[1]})", "basis": basis}
        return word, {"name": material["name"], "amount": req[0] if req else None, "unit": req[1] if req else None,
                      "display": need["amount"] if req else None, "basis": basis}

    def _products_for(self, named, state, entry=None):
        state["mode"] = "recipe"
        picked = named[:MAX_SHORTAGE_SEARCHES]
        needs = dict(self._shop_need(entry, m, state) for m in picked) if entry is not None else {}
        names = list(needs) or [m["name"] for m in picked]
        return RecipeTurn([B.text("요청하신 재료 상품을 찾아봤어요: " + ", ".join(m["name"] for m in picked)),
                           *_rest_blocks([m["name"] for m in named[MAX_SHORTAGE_SEARCHES:]])],
                          state, "recipe_products", shopping=names, shopping_needs=needs)

    def _shortage_products(self, entry, state, recipe_sid, db):
        try:
            review = self._read_review(db, recipe_sid, entry)
        except Exception:  # noqa: BLE001
            return _storage_failed(state)
        items = shortage_review.candidates(review)
        rf = state.get("recipe_facts") or {}
        no_buy = set(rf.get("no_buy") or []) if rf.get("recipe_id") == entry.recipe_id else set()
        skipped = [c["name"] for c in items if c["name"] in no_buy]     # 2026-12-21: '버터 사러 갈 생각은 없어'
        items = [c for c in items if c["name"] not in no_buy]
        state["mode"] = "recipe"
        if skipped and not items:
            return RecipeTurn([B.text(f"**{'·'.join(skipped)}**은 사지 않기로 하셔서 상품을 찾지 않았어요. "
                                      "더 부족한 재료가 있으면 말씀해 주세요.")], state, "recipe_products_none")
        if not items and (said_none := (state.get("dish_ctx") or {}).get("none")):
            # 2026-12-14 GPT 검토(삶은 문어): 준비 재료 카드에서 '없음'으로 받은 재료가 레시피 기록에 아직 없으면 그 기록을 쓴다 —
            #   화면에 '없음'이 있는데 '없다고 알려 주신 재료가 없어요'라고 답하지 않는다
            named = [m for m in entry.materials()
                     if any(parsing.mentioned_materials(n, [m]) or n == m["name"] for n in said_none)]
            if named:
                return self._products_for(named, state, entry)
        if not items:
            return RecipeTurn([
                B.text("아직 부족하거나 없다고 알려 주신 재료가 없어요. 예: **생크림 부족해요** 라고 알려 주시거나, **생크림 상품 보여줘** 처럼 재료를 직접 말씀해 주세요."),
            ], state, "recipe_products_none")
        # 2026-10-30: a '부족' answer given at other servings is not a shortage at the current servings —
        # it is kept as recorded, but not searched; the customer is asked again (없음 does not depend on servings)
        current, base = self._current_servings(entry, state)
        states = {r["material"]["context"]["ingredient_id"]: r["record"]["state"] for r in review}
        confirmed, recheck = [], []
        for c in items:
            judged = states[c["ingredient_id"]].get("judged_servings") or base
            if c["status"] == "CUSTOMER_REPORTED_SHORT" and judged and current and judged != current:
                recheck.append((c, judged))
            else:
                confirmed.append(c)
        blocks, names = [], []
        if confirmed:
            names = [c["name"] for c in confirmed][:MAX_SHORTAGE_SEARCHES]
            # 2027-01-01: 네 가지가 넘으면 세 가지만 찾으면서 모두 찾은 것처럼 적었다 — 찾은 것만 적고 나머지는 이어 보게 한다
            detail = ", ".join(f"{c['name']}({c['judgement']})" for c in confirmed[:MAX_SHORTAGE_SEARCHES])
            # 2026-12-14 GPT 검토: 무엇을 기준으로 찾는지 · 확인 전 재료는 검색에서 뺐다는 것을 함께
            unknown = len([r for r in review if not r["record"].get("revision") and "선택" not in r["material"]["name"]
                           and not re.match(r"^(?:물|찬물|생수)(?:\(|$)", r["material"]["name"])])
            blocks.append(B.text("부족·미보유로 알려 주신 재료의 상품이에요: " + detail
                                 + (f". 집에 있는지 아직 모르는 재료 {unknown}개는 이번 검색에서 뺐어요." if unknown else "")))
            blocks += _rest_blocks([c["name"] for c in confirmed[MAX_SHORTAGE_SEARCHES:]])
        if recheck:
            parts = []
            for c, judged in recheck:
                m = next(x for x in entry.materials() if x["context"]["ingredient_id"] == c["ingredient_id"])
                need = self._need(entry, m, state)
                parts.append(f"{_topic(c['name'])} {judged}인분 기준일 때 '부족'이라고 하셨어요. "
                             f"지금은 {current}인분(필요량 {need['amount']}) 기준이라 다시 확인이 필요해요.")
            msg = " ".join(parts) + " 이 재료는 상품을 찾지 않았고, 이전 답변은 그대로 두었어요. 지금 인분에서도 부족한지 알려 주세요."
            blocks.append(B.notice(msg))
            chips = []
            for c, _j in recheck[:2]:
                chips += [f"{c['name']} 부족해요", f"{c['name']} 충분해요"]
            blocks.append(B.chips(chips))
        needs = {}
        if names:
            mats = {x["context"]["ingredient_id"]: x for x in entry.materials()}
            needs = dict(self._shop_need(entry, mats[c["ingredient_id"]], state)
                         for c in confirmed[:MAX_SHORTAGE_SEARCHES] if c["ingredient_id"] in mats)
            names = list(needs) or names
        stage = "recipe_products" if names else "recipe_products_recheck"
        return RecipeTurn(blocks, state, stage, shopping=names, shopping_needs=needs)


def _rest_blocks(names: list[str]) -> list[dict]:
    """한 번에 찾는 수를 넘은 재료 — 아직 찾지 않았다고 말하고, 누르면 이어서 찾는다."""
    if not names:
        return []
    return [B.text(f"한 번에 {MAX_SHORTAGE_SEARCHES}가지씩 찾아요. 아직 찾지 않은 재료: " + ", ".join(names)),
            B.chips([", ".join(names) + " 상품 보여줘"])]


_ASK_HAVE = re.compile(r"(?:집에\s*)?(?P<w>[가-힣]{2,8}?)(?:은|는|이|가|도)?\s*(?:집에\s*)?있(?:어요?|나요?|니)\s*\?+$")


def _times(factor) -> str:
    """2 → '2배', 3/2 → '1.5배', 2/3 → '3분의 2' ('3/2을 곱했어요'는 읽기 어렵다)."""
    if factor.denominator in (1, 2, 4, 5):
        return f"{float(factor):g}배"
    return f"{factor.denominator}분의 {factor.numerator}"


def _eun(word: str) -> str:
    c = ord(re.sub(r"\s*\([^)]*\)", "", word)[-1]) - 0xAC00
    return "은" if 0 <= c < 11172 and c % 28 else "는"


def _fat_swap(entry, name: str) -> bool:
    """버터를 빼도 되는가 — 같은 레시피에 다른 기름이 있을 때만 '빼고 하세요'라고 말한다."""
    if "버터" not in name:
        return False
    return any(re.search(r"식용유|올리브유|오일", m["name"]) for m in entry.materials())


def _plan(status: str, judgement: str) -> list[str]:
    base = {"absent": ["none"], "short": ["have", "short"], "enough": ["have", "enough"], "have": ["have"]}[judgement]
    if status == "ASK_PRESENCE":
        return base
    if status == "ASK_SUFFICIENCY":
        if judgement in ("short", "enough"):
            return base[1:]
        return ["skip", "recheck"] + base
    return ["recheck"] + base


def _unit_hint(recipe, name: str) -> str:
    """Example amount in a unit the customer can type for this ingredient ('100g', '1개', '100mL')."""
    m = next((x for x in recipe.materials() if x["name"] == name), None)
    req = parsing.requirement_amount(m["quantity"]) if m else None
    if req:
        return ("100" if req[1].lower() in ("g", "ml") else "1") + req[1]        # '감자 100개 있어요'라는 예시가 나왔다
    if m and m["quantity"].rstrip().endswith("개"):
        return "1개"
    for unit in ("컵", "큰술", "작은술"):          # cups / spoons are recorded as said (2026-10-30)
        if m and unit in m["quantity"]:
            return "1" + unit
    return "100g"


def _ro_eun(word: str) -> str:
    """'두쫀쿠' → '는', '김치찌개' → '는', '약과' → '는', '탕후루' → '는', '떡' → '은'."""
    last = (word or "").rstrip()[-1:]
    if "가" <= last <= "힣":
        return "은" if (ord(last) - 0xAC00) % 28 else "는"
    return "는"


def _ro(word: str) -> str:
    """'1컵' → '으로', '반 큰술' → '로' (ㄹ), '30g'·'200mL'·'2개' → '로' (as before)."""
    last = (word or "").rstrip()[-1:] 
    if "가" <= last <= "힣":
        jong = (ord(last) - 0xAC00) % 28
        return "으로" if jong and jong != 8 else "로"
    return "로"


def _copula(word: str) -> str:
    """'1개' → '예요', '3/4컵' → '이에요', '100g' → '이에요' (그램)."""
    last = word[-1] if word else ""
    if "가" <= last <= "힣":
        return "이에요" if _has_batchim(word) else "예요"
    return "이에요"


def _has_batchim(word: str) -> bool:
    last = word[-1] if word else ""
    return "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 != 0


def _topic(word: str) -> str:
    """'생크림' → '생크림은', '파스타' → '파스타는' (받침 여부)."""
    last = word[-1] if word else ""
    if "가" <= last <= "힣":
        return word + ("은" if _has_batchim(word) else "는")
    return word + "은(는)"


def _fmt(value: Decimal) -> str:
    return format(value.normalize(), "f") if value != value.to_integral() else format(value.to_integral(), "f")


def _storage_failed(state):
    return RecipeTurn([B.notice("기록 저장소에 연결하지 못했어요. 저장된 보유량은 그대로예요. 잠시 후 다시 시도해 주세요.", "warn")],
                      state, "storage_error")


__all__ = ["RecipeChat", "RecipeTurn", "RevisionConflict"]


_BARE_HAVE = re.compile(r"^\s*(?:은|는|이|가|도)?\s*(?:사실\s*)?(?:집에\s*)?(?:는\s*)?(?:있어요|있어|있음|있습니다|있네요|있어용)\s*[.!~]*\s*$")


_HAVE_STATUS = ("REQUIREMENT_UNRESOLVED", "ASK_SUFFICIENCY")          # '집에 있음' — stock_view 와 같은 기준


def _about_amount(state: dict, name: str, st: dict, stock: dict | None) -> str | None:
    """어림으로 말한 양('약 200mL'·'2장') — 준비 재료 기록에 있다. 그 뒤에 다른 말을 했으면 None (2026-12-26)."""
    from app.services.chat import dish_ctx

    if not (ctx := dish_ctx.current(state)) or st.get("status") not in _HAVE_STATUS:
        return None
    view = dict(ctx, _stock={name: {"status": "have", "stock": parsing.stock_display(stock) if stock else None}})
    return dish_ctx._amount_of(view, name) if dish_ctx.approx_of(view, name) else None


def _bare_have(text: str, name: str) -> bool:
    """'부침가루 있어요'·'실파는 집에 있어' — 재료 이름 + 있다 뿐 (양·다른 말 없음). 2026-12-12"""
    core = re.sub(r"\([^)]*\)", "", name).strip()
    t = text.strip()
    for n in (name, core):
        if n and t.startswith(n):
            return bool(_BARE_HAVE.match(t[len(n):]))
    return False


RECORD_ONLY: contextvars.ContextVar[bool] = contextvars.ContextVar("recipe_record_only", default=False)
_RECOMMEND = re.compile(r"추천\s*(?:해|좀|부탁)")
_NOT_DISH = re.compile(r"(?:거나|하고|하며|싶[다어지]?|않[아고]?|말고|[었았였]어?|겠|는데|니까|해서|해)$")


# 2026-12-24 사이트 확인: '계란 노른자'로 찾으니 전란액·난백액(흰자)이, '베이컨'에 상표가 베이컨인 햄이 먼저 나왔다
_EGG_PART = re.compile(r"(?:계란|달걀)?\s*(?:노른자|흰자)")
_SHOP_WHOLE = {
    "계란": r"^(?!.*(?:액상|액란|전란|난백|난황|흰자|노른자|구운|훈제|반숙|감동란|맥반석|분말|가루|지단|찜|장조림|과자)).*(?:계란|달걀|유정란|특란|대란|왕란)",
    "베이컨": r"^(?!.*(?:맛|향|칩|비츠|시즈닝)).*베이컨(?!\s*리얼리즘)",
}


def _shop_whole(turn):
    """재료 상품 찾기의 이름을 살 수 있는 것으로 — 노른자·흰자는 계란으로, 이름만 비슷한 상품은 뺀다."""
    if turn is None or not turn.shopping:
        return turn
    names, needs = [], dict(turn.shopping_needs or {})
    for q in turn.shopping:
        new = "계란" if _EGG_PART.fullmatch(q.strip()) else q
        if new != q and q in needs:
            old = needs.pop(q)
            needs.setdefault(new, dict(old, name=new))
        if new not in names:
            names.append(new)
    turn.shopping = names
    turn.shopping_needs = needs or turn.shopping_needs
    if rules := {q: _SHOP_WHOLE[q] for q in names if q in _SHOP_WHOLE and not (turn.shopping_must or {}).get(q)}:
        turn.shopping_must = {**(turn.shopping_must or {}), **rules}
    return turn


_POINTING = re.compile(r"(?:그|이|저)(?:걸|거|것|게|건|요리|메뉴)?(?:으?로)?|처음|원래|아까|방금|다시|앞|본|보던")


def plausible_dish(dish: str | None) -> bool:
    """요리 이름으로 볼 수 있는가 — '가루 바꾸거나'·'넣고 싶지' 같은 서술·조건 말은 아님 (2026-12-14)."""
    words = [w for w in re.split(r"\s+", (dish or "").strip()) if w]
    # 2026-12-24: '그걸로 레시피 알려줘'·'처음 레시피 다시 보여줘'에 '그걸'·'처음'이라는 요리를 만들었다
    from app.services.chat import carry_dish

    if carry_dish.nameless(dish):
        return False
    return bool(words) and not all(_POINTING.fullmatch(w) for w in words) and not any(_NOT_DISH.search(w) for w in words)
