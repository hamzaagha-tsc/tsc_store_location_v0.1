"""Snapmint EMI tab.

Ported from SnapmintCalculator.tsx:
  - 3 and 6 month plans are no-cost (total repaid == loan amount)
  - 9 month plan uses a reducing-balance EMI at the given monthly rate
"""

from __future__ import annotations

import streamlit as st

from .. import ui

DEFAULT_DOWN_PAYMENT_PCT = 25
DEFAULT_MONTHLY_INTEREST_PCT = 0.45
PRICE_PRESETS = [15000, 35000, 65000, 95000, 125000]


def _rupees(value: float) -> str:
    return "₹" + f"{round(value):,}".replace(",", " ").replace(" ", ",")


def _inr(value: float) -> str:
    """Indian digit grouping (1,23,456)."""
    whole = str(int(round(value)))
    if len(whole) <= 3:
        return f"₹{whole}"
    head, tail = whole[:-3], whole[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return "₹" + ",".join(parts) + "," + tail


def emi_reducing_balance(principal: float, monthly_rate: float, months: int) -> float:
    if principal <= 0 or months <= 0:
        return 0.0
    if monthly_rate <= 0:
        return principal / months
    factor = (1 + monthly_rate) ** months
    return principal * monthly_rate * factor / (factor - 1)


def render() -> None:
    ui.hero(
        "EMI Calculator - Snapmint",
        "Check down payment, loan amount, and accurate monthly EMI installment options.",
    )

    if "snapmint_price" not in st.session_state:
        st.session_state.snapmint_price = 35000

    left, right = st.columns([5, 7], gap="large")

    with left:
        ui.md('<p class="tsc-sec">Interactive Settings</p>')

        price = st.number_input(
            "Product Price (₹)", min_value=0, max_value=1_000_000,
            value=int(st.session_state.snapmint_price), step=500,
        )
        st.session_state.snapmint_price = price

        preset_columns = st.columns(len(PRICE_PRESETS))
        for column, preset in zip(preset_columns, PRICE_PRESETS):
            label = f"{preset // 100000}L" if preset >= 100000 else f"{preset // 1000}k"
            with column:
                if st.button(label, key=f"preset_{preset}", use_container_width=True):
                    st.session_state.snapmint_price = preset
                    st.rerun()

        down_pct = st.slider("Down Payment Ratio (%)", 0, 100, DEFAULT_DOWN_PAYMENT_PCT, 1)
        interest_pct = st.slider(
            "Monthly Interest for 9-month plan (%)", 0.0, 3.0,
            DEFAULT_MONTHLY_INTEREST_PCT, 0.05,
        )

        if st.button("Reset Values", use_container_width=True):
            st.session_state.snapmint_price = 35000
            st.rerun()

    down_payment = price * down_pct / 100
    loan = price - down_payment
    emi_9 = emi_reducing_balance(loan, interest_pct / 100, 9)
    total_9 = emi_9 * 9

    with right:
        ui.md('<p class="tsc-sec">Breakdown</p>')
        ui.md(f"""
            <div class="tsc-stats" style="grid-template-columns:repeat(2,minmax(0,1fr))">
              <div class="tsc-stat accent"><p class="k">Down Payment</p>
                <p class="v">{_inr(down_payment)}</p><p class="s">{down_pct}% paid upfront</p></div>
              <div class="tsc-stat"><p class="k">Loan Amount</p>
                <p class="v">{_inr(loan)}</p><p class="s">financed across the tenure</p></div>
            </div>
            """)

        ui.md('<p class="tsc-sec" style="margin-top:1.25rem">Installment Plans</p>')

        plans = [
            ("3 Months", loan / 3 if loan else 0, loan, "No Cost EMI", "emerald"),
            ("6 Months", loan / 6 if loan else 0, loan, "No Cost EMI", "indigo"),
            ("9 Months", emi_9, total_9, f"{interest_pct:.2f}% / month", "amber"),
        ]

        blocks = []
        for label, monthly, total, tag, theme_name in plans:
            theme = ui._THEMES[theme_name]
            extra = total - loan
            extra_line = (
                f"<span style='color:#94a3b8'>Total {_inr(total)}</span>"
                if extra < 1 else
                f"<span style='color:#94a3b8'>Total {_inr(total)} &middot; "
                f"+{_inr(extra)} interest</span>"
            )
            blocks.append(
                f"""<div class="tsc-psection" style="border-color:{theme['border']}">
                      <div class="head" style="background:{theme['head_bg']};
                           border-bottom-color:{theme['border']}">
                        <span class="t" style="color:{theme['text']}">{label}</span>
                        <span class="n" style="background:{theme['pill_bg']};
                              color:{theme['pill_text']}">{tag}</span>
                      </div>
                      <div class="body" style="padding:.9rem">
                        <div style="font-size:1.45rem;font-weight:800;color:{theme['text']};
                             letter-spacing:-.02em">{_inr(monthly)}
                          <span style="font-size:.7rem;font-weight:600;color:#94a3b8">
                            /month</span></div>
                        <div style="font-size:.68rem;margin-top:.2rem">{extra_line}</div>
                      </div>
                    </div>"""
            )
        ui.md("".join(blocks))

    ui.note(
        "blue",
        "How Snapmint EMI works",
        f"A down payment of <strong>{down_pct}%</strong> ({_inr(down_payment)}) is collected "
        f"upfront and the remaining <strong>{_inr(loan)}</strong> is split into installments. "
        "The 3 and 6 month plans are no-cost: the customer repays exactly the loan amount. "
        "The 9 month plan applies a reducing-balance interest rate.",
    )
