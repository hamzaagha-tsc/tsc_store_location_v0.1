"""Build the unified store list by joining the three sources on TSC store id.

Source of truth per field:

    display sheet   which products are on display, and how many units
    details sheet   address, phone, email, floor, zone, active flag
    stores API      latitude, longitude, pincode, timings, rating, map link

A store must appear in the display sheet to be shown: that sheet contains only
currently-trading stores, so absence from it is what marks a store closed. The
details sheet's "Active / Inactive Store" column is applied as a second guard.

If any live source fails, `load_stores` falls back to the baked snapshot in
data/stores_snapshot.json so the app degrades instead of going blank.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import config, sources
from .sources import SourceError

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SNAPSHOT_PATH = DATA_DIR / "stores_snapshot.json"

_PINCODE_RE = re.compile(r"\b(\d{6})\b")


# --------------------------------------------------------------------------
# Model
# --------------------------------------------------------------------------

@dataclass
class Store:
    store_id: str
    name: str                      # display name, e.g. "The Sleep Company Experience Store - Kondapur"
    internal_name: str             # sheet name, e.g. "Kondapur_Hyderabad"
    city: str
    zone: str
    asm: str
    address: str
    pincode: str
    phone: str
    email: str
    floor: str
    lat: float | None
    lon: float | None
    timings: str = ""
    map_link: str = ""
    store_url: str = ""
    rating: str = ""
    review_count: str = ""
    products: dict[str, int] = field(default_factory=dict)   # product name -> units on display
    categories: dict[str, str] = field(default_factory=dict)  # product name -> category
    distance: float | None = None
    # True when the store's own pincode equals the one being searched. Such a
    # store is in the customer's postal area by definition and is ranked ahead
    # of anything outside it, whatever the measured distance says.
    exact_pincode: bool = False

    # -- derived -----------------------------------------------------------

    @property
    def is_home_store(self) -> bool:
        """Premium 'Home Store' / Luxe branding, which the UI styles in amber."""
        blob = f"{self.name} {self.internal_name} {self.email}".lower()
        return "luxe" in blob or "home store" in blob or "luxestore" in blob

    @property
    def display_name(self) -> str:
        return self.name or self.internal_name.replace("_", " ")

    def available_products(self) -> dict[str, int]:
        """Products with at least one unit physically on display."""
        return {name: count for name, count in self.products.items() if count > 0}

    def products_by_category(self) -> dict[str, list[tuple[str, int]]]:
        """Available products grouped by category, preserving sheet order."""
        grouped: dict[str, list[tuple[str, int]]] = {}
        for name, count in self.products.items():
            if count > 0:
                grouped.setdefault(self.categories.get(name, "Other"), []).append((name, count))
        return grouped

    def has_product(self, product: str) -> bool:
        return self.products.get(product, 0) > 0

    def to_dict(self) -> dict[str, Any]:
        data = self.__dict__.copy()
        data.pop("distance", None)
        data.pop("exact_pincode", None)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Store":
        allowed = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        allowed.setdefault("distance", None)
        return cls(**allowed)


# --------------------------------------------------------------------------
# Join
# --------------------------------------------------------------------------

def _pretty_name(api_name: str, internal_name: str) -> str:
    """Prefer the API's customer-facing name, else humanise the sheet name."""
    api_name = (api_name or "").strip()
    if api_name:
        return api_name
    area = (internal_name or "").split("_")[0]
    spaced = re.sub(r"(?<!^)(?=[A-Z])", " ", area).strip()
    return f"The Sleep Company Experience Store - {spaced}" if spaced else internal_name


def _to_float(value: Any) -> float | None:
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return None if number == 0 else number


def build_stores(
    display: sources.DisplaySheet,
    details: dict[str, dict[str, str]],
    api_stores: list[dict[str, Any]],
) -> list[Store]:
    """Join the three sources into one store list, keyed on TSC store id."""
    api_by_id = {
        str(store.get("storeId", "")).strip().upper(): store
        for store in api_stores
        if store.get("storeId")
    }
    category_of = {column.name: column.category for column in display.columns}

    built: list[Store] = []
    for store_id, row in display.stores.items():
        if store_id in config.FORCE_HIDDEN_STORE_IDS:
            continue

        detail = details.get(store_id, {})
        api = api_by_id.get(store_id, {})

        # A store marked inactive in the details sheet is excluded even if it
        # still has a display-sheet row.
        if "inactive" in (detail.get("active", "") or "").lower():
            continue

        address = detail.get("address") or str(api.get("address", "")).strip()

        pincode = str(api.get("pincode", "")).strip()
        if not pincode:
            match = _PINCODE_RE.search(address)
            pincode = match.group(1) if match else ""

        built.append(
            Store(
                store_id=store_id,
                name=_pretty_name(str(api.get("storeName", "")), row["store_name"]),
                internal_name=row["store_name"],
                city=row["city"] or detail.get("city", "") or str(api.get("city", "")),
                zone=row["zone"] or detail.get("zone", ""),
                asm=row["asm"] or detail.get("asm", ""),
                address=address,
                pincode=pincode,
                phone=detail.get("phone", "") or str(api.get("contact", "")).strip(),
                email=detail.get("email", ""),
                floor=detail.get("floor", ""),
                lat=_to_float(api.get("latitude")),
                lon=_to_float(api.get("longitude")),
                timings=str(api.get("storeTimings", "") or "").strip(),
                map_link=str(api.get("mapLink", "") or "").strip(),
                store_url=str(api.get("storeUrl", "") or "").strip(),
                rating=str(api.get("storeRating", "") or "").strip(),
                review_count=str(api.get("reviewCount", "") or "").strip(),
                products=row["counts"],
                categories=category_of,
            )
        )

    built.sort(key=lambda s: (s.city.lower(), s.display_name.lower()))
    return built


# --------------------------------------------------------------------------
# Snapshot fallback
# --------------------------------------------------------------------------

def save_snapshot(stores: list[Store], meta: dict[str, Any] | None = None) -> None:
    """Write the offline fallback.

    The product->category map is identical for every store, so it is hoisted to
    the top level, and zero counts are dropped: both are reconstructed on load.
    That keeps the committed file roughly a tenth of the naive size.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    categories: dict[str, str] = {}
    for store in stores:
        categories.update(store.categories)

    rows = []
    for store in stores:
        row = store.to_dict()
        row["products"] = {n: c for n, c in store.products.items() if c > 0}
        row.pop("categories", None)
        rows.append(row)

    SNAPSHOT_PATH.write_text(
        json.dumps(
            {"meta": meta or {}, "categories": categories, "stores": rows},
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )


def load_snapshot() -> tuple[list[Store], dict[str, Any]]:
    if not SNAPSHOT_PATH.exists():
        return [], {}
    try:
        payload = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], {}

    categories = payload.get("categories", {})
    loaded: list[Store] = []
    for item in payload.get("stores", []):
        item.setdefault("categories", categories)
        loaded.append(Store.from_dict(item))
    return loaded, payload.get("meta", {})


# --------------------------------------------------------------------------
# Public entry point
# --------------------------------------------------------------------------

def load_stores(pincode: str | None = None) -> tuple[list[Store], dict[str, Any]]:
    """Return (stores, status).

    status carries what succeeded so the UI can show an honest freshness
    indicator instead of the old hard-coded "Data integrity: 100%".
    """
    status: dict[str, Any] = {
        "live": False,
        "source": "live",
        "errors": [],
        "sheet_updated": "",
        "api_distances": False,
    }

    try:
        display = sources.fetch_display_sheet()
        status["sheet_updated"] = display.last_updated
    except SourceError as exc:
        status["errors"].append(f"Display sheet: {exc}")
        display = None

    try:
        details = sources.fetch_store_details()
    except SourceError as exc:
        status["errors"].append(f"Store details sheet: {exc}")
        details = {}

    try:
        api_stores = sources.fetch_api_stores(pincode)
        status["api_distances"] = bool(pincode)
    except SourceError as exc:
        status["errors"].append(f"Stores API: {exc}")
        api_stores = []

    # The display sheet is the spine of the join: without it there is no
    # product data and no authoritative list of trading stores.
    if display is not None and (details or api_stores):
        stores = build_stores(display, details, api_stores)
        if stores:
            if not api_stores:
                # Coordinates and pincodes come from the API. When it is
                # unreachable (or the key is unset) the sheets alone would
                # yield stores that cannot be mapped or ranked, so backfill
                # those fields from the last good snapshot.
                status["geo_from_snapshot"] = _backfill_geo(stores)
            status["live"] = True
            status["count"] = len(stores)
            return stores, status

    snapshot, meta = load_snapshot()
    status["source"] = "snapshot"
    status["count"] = len(snapshot)
    status["snapshot_meta"] = meta
    return snapshot, status


def _backfill_geo(stores: list[Store]) -> int:
    """Fill missing coordinates/pincodes/timings from the snapshot.

    Returns how many stores were patched. Used when the sheets load but the
    stores API does not, so the map and distance ranking keep working.
    """
    snapshot, _ = load_snapshot()
    if not snapshot:
        return 0

    by_id = {s.store_id: s for s in snapshot}
    patched = 0
    for store in stores:
        if store.lat and store.lon:
            continue
        old = by_id.get(store.store_id)
        if not (old and old.lat and old.lon):
            continue
        store.lat, store.lon = old.lat, old.lon
        store.pincode = store.pincode or old.pincode
        store.timings = store.timings or old.timings
        store.map_link = store.map_link or old.map_link
        patched += 1
    return patched


# --------------------------------------------------------------------------
# Distance
# --------------------------------------------------------------------------

def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2) ** 2
    )
    return radius * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def apply_distances(
    stores: list[Store],
    origin: tuple[float, float] | None,
    api_distances: dict[str, float] | None = None,
    searched_pincode: str | None = None,
) -> list[Store]:
    """Attach a distance to each store and return them nearest-first.

    Distance is computed from our own store coordinates rather than from the
    stores API's `distance` field. That field is not measured from the searched
    pincode: it regularly reports a road distance shorter than the straight-line
    distance (geometrically impossible), and for pincode 560064 it placed a
    store standing *on* that pincode 11.3 km away while ranking one 5.4 km out
    as 2.4 km. The API's coordinates are reliable; its distances are not, so
    they are used only when we cannot resolve an origin ourselves.

    Ordering puts stores whose own pincode matches the search first — they are
    in the customer's postal area by definition — then everything else by
    distance. Displayed distances stay truthful either way.
    """
    api_distances = api_distances or {}
    searched = (searched_pincode or "").strip()

    for store in stores:
        store.exact_pincode = bool(searched) and store.pincode == searched

        if origin and store.lat is not None and store.lon is not None:
            store.distance = haversine_km(origin[0], origin[1], store.lat, store.lon)
        else:
            store.distance = api_distances.get(store.store_id)

    stores.sort(key=lambda s: (
        not s.exact_pincode,                                    # same pincode first
        s.distance is None,                                     # unrankable last
        s.distance if s.distance is not None else 0.0,
    ))
    return stores
