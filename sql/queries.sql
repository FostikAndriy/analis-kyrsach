-- Аналітичні запити. Кожен блок починається рядком "-- name: <ім'я>",
-- за ним модуль queries.py знаходить потрібний запит.
-- Параметр :exp — код експерименту ('cookie_cats' або 'landing_page').


-- name: variant_summary
-- Розмір груп, частка кожної групи в експерименті (перевірка SRM "на око")
-- і середні метрики. SUM() OVER () рахує загальну кількість без підзапиту.
SELECT
    v.code                                           AS variant,
    v.is_control                                     AS is_control,
    COUNT(*)                                         AS users,
    ROUND(1.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 4) AS share,
    ROUND(AVG(g.retention_1), 4)                     AS retention_1,
    ROUND(AVG(g.retention_7), 4)                     AS retention_7,
    ROUND(AVG(g.sum_gamerounds), 2)                  AS avg_rounds
FROM participants p
JOIN experiments e      ON e.experiment_id = p.experiment_id
JOIN variants v         ON v.variant_id    = p.variant_id
JOIN gameplay_metrics g ON g.participant_id = p.participant_id
WHERE e.code = :exp
  AND g.is_outlier = 0
GROUP BY v.code, v.is_control
ORDER BY v.is_control DESC;


-- name: retention_lift
-- Абсолютний і відносний приріст метрик тестової групи відносно контролю.
-- FIRST_VALUE бере значення контрольної групи (вона перша після сортування).
WITH agg AS (
    SELECT v.code AS variant, v.is_control,
           AVG(g.retention_1) AS r1,
           AVG(g.retention_7) AS r7,
           AVG(g.sum_gamerounds) AS rounds
    FROM participants p
    JOIN experiments e      ON e.experiment_id = p.experiment_id
    JOIN variants v         ON v.variant_id    = p.variant_id
    JOIN gameplay_metrics g ON g.participant_id = p.participant_id
    WHERE e.code = :exp AND g.is_outlier = 0
    GROUP BY v.code, v.is_control
)
SELECT variant,
       ROUND(r1, 4) AS retention_1,
       ROUND(r1 - FIRST_VALUE(r1) OVER w, 4)                          AS r1_abs_diff,
       ROUND(100.0 * (r1 / FIRST_VALUE(r1) OVER w - 1), 2)            AS r1_rel_lift_pct,
       ROUND(r7, 4) AS retention_7,
       ROUND(r7 - FIRST_VALUE(r7) OVER w, 4)                          AS r7_abs_diff,
       ROUND(100.0 * (r7 / FIRST_VALUE(r7) OVER w - 1), 2)            AS r7_rel_lift_pct,
       ROUND(rounds, 2) AS avg_rounds
FROM agg
WINDOW w AS (ORDER BY is_control DESC
             ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING);


-- name: rounds_deciles
-- Децилі активності всередині кожної групи. NTILE ділить гравців
-- на 10 рівних частин, далі дивимось межі й утримання по децилях.
WITH ranked AS (
    SELECT v.code AS variant,
           g.sum_gamerounds,
           g.retention_7,
           NTILE(10) OVER (PARTITION BY v.code ORDER BY g.sum_gamerounds) AS decile
    FROM participants p
    JOIN experiments e      ON e.experiment_id = p.experiment_id
    JOIN variants v         ON v.variant_id    = p.variant_id
    JOIN gameplay_metrics g ON g.participant_id = p.participant_id
    WHERE e.code = :exp AND g.is_outlier = 0
)
SELECT variant, decile,
       MIN(sum_gamerounds)            AS min_rounds,
       MAX(sum_gamerounds)            AS max_rounds,
       COUNT(*)                       AS users,
       ROUND(AVG(retention_7), 4)     AS retention_7
FROM ranked
GROUP BY variant, decile
ORDER BY variant, decile;


-- name: engagement_funnel
-- Воронка утримання з вкладеними кроками: встановили гру -> зіграли хоч
-- один раунд -> повернулись наступного дня -> повернулись і на 1-й, і на 7-й день.
-- Кожен наступний крок є підмножиною попереднього, тому воронка монотонна.
-- Конверсія між кроками рахується через LAG по впорядкованих кроках.
WITH base AS (
    SELECT v.code AS variant, g.*
    FROM participants p
    JOIN experiments e      ON e.experiment_id = p.experiment_id
    JOIN variants v         ON v.variant_id    = p.variant_id
    JOIN gameplay_metrics g ON g.participant_id = p.participant_id
    WHERE e.code = :exp AND g.is_outlier = 0
),
steps AS (
    SELECT variant, 1 AS step, 'install'        AS step_name, COUNT(*) AS users FROM base GROUP BY variant
    UNION ALL
    SELECT variant, 2, 'played_1_round',   SUM(sum_gamerounds >= 1)  FROM base GROUP BY variant
    UNION ALL
    SELECT variant, 3, 'returned_day_1',   SUM(sum_gamerounds >= 1 AND retention_1 = 1) FROM base GROUP BY variant
    UNION ALL
    SELECT variant, 4, 'returned_day_1_and_7',
           SUM(sum_gamerounds >= 1 AND retention_1 = 1 AND retention_7 = 1)          FROM base GROUP BY variant
)
SELECT variant, step, step_name, users,
       ROUND(1.0 * users / FIRST_VALUE(users) OVER (PARTITION BY variant ORDER BY step), 4) AS from_start,
       ROUND(1.0 * users / LAG(users) OVER (PARTITION BY variant ORDER BY step), 4)         AS from_prev
FROM steps
ORDER BY variant, step;


-- name: gate_reach
-- Яка частка гравців узагалі доходить до рівня з воротами.
-- Якщо до 30-го рівня доходить лише третина, ефект перенесення воріт
-- може проявитись тільки на цій третині — решта гравців його не бачить.
SELECT v.code AS variant,
       COUNT(*) AS users,
       ROUND(AVG(g.sum_gamerounds >= 30), 4) AS share_reached_30,
       ROUND(AVG(g.sum_gamerounds >= 40), 4) AS share_reached_40,
       ROUND(AVG(CASE WHEN g.sum_gamerounds >= 30 THEN g.retention_7 END), 4) AS r7_if_reached_30,
       ROUND(AVG(CASE WHEN g.sum_gamerounds <  30 THEN g.retention_7 END), 4) AS r7_if_below_30
FROM participants p
JOIN experiments e      ON e.experiment_id = p.experiment_id
JOIN variants v         ON v.variant_id    = p.variant_id
JOIN gameplay_metrics g ON g.participant_id = p.participant_id
WHERE e.code = :exp AND g.is_outlier = 0
GROUP BY v.code
ORDER BY v.code;


-- name: top_players
-- Найактивніші гравці: кандидати у викиди. PERCENT_RANK показує,
-- яку частку вибірки гравець "обганяє".
SELECT * FROM (
    SELECT p.external_user_id AS userid,
           v.code             AS variant,
           g.sum_gamerounds,
           g.is_outlier,
           ROW_NUMBER()   OVER (ORDER BY g.sum_gamerounds DESC)           AS overall_rank,
           DENSE_RANK()   OVER (PARTITION BY v.code ORDER BY g.sum_gamerounds DESC) AS rank_in_variant,
           ROUND(PERCENT_RANK() OVER (ORDER BY g.sum_gamerounds), 6)      AS pct_rank
    FROM participants p
    JOIN experiments e      ON e.experiment_id = p.experiment_id
    JOIN variants v         ON v.variant_id    = p.variant_id
    JOIN gameplay_metrics g ON g.participant_id = p.participant_id
    WHERE e.code = :exp
)
WHERE overall_rank <= :limit
ORDER BY overall_rank;


-- name: daily_conversion
-- Щоденна і накопичувальна конверсія лендингу по групах.
-- Накопичувальна крива потрібна, щоб побачити ефект "підглядання":
-- на перших днях різниця стрибає, потім стабілізується.
WITH daily AS (
    SELECT v.code AS variant,
           s.event_date,
           COUNT(*)         AS visitors,
           SUM(s.converted) AS conversions
    FROM web_sessions s
    JOIN participants p ON p.participant_id = s.participant_id
    JOIN experiments e  ON e.experiment_id  = p.experiment_id
    JOIN variants v     ON v.variant_id     = p.variant_id
    WHERE e.code = :exp
    GROUP BY v.code, s.event_date
)
SELECT variant, event_date, visitors, conversions,
       ROUND(1.0 * conversions / visitors, 5) AS daily_cr,
       SUM(visitors)    OVER run AS cum_visitors,
       SUM(conversions) OVER run AS cum_conversions,
       ROUND(1.0 * SUM(conversions) OVER run / SUM(visitors) OVER run, 5) AS cum_cr,
       ROUND(1.0 * conversions / visitors
             - LAG(1.0 * conversions / visitors) OVER (PARTITION BY variant ORDER BY event_date), 5) AS cr_change_dod,
       ROUND(AVG(1.0 * conversions / visitors) OVER (PARTITION BY variant ORDER BY event_date
                                                     ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 5) AS cr_ma7
FROM daily
WINDOW run AS (PARTITION BY variant ORDER BY event_date ROWS UNBOUNDED PRECEDING)
ORDER BY event_date, variant;


-- name: conversion_summary
-- Підсумок по лендингу: відвідувачі, конверсії, частка групи.
SELECT v.code AS variant,
       v.is_control,
       COUNT(*)                                          AS visitors,
       SUM(s.converted)                                  AS conversions,
       ROUND(AVG(s.converted), 5)                        AS conversion_rate,
       ROUND(1.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 4)  AS share
FROM web_sessions s
JOIN participants p ON p.participant_id = s.participant_id
JOIN experiments e  ON e.experiment_id  = p.experiment_id
JOIN variants v     ON v.variant_id     = p.variant_id
WHERE e.code = :exp
GROUP BY v.code, v.is_control
ORDER BY v.is_control DESC;


-- name: weekday_conversion
-- Конверсія за днями тижня: перевірка, чи ефект не залежить від дня.
SELECT v.code AS variant,
       CAST(strftime('%w', s.event_date) AS INTEGER) AS weekday,
       COUNT(*) AS visitors,
       ROUND(AVG(s.converted), 5) AS conversion_rate,
       RANK() OVER (PARTITION BY v.code ORDER BY AVG(s.converted) DESC) AS rank_in_variant
FROM web_sessions s
JOIN participants p ON p.participant_id = s.participant_id
JOIN experiments e  ON e.experiment_id  = p.experiment_id
JOIN variants v     ON v.variant_id     = p.variant_id
WHERE e.code = :exp
GROUP BY v.code, weekday
ORDER BY weekday, v.code;


-- name: quality_log
SELECT e.code AS experiment, q.check_name, q.rows_affected, q.note
FROM data_quality_log q
LEFT JOIN experiments e ON e.experiment_id = q.experiment_id
ORDER BY q.log_id;
