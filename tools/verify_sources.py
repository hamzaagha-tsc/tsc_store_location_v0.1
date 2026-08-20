"""Smoke-test the data layer against the live sources.

Run from the project root:   python tools/verify_sources.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from tsc import sources, stores  # noqa: E402


def main() -> int:
    print("=" * 74)
    print("DISPLAY SHEET")
    display = sources.fetch_display_sheet()
    print(f"  last updated     : {display.last_updated}")
    print(f"  stores           : {len(display.stores)}")
    print(f"  product columns  : {len(display.columns)}")
    print(f"  categories       : {len(display.categories)} -> {', '.join(display.categories)}")

    print("\nSTORE DETAILS SHEET")
    details = sources.fetch_store_details()
    print(f"  rows with store id : {len(details)}")
    active = sum(1 for d in details.values() if "inactive" not in d.get("active", "").lower())
    print(f"  active             : {active}")

    print("\nSTORES API")
    if not os.environ.get("TSC_API_KEY"):
        print("  !! TSC_API_KEY not set - skipping (coordinates would be missing)")
        api_stores = []
    else:
        api_stores = sources.fetch_api_stores()
        print(f"  stores             : {len(api_stores)}")

    print("\nJOIN")
    built = stores.build_stores(display, details, api_stores)
    print(f"  joined stores      : {len(built)}")
    if not built:
        print("  !! join produced nothing")
        return 1

    with_coords = sum(1 for s in built if s.lat and s.lon)
    with_pin = sum(1 for s in built if len(s.pincode) == 6)
    with_addr = sum(1 for s in built if s.address)
    with_phone = sum(1 for s in built if s.phone)
    with_email = sum(1 for s in built if s.email)
    with_floor = sum(1 for s in built if s.floor)
    with_zone = sum(1 for s in built if s.zone)
    total = len(built)

    def line(label: str, value: int) -> None:
        flag = "  <-- GAP" if value < total else ""
        print(f"  {label:<18}: {value:>3}/{total}{flag}")

    line("coordinates", with_coords)
    line("pincode", with_pin)
    line("address", with_addr)
    line("phone", with_phone)
    line("email", with_email)
    line("floor", with_floor)
    line("zone", with_zone)

    home = [s for s in built if s.is_home_store]
    print(f"\n  home/luxe stores   : {len(home)}")
    for s in home[:6]:
        print(f"      {s.store_id:<8} {s.display_name}")

    print("\nSAMPLE STORE")
    sample = next((s for s in built if s.available_products()), built[0])
    print(f"  {sample.store_id}  {sample.display_name}")
    print(f"    city/zone : {sample.city} / {sample.zone}")
    print(f"    pincode   : {sample.pincode}   coords: {sample.lat}, {sample.lon}")
    print(f"    phone     : {sample.phone}    floor: {sample.floor}")
    print(f"    email     : {sample.email}")
    print(f"    address   : {sample.address[:88]}")
    print(f"    timings   : {sample.timings[:70]}")
    grouped = sample.products_by_category()
    print(f"    on display: {len(sample.available_products())} products "
          f"across {len(grouped)} categories")
    for category, items in list(grouped.items())[:4]:
        shown = ", ".join(f"{n} x{c}" for n, c in items[:3])
        print(f"      - {category:<22} {shown}")

    empty = [s for s in built if not s.available_products()]
    print(f"\n  stores with zero products on display: {len(empty)}")
    for s in empty[:5]:
        print(f"      {s.store_id:<8} {s.display_name}")

    print("\nOK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
