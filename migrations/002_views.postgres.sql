CREATE OR REPLACE VIEW mf_credit_card_master AS SELECT card_id,issuer_id,card_name,official_url,
 payload->>'card_network' AS card_network,payload->>'card_category' AS card_category,
 payload->>'card_variant' AS card_variant,(payload->>'joining_fee')::numeric AS joining_fee,
 (payload->>'annual_fee')::numeric AS annual_fee,payload->>'status' AS status FROM mf_cards;
CREATE OR REPLACE VIEW mf_eligibility AS SELECT card_id,(payload->>'minimum_age')::integer AS minimum_age,
 (payload->>'maximum_age')::integer AS maximum_age,(payload->>'minimum_monthly_salary')::numeric AS minimum_monthly_salary,
 (payload->>'minimum_annual_income')::numeric AS minimum_annual_income,payload->>'employment_type' AS employment_type,
 payload->'city_criteria' AS city_criteria,payload->>'eligibility_notes' AS eligibility_notes FROM mf_cards;
CREATE OR REPLACE VIEW mf_rewards AS SELECT card_id,r.* FROM mf_cards CROSS JOIN LATERAL
 jsonb_to_recordset(payload->'rewards') r(spend_category text,reward_type text,reward_rate numeric,reward_unit text,monthly_cap numeric,exclusions text,evidence text);
CREATE OR REPLACE VIEW mf_benefits AS SELECT card_id,b.* FROM mf_cards CROSS JOIN LATERAL
 jsonb_to_recordset(payload->'benefits') b(benefit_type text,benefit_description text,frequency text,conditions text);
CREATE OR REPLACE VIEW mf_merchant_offers AS SELECT card_id,o.* FROM mf_cards CROSS JOIN LATERAL
 jsonb_to_recordset(payload->'merchant_offers') o(description text);
CREATE OR REPLACE VIEW mf_employment_rules AS SELECT card_id,e.* FROM mf_cards CROSS JOIN LATERAL
 jsonb_to_recordset(payload->'eligibility_rules') e(employment_type text,minimum_age integer,maximum_age integer,minimum_annual_income numeric,income_evidence text,age_evidence text);
