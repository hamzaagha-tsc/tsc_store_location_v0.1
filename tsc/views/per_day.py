"""Per Day Value tab. Effective cost per day/month/year over the warranty term.

Warranty terms are ported verbatim from the original PerDayCalculator.tsx.
"""

from __future__ import annotations

import streamlit as st

from .. import ui

# (category, product, warranty years)
WARRANTIES: list[tuple[str, str, int]] = [
    ("Mattress", "Smart Ortho", 10),
    ("Mattress", "Smart Ortho Pro", 10),
    ("Mattress", "Smart Ortho Royale", 12),
    ("Mattress", "Smart Ortho Hybrid", 10),
    ("Mattress", "Smart Ortho SnowTec", 10),
    ("Mattress", "Smart Luxe Pro", 10),
    ("Mattress", "Smart Luxe Pro SnowTec", 10),
    ("Mattress", "Smart Luxe Royale", 12),
    ("Mattress", "Grand Elite", 15),
    ("Chair", "Onyx Orthopedic Chair", 3),
    ("Chair", "Stylux Ergonomic Chair", 3),
    ("Chair", "Uno Ergonomic Chair", 3),
    ("Chair", "Ultron Premium Chair", 3),
    ("Chair", "Flex Ergonomic Chair", 3),
    ("Chair", "Tranquo Massager Chair", 3),
    ("Chair", "Aura Executive Chair", 3),
    ("Chair", "Elite Premium Chair", 5),
    ("Gaming Chair", "XGen Pro Gaming Chair", 3),
    ("Adjustable Desk", "AeroFlip Adjustable Desk", 2),
    ("Adjustable Desk", "AeroMini Adjustable Desk", 2),
    ("Adjustable Desk", "AeroPlus Adjustable Desk", 2),
    ("Adjustable Desk", "AeroSleek Adjustable Desk", 2),
    ("Recliner Bed", "Recliner Bed (Without Storage)", 5),
    ("Recliner Bed", "Recliner Bed (With Storage)", 5),
    ("Pillow & Cushion", "All Pillows & Cushions", 2),
    ("Sofa", "All Recliner Sofa", 2),
    ("Elite Sofa", "All Elite Range", 3),
]


def _rupees(value: float) -> str:
    """Format as Indian-grouped rupees with two decimals."""
    whole, _, frac = f"{value:.2f}".partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts) + "," + tail
    return f"₹{whole}.{frac}"


def render() -> None:
    ui.hero(
        "Per Day Value Calculator",
        "Calculate the effective cost per day, month, and year based on product warranty.",
    )

    categories = sorted({c for c, _, _ in WARRANTIES}, key=lambda c: [x[0] for x in WARRANTIES].index(c))

    columns = st.columns(3)
    with columns[0]:
        ui.md('<p class="tsc-sec">1. Product Category</p>')
        category = st.selectbox(
            "Category", ["Select Category..."] + categories,
            label_visibility="collapsed",
        )
    with columns[1]:
        ui.md('<p class="tsc-sec">2. Select Product</p>')
        options = [p for c, p, _ in WARRANTIES if c == category]
        product = st.selectbox(
            "Product", ["Select Product..."] + options,
            label_visibility="collapsed", disabled=not options,
        )
    with columns[2]:
        ui.md('<p class="tsc-sec">3. Total Price (₹)</p>')
        price_text = st.text_input(
            "Price", placeholder="e.g. 45000", label_visibility="collapsed",
        )

    years = next((w for c, p, w in WARRANTIES if c == category and p == product), 0)

    try:
        price = float(price_text.replace(",", "").replace("₹", "").strip())
    except ValueError:
        price = 0.0

    if years and price > 0:
        per_year = price / years
        per_month = per_year / 12
        per_day = per_year / 365

        ui.md(f"""
            <div style="text-align:center;margin:1.5rem 0 1rem">
              <span class="tsc-kicker">{ui.esc_pretty(product)} &middot; {years}-year warranty</span>
            </div>
            <div class="tsc-stats">
              <div class="tsc-stat"><p class="k">Per Year</p><p class="v">{_rupees(per_year)}</p>
                <p class="s">over {years} years</p></div>
              <div class="tsc-stat"><p class="k">Per Month</p><p class="v">{_rupees(per_month)}</p>
                <p class="s">{years * 12} months total</p></div>
              <div class="tsc-stat accent"><p class="k">Per Day</p><p class="v">{_rupees(per_day)}</p>
                <p class="s">{years * 365:,} days of use</p></div>
            </div>
            """)

        ui.note(
            "blue",
            "How this is calculated",
            f"Total price of <strong>{_rupees(price)}</strong> divided across the "
            f"<strong>{years}-year</strong> warranty period. "
            "Per-day value is a useful way to frame long-term product value against daily cost.",
        )
    elif price_text or product not in ("", "Select Product..."):
        st.info("Select a category, a product, and enter a valid price to see the breakdown.")
