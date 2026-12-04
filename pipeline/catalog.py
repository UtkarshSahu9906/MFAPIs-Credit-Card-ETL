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

from extractors.catalog_rules import hsbc_eligibility, sbi_cashback_table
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
            for path in sorted((ROOT/"migrations").glob("*.sql")):
                if "postgres" in path.name and not self.pg:
                    continue
                for statement in path.read_text().split(";"):
                    if statement.strip():
                        self.sql(statement)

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
            if old and unpack(old[0]) != payload:
                issues.append("changed fields: "+", ".join(k for k in payload if payload[k]!=unpack(old[0]).get(k)))
            if issues:
                result = "flagged"
            elif old:
                result = "unchanged"
                if datetime.fromisoformat(str(old[2]).replace("Z","+00:00")) <= datetime.fromisoformat(stamp.replace("Z","+00:00")):
                    self.sql("UPDATE mf_cards SET last_verified_at=? WHERE card_id=?", (stamp,card))
            else:
                result = "inserted"
                self.sql("INSERT INTO mf_issuers VALUES (?,?) ON CONFLICT DO NOTHING",(bank,issuer))
                known = sum(bool(group) for group in (payload["evidence"],payload["benefits"],payload["rewards"],payload.get("eligibility_rules")))
                self.sql("INSERT INTO mf_cards VALUES (?,?,?,?,?,?,?,?,?,?,?)",(card,bank,name,url,url,stamp,stamp,"mapped_partial" if kind=="mapped_excerpt" else "partial",known/4,1,encode(payload)))
            self.sql("INSERT INTO mf_history VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (str(uuid.uuid4()),card,url,kind,stamp,digest,result,encode(payload),encode(issues),version))
        return result

    def export(self):
        rows = self.sql("SELECT c.card_id,i.name,c.card_name,c.source_url,c.extracted_at,c.last_verified_at,c.data_status,c.confidence_score,c.version,c.payload FROM mf_cards c JOIN mf_issuers i ON i.issuer_id=c.issuer_id ORDER BY i.name,c.card_name")
        keys = "card_id issuer card_name source_url extracted_at last_verified_at data_status confidence_score version".split()
        return [dict(dict(zip(keys, row[:-1])), **unpack(row[-1])) for row in rows]


def review(store, observation, decision):
    with store.transaction():
        row = store.sql("SELECT entity_id,base_version,candidate,source_url,extracted_at,verification_status,issues FROM mf_history WHERE observation_id=?", (observation,)).fetchone()
        if not row or row[5] != "flagged":
            raise ValueError("expected a pending flagged observation")
        card, version, candidate, url, stamp, _, issues = row
        store.lock(str(card))
        if decision == "approve":
            if not version or any(not reason.startswith("changed fields:") for reason in unpack(issues)):
                raise ValueError("resolve validation issues in the source mapping and rerun")
            changed = store.sql("UPDATE mf_cards SET payload=?,source_url=?,extracted_at=?,last_verified_at=?,version=version+1,data_status='reviewed' WHERE card_id=? AND version=?",
                                (encode(unpack(candidate)),url,stamp,stamp,card,version))
            if changed.rowcount != 1:
                raise ValueError("stale review; compare current version")
        changed = store.sql("UPDATE mf_history SET verification_status=? WHERE observation_id=? AND verification_status='flagged'",(decision,observation))
        if changed.rowcount != 1:
            raise ValueError("observation already reviewed")


def execute(store, products, output, sample=False):
    output.mkdir(parents=True, exist_ok=True)
    run_id, started = str(uuid.uuid4()), now()
    collector = Collector(output/"raw")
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
            if not sample and source["card_name"] == "Gaj: Credit Card":
                # The FAQ names the product and specifies the year the annual fee starts.
                for line in lines:
                    match = re.match(r"The Gaj: Credit Card comes with a Joining Fee of ₹([\d,]+) \+ GST and an Annual Fee \(applicable from second card anniversary year\) of ₹([\d,]+) \+ GST(?:[.]|$)", " ".join(line.split()), re.I)
                    if match:
                        for key, value in zip(("joining_fee","annual_fee"),match.groups()):
                            payload[key] = float(value.replace(",",""))
                            payload["evidence"][key] = [line]
                        warnings = [w for w in warnings if w not in {"conflicting joining_fee","conflicting annual_fee"}]
                        break
            if source["issuer"] == "HSBC":
                payload["eligibility_rules"] = hsbc_eligibility(lines)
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
                if source["issuer"] == "HSBC":
                    pdf_fields, pdf_issues = parse(terms)
                    issues.extend(pdf_issues)
                    for field in ("annual_fee","joining_fee"):
                        if pdf_fields[field] is None:
                            continue
                        if payload[field] is not None and payload[field] != pdf_fields[field]:
                            issues.append("HTML/PDF conflict: "+field)
                        elif payload[field] is None:
                            payload[field] = pdf_fields[field]
                            payload["evidence"][field] = pdf_fields["evidence"][field]
                            payload.setdefault("field_sources",{})[field] = source["terms_url"]
                rules = sbi_cashback_table(terms,source["terms_url"]) if source["issuer"] == "SBI Card" else []
                payload["rewards"].extend(rules)
                if source["issuer"] == "SBI Card" and not rules and not payload.get("fee_schedule"):
                    issues.append("cashback PDF layout requires review")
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
    report = dict(run_id=run_id, started_at=started, finished_at=now(), mode="mapped_excerpt" if sample else "live",
                  counts=dict(Counter(e["result"] for e in events)), events=events)
    with store.transaction():
        store.sql("INSERT INTO mf_runs VALUES (?,?,?)",(run_id,started,encode(report)))
    (output/(run_id+".json")).write_text(encode(report))
    dataset = store.export()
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
    quality = dict(record_count=len(dataset),issuer_counts=dict(coverage),populated_fields=dict(completeness),run_counts=report["counts"])
    (output/"quality.json").write_text(encode(quality))
    print("Coverage",encode(quality),flush=True)
    (output/"cards.json").write_text(json.dumps(dataset,default=str,ensure_ascii=False,indent=2))
    return report


def cli():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample",action="store_true")
    parser.add_argument("--sqlite",help="SQLite rehearsal database; defaults to PostgreSQL via DATABASE_URL")
    parser.add_argument("--output",type=Path,default=Path("artifacts"))
    parser.add_argument("--review",metavar="OBSERVATION_UUID")
    parser.add_argument("--decision",choices=["approve","reject"])
    args = parser.parse_args()
    if bool(args.review) != bool(args.decision):
        parser.error("--review and --decision must be used together")
    manifest = "samples/observations.json" if args.sample else "config/products.json"
    store = Store(args.sqlite)
    try:
        if args.review:
            review(store,args.review,args.decision)
            return 0
        report = execute(store,json.loads((ROOT/manifest).read_text()),args.output,args.sample)
        print(json.dumps(report["counts"]))
        return int(bool(report["counts"].get("failed")))
    finally:
        store.db.close()
