DROP VIEW mf_credit_card_master;
CREATE VIEW mf_credit_card_master AS SELECT card_id,issuer_id,card_name,official_url,
(payload->>'joining_fee')::numeric AS joining_fee,(payload->>'annual_fee')::numeric AS annual_fee,
payload->'fee_options' AS fee_options,last_fetched_at,last_verified_at,
EXISTS(SELECT 1 FROM mf_history h WHERE h.entity_id=c.card_id AND verification_status='flagged') AS pending_review
FROM mf_cards c;
