"""Rebuild data/stores_snapshot.json from the live sources.

The snapshot is the offline fallback the app serves when a sheet stops being
shared or the API is unreachable. Refresh it whenever stores are added or
closed, and commit the result.

    set TSC_API_KEY=...           (PowerShell: $env:TSC_API_KEY="...")
    python tools/refresh_snapshot.py
"""

from __future__ import annotations

import datetime as dt
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from tsc import sources, stores  # noqa: E402


def main() -> int:
    if not os.environ.get("TSC_API_KEY"):
        print("ERROR: TSC_API_KEY is not set. Coordinates and pincodes come from "
              "the stores API, so the snapshot would be incomplete without it.")
        return 1

    print("Fetching display sheet...")
    display = sources.fetch_display_sheet()
    print(f"  {len(display.stores)} stores, {len(display.columns)} product columns, "
          f"updated {display.last_updated}")

    print("Fetching store details sheet...")
    details = sources.fetch_store_details()
    print(f"  {len(details)} rows")

    print("Fetching stores API...")
    api_stores = sources.fetch_api_stores()
    print(f"  {len(api_stores)} stores")

    built = stores.build_stores(display, details, api_stores)
    if not built:
        print("ERROR: join produced no stores; refusing to overwrite the snapshot.")
        return 1

    with_coords = sum(1 for s in built if s.lat and s.lon)
    if with_coords < len(built) * 0.9:
        print(f"ERROR: only {with_coords}/{len(built)} stores have coordinates; "
              "refusing to overwrite the snapshot.")
        return 1

    stores.save_snapshot(built, meta={
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "sheet_last_updated": display.last_updated,
        "store_count": len(built),
        "product_count": len(display.columns),
        "categories": display.categories,
    })

    print(f"\nWrote {stores.SNAPSHOT_PATH}")
    print(f"  stores       : {len(built)}")
    print(f"  coordinates  : {with_coords}/{len(built)}")
    print(f"  products     : {len(display.columns)} across {len(display.categories)} categories")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
