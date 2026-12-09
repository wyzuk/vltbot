"""Start an isolated loopback demo with sample paid receipts."""
from pathlib import Path
from tempfile import TemporaryDirectory
from webbrowser import open_new_tab

from waitress import create_server

from storage import Store
from web import create_app


def main():
    with TemporaryDirectory(prefix="vaultrix-demo-") as folder:
        path = Path(folder) / "demo.sqlite3"
        store = Store(path, database_url="")
        server = create_server(create_app(path), host="127.0.0.1", port=0)
        links = []
        examples = (("Test Product 1", 100), ("Test Product 2", 400))
        for index, (item, cents) in enumerate(examples, start=1):
            receipt = store.create_receipt(1, 88388282, "Sample Buyer", "sample.buyer", item, cents)
            url = f"http://127.0.0.1:{server.effective_port}/r/{receipt['token']}"
            print(f"{item}   {url}", flush=True)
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
