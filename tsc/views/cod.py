"""COD Eligibility tab. Membership test against the bundled pincode list."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import streamlit as st

from .. import ui

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"


@lru_cache(maxsize=1)
def cod_pincodes() -> frozenset[str]:
    path = DATA_DIR / "cod_pincodes.json"
    if not path.exists():
        return frozenset()
    try:
        return frozenset(str(p).strip() for p in json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return frozenset()


def render() -> None:
    ui.hero(
        "Check COD Eligibility",
        "Verify if Cash on Delivery is available for your specific pincode.",
    )

    eligible = cod_pincodes()

    with st.form("cod_form"):
        columns = st.columns([4, 1])
        with columns[0]:
            pincode = st.text_input(
                "Pincode", max_chars=6, placeholder="Enter 6-digit Pincode",
                label_visibility="collapsed",
            )
        with columns[1]:
            submitted = st.form_submit_button("Check Now", type="primary",
                                              use_container_width=True)

    if submitted:
        digits = "".join(ch for ch in pincode if ch.isdigit())
        if len(digits) != 6:
            st.warning("Please enter a valid 6-digit pincode.")
        elif digits in eligible:
            ui.md(f'<div class="tsc-result ok"><div class="ic">&#9989;</div><div>'
                f"<h3>COD Available!</h3>"
                f"<p>Cash on Delivery is eligible for pincode {ui.esc(digits)}.</p>"
                "</div></div>")
        else:
            ui.md(f'<div class="tsc-result no"><div class="ic">&#10060;</div><div>'
                f"<h3>COD Not Available</h3>"
                f"<p>Sorry, Cash on Delivery is not available for {ui.esc(digits)}.</p>"
                "</div></div>")

    st.caption(f"Direct data query against {len(eligible):,} serviceable pincodes.")

    ui.note(
        "amber",
        "Important Note",
        "Cash on Delivery (COD) eligibility is strictly determined based on our "
        "logistics partner's service areas. If your pincode is not listed as "
        "eligible, you can still proceed with prepaid payment options.",
    )
