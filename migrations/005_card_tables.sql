DROP VIEW IF EXISTS mf_credit_card_master;
DROP VIEW IF EXISTS mf_eligibility;
DROP VIEW IF EXISTS mf_employment_rules;
DROP VIEW IF EXISTS mf_rewards;
DROP VIEW IF EXISTS mf_benefits;
DROP VIEW IF EXISTS mf_merchant_offers;
CREATE TABLE card_catalog (
 card_id UUID PRIMARY KEY, issuer TEXT NOT NULL,
 card_name TEXT NOT NULL, official_url TEXT UNIQUE NOT NULL, source_url TEXT NOT NULL,
 extracted_at TIMESTAMPTZ NOT NULL, last_verified_at TIMESTAMPTZ NOT NULL,
 data_status TEXT NOT NULL, completeness NUMERIC NOT NULL, version INTEGER NOT NULL,
 payload JSONB NOT NULL, last_fetched_at TIMESTAMPTZ, UNIQUE(issuer,card_name)
);
INSERT INTO card_catalog SELECT c.card_id,i.name,c.card_name,c.official_url,c.source_url,c.extracted_at,
 c.last_verified_at,c.data_status,c.completeness,c.version,c.payload,c.last_fetched_at
 FROM mf_cards c LEFT JOIN mf_issuers i ON i.issuer_id=c.issuer_id;
DROP TABLE mf_cards;
DROP TABLE mf_issuers;
DROP TABLE mf_runs;
ALTER TABLE mf_history RENAME TO card_history;
ALTER TABLE mf_documents RENAME TO card_documents;
DROP INDEX mf_history_entity;
DROP INDEX mf_one_pending;
CREATE INDEX card_history_entity ON card_history(entity_id,extracted_at);
CREATE UNIQUE INDEX card_one_pending ON card_history(entity_id) WHERE verification_status='flagged';
