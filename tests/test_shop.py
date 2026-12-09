import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock

import discord

from bot import ShopBot, Panel, ProductPicker, done_command, panel_command
from storage import Store
from web import create_app


class Fixture:
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "shop.sqlite3"
        self.store = Store(self.path)

    def ticket(self, channel, product="p1", buyer=42, guild=10):
        self.store.open_ticket(channel, guild, buyer, "A <Buyer>", "buyer", product)


class Purchases(Fixture, unittest.TestCase):
    def test_concurrent_payment_and_restart(self):
        self.ticket(100)
        with ThreadPoolExecutor(8) as pool:
            orders = list(pool.map(self.store.pay, [100] * 16))
        self.assertEqual({r["order_id"] for r in orders}, {"p1-42-1"})
        self.assertEqual(len({r["token"] for r in orders}), 1)
        self.assertEqual(Store(self.path).pay(100)["token"], orders[0]["token"])

    def test_independent_sequences_and_simultaneous_sales(self):
        self.ticket(20)
        self.ticket(21, guild=11)
        with ThreadPoolExecutor(2) as pool:
            rows = list(pool.map(self.store.pay, [20, 21]))
        self.assertEqual({r["sequence"] for r in rows}, {1, 2})
        self.ticket(22, "p2")
        self.ticket(23, buyer=43)
        self.assertEqual(self.store.pay(22)["order_id"], "p2-42-1")
        self.assertEqual(self.store.pay(23)["order_id"], "p1-43-1")

    def test_private_routes_and_escaping(self):
        self.ticket(30, "p2")
        row = self.store.pay(30)
        client = create_app(self.path).test_client()
        response = client.get("/r/" + row["token"])
        for fragment in (b"$4.00", b"A &lt;Buyer&gt;", b"(buyer)", b"UTC", b"p2-42-1"):
            self.assertIn(fragment, response.data)
        self.assertIn("no-store", response.headers["Cache-Control"])
        for url in ("/", "/r/", "/r/"+row["order_id"], "/r/"+"x"*43, "/.env", "/data/shop.sqlite3"):
            self.assertEqual(client.get(url).status_code, 404)

    def test_deleted_ticket_preserves_paid_history(self):
        self.ticket(40)
        self.store.discard_open(40)
        self.assertIsNone(self.store.pending(10, 42, "p1"))
        self.ticket(41)
        self.store.pay(41)
        self.store.discard_open(41)
        self.assertEqual(self.store.ticket(41)["sequence"], 1)


class DiscordFlow(Fixture, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.bot = ShopBot(self.store, 10, 77)
        self.guild = MagicMock(id=10, owner_id=1)
        self.buyer = MagicMock(id=42, display_name="Sample")
        self.buyer.name = "sample.buyer"
        self.buyer.send = AsyncMock()
        self.guild.get_member.return_value = self.buyer
        self.guild.get_role.return_value.is_default.return_value = False
        self.channel = MagicMock(id=100)
        self.channel.send = AsyncMock()
        self.channel.set_permissions = AsyncMock()
        self.channel.overwrites_for.return_value = discord.PermissionOverwrite(view_channel=True)
        self.guild.create_text_channel = AsyncMock(return_value=self.channel)
        self.guild.fetch_channel = AsyncMock(return_value=self.channel)
        self.ctx = SimpleNamespace(bot=self.bot, channel=self.channel, guild=self.guild,
                                   author=SimpleNamespace(id=1, roles=[]), send=AsyncMock())

    async def test_private_ticket_and_persistence(self):
        await self.bot.setup_hook()
        self.assertEqual(len(self.bot.persistent_views), 2)
        self.assertTrue(Panel().is_persistent() and ProductPicker().is_persistent())
        for _ in range(2):
            await self.bot.open_channel(self.guild, self.buyer, "p1")
        self.guild.create_text_channel.assert_awaited_once()
        args = self.guild.create_text_channel.await_args
        self.assertEqual(args.args[0], "sample-buyer-test-product-1")
        permissions = args.kwargs["overwrites"]
        self.assertFalse(permissions[self.guild.default_role].view_channel)
        self.assertTrue(permissions[self.buyer].send_messages)
        self.assertTrue(permissions[self.guild.get_role(77)].view_channel)

    async def test_authorization(self):
        async def allowed(command):
            try:
                return await command.can_run(self.ctx)
            except discord.ext.commands.CheckFailure:
                return False

        self.ctx.command = None
        self.ctx.author = SimpleNamespace(id=42, roles=[], guild_permissions=discord.Permissions.none())
        self.assertFalse(await allowed(panel_command))
        self.assertFalse(await allowed(done_command))
        self.ctx.author.guild_permissions.administrator = True
        self.assertTrue(await allowed(panel_command))
        self.assertFalse(await allowed(done_command))
        self.ctx.author.roles = [SimpleNamespace(id=77)]
        self.assertTrue(await allowed(done_command))
        self.ctx.author.roles = []
        self.ctx.author.id = 1
        self.assertTrue(await allowed(done_command))
        self.guild.id = 11
        self.assertFalse(await allowed(done_command))
        self.assertFalse(await allowed(panel_command))

    async def test_dm_failure_and_retry(self):
        self.ticket(100)
        forbidden = discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "DM closed")
        self.buyer.send.side_effect = [forbidden, None]
        await done_command.callback(self.ctx)
        first = self.store.ticket(100)
        self.assertEqual((first["locked"], first["posted"], first["dm_sent"]), (1, 1, 0))
        lock = self.channel.set_permissions.await_args.kwargs["overwrite"]
        self.assertFalse(lock.send_messages)
        self.assertFalse(lock.create_public_threads)
        self.assertTrue(lock.view_channel)
        self.assertIn("blocked the DM", self.channel.send.await_args.args[0])
        await asyncio.gather(done_command.callback(self.ctx), done_command.callback(self.ctx))
        self.assertEqual(self.store.ticket(100)["dm_sent"], 1)
        self.assertEqual(self.store.ticket(100)["order_id"], "p1-42-1")
        self.assertEqual(self.buyer.send.await_count, 2)
        self.assertEqual(self.channel.send.await_count, 2)
        self.channel.set_permissions.assert_awaited_once()
        self.assertIn(first["token"], self.buyer.send.await_args.args[0])
