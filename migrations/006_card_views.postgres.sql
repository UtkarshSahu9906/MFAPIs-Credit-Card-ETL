ALTER TABLE card_history RENAME CONSTRAINT mf_history_pkey TO card_history_pkey;
ALTER TABLE card_documents RENAME CONSTRAINT mf_documents_pkey TO card_documents_pkey;
CREATE VIEW card_master AS SELECT card_id,issuer,card_name,official_url,
(payload->>'joining_fee')::numeric AS joining_fee,(payload->>'annual_fee')::numeric AS annual_fee,
payload->'fee_options' AS fee_options,last_fetched_at,last_verified_at,
EXISTS(SELECT 1 FROM card_history h WHERE h.entity_id=c.card_id AND verification_status='flagged') AS pending_review
FROM card_catalog c;
CREATE VIEW card_eligibility AS SELECT card_id,(payload->>'minimum_age')::integer AS minimum_age,
 (payload->>'maximum_age')::integer AS maximum_age,(payload->>'minimum_monthly_salary')::numeric AS minimum_monthly_salary,
 (payload->>'minimum_annual_income')::numeric AS minimum_annual_income,payload->>'employment_type' AS employment_type,
 payload->'city_criteria' AS city_criteria,payload->>'eligibility_notes' AS eligibility_notes FROM card_catalog;
CREATE VIEW card_rewards AS SELECT card_id,r.* FROM card_catalog CROSS JOIN LATERAL
 jsonb_to_recordset(payload->'rewards') r(spend_category text,reward_type text,reward_rate numeric,reward_unit text,monthly_cap numeric,exclusions text,evidence text);
CREATE VIEW card_benefits AS SELECT card_id,b.* FROM card_catalog CROSS JOIN LATERAL
 jsonb_to_recordset(payload->'benefits') b(benefit_type text,benefit_description text,frequency text,conditions text);
CREATE VIEW card_merchant_offers AS SELECT card_id,o.* FROM card_catalog CROSS JOIN LATERAL
 jsonb_to_recordset(payload->'merchant_offers') o(description text);
CREATE VIEW card_employment_rules AS SELECT card_id,e.* FROM card_catalog CROSS JOIN LATERAL
 jsonb_to_recordset(payload->'eligibility_rules') e(employment_type text,minimum_age integer,maximum_age integer,minimum_annual_income numeric,income_evidence text,age_evidence text);
