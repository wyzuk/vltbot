from pathlib import Path
import os
from urllib.parse import urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
DB_PATH = ROOT / os.getenv("DATABASE_PATH", "data/shop.sqlite3")
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
WEB_HOST = os.getenv("WEB_HOST", "0.0.0.0" if os.getenv("RENDER") or os.getenv("PORT") else "127.0.0.1")
WEB_PORT = int(os.getenv("PORT", os.getenv("WEB_PORT", "5050")))
PUBLIC_BASE_URL = (os.getenv("PUBLIC_BASE_URL") or os.getenv("RENDER_EXTERNAL_URL")
                   or f"http://127.0.0.1:{WEB_PORT}").rstrip("/")

PRODUCTS = {"p1": ("Test Product 1", 100), "p2": ("Test Product 2", 400)}


def dollars(cents):
    return f"${cents // 100}.{cents % 100:02d}"


def discord_config():
    token = os.getenv("DISCORD_TOKEN", "").strip()
    guild = os.getenv("GUILD_ID", "").strip()
    staff = os.getenv("STAFF_ROLE_ID", "").strip()
    if not token or not guild.isdecimal() or int(guild) < 1:
        raise SystemExit("Set DISCORD_TOKEN and a numeric GUILD_ID in .env first.")
    if staff and (not staff.isdecimal() or int(staff) < 1 or int(staff) == int(guild)):
        raise SystemExit("STAFF_ROLE_ID must be blank or a role ID other than @everyone.")
    url = urlsplit(PUBLIC_BASE_URL)
    if (url.scheme not in {"http", "https"} or not url.hostname or url.username
            or url.password or url.query or url.fragment or url.path):
        raise SystemExit("PUBLIC_BASE_URL must be an http(s) origin such as http://127.0.0.1:5050.")
    return token, int(guild), int(staff) if staff else None
