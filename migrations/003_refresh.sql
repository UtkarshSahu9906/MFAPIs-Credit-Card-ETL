ALTER TABLE mf_cards ADD COLUMN last_fetched_at TIMESTAMPTZ;
UPDATE mf_cards SET last_fetched_at=last_verified_at WHERE data_status NOT LIKE 'mapped%';
ALTER TABLE mf_history ADD COLUMN candidate_hash TEXT;
ALTER TABLE mf_history ADD COLUMN last_seen_at TIMESTAMPTZ;
ALTER TABLE mf_history ADD COLUMN issuer TEXT;
ALTER TABLE mf_history ADD COLUMN card_name TEXT;
UPDATE mf_history SET verification_status='superseded' WHERE verification_status='flagged' AND observation_id IN (
 SELECT observation_id FROM (SELECT observation_id,row_number() OVER(PARTITION BY entity_id ORDER BY extracted_at DESC,observation_id DESC) AS n FROM mf_history WHERE verification_status='flagged') ranked WHERE n>1
);
CREATE UNIQUE INDEX mf_one_pending ON mf_history(entity_id) WHERE verification_status='flagged';
CREATE TABLE mf_documents(content_hash TEXT PRIMARY KEY, source_type TEXT NOT NULL, body BYTEA NOT NULL);
ALTER TABLE mf_history ADD COLUMN resolution JSONB;
ALTER TABLE mf_cards RENAME COLUMN confidence_score TO completeness;
