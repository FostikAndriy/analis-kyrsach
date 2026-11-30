-- Схема аналітичного сховища для A/B-експериментів.
-- Одна база тримає кілька експериментів одночасно, тому всі таблиці
-- з фактами прив'язані до experiment_id через учасника.

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS web_sessions;
DROP TABLE IF EXISTS gameplay_metrics;
DROP TABLE IF EXISTS participants;
DROP TABLE IF EXISTS variants;
DROP TABLE IF EXISTS data_quality_log;
DROP TABLE IF EXISTS experiments;

CREATE TABLE experiments (
    experiment_id   INTEGER PRIMARY KEY,
    code            TEXT    NOT NULL UNIQUE,
    title           TEXT    NOT NULL,
    primary_metric  TEXT    NOT NULL,
    source_url      TEXT
);

CREATE TABLE variants (
    variant_id      INTEGER PRIMARY KEY,
    experiment_id   INTEGER NOT NULL REFERENCES experiments(experiment_id),
    code            TEXT    NOT NULL,
    is_control      INTEGER NOT NULL CHECK (is_control IN (0, 1)),
    description     TEXT,
    UNIQUE (experiment_id, code)
);

-- Учасник експерименту. external_user_id береться з сирого датасету,
-- тому унікальний лише в межах одного експерименту.
CREATE TABLE participants (
    participant_id   INTEGER PRIMARY KEY,
    experiment_id    INTEGER NOT NULL REFERENCES experiments(experiment_id),
    external_user_id INTEGER NOT NULL,
    variant_id       INTEGER NOT NULL REFERENCES variants(variant_id),
    UNIQUE (experiment_id, external_user_id)
);

-- Ігрова активність (експеримент cookie_cats): одна строка на гравця.
CREATE TABLE gameplay_metrics (
    participant_id  INTEGER PRIMARY KEY REFERENCES participants(participant_id),
    sum_gamerounds  INTEGER NOT NULL CHECK (sum_gamerounds >= 0),
    retention_1     INTEGER NOT NULL CHECK (retention_1 IN (0, 1)),
    retention_7     INTEGER NOT NULL CHECK (retention_7 IN (0, 1)),
    is_outlier      INTEGER NOT NULL DEFAULT 0
);

-- Візити на лендинг (експеримент landing_page): подія з часом.
CREATE TABLE web_sessions (
    session_id      INTEGER PRIMARY KEY,
    participant_id  INTEGER NOT NULL REFERENCES participants(participant_id),
    event_ts        TEXT    NOT NULL,
    event_date      TEXT    NOT NULL,
    landing_page    TEXT    NOT NULL,
    converted       INTEGER NOT NULL CHECK (converted IN (0, 1))
);

-- Журнал очищення: що саме викинули з сирих даних і чому.
CREATE TABLE data_quality_log (
    log_id          INTEGER PRIMARY KEY,
    experiment_id   INTEGER REFERENCES experiments(experiment_id),
    check_name      TEXT    NOT NULL,
    rows_affected   INTEGER NOT NULL,
    note            TEXT
);

CREATE INDEX idx_participants_variant ON participants(variant_id);
CREATE INDEX idx_sessions_date        ON web_sessions(event_date);
CREATE INDEX idx_sessions_participant ON web_sessions(participant_id);
