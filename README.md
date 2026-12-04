# MFAPIs credit card ETL

The catalog tracks 66 identified products at the ten issuers in the assignment. Each product has an official page in `config/products.json`. A mapped product is distinct from a successful live extraction. The original HDFC, ICICI, Axis, SBI and IDFC modules remain available. The new entry point uses one configurable product-page collector and issuer-specific rules for HSBC income bands and SBI cashback terms.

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

The same command performs the initial and incremental loads. SQL migrations run on startup. The new UUID catalog uses the mf_ prefix and leaves legacy integer tables intact. Populate it from the mapped sources. Existing legacy database rows are not imported. PostgreSQL views expose master records, employment-specific eligibility, rewards, benefits and offers. Indian rupee amounts exclude taxes when qualified by the source text. An absent field means unknown. Empty lists mean no supported rule was extracted.

## Reproduce the sample

```sh
python main.py --sample --sqlite demo.sqlite --output demo
python main.py --sample --sqlite demo.sqlite --output demo
python -m unittest discover -s tests -v
```

Use a separate database for demonstration and live data. The sample contains mapped evidence excerpts collected from official pages, plus two rows from SBI's cashback revision PDF. These are excerpts, not downloaded source files. The checked-in sample API export and both execution reports are in `samples/replay/`. The first run inserted 52 records. The repeat saw 52 unchanged. Of 52 records, 18 contain a joining fee and two contain an annual fee. One has employment-specific income requirements and one has two cashback rules. Most product details still need enrichment. No popularity ranking or full terms audit was performed.

## Scheduling, monitoring and review

On a persistent Linux host use the provided weekly crontab in `deploy/mfapis.cron`. Adjust its absolute path. Keep PostgreSQL and the archive on persistent volumes. Back up both together. Live collection checks robots.txt, retries transient HTTP failures, archives HTML/PDF by SHA-256 and records per-source outcomes. Failed fetches leave existing data intact. Inspect run reports, mf_runs and mf_history for failures, conflicts and stale observations. Each product is committed separately and PostgreSQL writers serialize by card ID. Review records have a candidate payload, exact evidence, URL, timestamp and version. The confidence field is a coarse completeness heuristic across four field groups.

```sql
SELECT observation_id,source_url,issues,candidate
FROM mf_history WHERE verification_status='flagged';
SELECT card_name,last_verified_at FROM mf_cards
WHERE last_verified_at < now() - interval '90 days';
```

Compare the candidate with archived source material. Use the observation UUID with `python main.py --review UUID --decision approve` or `--decision reject`. Approval requires the same baseline version and a change-only flag. For blocking validation errors, fix the mapping or parser and rerun. Preserve distinct eligibility bands and statement-cycle caps. Review product-specific exclusions in linked terms before using partial records for financial decisions.

## Verification and maintenance

The acceptance workflow installs parser dependencies, starts temporary PostgreSQL, runs HTML/PDF and review tests, and replays the sample twice. Push and manual runs also attempt live retrieval against a fresh database and upload execution artifacts. Issuer access restrictions and changed layouts can produce failed or flagged results. A successful sample replay does not establish current source availability. For a renamed product, reconcile the catalog key before loading. Review changed redirects and fee conditions against the official product page. Sample data older than 90 days is flagged by design.

## Combined coverage report

Run `python -m pipeline.coverage` to collect all live pages. For failed URLs or pages with no parsable facts and no accepted record, this command imports a dated official-source excerpt only when it contains captured facts. The export labels these rows `mapped_partial`. The live report still counts the original fetch failure. Stale excerpts go to review. The GitHub coverage job checks for at least 50 loaded cards across ten issuers in the combined export. Inspect `live/quality.json` for live-only coverage and `live/combined/quality.json` for the combined breakdown. Archived raw documents, machine-readable data, and both reports are downloadable from the run artifact. 

The Weekly issuer refresh workflow runs Mondays at 02:15 India time on main. Each refresh restores the last successful PostgreSQL checkpoint and verifies the new dump by restoring it to another database. A missing prior artifact stops the run. Checkpoints are retained for 90 days. The weekly-execution artifact includes card records, field counts, review events and raw documents. Product application and terms links are collected from issuer-hosted anchors. Reward and eligibility notes retain original wording when a numeric rule cannot be normalized safely.
