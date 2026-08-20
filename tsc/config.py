"""Central configuration: data source URLs, cache policy, tunables.

Every remote source used by the app is declared here so there is exactly one
place to change when a sheet is re-published or an endpoint moves.
"""

from __future__ import annotations

import os

try:
    import streamlit as st
except ImportError:  # allows tools/ scripts to import this module without Streamlit
    st = None


# --------------------------------------------------------------------------
# Remote data sources
# --------------------------------------------------------------------------

# Store display sheet: published to the web as CSV.
# Layout: row 0 = "Last Updated" + per-column totals, row 1 = category group,
# row 2 = headers, rows 3+ = one row per store. Values are unit counts.
DISPLAY_SHEET_CSV = (
    "https://docs.google.com/spreadsheets/d/e/2PACX-1vS-4Wf2B6R6sI9t74xRRzMW9TJeRIQQ"
    "_vK_6godqBJGnQjADFH21qjovE3SHe3Mrw-9kE-gNkpI5SAI/pub?gid=1898682211&single=true&output=csv"
)

# Store details sheet: not published, read via the CSV export endpoint.
# Supplies address, phone, email, floor and the active/inactive flag.
STORE_DETAILS_ID = "1U_33X-xTHZCLZxIhLEYOIoFuVC4AJ5f-yXW3ceMEPaw"
STORE_DETAILS_GID = "0"
STORE_DETAILS_CSV = (
    f"https://docs.google.com/spreadsheets/d/{STORE_DETAILS_ID}"
    f"/export?format=csv&gid={STORE_DETAILS_GID}"
)

# The Sleep Company stores API. Returns the full store list on every call,
# sorted by distance from the supplied pincode, with server-computed distances.
TSC_API_URL = "https://api.thesleepcompany.in/stores"

# Free postal lookup used by the Find Pincode tab.
POSTAL_PINCODE_API = "https://api.postalpincode.in"

# Reference pincode used when we only want the canonical store list and do not
# care about distance ordering.
CATALOG_PINCODE = "500084"


# --------------------------------------------------------------------------
# Cache policy (seconds)
# --------------------------------------------------------------------------

TTL_SHEETS = 15 * 60      # Google Sheets rarely change intraday
TTL_API = 10 * 60         # store list / coordinates
TTL_POSTAL = 60 * 60      # postal lookups are effectively static

HTTP_TIMEOUT = 20         # per-request timeout, seconds
HTTP_RETRIES = 3          # attempts before falling back to the baked snapshot


# --------------------------------------------------------------------------
# Business rules
# --------------------------------------------------------------------------

# Stores farther than this from the searched pincode are shown in the
# "other cities" section rather than the main results list.
NEARBY_RADIUS_KM = 100

# Categories excluded from the display-product breakdown. The old app filtered
# carpets out of every store card; the new sheet has no carpet columns, but the
# guard is kept so re-introduced non-saleable rows do not leak into the UI.
EXCLUDED_CATEGORY_TOKENS = ("carpet", "crapet", "foot runner", "pillow sleeve")

# Store IDs whose display-sheet row should never be shown even if present.
# Empty by design: closure is now driven by the details sheet's
# "Active / Inactive Store" column plus absence from the display sheet.
FORCE_HIDDEN_STORE_IDS: set[str] = set()


# --------------------------------------------------------------------------
# Secrets
# --------------------------------------------------------------------------

def get_api_key() -> str:
    """Resolve the TSC API key from Streamlit secrets or the environment.

    Looked up in order: st.secrets["TSC_API_KEY"], then $TSC_API_KEY.
    Returns "" when unset so callers can degrade to the baked snapshot
    instead of raising on import.
    """
    if st is not None:
        try:
            value = st.secrets.get("TSC_API_KEY", "")
            if value:
                return str(value).strip()
        except Exception:
            # st.secrets raises when no secrets.toml exists at all.
            pass
    return os.environ.get("TSC_API_KEY", "").strip()
