CREATE SCHEMA IF NOT EXISTS ai_raw;
CREATE SCHEMA IF NOT EXISTS ai_curated;

CREATE TABLE IF NOT EXISTS ai_raw.housing_raw (
    record_id       TEXT PRIMARY KEY,
    med_inc         DOUBLE PRECISION NOT NULL CHECK (med_inc > 0),
    house_age       DOUBLE PRECISION NOT NULL CHECK (house_age >= 0),
    ave_rooms       DOUBLE PRECISION NOT NULL CHECK (ave_rooms > 0),
    ave_bedrms      DOUBLE PRECISION NOT NULL CHECK (ave_bedrms > 0),
    population      DOUBLE PRECISION NOT NULL CHECK (population > 0),
    ave_occup       DOUBLE PRECISION NOT NULL CHECK (ave_occup > 0),
    latitude        DOUBLE PRECISION NOT NULL,
    longitude       DOUBLE PRECISION NOT NULL,
    med_house_val   DOUBLE PRECISION NOT NULL CHECK (med_house_val > 0),
    dataset_version TEXT NOT NULL,
    owner_email     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_curated.housing_training (
    record_id       TEXT PRIMARY KEY,
    med_inc         DOUBLE PRECISION NOT NULL CHECK (med_inc > 0),
    house_age       DOUBLE PRECISION NOT NULL CHECK (house_age >= 0),
    ave_rooms       DOUBLE PRECISION NOT NULL CHECK (ave_rooms > 0),
    ave_bedrms      DOUBLE PRECISION NOT NULL CHECK (ave_bedrms > 0),
    population      DOUBLE PRECISION NOT NULL CHECK (population > 0),
    ave_occup       DOUBLE PRECISION NOT NULL CHECK (ave_occup > 0),
    latitude        DOUBLE PRECISION NOT NULL,
    longitude       DOUBLE PRECISION NOT NULL,
    med_house_val   DOUBLE PRECISION NOT NULL CHECK (med_house_val > 0),
    dataset_version TEXT NOT NULL
);

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'analyst_role') THEN
        CREATE ROLE analyst_role LOGIN PASSWORD 'ZmienHasloAnalityka!';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'trainer_role') THEN
        CREATE ROLE trainer_role LOGIN PASSWORD 'ZmienHasloTreningu!';
    END IF;
END$$;

REVOKE ALL ON SCHEMA public FROM PUBLIC;

-- Blokada ai_raw dla obu ról
REVOKE ALL ON SCHEMA ai_raw FROM analyst_role;
REVOKE ALL ON ALL TABLES IN SCHEMA ai_raw FROM analyst_role;
REVOKE ALL ON SCHEMA ai_raw FROM trainer_role;
REVOKE ALL ON ALL TABLES IN SCHEMA ai_raw FROM trainer_role;

-- Odczyt ai_curated dla analityka i procesu treningowego
GRANT USAGE ON SCHEMA ai_curated TO analyst_role;
GRANT SELECT ON ai_curated.housing_training TO analyst_role;

GRANT USAGE ON SCHEMA ai_curated TO trainer_role;
GRANT SELECT ON ai_curated.housing_training TO trainer_role;
