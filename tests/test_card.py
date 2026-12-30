"""Card smoke test: the JS bundle defines the custom element and WS commands."""

from pathlib import Path

CARD = Path(__file__).parent.parent / "custom_components/guotrace_android/frontend/guotrace-android-card.js"


def test_card_bundle():
    js = CARD.read_text("utf-8")
    assert "guotrace-android-card" in js
    assert "guotrace_android/packages" in js
    assert "guotrace_android/refresh" in js
    assert "customElements.define" in js
    # Per-parcel actions use the dedicated WS commands.
    for command in ("guotrace_android/note", "guotrace_android/follow",
                    "guotrace_android/hide", "guotrace_android/organizer",
                    "guotrace_android/install"):
        assert command in js
    # Theme presets and summary-only mode.
    for preset in ("ocean", "meadow", "apricot", "iris"):
        assert preset in js
    assert "summary_only" in js
    assert "17track" in js
    assert "callWS" in js
    assert "const esc" in js
    assert "hidden-row" in js
    # Every status the model can emit has a chip.
    for status in ("ready_for_pickup", "in_transit", "out_for_delivery",
                   "delivered", "picked_up", "returned", "cancelled",
                   "exception", "pending_shipment", "unknown"):
        assert status in js
