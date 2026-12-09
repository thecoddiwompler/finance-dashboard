"""The local dashboard: one page plus a JSON API. Serve it with `python -m finance serve`."""

import threading

from flask import Flask, jsonify, render_template

from .. import analytics, ledger, prices
from ..config import SettingsError


def create_app(paths):
    app = Flask(__name__)
    refresh_lock = threading.Lock()

    def refresh_prices(force=False):
        """Fetch stale price histories; None if a refresh is already running."""
        if not refresh_lock.acquire(blocking=False):
            return None
        try:
            feeds = analytics.price_feeds(ledger.load(paths).instruments)
            return prices.refresh(feeds, paths.prices, force=force)
        finally:
            refresh_lock.release()

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/portfolio")
    def portfolio():
        threading.Thread(target=refresh_prices, daemon=True).start()  # serves cached prices meanwhile
        try:
            return jsonify(analytics.analyze(paths))
        except SettingsError as exc:  # a typo in settings.toml: say where, rather than a bare 500
            return jsonify({"error": str(exc)}), 500

    @app.post("/api/refresh")
    def refresh():
        errors = refresh_prices(force=True)
        return jsonify({"errors": errors or {}, "busy": errors is None})

    app.refresh_prices = refresh_prices
    return app
