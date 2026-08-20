"""Store Locator tab.

Two search modes, matching the original:
  - Area / Pincode : nearest stores to a 6-digit pincode
  - Store Name     : pick a store, then see its city and zone neighbours

Ranking uses great-circle distance from the searched pincode, computed from our
own store coordinates, with stores sharing the searched pincode placed first.
See stores.apply_distances for why the API's own distance field is not trusted.
"""

from __future__ import annotations

import streamlit as st

from .. import config, geo, sources, ui
from ..stores import Store, apply_distances, haversine_km


def render(stores: list[Store], status: dict) -> None:
    ui.hero(
        "Find a TSC Experience Center",
        "Select your search method to locate active stores and see live display products.",
    )

    if not stores:
        ui.empty_state(
            "Store data unavailable",
            "None of the data sources could be reached and no offline snapshot exists.",
        )
        return

    mode = st.radio(
        "Search method",
        ["Area - Pincode", "Store Name"],
        horizontal=True,
        label_visibility="collapsed",
        key="locator_mode",
    )

    if mode == "Area - Pincode":
        _by_pincode(stores, status)
    else:
        _by_name(stores)


# --------------------------------------------------------------------------
# Pincode search
# --------------------------------------------------------------------------

_RESULT_KEY = "locator_result"


def _api_distances(pincode: str) -> dict[str, float]:
    """Server-computed distances from `pincode`, keyed by store id."""
    try:
        rows = sources.fetch_api_stores(pincode)
    except sources.SourceError:
        return {}

    distances: dict[str, float] = {}
    for row in rows:
        store_id = str(row.get("storeId", "")).strip().upper()
        distance = row.get("distance")
        if store_id and isinstance(distance, (int, float)):
            distances[store_id] = float(distance)
    return distances


def _search(stores: list[Store], pincode: str) -> dict:
    """Rank every store against a pincode. Cached in session state by caller."""
    with st.spinner("Locating nearby experience centers..."):
        distances = _api_distances(pincode)
        origin = geo.coords_for_pincode(pincode, stores)
        ranked = apply_distances([Store.from_dict(s.to_dict()) for s in stores],
                                 origin, distances, searched_pincode=pincode)
    return {
        "pincode": pincode,
        "origin": origin,
        "api_distances": bool(distances),
        "stores": [s for s in ranked if s.distance is not None],
    }


def _by_pincode(stores: list[Store], status: dict) -> None:
    with st.form("locator_pincode"):
        columns = st.columns([4, 1])
        with columns[0]:
            raw = st.text_input(
                "Pincode", max_chars=6,
                placeholder="Enter 6-digit Pincode (e.g. 500084)",
                label_visibility="collapsed",
            )
        with columns[1]:
            submitted = st.form_submit_button("Search", type="primary",
                                              use_container_width=True)

    # A form's submit flag is only true for the run right after the click, so
    # the result is cached in session state. Without this, pressing any card's
    # "Display Products" button would re-run the script and wipe the results.
    if submitted:
        pincode = geo.clean_pincode(raw)
        if len(pincode) != 6:
            st.warning("Please enter a valid 6-digit pincode.")
            return
        st.session_state[_RESULT_KEY] = _search(stores, pincode)

    result = st.session_state.get(_RESULT_KEY)
    if not result:
        st.caption("Enter a pincode to find the nearest experience centers.")
        return

    pincode = result["pincode"]
    origin = result["origin"]
    located = result["stores"]
    exact = result["api_distances"]

    if not located:
        ui.empty_state(
            "Could not rank stores",
            f"We could not resolve a location for pincode {pincode}.",
        )
        return

    nearest = located[0]
    nearby = [s for s in located[1:] if s.distance <= config.NEARBY_RADIUS_KM]
    far = [s for s in located[1:] if s.distance > config.NEARBY_RADIUS_KM]

    st.caption(
        f"Showing {1 + len(nearby)} active stores within "
        f"{config.NEARBY_RADIUS_KM} KM of {pincode}"
        + ("" if exact else "  ·  distances estimated offline")
    )

    if origin or nearest.lat:
        geo.render_map(origin, pincode, nearest, nearby[:12])

    ui.section_label("Nearest Match")
    ui.render_store_card(nearest, is_nearest=True, key=f"near_{nearest.store_id}")

    if nearby:
        ui.section_label(f"Stores Within {config.NEARBY_RADIUS_KM} KM")
        _card_grid(nearby, key_prefix="nearby")

    if far:
        ui.md('<div class="tsc-divider-block"><div style="text-align:center">'
            '<span class="tsc-kicker">Extended Search</span>'
            '<h2 style="font-size:1.25rem;font-weight:700;color:#1e293b;margin:0">'
            "We have our other experience centers in other cities</h2>"
            f'<p style="color:#64748b;font-size:.75rem;margin:.25rem 0 0">'
            f"These stores are currently beyond the {config.NEARBY_RADIUS_KM}KM "
            f"vicinity of {ui.esc(pincode)}</p></div></div>")
        _card_grid(far[:8], key_prefix="far")


# --------------------------------------------------------------------------
# Store-name search
# --------------------------------------------------------------------------

def _by_name(stores: list[Store]) -> None:
    by_city: dict[str, list[Store]] = {}
    for store in stores:
        by_city.setdefault(store.city or "Other", []).append(store)

    labels = {
        f"{ui.pretty(s.display_name)}  ·  {s.city}": s
        for city in sorted(by_city)
        for s in sorted(by_city[city], key=lambda x: x.display_name)
    }

    choice = st.selectbox(
        "Store",
        ["Select an experience center..."] + list(labels),
        label_visibility="collapsed",
    )
    if choice not in labels:
        st.caption(f"{len(stores)} active experience centers across {len(by_city)} cities.")
        return

    selected = labels[choice]
    selected.distance = None

    same_city = [
        s for s in stores
        if s.store_id != selected.store_id and geo.cities_equivalent(s.city, selected.city)
    ]
    same_zone = [
        s for s in stores
        if s.store_id != selected.store_id
        and s not in same_city
        and s.zone and s.zone.lower() == (selected.zone or "").lower()
    ]
    for store in same_city + same_zone:
        if selected.lat and selected.lon and store.lat and store.lon:
            store.distance = haversine_km(selected.lat, selected.lon, store.lat, store.lon)
        else:
            store.distance = None

    st.caption(
        f'Showing selected store "{ui.pretty(selected.display_name)}" and neighboring locations'
    )

    if selected.lat and selected.lon:
        geo.render_map(
            (selected.lat, selected.lon), selected.pincode, selected, same_city[:12]
        )

    ui.section_label("Selected Experience Center")
    ui.render_store_card(selected, is_nearest=True, key=f"sel_{selected.store_id}")

    if same_city:
        ui.section_label(f"Other Experience Centers in {selected.city}")
        _card_grid(same_city, key_prefix="city")

    if same_zone:
        ui.md('<div class="tsc-divider-block"><div style="text-align:center">'
            '<span class="tsc-kicker">Regional Alternatives</span>'
            '<h2 style="font-size:1.25rem;font-weight:700;color:#1e293b;margin:0">'
            f"Explore more experience centers in the {ui.esc(selected.zone or 'same')} region"
            "</h2></div></div>")
        _card_grid(same_zone[:8], key_prefix="zone")


# --------------------------------------------------------------------------

def _card_grid(items: list[Store], key_prefix: str) -> None:
    """Two-column responsive card grid, matching the original md:grid-cols-2."""
    for row_start in range(0, len(items), 2):
        columns = st.columns(2, gap="medium")
        for column, store in zip(columns, items[row_start:row_start + 2]):
            with column:
                ui.render_store_card(store, key=f"{key_prefix}_{store.store_id}")
