"""Render entry point: serve receipts and run the Discord bot in one web service."""
import logging
from threading import Event, Thread

from bot import ShopBot
from settings import DB_PATH, WEB_HOST, WEB_PORT, discord_config
from storage import Store
from waitress import serve
from web import create_app

log = logging.getLogger("vaultrix.service")


def serve_web():
    serve(create_app(), host=WEB_HOST, port=WEB_PORT, threads=4)


def serve_bot():
    try:
        token, guild_id, staff_role = discord_config()
    except SystemExit as error:
        log.warning("Discord bot not started: %s", error)
        return
    try:
        ShopBot(Store(DB_PATH), guild_id, staff_role).run(token, log_handler=None)
    except Exception:
        log.exception("Discord bot stopped unexpectedly")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    Thread(target=serve_web, name="vaultrix-web", daemon=True).start()
    Thread(target=serve_bot, name="vaultrix-bot", daemon=True).start()
    log.info("Vaultrix web service listening on %s:%s", WEB_HOST, WEB_PORT)
    Event().wait()
