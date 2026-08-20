"""TSC Store Locator & Display Products - Streamlit rebuild.

Data flow:

    display sheet  ─┐
    details sheet  ─┼─ joined on TSC store id ──▶ Store[] ──▶ tabs
    stores API     ─┘                              │
                                                   └─ falls back to
                                                      data/stores_snapshot.json

Run locally:   streamlit run app.py
"""

from __future__ import annotations

import streamlit as st

from tsc import config, stores as store_lib, ui
from tsc.views import cod, per_day, pincode_finder, product_search, snapmint, store_locator

st.set_page_config(
    page_title="TSC Store Locator & Display Products",
    page_icon="🛏️",
    layout="wide",
    initial_sidebar_state="collapsed",
)


@st.cache_data(ttl=config.TTL_SHEETS, show_spinner="Loading store data...")
def _load() -> tuple[list[dict], dict]:
    """Cached loader. Stores are cached as plain dicts so Streamlit can hash them."""
    loaded, status = store_lib.load_stores()
    return [s.to_dict() for s in loaded], status


def main() -> None:
    ui.inject_css()

    raw, status = _load()
    all_stores = [store_lib.Store.from_dict(item) for item in raw]

    ui.header(live=status.get("live", False), sheet_updated=status.get("sheet_updated", ""))

    if not status.get("live"):
        errors = status.get("errors") or ["Unknown error."]
        st.warning(
            "**Live data unavailable — showing the offline snapshot.**\n\n"
            + "\n".join(f"- {e}" for e in errors),
            icon="⚠️",
        )
    elif status.get("geo_from_snapshot"):
        # Sheets loaded but the API did not: store details are current, while
        # coordinates and distances come from the last good snapshot. Quote the
        # underlying error, because "key not set" and "key rejected" look
        # identical from the outside but need different fixes.
        reason = next((e for e in status.get("errors", []) if "Stores API" in e), "")
        st.warning(
            f"**Stores API unreachable.** Store and product data is live, but map "
            f"coordinates for {status['geo_from_snapshot']} stores come from the "
            f"offline snapshot, so distances are approximate."
            + (f"\n\nReason: `{reason}`" if reason else "")
            + "\n\nIf the key is unset, add `TSC_API_KEY` under App settings → "
              "Secrets. If it was rejected, the key is wrong or this host's IP "
              "is not allowed to call the API.",
            icon="⚠️",
        )
    elif status.get("errors"):
        # Partial degradation: the join succeeded but one source was missing.
        with st.expander("⚠️ Some data sources were unavailable", expanded=False):
            for error in status["errors"]:
                st.write(f"- {error}")

    tabs = st.tabs([
        "Store Locator",
        "Product Search",
        "COD Eligibility",
        "Find Pincode",
        "Snapmint EMI",
        "Per Day Value",
    ])

    with tabs[0]:
        store_locator.render(all_stores, status)
    with tabs[1]:
        product_search.render(all_stores, status)
    with tabs[2]:
        cod.render()
    with tabs[3]:
        pincode_finder.render()
    with tabs[4]:
        snapmint.render()
    with tabs[5]:
        per_day.render()

    st.divider()
    left, right = st.columns([3, 1])
    with right:
        if st.button("↻ Refresh data", use_container_width=True,
                     help="Clear the cache and re-read the sheets and API"):
            st.cache_data.clear()
            st.rerun()

    ui.footer(status)


if __name__ == "__main__":
    main()
