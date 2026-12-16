# MFAPIs credit card ETL

The catalog tracks 66 identified products at the ten issuers in the assignment. Each product has an official page in `config/products.json`. A mapped product is distinct from a successful live extraction. Historical per-bank implementations are under legacy/. The new entry point uses one configurable product-page collector and issuer-specific rules for HSBC income bands and SBI cashback terms.

## Install and run

Use Python 3.11+ and PostgreSQL 15+. Create a database and a role with permission to create tables. From the repository root:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env to identify your database and credentials.
set -a
. ./.env
set +a
python main.py
```

The same command performs the initial and incremental loads. SQL migrations run on startup. The new UUID catalog uses the card_ prefix and leaves legacy integer tables intact. Run reports are written as JSON files to the output directory. Populate it from the mapped sources. Existing legacy database rows are not imported. PostgreSQL views expose master records, employment-specific eligibility, rewards, benefits and offers. Indian rupee amounts exclude taxes when qualified by the source text. An absent field means unknown. Empty lists mean no supported rule was extracted.

## Reproduce the sample

```sh
python main.py --sample --sqlite demo.sqlite --output demo
python main.py --sample --sqlite demo.sqlite --output demo
python -m unittest discover -s tests -v
```

Use a separate database for demonstration and live data. The sample contains mapped evidence excerpts collected from official pages, plus two rows from SBI's cashback revision PDF. These are excerpts, not downloaded source files. The checked-in sample API export and both execution reports are in `samples/replay/`. The first run inserted 52 records. The repeat saw 52 unchanged. Of 52 records, 18 contain a joining fee and two contain an annual fee. One has employment-specific income requirements and one has two cashback rules. Most product details still need enrichment. No popularity ranking or full terms audit was performed.

## Scheduling, monitoring and review

On a persistent Linux host use the provided weekly crontab in `deploy/mfapis.cron`. Adjust its absolute path. Keep PostgreSQL and the archive on persistent volumes. Back up both together. Live collection checks robots.txt, retries transient HTTP failures, archives HTML/PDF by SHA-256 and records per-source outcomes. Failed fetches leave existing data intact. Inspect run reports and card_history for failures, conflicts and stale observations. Each product is committed separately and PostgreSQL writers serialize by card ID. Review records have a candidate payload, exact evidence, URL, timestamp and version. The export labels the four-group coverage metric completeness.

```sql
SELECT observation_id,source_url,issues,candidate
FROM card_history WHERE verification_status='flagged';
SELECT card_name,last_verified_at FROM card_catalog
WHERE last_verified_at < now() - interval '90 days';
```

Compare the candidate with archived source material. Use the observation UUID with `python main.py --review UUID --decision approve` or `--decision reject`. Approval checks the current version. For conflicting parsed values, supply an evidence-backed selection such as `--choices '{"annual_fee":500}'`. For blocking validation errors, fix the mapping or parser and rerun. Preserve distinct eligibility bands and statement-cycle caps. Review product-specific exclusions in linked terms before using partial records for financial decisions.

## Verification and maintenance

The acceptance workflow installs parser dependencies, starts temporary PostgreSQL, runs HTML/PDF and review tests, and replays the sample twice. Push and manual runs also attempt live retrieval against a fresh database and upload execution artifacts. Issuer access restrictions and changed layouts can produce failed or flagged results. A successful sample replay does not establish current source availability. For a renamed product, reconcile the catalog key before loading. Review changed redirects and fee conditions against the official product page. Sample data older than 90 days is flagged by design.

## Weekly refresh and deployment

Set the GitHub Actions secret `MFAPIS_DATABASE_URL` to a persistent PostgreSQL database. Use the same connection in the operator shell as `DATABASE_URL` for reviews. Configure TLS, restrict network access and schedule database backups on the host. Choose either the Monday workflow or host cron. Workflow dumps are secondary backups. Test recovery into a separate empty database with `pg_restore --exit-on-error --no-owner -d restore_test catalog.dump`.

Newly fetched source bytes are stored by SHA-256 in `card_documents` in PostgreSQL. The history content hash identifies the primary document. Terms and fee schedules retain their own hashes. Include the document table in backups. Historical artifact-only bytes require a separate import from retained archives.

Production coverage uses live issuer sources. Previous fixture-only rows are excluded from live exports until confirmed. Use a separate fixture database for demonstrations. A changed critical value keeps the verified value visible and sets pending_review. A repeated proposal updates its last_seen_at. A superseded proposal cannot be approved. last_fetched_at records live observations. last_verified_at records confirmation of the stored critical facts.

Use live/submission.md, live/quality.json and the linked workflow from the same run for the assignment submission. Stored-card totals include historical accepted cards. Run outcomes describe the current refresh. Review failures before quoting coverage.
