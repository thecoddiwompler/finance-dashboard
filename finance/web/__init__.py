"""The local dashboard: one page plus a JSON API. Serve it with `python -m finance serve`."""

import json
import threading
from datetime import date

from flask import Flask, Response, jsonify, render_template

from .. import analytics, export, ledger, prices
from ..config import SettingsError


def create_app(paths):
    app = Flask(__name__)
    refresh_lock = threading.Lock()

    def refresh_prices(force=False):
        """Fetch stale price histories for what you hold now, and the benchmark; None if a refresh is
        already running. Sold holdings keep the history already cached: new prices change nothing for
        them, and some have none to fetch (delisted, or a bond Yahoo doesn't carry)."""
        if not refresh_lock.acquire(blocking=False):
            return None
        try:
            held = [i for i in ledger.load(paths).instruments if i.is_active(date.today())]
            return prices.refresh(analytics.price_feeds(held), paths.prices, force=force)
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

    @app.get("/api/export")
    def export_json():
        """Everything as one JSON file to download, for the header's download button."""
        try:
            body = json.dumps(export.build(paths), ensure_ascii=False, separators=(",", ":"))  # compact: fewer tokens
        except SettingsError as exc:
            return jsonify({"error": str(exc)}), 500
        return Response(body, mimetype="application/json",
                        headers={"Content-Disposition": f'attachment; filename="money-dashboard-{date.today()}.json"'})

    @app.post("/api/refresh")
    def refresh():
        errors = refresh_prices(force=True)
        return jsonify({"errors": errors or {}, "busy": errors is None})

    app.refresh_prices = refresh_prices
    return app
