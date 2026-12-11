import argparse
import hashlib
import json
import os
import re
import sqlite3
import uuid
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path

from extractors.catalog_rules import product_rules, terms_rules
from pipeline.enrichment import enrich
from pipeline.evidence import Collector, parse

ROOT = Path(__file__).resolve().parents[1]


def now():
    return datetime.now(timezone.utc).isoformat()


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def unpack(value):
    return json.loads(value) if isinstance(value, str) else value


def identity(name):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "mfapis:"+name.casefold().strip()))


AUTO_TEXT = {"merchant_offers","reward_notes","eligibility_notes","application_links","terms_links","benefits"}
DESCRIPTIVE = AUTO_TEXT | {"evidence","field_sources","terms","fee_schedule"}


def completeness(payload):
    return sum(bool(payload.get(k)) for k in ("evidence","benefits","rewards","eligibility_rules"))/4


def semantic(value):
    if isinstance(value, list):
        return sorted((semantic(item) for item in value), key=encode)
    if isinstance(value, dict):
        return {k:semantic(v) for k,v in value.items() if "evidence" not in k}
    return value


def critical(payload):
    return {k:semantic(v) for k,v in payload.items() if k not in DESCRIPTIVE}


class Store:
    def __init__(self, sqlite_path=None):
        self.pg = sqlite_path is None
        if self.pg:
            import psycopg
            self.db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
        else:
            self.db = sqlite3.connect(sqlite_path)
            self.db.execute("PRAGMA foreign_keys=ON")
        with self.transaction():
            if self.pg:
                self.sql("SELECT pg_advisory_xact_lock(742561)")
            else:
                self.sql("BEGIN IMMEDIATE")
            self.sql("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY)")
            for path in sorted((ROOT/"migrations").glob("*.sql")):
                if "postgres" in path.name and not self.pg:
                    continue
                if self.sql("SELECT 1 FROM schema_migrations WHERE name=?", (path.name,)).fetchone():
                    continue
                script = path.read_text()
                if self.pg:
                    self.db.execute(script)
                else:
                    statement = ""
                    for char in script:
                        statement += char
                        if char == ";" and sqlite3.complete_statement(statement):
                            self.db.execute(statement)
                            statement = ""
                    if statement.strip():
                        raise ValueError("incomplete migration: " + path.name)
                self.sql("INSERT INTO schema_migrations VALUES (?)", (path.name,))

    def transaction(self):
        return self.db.transaction() if self.pg else self.db

    def sql(self, statement, args=()):
        return self.db.execute(statement.replace("?", "%s") if self.pg else statement, args)

    def lock(self, card):
        if self.pg:
            self.sql("SELECT pg_advisory_xact_lock(hashtext(?))",(card,))
        else:
            self.sql("BEGIN IMMEDIATE")

    def observe(self, source, payload, issues, digest, kind, stamp):
        name, issuer, url = (source[k] for k in ("card_name","issuer","source_url"))
        card, bank = identity(issuer+"/"+name), identity(issuer)
        with self.transaction():
            self.lock(card)
            old = self.sql("SELECT payload,version,last_verified_at FROM mf_cards WHERE card_id=?",(card,)).fetchone()
            version = old[1] if old else 0
            prior = unpack(old[0]) if old else {}
            # Reuse an explicit conflict resolution only for identical source bytes
            # and the exact candidate the reviewer examined.
            if issues and old:
                resolved = self.sql("SELECT candidate,resolution FROM mf_history WHERE entity_id=? AND content_hash=? AND verification_status='approve' AND resolution IS NOT NULL ORDER BY extracted_at DESC", (card,digest)).fetchall()
                for recorded, resolution in resolved:
                    choices = unpack(resolution)
                    if choices and unpack(recorded) == payload and set(issues) == {"conflicting "+field for field in choices}:
                        for field,value in choices.items():
                            payload[field] = value
                            payload["evidence"][field] = [line for line in payload["evidence"][field] if parse([line])[0].get(field)==value]
                        issues.clear()
                        break
            fields = sorted(k for k in set(prior) | set(payload)
                            if k not in DESCRIPTIVE and semantic(prior.get(k)) != semantic(payload.get(k)))
            if old and fields:
                issues.append("changed fields: " + ", ".join(fields))
            signature = hashlib.sha256(encode([critical(payload), sorted(set(issues))]).encode()).hexdigest()
            pending = self.sql("SELECT observation_id,candidate_hash FROM mf_history WHERE entity_id=? AND verification_status='flagged'", (card,)).fetchone()
            fetched = None if kind.startswith("mapped") else stamp
            if old and fetched:
                self.sql("UPDATE mf_cards SET last_fetched_at=? WHERE card_id=? AND (last_fetched_at IS NULL OR last_fetched_at<?)", (stamp,card,stamp))
            if pending and (not issues or pending[1] != signature):
                self.sql("UPDATE mf_history SET verification_status='superseded' WHERE observation_id=?", (pending[0],))
            if issues:
                result = "flagged"
                if old and all(i.startswith("changed fields:") for i in issues):
                    merged = dict(prior)
                    for field in AUTO_TEXT:
                        if field in payload:
                            merged[field] = payload[field]
                        else:
                            merged.pop(field,None)
                    if merged != prior:
                        self.sql("UPDATE mf_cards SET payload=?,completeness=?,version=version+1 WHERE card_id=?", (encode(merged),completeness(merged),card))
                        version += 1
                        self.history(card,source,kind,stamp,digest,"updated",merged,[],version-1,None)
                if pending and pending[1] == signature:
                    self.sql("UPDATE mf_history SET last_seen_at=?,candidate=?,content_hash=?,base_version=?,issuer=?,card_name=? WHERE observation_id=?",
                             (stamp,encode(payload),digest,version,issuer,name,pending[0]))
                    return result
            elif old:
                result = "updated" if prior != payload else "unchanged"
                self.sql("UPDATE mf_cards SET payload=?,completeness=?,version=version+?,data_status=CASE WHEN ?=1 AND data_status='mapped_partial' THEN 'partial' ELSE data_status END,last_verified_at=CASE WHEN last_verified_at<? THEN ? ELSE last_verified_at END WHERE card_id=?",
                         (encode(payload),completeness(payload),int(result=="updated"),int(bool(fetched)),stamp,stamp,card))
            else:
                result = "inserted"
                self.insert_card(source,payload,stamp,kind,fetched)
            self.history(card,source,kind,stamp,digest,result,payload,issues,version,signature)
        return result

    def history(self,card,source,kind,stamp,digest,status,payload,issues,version,signature):
        self.sql("INSERT INTO mf_history (observation_id,entity_id,source_url,source_type,extracted_at,content_hash,verification_status,candidate,issues,base_version,candidate_hash,last_seen_at,issuer,card_name) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                 (str(uuid.uuid4()),card,source["source_url"],kind,stamp,digest,status,encode(payload),encode(issues),version,signature,stamp,source["issuer"],source["card_name"]))

    def insert_card(self,source,payload,stamp,kind,fetched):
        name,issuer,url=(source[k] for k in ("card_name","issuer","source_url"))
        bank=identity(issuer)
        self.sql("INSERT INTO mf_issuers VALUES (?,?) ON CONFLICT DO NOTHING",(bank,issuer))
        score=completeness(payload)
        self.sql("INSERT INTO mf_cards VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                 (identity(issuer+"/"+name),bank,name,url,url,stamp,stamp,"mapped_partial" if kind.startswith("mapped") else "partial",score,1,encode(payload),fetched))

    def export(self, live_only=False):
        rows = self.sql("SELECT c.card_id,i.name,c.card_name,c.source_url,c.extracted_at,c.last_verified_at,c.data_status,c.completeness,c.version,c.last_fetched_at,EXISTS(SELECT 1 FROM mf_history h WHERE h.entity_id=c.card_id AND h.verification_status='flagged'),c.payload FROM mf_cards c JOIN mf_issuers i ON i.issuer_id=c.issuer_id WHERE (?=0 OR c.last_fetched_at IS NOT NULL AND c.data_status<>'mapped_partial') ORDER BY i.name,c.card_name",(int(live_only),))
        keys = "card_id issuer card_name source_url extracted_at last_verified_at data_status completeness version last_fetched_at pending_review".split()
        return [dict(dict(zip(keys, row[:-1])), **unpack(row[-1])) for row in rows]


def review(store, observation, decision, choices=None):
    with store.transaction():
        if store.pg:
            entity = store.sql("SELECT entity_id FROM mf_history WHERE observation_id=?", (observation,)).fetchone()
            if entity:
                store.lock(str(entity[0]))
        else:
            store.lock(None)
        row = store.sql("SELECT entity_id,base_version,candidate,source_url,extracted_at,verification_status,issues,issuer,card_name,source_type,last_seen_at FROM mf_history WHERE observation_id=?", (observation,)).fetchone()
        if not row or row[5] != "flagged":
            raise ValueError("expected a pending flagged observation")
        card, version, candidate, url, stamp, _, issues, issuer, name, kind, seen = row
        if decision == "approve":
            candidate = unpack(candidate)
            reasons = [i for i in unpack(issues) if not i.startswith("changed fields:")]
            selected = choices or {}
            conflicts = {i[len("conflicting "):] for i in reasons if i.startswith("conflicting ")}
            if len(set(reasons)) != len(conflicts) or set(selected) != conflicts:
                raise ValueError("resolve each conflicting field with an evidenced value; other validation issues require remapping")
            for field,value in selected.items():
                lines = candidate.get("evidence",{}).get(field,[])
                matches = [line for line in lines if parse([line])[0].get(field) == value and value is not None]
                if not matches:
                    raise ValueError("selected value has no matching source line")
                candidate[field] = value
                candidate["evidence"][field] = matches
            if version:
                changed = store.sql("UPDATE mf_cards SET payload=?,completeness=?,source_url=?,extracted_at=?,last_verified_at=?,version=version+1,data_status='reviewed' WHERE card_id=? AND version=?",
                                    (encode(candidate),completeness(candidate),url,seen or stamp,seen or stamp,card,version))
                if changed.rowcount != 1:
                    raise ValueError("stale review; compare current version")
            else:
                if not issuer or not name:
                    raise ValueError("refresh legacy observation before approval")
                store.insert_card(dict(issuer=issuer,card_name=name,source_url=url),candidate,seen or stamp,kind,None if kind.startswith("mapped") else seen or stamp)
            store.sql("UPDATE mf_history SET resolution=? WHERE observation_id=?", (encode(selected),observation))
        changed = store.sql("UPDATE mf_history SET verification_status=? WHERE observation_id=? AND verification_status='flagged'",(decision,observation))
        if changed.rowcount != 1:
            raise ValueError("observation already reviewed")


def execute(store, products, output, sample=False):
    output.mkdir(parents=True, exist_ok=True)
    run_id, started = str(uuid.uuid4()), now()
    def archive(digest,kind,body):
        with store.transaction():
            store.sql("INSERT INTO mf_documents VALUES (?,?,?) ON CONFLICT DO NOTHING", (digest,kind,body))
    collector = Collector(output/"raw", archive)
    fee_schedules = {}
    events, seen = [], set()
    for source in products:
        event = {key: source.get(key) for key in ("card_name","issuer","source_url")}
        try:
            if not all(event.values()) or not event["source_url"].startswith("https://"):
                raise ValueError("missing identity or official HTTPS source URL")
            key = identity(event["issuer"]+"/"+event["card_name"])
            if key in seen:
                raise ValueError("duplicate product in manifest")
            seen.add(key)
            issues = []
            if sample:
                lines = source["evidence"]
                digest = hashlib.sha256(encode(source).encode()).hexdigest()
                kind, stamp = "mapped_excerpt", source["observed_at"]
            else:
                lines, digest, kind = collector.fetch(source["source_url"])
                stamp = now()
                tokens = re.findall(r"[a-z0-9]+",source["card_name"].lower())
                distinctive = [t for t in tokens if t not in {"credit","bank","card","cards"}]
                if not any(all(t in re.sub(r"[^a-z0-9]","",line.lower()) for t in distinctive) for line in lines):
                    issues.append("product identity requires review")
            payload, warnings = parse(lines)
            if sample and source.get("mapped_fee_row"):
                row = source["mapped_fee_row"]
                for field, column in (("annual_fee","renewal"),("joining_fee","first_year")):
                    if payload[field] not in (None,row[column]):
                        issues.append("conflicting "+field)
                    else:
                        payload[field]=row[column]
                        payload["evidence"].setdefault(field,[]).append(row["row"])
                        payload.setdefault("field_sources",{})[field]=row["source_url"]
            if not sample:
                warnings.extend(enrich(payload,lines,source["source_url"]))
                payload.update(collector.links)
            warnings = product_rules(source,payload,lines,warnings,sample)
            if not sample and source.get("fee_schedule"):
                url = source["fee_schedule"]
                if url not in fee_schedules:
                    fee_schedules[url] = collector.fetch(url)
                fee_lines, fee_hash, fee_kind = fee_schedules[url]
                for row in fee_lines:
                    hit = re.match(re.escape(source["card_name"])+r"\s+([\d,]+)\s+([\d,]+)(?:\s|$)",row.strip(),re.I)
                    if hit:
                        for field, amount in zip(("joining_fee","annual_fee"),hit.groups()):
                            amount = int(amount.replace(",",""))
                            if payload[field] not in (None,amount):
                                issues.append("conflicting "+field)
                            else:
                                payload[field]=amount
                                payload["evidence"].setdefault(field,[]).append(row)
                                payload.setdefault("field_sources",{})[field]=url
                        payload["fee_schedule"]=dict(source_url=url,content_hash=fee_hash,source_type=fee_kind)
                        break
            if source.get("terms_url"):
                if sample:
                    terms = source["terms_excerpt"]
                    terms_hash = hashlib.sha256(encode(terms).encode()).hexdigest()
                    terms_kind = "mapped_pdf_excerpt"
                else:
                    terms, terms_hash, terms_kind = collector.fetch(source["terms_url"])
                payload["terms"] = dict(source_url=source["terms_url"], content_hash=terms_hash, source_type=terms_kind)
                terms_rules(source,payload,terms,issues)
            if not sample and not any((payload["evidence"],payload["benefits"],payload["rewards"],payload.get("eligibility_rules"))):
                issues.append("no supported product facts")
            if datetime.fromisoformat(stamp.replace("Z","+00:00")) < datetime.now(timezone.utc)-timedelta(days=90):
                issues.append("stale observation")
            issues.extend(warnings)
            event["result"] = store.observe(source,payload,issues,digest,kind,stamp)
            event.update(issues=issues,content_hash=digest)
        except Exception as exc:
            event.update(result="failed",error=str(exc))
        events.append(event)
        if not sample:
            print(encode(event),flush=True)
    report = dict(workflow_url=("https://github.com/"+os.environ["GITHUB_REPOSITORY"]+"/actions/runs/"+os.environ["GITHUB_RUN_ID"]) if os.getenv("GITHUB_RUN_ID") else None, run_id=run_id, started_at=started, finished_at=now(), mode="mapped_excerpt" if sample else "live",
                  counts=dict(Counter(e["result"] for e in events)), events=events)
    with store.transaction():
        store.sql("INSERT INTO mf_runs VALUES (?,?,?)",(run_id,started,encode(report)))
    (output/(run_id+".json")).write_text(encode(report))
    dataset = store.export(live_only=not sample)
    from collections import defaultdict
    coverage = defaultdict(int)
    completeness = Counter()
    field_gaps = []
    tracked = ("joining_fee","annual_fee","minimum_monthly_salary","minimum_annual_income","eligibility_rules","benefits","rewards","reward_notes","eligibility_notes","merchant_offers","application_links","terms_links","terms","fee_schedule")
    for row in dataset:
        missing = []
        coverage[row["issuer"]] += 1
        for field in tracked:
            value = row.get(field)
            if value is not None and value != []:
                completeness[field] += 1
            else:
                missing.append(field)
        field_gaps.append(dict(card_name=row["card_name"],issuer=row["issuer"],source_url=row["source_url"],missing_fields=missing))
    (output/"field-gaps.json").write_text(json.dumps(field_gaps,indent=2))
    quality = dict(run_id=run_id,workflow_url=report["workflow_url"],record_count=len(dataset),issuer_counts=dict(coverage),populated_fields=dict(completeness),run_counts=report["counts"])
    (output/"quality.json").write_text(encode(quality))
    summary = ["# MFAPIs execution report", "", "ETL run: " + run_id, "Mode: " + report["mode"],
               "Workflow: " + (report["workflow_url"] or "local execution"),
               "Stored cards: " + str(len(dataset)), "Issuers: " + str(len(coverage)),
               "Current run outcomes: " + encode(report["counts"]), "Populated fields: " + encode(dict(completeness))]
    (output/"submission.md").write_text("\n\n".join(summary)+"\n")
    print("Coverage",encode(quality),flush=True)
    (output/"cards.json").write_text(json.dumps(dataset,default=str,ensure_ascii=False,indent=2))
    return report


def cli():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample",action="store_true")
    parser.add_argument("--sqlite",help="SQLite rehearsal database; defaults to PostgreSQL via DATABASE_URL")
    parser.add_argument("--output",type=Path,default=Path("artifacts"))
    parser.add_argument("--choices",type=json.loads,help='JSON mapping of conflicting fields to evidenced values')
    parser.add_argument("--review",metavar="OBSERVATION_UUID")
    parser.add_argument("--decision",choices=["approve","reject"])
    args = parser.parse_args()
    if bool(args.review) != bool(args.decision):
        parser.error("--review and --decision must be used together")
    manifest = "samples/observations.json" if args.sample else "config/products.json"
    if args.sample and not args.sqlite and os.getenv("MFAPIS_FIXTURE_DB") != "1":
        parser.error("use a separate SQLite fixture database or explicitly set MFAPIS_FIXTURE_DB=1 on a test database")
    store = Store(args.sqlite)
    try:
        if args.review:
            review(store,args.review,args.decision,args.choices)
            return 0
        report = execute(store,json.loads((ROOT/manifest).read_text()),args.output,args.sample)
        print(json.dumps(report["counts"]))
        return int(bool(report["counts"].get("failed")))
    finally:
        store.db.close()
