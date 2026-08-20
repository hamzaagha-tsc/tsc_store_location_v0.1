"""Product Search tab.

Pick a product, enter a pincode, and see which experience centers have it
physically on display, nearest first.

The product catalog is derived from the display sheet at runtime rather than
hard-coded as it was in the React app, so products added to the sheet appear
here automatically instead of requiring a code change.
"""

from __future__ import annotations

import streamlit as st

from .. import config, geo, ui
from ..stores import Store, apply_distances
from . import store_locator

ALL_CATEGORIES = "All Categories"
_RESULT_KEY = "product_search_result"


def render(stores: list[Store], status: dict) -> None:
    ui.hero(
        "Product Search by Pincode",
        "Find exactly which showroom has your preferred mattress, sofa, or chair "
        "on display to try live.",
    )

    if not stores:
        ui.empty_state(
            "Product data unavailable",
            "The display sheet could not be read and no offline snapshot exists.",
        )
        return

    catalog = _catalog(stores)
    if not catalog:
        ui.empty_state("No products found", "The display sheet returned no product columns.")
        return

    # Deliberately NOT wrapped in st.form: widgets inside a form do not rerun
    # until it is submitted, so picking a category could not narrow the product
    # list. Plain widgets plus a button keep the two selects in step.
    columns = st.columns([3, 4, 2, 1.4])
    with columns[0]:
        category = st.selectbox(
            "Category", [ALL_CATEGORIES] + sorted(catalog), format_func=ui.pretty
        )
    with columns[1]:
        options = (
            sorted({p for items in catalog.values() for p in items})
            if category == ALL_CATEGORIES
            else sorted(catalog[category])
        )
        product = st.selectbox("Product", options, format_func=ui.pretty)
    with columns[2]:
        raw = st.text_input("Pincode", max_chars=6, placeholder="6-digit pincode")
    with columns[3]:
        ui.md("<div style='height:1.75rem'></div>")
        submitted = st.button("Search", type="primary", use_container_width=True,
                              key="product_search_go")

    if product:
        total_stocking = sum(1 for s in stores if s.has_product(product))
        scope = "" if category == ALL_CATEGORIES else f" in {ui.pretty(category)}"
        noun = "product" if len(options) == 1 else "products"
        st.caption(
            f"{len(options)} {noun}{scope} · {total_stocking} of {len(stores)} "
            f"experience centers have **{ui.pretty(product)}** on display nationally."
        )

    # Cached in session state so the card buttons do not wipe the results;
    # a form's submit flag is only true on the run right after the click.
    if submitted:
        pincode = geo.clean_pincode(raw)
        if len(pincode) != 6:
            st.warning("Please enter a valid 6-digit pincode.")
            return
        with st.spinner(f"Finding stores with {ui.pretty(product)} near {pincode}..."):
            distances = store_locator._api_distances(pincode)
            origin = geo.coords_for_pincode(pincode, stores)
            ranked = apply_distances(
                [Store.from_dict(s.to_dict()) for s in stores], origin, distances,
                searched_pincode=pincode,
            )
        st.session_state[_RESULT_KEY] = {
            "pincode": pincode, "product": product,
            "origin": origin, "stores": ranked,
        }

    result = st.session_state.get(_RESULT_KEY)
    if not result:
        return

    pincode = result["pincode"]
    product = result["product"]
    origin = result["origin"]
    ranked = result["stores"]

    matching = [s for s in ranked if s.has_product(product)]
    others = [s for s in ranked if not s.has_product(product)]

    if not matching:
        ui.empty_state(
            "Not on display nearby",
            f"No experience center currently has {ui.pretty(product)} on display.",
            icon="🛏️",
        )
    else:
        nearest = matching[0]
        units = nearest.products.get(product, 0)

        ui.md(f"""
            <div style="text-align:center;margin:1.25rem 0 .5rem">
              <span class="tsc-kicker">Nearest store with this product</span>
              <h2 style="font-size:1.15rem;font-weight:700;color:#1e293b;margin:0">
                {ui.esc_pretty(product)}</h2>
              <p style="color:#64748b;font-size:.78rem;margin:.25rem 0 0">
                {units} unit{'s' if units != 1 else ''} on display at
                {ui.esc_pretty(nearest.display_name)}</p>
            </div>
            """)

        if origin or nearest.lat:
            geo.render_map(origin, pincode, nearest, matching[1:12])

        ui.section_label("Nearest Match with Display Unit")
        ui.render_store_card(nearest, is_nearest=True, key=f"ps_near_{nearest.store_id}")

        rest = matching[1:]
        if rest:
            ui.section_label(f"{len(rest)} More Stores With This Product on Display")
            _grid(rest[:12], product, "ps_more")

    nearby_without = [
        s for s in others
        if s.distance is not None and s.distance <= config.NEARBY_RADIUS_KM
    ][:4]
    if nearby_without:
        ui.md('<div class="tsc-divider-block"><div style="text-align:center">'
            '<span class="tsc-kicker">Also Nearby</span>'
            '<h2 style="font-size:1.15rem;font-weight:700;color:#1e293b;margin:0">'
            "Closer stores that do not have this product on display</h2>"
            '<p style="color:#64748b;font-size:.75rem;margin:.25rem 0 0">'
            "Useful if the customer wants to visit for the wider range</p></div></div>")
        _grid(nearby_without, product, "ps_alt")


def _catalog(stores: list[Store]) -> dict[str, list[str]]:
    """Category -> product names, built from the stores' own category map."""
    catalog: dict[str, set[str]] = {}
    for store in stores:
        for name, category in store.categories.items():
            catalog.setdefault(category, set()).add(name)
    return {category: sorted(names) for category, names in catalog.items()}


def _grid(items: list[Store], product: str, key_prefix: str) -> None:
    for row_start in range(0, len(items), 2):
        columns = st.columns(2, gap="medium")
        for column, store in zip(columns, items[row_start:row_start + 2]):
            with column:
                units = store.products.get(product, 0)
                if units:
                    ui.md(f'<div style="margin-bottom:-.6rem"><span class="tsc-kicker" '
                        f'style="background:#dcfce7;color:#15803d">'
                        f"{units} unit{'s' if units != 1 else ''} on display</span></div>")
                ui.render_store_card(store, key=f"{key_prefix}_{store.store_id}")
