"""Headless UI test: selecting a category must narrow the product dropdown.

Uses Streamlit's own AppTest harness, so it exercises the real widget wiring
(including the rerun semantics that a st.form would have broken) without a
browser.

    python tools/test_product_filter.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from streamlit.testing.v1 import AppTest  # noqa: E402

failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))
    if not ok:
        failures.append(name)


def main() -> int:
    if not os.environ.get("TSC_API_KEY"):
        secrets = ROOT / ".streamlit" / "secrets.toml"
        if not secrets.exists():
            print("TSC_API_KEY unset and no secrets.toml; run with the key set.")
            return 1

    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180)
    app.run()

    if app.exception:
        print("App raised:", app.exception)
        return 1

    selects = list(app.selectbox)
    print(f"\nselectboxes discovered: {len(selects)}")
    for s in selects:
        print(f"  - {s.label!r}: {len(s.options)} options, value={s.value!r}")

    category = next((s for s in selects if s.label == "Category"), None)
    product = next((s for s in selects if s.label == "Product"), None)
    check("Category selectbox exists", category is not None)
    check("Product selectbox exists", product is not None)
    if not (category and product):
        return 1

    full_count = len(product.options)
    check("defaults to the full catalog", full_count > 60, f"{full_count} products")

    # The reported bug: choosing a category left every product listed.
    print("\nnarrowing by category:")
    for name in ("Luxe Recliner Sofa", "Chair", "Mattress", "Comforter"):
        if name not in category.options:
            check(f"category {name!r} present", False)
            continue

        app.selectbox(key=category.key).set_value(name).run()
        narrowed = next(s for s in app.selectbox if s.label == "Product")
        opts = list(narrowed.options)

        check(f"{name}: narrowed", 0 < len(opts) < full_count,
              f"{len(opts)} of {full_count}")
        check(f"{name}: selection is valid for the category", narrowed.value in opts,
              f"value={narrowed.value!r}")
        print(f"        -> {', '.join(opts[:4])}{' ...' if len(opts) > 4 else ''}")

    # Back to All Categories restores the full list.
    app.selectbox(key=category.key).set_value("All Categories").run()
    restored = next(s for s in app.selectbox if s.label == "Product")
    check("All Categories restores full list", len(restored.options) == full_count,
          f"{len(restored.options)}")

    # Display spelling reaches the rendered option labels.
    from tsc import ui  # noqa: E402
    ai = [o for o in restored.options if "ai " in o.lower()]
    if ai:
        check("'Ai' renders as 'AI'", ui.pretty(ai[0]).startswith("AI"),
              f"{ai[0]!r} -> {ui.pretty(ai[0])!r}")

    print("\n" + "=" * 62)
    if failures:
        print(f"{len(failures)} FAILURE(S): {failures}")
        return 1
    print("ALL PRODUCT-FILTER CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
