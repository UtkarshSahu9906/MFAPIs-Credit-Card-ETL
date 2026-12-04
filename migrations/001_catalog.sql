CREATE TABLE IF NOT EXISTS mf_issuers (issuer_id UUID PRIMARY KEY, name TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS mf_cards (
 card_id UUID PRIMARY KEY, issuer_id UUID NOT NULL REFERENCES mf_issuers,
 card_name TEXT NOT NULL, official_url TEXT UNIQUE NOT NULL, source_url TEXT NOT NULL,
 extracted_at TIMESTAMPTZ NOT NULL, last_verified_at TIMESTAMPTZ NOT NULL,
 data_status TEXT NOT NULL, confidence_score NUMERIC NOT NULL, version INTEGER NOT NULL,
 payload JSONB NOT NULL, UNIQUE(issuer_id,card_name)
);
CREATE TABLE IF NOT EXISTS mf_history (
 observation_id UUID PRIMARY KEY, entity_id UUID NOT NULL, source_url TEXT NOT NULL,
 source_type TEXT NOT NULL, extracted_at TIMESTAMPTZ NOT NULL, content_hash TEXT NOT NULL,
 verification_status TEXT NOT NULL, candidate JSONB NOT NULL, issues JSONB NOT NULL,
 base_version INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS mf_history_entity ON mf_history(entity_id,extracted_at);
CREATE TABLE IF NOT EXISTS mf_runs (run_id UUID PRIMARY KEY, started_at TIMESTAMPTZ NOT NULL, report JSONB NOT NULL);
