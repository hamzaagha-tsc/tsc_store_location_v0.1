# TSC Store Locator & Display Products

Streamlit rebuild of the internal store locator. Same six-tab interface as the
React app it replaces, rebuilt against the current data sources.

```bash
pip install -r requirements.txt
streamlit run app.py
```

---

## Why this was rebuilt

The two data-driven tabs broke when the upstream sheets changed:

| Source | State | Effect |
|---|---|---|
| Master store sheet (`1vKtP…`) | **Dead** — one tab, header plus a single `#N/A` row | Store Locator lost all addresses, pincodes and phones |
| Apps Script feed | **Dead** — returns HTTP 200 with `total_stores: 999` of `#N/A`/blank rows (it read the same sheet) | Poisoned the store list on every page load |
| Old display sheet (`1BOaF…`) | Alive, but 3 product columns were inserted mid-sheet | The index-based parser misattributed every product after column 14 |
| Old pincode sheet (`1ir2Y…`) | **401 Unauthorized** — no longer shared | Find Pincode silently fell back to bundled data |

The rebuild drops all four and reads the current sources instead.

## Data sources

All three carry the TSC store id (`TSC02`), which is the join key. The join is
exact — **216/216 stores match across all three**, so none of the old fuzzy
name-matching is needed.

| Source | Supplies | Configured in |
|---|---|---|
| **Display sheet** (published CSV) | products on display, per-store unit counts, zone, ASM | `DISPLAY_SHEET_CSV` |
| **Store details sheet** (CSV export) | address, phone, email, floor, active/inactive flag | `STORE_DETAILS_CSV` |
| **Stores API** (`api.thesleepcompany.in`) | coordinates, pincode, timings, ratings, map links | `TSC_API_URL` |

All in [`tsc/config.py`](tsc/config.py) — the single place to change a URL.

### The display sheet's shape

Row 0 is `Last Updated` plus per-column totals, row 1 is the category group,
row 2 is the headers, rows 3+ are stores. Columns 0–5 are
`Store Total Count, Zone, ASM, City, store_name, Store Code`; columns 6+ are
products. **Cell values are unit counts, not text** — `0` means not on display.

The parser reads columns by *header name*, not position, so inserting a product
column no longer corrupts the data the way it did before. Trailing `#N/A`
formula columns are skipped automatically.

## How stores are ranked

Two rules, in order:

1. **Stores whose own pincode matches the search come first.** They are in the
   customer's postal area by definition. They show `EXACT` on the card.
2. **Everything else by great-circle distance** from the searched pincode,
   computed from our own store coordinates.

The origin for the searched pincode resolves in this order: the centroid of any
stores sitting on that pincode → the bundled area directory → postalpincode.in
plus Nominatim → the centroid of our stores sharing the 3-digit prefix → a city
centroid. The last two are offline, so a rate-limited geocoder cannot leave a
search unrankable.

**The stores API's `distance` field is deliberately not used for ranking.** It
is not measured from the searched pincode: it routinely reports a road distance
shorter than the straight-line distance, which is geometrically impossible. For
pincode 560064 it placed a store standing on that very pincode 11.3 km away
while ranking one 5.4 km out as 2.4 km; for 122101 it put Felix Plaza Mall
(122001, 9.6 km away) ahead of two stores actually on 122101. The API's
*coordinates* are accurate and are used; its distances are consulted only if we
cannot resolve an origin at all.

`tools/selftest.py` covers these rules so the behaviour cannot regress.

## Freshness and fallback

Live sources are cached for 15 minutes (`TTL_SHEETS`). If any source fails, the
app serves [`data/stores_snapshot.json`](data/stores_snapshot.json) and the
header switches from "Live Hub Sync Active" to "Offline Snapshot" with the
reason shown. It never renders a blank or half-populated store list.

Refresh the baked snapshot when stores open or close, then commit it:

```bash
python tools/refresh_snapshot.py
```

It refuses to overwrite the snapshot if the join returns nothing or if fewer
than 90% of stores have coordinates, so a bad upstream day cannot poison the
fallback.

## Configuration

The API key comes from Streamlit secrets, falling back to `$TSC_API_KEY`:

```toml
# .streamlit/secrets.toml   (gitignored)
TSC_API_KEY = "..."
```

On Streamlit Community Cloud, paste it into **App settings → Secrets** instead.

Never commit the key — `.gitignore` already excludes `secrets.toml`. If the key
is ever rotated, update it in Streamlit secrets; nothing in the code changes.

If the key is missing or wrong, the app still runs: sheet data stays live, and
coordinates plus pincodes are backfilled from the snapshot so the map and
distance ranking keep working. A banner explains what happened.

## Deploying to Streamlit Community Cloud

1. Push this directory to a Git repository (`.gitignore` already excludes
   `secrets.toml`).
2. On [share.streamlit.io](https://share.streamlit.io), create an app pointing
   at the repo, branch, and `app.py`.
3. Add `TSC_API_KEY` under **App settings → Secrets**.
4. Deploy. `requirements.txt` pins what the runtime needs.

**Sheet access.** The app reads both sheets anonymously. The display sheet is
published to the web. The store details sheet is deliberately *not* published —
it is read through its CSV export link, which works as long as the sheet stays
link-readable ("Anyone with the link → Viewer"). Don't tighten that below
link-readable, or the app will drop to the snapshot; it will say so in the
header if that happens.

## Layout

```
app.py                     entry point, tab wiring, caching
tsc/
  config.py                URLs, TTLs, business rules
  sources.py               fetch + parse the three sources
  stores.py                Store model, the three-way join, snapshot fallback
  geo.py                   pincode geocoding, distance, Leaflet map
  ui.py                    design tokens, CSS, HTML renderers
  views/
    store_locator.py       pincode and store-name search
    product_search.py      product -> which stores have it on display
    cod.py                 COD eligibility
    pincode_finder.py      state/area browse + postal search
    snapmint.py            EMI calculator
    per_day.py             per-day value calculator
data/
  stores_snapshot.json     offline fallback (regenerate with tools/)
  cod_pincodes.json        3,851 COD-serviceable pincodes
  pincode_areas.json       offline state -> area directory
tools/
  refresh_snapshot.py      rebuild the offline snapshot
  verify_sources.py        smoke-test the sources and report field coverage
  selftest.py              end-to-end logic checks, no browser needed
```

## Checks

```bash
python tools/verify_sources.py      # field coverage across the join
python tools/selftest.py            # end-to-end assertions, incl. ranking rules
python tools/test_product_filter.py # widget test via Streamlit's AppTest harness
```

## Display names

Names render exactly as the sheets spell them, with one exception: `pretty()` in
[`tsc/ui.py`](tsc/ui.py) rewrites the standalone word `Ai` to `AI`, so
"Ai Mattress Split Sheet" reads correctly. The word-boundary match leaves
"Airia Mall", "AeroPlus" and "SensAI" alone.

This is **display-only** — lookups, joins and the product catalog all keep the
sheet's exact text, so renaming a product in the sheet still flows straight
through. Add further corrections to `_SPELLING` rather than editing render
sites, and apply them with `ui.pretty` / `ui.esc_pretty`, or `format_func` on a
widget.

## Notes on the rebuild

Things the old code needed that the current data made unnecessary:

- **The eight-tier geocoding waterfall and the hand-maintained coordinate
  correction tables.** The API returns correct coordinates for all 216 stores,
  including the Noida/Gurgaon/Faridabad cases the old code special-cased.
- **The hardcoded closed-store list.** Closure is now driven by the details
  sheet's active flag plus absence from the display sheet.
- **The Andheri → Andheri Luxe and Yelahanka ↔ Galleria overrides.** Both exist
  as real stores with their own ids, addresses and phone numbers.
- **The hardcoded 46-product catalog.** Product Search builds its catalog from
  the sheet, so new products appear without a code change.

**Categories are driven entirely by the sheet.** Whatever is in the category row
is what the app groups by. Known categories get their designed colour; anything
new renders in a neutral theme and is appended after the known ones, with no
code change required. So oddities like `WaveX Full Body Massager` sitting under
`Luxe Recliner Sofa`, or `Seattle Recliner Sofa` and `Seattle Recliner Sofa Old`
existing as separate columns, are shown as-is by design — correct them in the
sheet and the app follows on the next refresh.

The one exception: per-day warranty terms are a hardcoded table ported verbatim
from the old app, because that data does not exist in any sheet.
