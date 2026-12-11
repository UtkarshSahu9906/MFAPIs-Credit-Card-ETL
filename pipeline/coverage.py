"""Refresh the production catalog exclusively from live issuer sources."""
import json
from pathlib import Path
from pipeline.catalog import ROOT, Store, execute


def main():
    store = Store()
    try:
        products = json.loads((ROOT/"config/products.json").read_text())
        report = execute(store, products, Path("live"))
        quality = json.loads(Path("live/quality.json").read_text())
        return int(bool(report["counts"].get("failed")) or quality["record_count"] < 50
                   or len(quality["issuer_counts"]) < 10)
    finally:
        store.db.close()


if __name__ == "__main__":
    raise SystemExit(main())
