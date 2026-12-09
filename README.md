# vltbot

A Discord bot for creating manual sales receipts with `+rcpt`, plus a local website that shows and downloads the receipt as a PNG.

## Start everything for a test

1. Install Python 3.11 or newer.
2. Double-click `setup.cmd` to create the local environment and install libraries.
3. Add your Discord bot token, server ID, and optional seller role to `.env` once.
4. Double-click `start-test.cmd`. It starts the receipt site and bot, creates a temporary public tunnel, saves the new URL to `.env`, and prints the receipt URL.
5. Keep the computer awake during the test. Double-click `stop-test.cmd` to turn the test services off. Run `start-test.cmd` again whenever you want a fresh session; it can reuse an active tunnel or create a new one.

## Connect the bot

1. Create a Discord application in the Discord Developer Portal. On its Bot page, enable **Message Content Intent** and copy the bot token into `.env` as `DISCORD_TOKEN`.
2. Invite the bot to your server with **View Channels**, **Send Messages**, and **Read Message History** permissions.
3. Copy your server ID into `GUILD_ID`. Set `STAFF_ROLE_ID` to the role allowed to issue receipts. Leave it blank to allow only the server owner.
4. Keep `WEB_HOST=127.0.0.1`, `WEB_PORT=5050`, and `PUBLIC_BASE_URL=http://127.0.0.1:5050` for testing on this PC. Run `web.cmd` and `bot.cmd` in separate windows.

Keep your bot token in your local `.env` file and do not post or send it to anyone. If the token has been shared outside your private machine, reset it in the Discord Developer Portal before using the bot.

## Create a receipt

In the configured server, an owner or staff member can run:

```text
+rcpt @user, Product Name, Price
```

Example:

```text
+rcpt @nebulavex, Nitro Boost 1 Month, 3$
```

The bot uses the Discord mention to find the member and saves their display name, username, and numeric Discord user ID. Prices accept forms like `3$`, `$3`, and `3.50$`. Product names can include commas only if the command format is extended; for now use a name without commas. Receipts are recorded as paid because the seller invokes this command manually. The same receipt link is sent in the channel and by DM. If DMs are closed, the bot still displays the link in the channel.

Each buyer and product has its own purchase count. For example, the first Nitro Boost receipt for a buyer gets an order ID like `nitroboost-88388282-1`; their next Nitro Boost receipt ends in `-2`. Distinct product names have separate counters. Receipts are private to anyone holding the long random link.

## Receipt appearance and time

The receipt uses the dark navy and orange Vaultrix style based on the supplied image. It includes buyer name, Discord ID, order ID, product, price, paid status, total, exact date and time in Bangladesh time (BST, UTC+06:00), copy buttons, and a PNG download button. It does not include a barcode or QR code. Add your logo as `assets/logo.png`; the included vault graphic is used as a fallback.

## Local testing and hosting

The temporary Cloudflare Quick Tunnel makes the receipt website reachable from anywhere while the website and tunnel are running. These test URLs are temporary and can change on restart. Anyone who gets a receipt link can view that receipt. The bot sends the buyer and seller a PNG attachment along with the link, and Discord can show a link preview using the page’s receipt image. For a lasting site, use a permanent HTTPS host and set `PUBLIC_BASE_URL` to that address. The bot and website must use the same persistent database. Back up `data/shop.sqlite3` and keep it private. [Cloudflare Quick Tunnel notes](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)

Existing unpaid ticket data from the earlier version remains in the database but is no longer used by the manual receipt command.
