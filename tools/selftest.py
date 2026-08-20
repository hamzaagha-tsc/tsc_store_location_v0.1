"""End-to-end logic checks that do not need a browser.

    python tools/selftest.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from tsc import geo, stores as store_lib  # noqa: E402
from tsc.views.cod import cod_pincodes  # noqa: E402
from tsc.views.per_day import WARRANTIES  # noqa: E402
from tsc.views.snapmint import emi_reducing_balance  # noqa: E402

failures: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    print(f"  [{'PASS' if condition else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))
    if not condition:
        failures.append(name)


def main() -> int:
    print("LOADING")
    all_stores, status = store_lib.load_stores()
    print(f"  source={status['source']}  live={status['live']}  stores={len(all_stores)}")

    print("\nSTORE DATA")
    check("stores loaded", len(all_stores) > 200, f"{len(all_stores)}")
    check("all have pincode", all(len(s.pincode) == 6 for s in all_stores))
    check("all have coordinates", all(s.lat and s.lon for s in all_stores))
    check("all have address", all(s.address for s in all_stores))
    check("all have phone", all(s.phone for s in all_stores))
    check("phones are store-specific",
          len({s.phone for s in all_stores}) > 100,
          f"{len({s.phone for s in all_stores})} distinct")
    check("no inactive stores leaked",
          not any("inactive" in (s.name + s.internal_name).lower() for s in all_stores))
    closed = {"turbhe", "chandnichowko", "tolichowki", "maninagar", "aliganj"}
    leaked = [s.internal_name for s in all_stores
              if any(c in s.internal_name.lower().replace("_", "") for c in closed)]
    check("known-closed stores absent", not leaked, str(leaked))

    print("\nPRODUCTS")
    total_units = sum(sum(s.available_products().values()) for s in all_stores)
    check("every store has products on display",
          all(s.available_products() for s in all_stores))
    check("display units counted", total_units > 1000, f"{total_units:,} units")
    categories = {c for s in all_stores for c in s.products_by_category()}
    check("categories present", len(categories) >= 10, f"{len(categories)}: {sorted(categories)}")

    print("\nSTORE-NAME MODE (Yelahanka)")
    selected = next((s for s in all_stores if "yelahanka" in s.display_name.lower()), None)
    check("Yelahanka store exists", selected is not None)
    if selected:
        same_city = [s for s in all_stores
                     if s.store_id != selected.store_id
                     and geo.cities_equivalent(s.city, selected.city)]
        same_zone = [s for s in all_stores
                     if s.store_id != selected.store_id and s not in same_city
                     and s.zone and s.zone.lower() == (selected.zone or "").lower()]
        print(f"    {selected.display_name}  ({selected.city}/{selected.zone})")
        print(f"    phone={selected.phone}  pin={selected.pincode}")
        check("has same-city neighbours", len(same_city) > 5, f"{len(same_city)} in {selected.city}")
        check("has same-zone neighbours", len(same_zone) > 0, f"{len(same_zone)} in {selected.zone}")

    print("\nPINCODE MODE (400053 Andheri)")
    origin = geo.coords_for_pincode("400053", all_stores)
    check("resolves coordinates", origin is not None, str(origin))
    ranked = store_lib.apply_distances(
        [store_lib.Store.from_dict(s.to_dict()) for s in all_stores],
        origin, {}, searched_pincode="400053")
    located = [s for s in ranked if s.distance is not None]
    check("ranks all stores", len(located) == len(all_stores))
    check("nearest is in Mumbai", "mumbai" in located[0].city.lower(),
          f"{located[0].display_name} @ {located[0].distance:.1f}km")

    print("\nRANKING RULES")
    # Regression: the stores API reports distances that are not measured from
    # the searched pincode, which once put Felix Plaza Mall (122001) ahead of
    # two stores standing on 122101. Ranking must come from our own coordinates.
    for pin, expect_city in (("122101", "gurugram"), ("560064", "bengaluru"),
                             ("600042", "chennai")):
        pin_origin = geo.coords_for_pincode(pin, all_stores)
        pin_ranked = store_lib.apply_distances(
            [store_lib.Store.from_dict(s.to_dict()) for s in all_stores],
            pin_origin, {}, searched_pincode=pin)

        same = [i for i, s in enumerate(pin_ranked) if s.exact_pincode]
        other = [i for i, s in enumerate(pin_ranked) if not s.exact_pincode]
        stores_on_pin = [s for s in all_stores if s.pincode == pin]

        check(f"{pin}: origin resolves", pin_origin is not None)
        check(f"{pin}: every store rankable",
              all(s.distance is not None for s in pin_ranked))
        if stores_on_pin:
            check(f"{pin}: same-pincode stores rank first",
                  bool(same) and (not other or max(same) < min(other)),
                  f"{len(stores_on_pin)} store(s) on {pin}, top = "
                  f"{pin_ranked[0].display_name}")
        check(f"{pin}: distances ascending within groups",
              all(pin_ranked[i].distance <= pin_ranked[i + 1].distance
                  for i in range(len(pin_ranked) - 1)
                  if pin_ranked[i].exact_pincode == pin_ranked[i + 1].exact_pincode))

    # 110001 previously resolved to None and left the search unrankable.
    check("110001 resolves (was a failure case)",
          geo.coords_for_pincode("110001", all_stores) is not None)

    print("\nCOD")
    cod = cod_pincodes()
    check("COD list loaded", len(cod) > 3000, f"{len(cod):,}")
    check("known eligible pincode", "400053" in cod or "500084" in cod)
    check("rejects nonsense", "000000" not in cod)

    print("\nPINCODE DIRECTORY")
    check("states loaded", len(geo.states()) > 20, f"{len(geo.states())}")
    check("areas resolvable", len(geo.areas_for_state("Karnataka")) > 0)

    print("\nCALCULATORS")
    check("warranty table intact", len(WARRANTIES) == 27, f"{len(WARRANTIES)}")
    emi = emi_reducing_balance(26250, 0.0045, 9)
    check("9-month EMI in range", 2900 < emi < 3050, f"₹{emi:,.2f}/month")
    check("zero-rate EMI is simple division",
          abs(emi_reducing_balance(9000, 0, 3) - 3000) < 0.01)
    check("zero principal is zero", emi_reducing_balance(0, 0.0045, 9) == 0)

    print("\n" + "=" * 60)
    if failures:
        print(f"{len(failures)} CHECK(S) FAILED: {failures}")
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
