"""Find Pincode tab.

Two ways in, matching the original:
  - browse: pick a state, then an area, from the bundled offline directory
  - search: free-text post office lookup via postalpincode.in

The Google Sheet the old app used for this data returns 401 (it stopped being
shared), so the offline directory is now the only local source and the postal
API is the live one.
"""

from __future__ import annotations

import streamlit as st

from .. import geo, sources, ui


def render() -> None:
    ui.hero(
        "Find Your Pincode",
        "Select your state and area to retrieve the correct postal code.",
    )

    browse_tab, search_tab = st.tabs(["Browse by State", "Search by Name"])

    with browse_tab:
        states = geo.states()
        if not states:
            st.error("Offline pincode directory is unavailable.")
        else:
            columns = st.columns(2)
            with columns[0]:
                state = st.selectbox("State", ["Select a state..."] + states)
            areas = geo.areas_for_state(state) if state != "Select a state..." else []
            with columns[1]:
                area_name = st.selectbox(
                    "Area",
                    ["Select an area..."] + [a["name"] for a in areas],
                    disabled=not areas,
                )

            match = next((a for a in areas if a["name"] == area_name), None)
            if match:
                _pincode_result(match["name"], match["pincode"], state)
            elif areas:
                st.caption(f"{len(areas)} areas available in {state}.")

    with search_tab:
        query = st.text_input(
            "Post office or area name",
            placeholder="e.g. Kondapur, Indiranagar, Bandra",
        )
        if query and len(query.strip()) >= 3:
            with st.spinner("Searching post offices..."):
                results = sources.search_post_offices(query)
            if not results:
                st.info(
                    "No post offices matched that name. Try a shorter or more "
                    "common spelling, or browse by state instead."
                )
            else:
                st.caption(f"{len(results)} post offices found.")
                for office in results[:40]:
                    _pincode_result(
                        office["city"], office["pincode"],
                        f"{office['district']}, {office['state']}",
                    )
        elif query:
            st.caption("Type at least 3 characters to search.")

    ui.note(
        "blue",
        "How to use",
        "If you don't know your pincode, find it here first. Once found, copy it "
        "and switch to the <strong>Store Locator</strong> tab to find experience "
        "centers near you, or the <strong>COD Eligibility</strong> tab to check "
        "payment options.",
    )


def _pincode_result(name: str, pincode: str, subtitle: str) -> None:
    ui.md(f"""
        <div class="tsc-card" style="margin-bottom:.6rem">
          <div class="tsc-card-top">
            <div>
              <h3>{ui.esc(name)}</h3>
              <p class="tsc-addr" style="margin-top:.2rem">{ui.esc(subtitle)}</p>
            </div>
            <span class="tsc-pill-dist" style="background:#e0e7ff;color:#4338ca;
                  font-size:.95rem;padding:.3rem .7rem;letter-spacing:.05em">
              {ui.esc(pincode)}</span>
          </div>
        </div>
        """)
