import re
from datetime import datetime
from datetime import timedelta, timezone
from io import BytesIO

from flask import Flask, abort, render_template, send_file
from PIL import Image, ImageDraw, ImageFont
from waitress import serve

from settings import DB_PATH, PUBLIC_BASE_URL, ROOT, WEB_HOST, WEB_PORT, dollars
from storage import Store


def create_app(path=DB_PATH, bot_online=None):
    app = Flask(__name__, static_folder="assets", static_url_path="/assets")
    store = Store(path)

    @app.get("/healthz")
    def health():
        store.ping()
        return {"status": "ok"}

    @app.get("/bot-healthz")
    def bot_health():
        store.ping()
        if bot_online is None or not bot_online.is_set():
            return {"status": "degraded", "bot": "offline"}, 503
        return {"status": "ok", "bot": "online"}

    @app.after_request
    def private_response(response):
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    def load_receipt(token):
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            abort(404)
        row = store.receipt(token)
        if row is None:
            abort(404)
        return row

    def render_receipt_image(row):
        image = Image.new("RGB", (1200, 900), "#0c202b")
        draw = ImageDraw.Draw(image)
        font_path = r"C:\Windows\Fonts\segoeui.ttf"
        bold_path = r"C:\Windows\Fonts\segoeuib.ttf"
        def font(size, bold=False):
            path = bold_path if bold else font_path
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                return ImageFont.load_default(size=size)
        draw.rounded_rectangle((30, 25, 1170, 875), radius=36, fill="#faf7f1", outline="#50677a", width=3)
        draw.rounded_rectangle((68, 55, 1132, 195), radius=20, fill="#f4f0e9", outline="#d7d3ca", width=2)
        draw.text((100, 75), "VAULTRIX", font=font(44, True), fill="#102c3e")
        draw.text((344, 82), ".SHOP", font=font(42, True), fill="#d6750c")
        draw.text((102, 135), "DIGITAL PRODUCTS STORE", font=font(18, True), fill="#43535b")
        draw.text((112, 222), "CASH MEMO / RECEIPT", font=font(29, True), fill="#102c3e")
        paid_at = row["paid_at"]
        if isinstance(paid_at, str):
            paid_at = datetime.fromisoformat(paid_at)
        stamp = paid_at.astimezone(timezone(timedelta(hours=6)))
        rows = [("Buyer Name", f"{row['display_name']} (@{row['username']})"),
                ("Discord ID", str(row["buyer"])), ("Order ID", row["order_id"]),
                ("Date & Time", stamp.strftime("%d %b %Y, %I:%M:%S %p") + " BST")]
        top = 278
        for label, value in rows:
            draw.line((105, top + 47, 1095, top + 47), fill="#d7d3ca", width=2)
            draw.text((112, top), label, font=font(23), fill="#43535b")
            draw.text((410, top), value[:54], font=font(23, True), fill="#102c3e")
            top += 60
        draw.rounded_rectangle((96, 535, 1104, 668), radius=16, fill="#f4f0e9", outline="#cfcac1", width=2)
        draw.rounded_rectangle((96, 535, 1104, 588), radius=14, fill="#153448", outline="#153448", width=2)
        draw.text((124, 546), "PRODUCT", font=font(20, True), fill="#fff")
        draw.text((944, 546), "PRICE", font=font(20, True), fill="#fff")
        draw.text((124, 610), row["item"][:47], font=font(25, True), fill="#102c3e")
        amount = f"${row['cents'] // 100}.{row['cents'] % 100:02d}"
        draw.text((943, 610), amount, font=font(26, True), fill="#102c3e")
        draw.text((125, 715), "PAYMENT STATUS", font=font(20), fill="#43535b")
        draw.rounded_rectangle((368, 706, 545, 752), radius=12, fill="#d5eadb", outline="#b6d6c1", width=2)
        draw.text((391, 711), "✓ PAID", font=font(22, True), fill="#125c3d")
        draw.text((645, 715), "TOTAL AMOUNT", font=font(20), fill="#43535b")
        draw.text((875, 706), amount, font=font(28, True), fill="#102c3e")
        draw.rounded_rectangle((98, 785, 1102, 844), radius=16, fill="#843e19", outline="#d6750c", width=2)
        draw.text((600, 792), "Thank You for Buying!  —  Vaultrix.Shop", font=font(28, True), fill="#fff", anchor="ma")
        output = BytesIO()
        image.save(output, format="PNG", optimize=True)
        output.seek(0)
        return output

    @app.get("/r/<token>/image.png")
    def receipt_image(token):
        row = load_receipt(token)
        return send_file(render_receipt_image(row), mimetype="image/png", download_name=f"{row['order_id']}.png")

    @app.get("/r/<token>")
    def receipt(token):
        row = load_receipt(token)
        paid_at = row["paid_at"]
        if isinstance(paid_at, str):
            paid_at = datetime.fromisoformat(paid_at)
        local_time = paid_at.astimezone(timezone(timedelta(hours=6)))
        stamp = local_time.strftime("%d %b %Y, %I:%M:%S %p") + " BST (UTC+06:00)"
        return render_template("receipt.html", r=row, price=dollars(row["cents"]),
                               stamp=stamp, logo=(ROOT / "assets/logo.png").is_file(),
                               image_url=f"{PUBLIC_BASE_URL}/r/{token}/image.png")

    @app.errorhandler(404)
    def missing(_error):
        return "Receipt unavailable. Open the complete private link from your ticket or DM.", 404

    return app


if __name__ == "__main__":
    print(f"Vaultrix.Shop is listening on {WEB_HOST}:{WEB_PORT}. Press Ctrl+C to stop.", flush=True)
    serve(create_app(), host=WEB_HOST, port=WEB_PORT)
