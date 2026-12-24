#!/usr/bin/env python3
"""검색량 급상승 리포트 만들기 (하루 1회 — 데이터랩은 전날까지의 일별 지수).

데이터랩 급상승 → 블로그 탐지 → (구글 트렌드: 실제 데이터 확인 시) → 유튜브 영상 수 → 교차 확인 → var/trends/surge_YYYY-MM-DD.json
필요한 .env: NAVER_CLIENT_ID, NAVER_CLIENT_SECRET, NAVER_DAILY_DIR(식품 순위 CSV 폴더),
            GOOGLE_DATA_DIR(구글 트렌드 CSV 폴더, 선택 — GOOGLE_TRENDS_VERIFIED=1 일 때만 사용),
            YOUTUBE_API_KEY(유튜브 영상 수, 선택 — 상위 TREND_YOUTUBE_TOP개, 기본 12, 1개당 100 할당량),
            DEEPSEEK_API_KEY/DEEPSEEK_MODEL(원인 추정, 선택)
실행: .venv/bin/python -m scripts.update_trend_surge [--top 500]   # 매일 자동 실행(launchd)도 이 명령
        오늘 리포트가 이미 있으면 아무것도 하지 않는다. 인터넷이 안 되면 될 때까지 기다렸다가 만든다(그날 23시까지).
      .venv/bin/python -m scripts.update_trend_surge --force          # 있어도 다시 만든다 (한 번만 시도)
      .venv/bin/python -m scripts.update_trend_surge --causes-only    # 가장 최근 리포트의 이유 후보만 다시 찾음
      .venv/bin/python -m scripts.update_trend_surge --youtube-only   # 가장 최근 리포트에 유튜브 근거만 덧붙임
"""
from __future__ import annotations

import argparse
import socket
import time
from collections.abc import Callable

from app.services.trends import surge

NET_WAIT = 5 * 60        # 인터넷이 안 될 때 다시 확인하는 간격(초)
RETRY_WAIT = 15 * 60     # 만들다 실패했을 때 다시 시도하는 간격(초)
MAX_TRIES = 4            # 하루 조회 한도를 지키려고 만들기 시도는 이만큼만
FIRST_HOUR, LAST_HOUR = 10, 23      # 새벽에 맥을 켜도 10시 전에는 만들지 않는다 (어제 검색량이 아직 덜 들어왔을 수 있다)


def online() -> bool:
    try:
        with socket.create_connection(("openapi.naver.com", 443), timeout=10):
            return True
    except OSError:
        return False


def make_today(make: Callable[[], dict], *, is_online: Callable[[], bool] = online, sleep: Callable[[float], None] = time.sleep,
               now: Callable = surge.now_kst, done: Callable[[], bool] = surge.made_today) -> dict | None:
    """오늘 리포트가 생길 때까지 — 인터넷을 기다리고, 실패하면 쉬었다 다시. 이미 있으면 None."""
    day, tries, told = now().date(), 0, False
    while True:
        if done():                      # 기다리는 동안 관리자 화면에서 만들었을 수도 있다
            print("오늘 리포트가 이미 있어요.", flush=True)
            return None
        if now().hour < FIRST_HOUR:
            print("아직 이른 시각이라 10시 자동 실행 때 만들어요.", flush=True)
            return None
        if now().date() != day or now().hour >= LAST_HOUR:
            raise SystemExit("오늘 안에 리포트를 만들지 못했어요. 다음 자동 실행 때 다시 만듭니다.")
        if not is_online():
            if not told:
                print(f"{now():%m-%d %H:%M} 인터넷 연결을 기다려요.", flush=True)
                told = True
            sleep(NET_WAIT)
            continue
        tries += 1
        try:
            return make()
        except Exception as exc:  # noqa: BLE001 — 실패 이유는 기록에 남기고 다시
            print(f"{now():%m-%d %H:%M} {tries}번째 실패: {type(exc).__name__}: {str(exc)[:200]}", flush=True)
            if tries >= MAX_TRIES:
                raise SystemExit("여러 번 실패해 멈췄어요.") from exc
            sleep(RETRY_WAIT)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=500)
    ap.add_argument("--force", action="store_true", help="오늘 리포트가 있어도 다시 만든다 (기다리지 않고 한 번만)")
    ap.add_argument("--youtube-only", action="store_true", help="가장 최근 리포트에 유튜브 근거만 덧붙여 다시 저장")
    ap.add_argument("--causes-only", action="store_true", help="가장 최근 리포트의 이유 후보(뉴스·유튜브·인스타그램)만 다시 찾아 저장")
    args = ap.parse_args()
    if args.causes_only:
        import os

        from dotenv import dotenv_values

        report = surge.refresh_causes({**dotenv_values(surge.ROOT / ".env"), **os.environ})
        if report is None:
            raise SystemExit("리포트가 없어요.")
        for it in report["items"]:
            c = it.get("cause_candidates") or {}
            print(f"■ {it['keyword']} · 뛴 날 {', '.join(c.get('spikes') or []) or '-'} · {c.get('status')}"
                  f" · 본 곳 {'/'.join(c.get('checked') or [])}" + (f" · 실패 {'/'.join(c['failed'])}" if c.get("failed") else ""))
            for r in c.get("rows") or []:
                print(f"    [{r['kind']}{'·간접' if r['match'] == 'clue' else ''}] {r['date']} {r['title']} ({r['source']}) {r['url']}")
        return
    if args.youtube_only:
        import os

        from dotenv import dotenv_values

        source = {**dotenv_values(surge.ROOT / ".env"), **os.environ}
        report = surge.load(env=source)
        search = surge.youtube_from_env(source)
        if report is None or search is None:
            raise SystemExit("리포트가 없거나 YOUTUBE_API_KEY 가 없습니다.")
        top = int(source.get("TREND_YOUTUBE_TOP") or 12)
        surge.add_youtube(report, search, top)
        path = surge.report_dir(source) / f"surge_{report['generated_at'][:10]}.json"
        tmp = path.with_suffix(".tmp")
        import json

        tmp.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)
        for it in report["items"][:top]:
            yt = it.get("youtube") or {}
            more = lambda flag: "개 이상" if flag else "개"  # noqa: E731
            print(f"  {it['keyword']:<16} 유튜브 최근 {yt.get('window_days', 14)}일 {yt.get('recent', '-')}"
                  f"{more(yt.get('recent_more'))} · 한 달 전 같은 기간 {yt.get('previous', '-')}{more(yt.get('previous_more'))}"
                  f" · 증가 {'비교 불가' if yt.get('rising') is None else yt.get('rising')}"
                  f" · 교차 {it['cross']['n']}/{it['cross']['of']}")
        print("저장:", path)
        return
    db = None
    try:
        from app.services.chat.service import engine_db

        db = engine_db()
    except Exception:  # noqa: BLE001 — customer search words are optional
        pass

    def make() -> dict:
        return surge.run_from_env(db=db, top=args.top)

    report = make() if args.force else make_today(make)
    if report is None:
        return
    print(f"데이터 기준일 {report['data_until']} · 감시 {report['universe']['total']}개 · 데이터랩 호출 {report['datalab']['calls']}회"
          + (f" · 오류 {len(report['datalab']['errors'])}건" if report["datalab"]["errors"] else ""))
    for it in report["items"][:15]:
        print(f"  {it['status']:8} {it['keyword']:<16} 평소의 {it['ratio_recent']:>5.1f}배 (최고 {it['ratio_peak']:.1f}배)"
              f" · 시작 {it['onset'] or '-'} · 교차 {it['cross']['n']}/{it['cross']['of']}")
    print("저장:", surge.report_dir() / f"surge_{report['generated_at'][:10]}.json")


if __name__ == "__main__":
    main()
