"""Start an isolated loopback demo with one paid receipt for each product."""
from tempfile import TemporaryDirectory
from pathlib import Path
from webbrowser import open_new_tab
from waitress import create_server

from storage import Store
from web import create_app


def main():
    with TemporaryDirectory(prefix="vaultrix-demo-") as folder:
        path = Path(folder) / "demo.sqlite3"
        store = Store(path)
        server = create_server(create_app(path), host="127.0.0.1", port=0)
        links = []
        for channel, product in enumerate(("p1", "p2"), start=1):
            store.open_ticket(channel, 1, 88388282, "Jamim Faiyaz", "jamim", product)
            receipt = store.pay(channel)
            url = f"http://127.0.0.1:{server.effective_port}/r/{receipt['token']}"
            print(f"{receipt['item']}   {url}", flush=True)
            links.append(url)
        print("Sample receipts only. Keep this window open. Press Ctrl+C to finish.", flush=True)
        open_new_tab(links[0])
        try:
            server.run()
        except KeyboardInterrupt:
            pass
        finally:
            server.close()


if __name__ == "__main__":
    main()
