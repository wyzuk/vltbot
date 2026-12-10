import asyncio
from io import BytesIO
import logging
import re
from weakref import WeakValueDictionary

import aiohttp
import discord
from discord.ext import commands

from settings import DB_PATH, PUBLIC_BASE_URL, discord_config
from storage import Store

log = logging.getLogger("vaultrix")


class ShopBot(commands.Bot):
    def __init__(self, store, guild_id, staff_role, online_event=None):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix="+", intents=intents, help_command=None,
                         allowed_mentions=discord.AllowedMentions.none())
        self.store = store
        self.shop_guild = guild_id
        self.staff_role = staff_role
        self.online_event = online_event
        self.locks = WeakValueDictionary()
        self.add_command(ping_command.copy())
        self.add_command(help_command.copy())
        self.add_command(receipt_command.copy())

    def lock_for(self, key):
        return self.locks.setdefault(key, asyncio.Lock())

    async def on_ready(self):
        if self.online_event is not None:
            self.online_event.set()
        log.info("Connected as %s. Shop server ID %s.", self.user, self.shop_guild)

    async def on_disconnect(self):
        if self.online_event is not None:
            self.online_event.clear()

    async def on_resumed(self):
        if self.online_event is not None:
            self.online_event.set()

    async def on_command_error(self, ctx, error):
        if isinstance(error, commands.CommandNotFound):
            return
        if isinstance(error, commands.CheckFailure):
            await ctx.send("Only the shop owner or configured sales staff can create receipts here.")
            return
        if isinstance(error, (commands.BadArgument, commands.MissingRequiredArgument)):
            await ctx.send("Use `+rcpt @user, Product Name, Price` — for example `+rcpt @buyer, Nitro Boost 1 Month, 3$`.")
            return
        if isinstance(error, commands.CommandInvokeError) and isinstance(error.original, ValueError):
            await ctx.send(str(error.original))
            return
        log.error("Command failed", exc_info=error)
        await ctx.send("Couldn’t create the receipt. Check the bot window and permissions, then retry.")


def in_shop(ctx):
    return ctx.guild is not None and ctx.guild.id == ctx.bot.shop_guild


def is_staff(ctx):
    return in_shop(ctx) and (ctx.author.id == ctx.guild.owner_id or
                            (ctx.bot.staff_role and any(role.id == ctx.bot.staff_role for role in ctx.author.roles)))


@commands.command(name="ping")
async def ping_command(ctx):
    """Check that the bot is responding to commands."""
    latency_ms = round(ctx.bot.latency * 1000)
    await ctx.send(f"🏓 Pong! `{latency_ms} ms`")


@commands.command(name="help", aliases=["commands"])
async def help_command(ctx):
    """Show the available Vaultrix.Shop commands."""
    await ctx.send(
        "**Vaultrix.Shop commands**\n"
        "`+ping` — check whether the bot responds\n"
        "`+help` — show this list\n"
        "`+rcpt @user, Product Name, Price` — create a receipt (shop owner or sales staff)"
    )


PRICE_RE = re.compile(r"^\s*(?:(\$)\s*(\d+(?:\.\d{1,2})?)|(\d+(?:\.\d{1,2})?)\s*(\$))\s*$")


def parse_price(raw):
    match = PRICE_RE.fullmatch(raw)
    if not match:
        raise ValueError("Price must be a positive amount such as `3$`, `$3`, or `3.50$`.")
    amount = match.group(2) or match.group(3)
    whole, _, fraction = amount.partition(".")
    cents = int(whole) * 100 + int((fraction + "00")[:2])
    if cents <= 0 or cents > 99_999_999:
        raise ValueError("Price must be greater than zero and no more than $999,999.99.")
    return cents


@commands.command(name="rcpt")
@commands.check(is_staff)
async def receipt_command(ctx, *, details: str):
    parts = [part.strip() for part in details.split(",", 2)]
    if len(parts) != 3:
        raise ValueError("Use `+rcpt @user, Product Name, Price` — for example `+rcpt @buyer, Nitro Boost 1 Month, 3$`.")
    buyer_text, item, price_text = parts
    if not item or len(item) > 100:
        raise ValueError("Enter a product name between 1 and 100 characters.")
    mention = re.fullmatch(r"<@!?([0-9]{15,22})>", buyer_text)
    if not mention:
        raise ValueError("Mention the buyer with a Discord @mention, then enter the product and price separated by commas.")
    buyer_id = int(mention.group(1))
    cents = parse_price(price_text)
    buyer = ctx.guild.get_member(buyer_id)
    if buyer is None:
        try:
            buyer = await ctx.guild.fetch_member(buyer_id)
        except discord.NotFound:
            raise ValueError("That user is not a member of this server.")
    async with ctx.bot.lock_for(("receipt", buyer.id, item.casefold())):
        row = ctx.bot.store.create_receipt(ctx.guild.id, buyer.id, buyer.display_name,
                                           buyer.name, item, cents)
    link = f"{PUBLIC_BASE_URL}/r/{row['token']}"
    message = (f"**Vaultrix.Shop · Receipt created**\nBuyer: {buyer.mention} (`{buyer.id}`)\n"
               f"{row['item']} · ${row['cents'] // 100}.{row['cents'] % 100:02d}\n"
               f"Order `{row['order_id']}`\nReceipt: <{link}>")
    image_data = None
    try:
        timeout = aiohttp.ClientTimeout(total=20)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(f"{link}/image.png") as response:
                response.raise_for_status()
                image_data = await response.read()
    except (aiohttp.ClientError, asyncio.TimeoutError):
        log.warning("Could not fetch receipt image for %s", row["order_id"])
    try:
        if image_data:
            await buyer.send(message, file=discord.File(BytesIO(image_data), filename=f"{row['order_id']}.png"))
        else:
            await buyer.send(message)
    except discord.Forbidden:
        pass
    seller_message = f"Receipt created for {buyer.mention}. Order `{row['order_id']}` · <{link}>"
    if image_data:
        await ctx.send(seller_message, file=discord.File(BytesIO(image_data), filename=f"{row['order_id']}.png"))
    else:
        await ctx.send(seller_message + " (Image unavailable; the receipt link still works.)")


if __name__ == "__main__":
    token, guild_id, staff_role = discord_config()
    logging.basicConfig(level=logging.INFO)
    ShopBot(Store(DB_PATH), guild_id, staff_role).run(token, log_handler=None)
