"""Fetch and parse the three upstream data sources.

    display sheet   products on display, per store (unit counts)
    details sheet   address, phone, email, floor, active flag
    stores API      coordinates, pincode, timings, ratings, map links

All three carry the TSC store id ("TSC02"), which is the join key used by
tsc.stores. Each loader returns plain Python structures and raises SourceError
on failure so the caller can decide whether to fall back to the snapshot.
"""

from __future__ import annotations

import csv
import io
import time
from dataclasses import dataclass, field
from typing import Any

import requests

from . import config


class SourceError(RuntimeError):
    """Raised when an upstream source cannot be read or parsed."""


# --------------------------------------------------------------------------
# HTTP helper
# --------------------------------------------------------------------------

def _get(url: str, *, headers: dict[str, str] | None = None,
         timeout: int = config.HTTP_TIMEOUT,
         retries: int = config.HTTP_RETRIES) -> requests.Response:
    """GET with bounded exponential backoff.

    Retries transient failures (connection errors, 5xx, 429) but fails fast on
    4xx such as 401/403, which mean a sheet stopped being shared and will not
    fix itself on retry.
    """
    delay = 1.0
    last: Exception | None = None

    for attempt in range(1, retries + 1):
        try:
            response = requests.get(url, headers=headers or {}, timeout=timeout)
            if response.status_code == 200:
                return response
            if response.status_code in (401, 403, 404):
                # Retrying will not help, and the two cases need different
                # remedies, so say which one this is.
                target = url.split("?")[0]
                if "thesleepcompany.in" in target:
                    hint = ("the key was rejected (wrong or rotated), or this "
                            "host's IP is not allowed to call the API")
                else:
                    hint = "the sheet is no longer readable without signing in"
                raise SourceError(f"HTTP {response.status_code} for {target} - {hint}.")
            last = SourceError(f"HTTP {response.status_code}")
        except SourceError:
            raise
        except Exception as exc:  # network-level failure
            last = exc

        if attempt < retries:
            time.sleep(delay)
            delay *= 2

    raise SourceError(f"Failed to fetch {url.split('?')[0]}: {last}")


def _rows(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text)))


def _clean(value: Any) -> str:
    """Normalise a cell: strip whitespace and turn spreadsheet errors into ''."""
    text = str(value or "").strip()
    if text in {"#N/A", "N/A", "#VALUE!", "#REF!", "#ERROR!", "-", "NA", "null", "undefined"}:
        return ""
    return text


def _to_int(value: Any) -> int:
    text = _clean(value).replace(",", "")
    try:
        return int(float(text))
    except (TypeError, ValueError):
        return 0


# --------------------------------------------------------------------------
# 1. Display sheet
# --------------------------------------------------------------------------

@dataclass
class ProductColumn:
    index: int
    name: str
    category: str


@dataclass
class DisplaySheet:
    last_updated: str
    columns: list[ProductColumn]
    # store id -> {"store_name", "city", "zone", "asm", "counts": {product: int}}
    stores: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def categories(self) -> list[str]:
        seen: list[str] = []
        for column in self.columns:
            if column.category not in seen:
                seen.append(column.category)
        return seen


# Fixed positions of the identity columns in the display sheet header row.
_D_ZONE, _D_ASM, _D_CITY, _D_NAME, _D_CODE = 1, 2, 3, 4, 5
_FIRST_PRODUCT_COL = 6


def parse_display_sheet(text: str) -> DisplaySheet:
    rows = _rows(text)
    if len(rows) < 4:
        raise SourceError("Display sheet has too few rows to parse.")

    group_row, header_row = rows[1], rows[2]
    last_updated = _clean(rows[0][1]) if len(rows[0]) > 1 else ""

    columns: list[ProductColumn] = []
    for i in range(_FIRST_PRODUCT_COL, len(header_row)):
        name = _clean(header_row[i])
        category = _clean(group_row[i]) if i < len(group_row) else ""
        if not name or not category:
            # Trailing #N/A formula columns and unlabelled spacers.
            continue
        low = f"{name} {category}".lower()
        if any(token in low for token in config.EXCLUDED_CATEGORY_TOKENS):
            continue
        columns.append(ProductColumn(index=i, name=name, category=category))

    if not columns:
        raise SourceError("Display sheet produced no usable product columns.")

    stores: dict[str, dict[str, Any]] = {}
    for row in rows[3:]:
        if len(row) <= _D_CODE:
            continue
        store_id = _clean(row[_D_CODE]).upper()
        store_name = _clean(row[_D_NAME])
        if not store_id or not store_name:
            continue
        stores[store_id] = {
            "store_name": store_name,
            "city": _clean(row[_D_CITY]),
            "zone": _clean(row[_D_ZONE]),
            "asm": _clean(row[_D_ASM]),
            "counts": {
                column.name: _to_int(row[column.index] if column.index < len(row) else 0)
                for column in columns
            },
        }

    if not stores:
        raise SourceError("Display sheet produced no store rows.")

    return DisplaySheet(last_updated=last_updated, columns=columns, stores=stores)


def fetch_display_sheet() -> DisplaySheet:
    return parse_display_sheet(_get(config.DISPLAY_SHEET_CSV).content.decode("utf-8-sig"))


# --------------------------------------------------------------------------
# 2. Store details sheet
# --------------------------------------------------------------------------

# Header labels are matched case-insensitively so column reordering in the
# sheet cannot silently shift the data, which is what broke the old parser.
_DETAIL_FIELDS = {
    "store_name": ("store_name",),
    "city": ("city",),
    "zone": ("zone",),
    "asm": ("asm",),
    "store_id": ("store id",),
    "email": ("store email",),
    "floor": ("floor flag", "floor  flag"),
    "phone": ("store numbers", "store number"),
    "address": ("store_address", "store address"),
    "active": ("active / inactive store", "active/inactive store"),
    "closing_date": ("closing date",),
    "store_code": ("store code",),
    "city_type": ("city type",),
    "size": ("size",),
}


def parse_store_details(text: str) -> dict[str, dict[str, str]]:
    rows = _rows(text)
    if len(rows) < 3:
        raise SourceError("Store details sheet has too few rows to parse.")

    header = [_clean(h).lower() for h in rows[1]]
    index: dict[str, int] = {}
    for key, labels in _DETAIL_FIELDS.items():
        for label in labels:
            if label in header:
                index[key] = header.index(label)
                break

    for required in ("store_id", "address"):
        if required not in index:
            raise SourceError(
                f"Store details sheet is missing the '{required}' column "
                f"(looked for {_DETAIL_FIELDS[required]})."
            )

    out: dict[str, dict[str, str]] = {}
    for row in rows[2:]:
        def cell(key: str) -> str:
            position = index.get(key, -1)
            return _clean(row[position]) if 0 <= position < len(row) else ""

        store_id = cell("store_id").upper()
        if not store_id:
            continue
        out[store_id] = {key: cell(key) for key in _DETAIL_FIELDS}
        out[store_id]["store_id"] = store_id

    if not out:
        raise SourceError("Store details sheet produced no rows.")
    return out


def fetch_store_details() -> dict[str, dict[str, str]]:
    return parse_store_details(_get(config.STORE_DETAILS_CSV).content.decode("utf-8-sig"))


# --------------------------------------------------------------------------
# 3. Stores API
# --------------------------------------------------------------------------

def fetch_api_stores(pincode: str | None = None) -> list[dict[str, Any]]:
    """Return the full store list, ordered by distance from `pincode`.

    The endpoint always returns every store; the pincode only sets the sort
    order and the per-store `distance` field.
    """
    api_key = config.get_api_key()
    if not api_key:
        raise SourceError(
            "TSC_API_KEY is not configured. Add it to .streamlit/secrets.toml "
            "or the TSC_API_KEY environment variable."
        )

    response = _get(
        f"{config.TSC_API_URL}?pincode={pincode or config.CATALOG_PINCODE}",
        headers={
            "accept": "*/*",
            "content-type": "application/json",
            "x-api-key": api_key,
        },
    )
    try:
        payload = response.json()
    except ValueError as exc:
        raise SourceError(f"Stores API returned non-JSON: {exc}") from exc

    stores = payload.get("stores") if isinstance(payload, dict) else payload
    if not isinstance(stores, list) or not stores:
        raise SourceError("Stores API returned no stores.")
    return stores


# --------------------------------------------------------------------------
# 4. Postal pincode lookups (Find Pincode tab)
# --------------------------------------------------------------------------

def search_post_offices(query: str) -> list[dict[str, str]]:
    """Search post offices by name. Returns [] rather than raising."""
    query = (query or "").strip()
    if len(query) < 3:
        return []
    try:
        response = _get(
            f"{config.POSTAL_PINCODE_API}/postoffice/{requests.utils.quote(query)}",
            retries=1,
            timeout=8,
        )
        data = response.json()
    except Exception:
        return []

    if not (isinstance(data, list) and data and isinstance(data[0], dict)):
        return []
    if str(data[0].get("Status", "")).lower() != "success":
        return []

    return [
        {
            "city": _clean(office.get("Name")),
            "pincode": _clean(office.get("Pincode")),
            "district": _clean(office.get("District")),
            "state": _clean(office.get("State")),
        }
        for office in (data[0].get("PostOffice") or [])
    ]


def lookup_pincode(pincode: str) -> list[dict[str, str]]:
    """Return the post offices served by a 6-digit pincode. [] on failure."""
    pincode = "".join(ch for ch in str(pincode) if ch.isdigit())
    if len(pincode) != 6:
        return []
    try:
        response = _get(
            f"{config.POSTAL_PINCODE_API}/pincode/{pincode}", retries=1, timeout=8
        )
        data = response.json()
    except Exception:
        return []

    if not (isinstance(data, list) and data and isinstance(data[0], dict)):
        return []
    if str(data[0].get("Status", "")).lower() != "success":
        return []

    return [
        {
            "city": _clean(office.get("Name")),
            "pincode": _clean(office.get("Pincode")),
            "district": _clean(office.get("District")),
            "state": _clean(office.get("State")),
        }
        for office in (data[0].get("PostOffice") or [])
    ]
