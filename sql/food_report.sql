-- 식품 전문가 리포트 (2026-12-26): 리포트 본문과, 대화가 답할 때 쓰는 낱개 사실을 함께 둔다.
-- Loaded by: python -m scripts.import_food_report --topic mushroom --apply
-- IF NOT EXISTS only. 파일에서 없어진 행은 지우지 않고 active=false 로 둔다.
CREATE TABLE IF NOT EXISTS public.food_report (
    topic         TEXT        NOT NULL,   -- 'mushroom'
    kind          TEXT        NOT NULL,   -- report · items · pairs · ways · dishes · wants · topics · photos · sources
    name          TEXT        NOT NULL,
    ord           INTEGER     NOT NULL,   -- 파일에 적힌 순서 (먼저 맞는 요리를 고를 때 쓴다)
    payload       JSONB       NOT NULL,
    content_hash  TEXT        NOT NULL,
    active        BOOLEAN     NOT NULL DEFAULT TRUE,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (topic, kind, name)
);
