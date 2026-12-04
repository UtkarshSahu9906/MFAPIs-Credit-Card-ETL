"""Produce a combined export with an explicit, dated manual fallback after failures."""
import json
from pathlib import Path
from pipeline.catalog import ROOT, Store, execute


def main():
    store = Store()
    try:
        products = json.loads((ROOT/"config/products.json").read_text())
        samples = json.loads((ROOT/"samples/observations.json").read_text())
        live = execute(store,products,Path("live"))
        failures = {e["source_url"] for e in live["events"] if e["result"]=="failed"}
        accepted = {r["source_url"] for r in store.export()}
        mapped = [s for s in samples if s["source_url"] in failures-accepted
                  and (s["evidence"] or s.get("terms_excerpt"))]
        combined = Path("live/combined")
        execute(store,mapped,combined,True)
        quality = json.loads((combined/"quality.json").read_text())
        statuses = {}
        for row in store.export():
            statuses[row["data_status"]] = statuses.get(row["data_status"],0)+1
        quality.update(statuses=statuses,live_counts=live["counts"])
        (combined/"quality.json").write_text(json.dumps(quality,indent=2))
        print("Combined coverage",json.dumps(quality))
        return int(quality["record_count"] < 50 or len(quality["issuer_counts"]) < 10)
    finally:
        store.db.close()


if __name__=="__main__":
    raise SystemExit(main())
