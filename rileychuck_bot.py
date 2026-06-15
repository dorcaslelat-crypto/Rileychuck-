import discord
from discord.ext import commands
from discord.ui import Select, View
import sqlite3
import asyncio
from datetime import datetime

# ========== CONFIG ==========
TOKEN = "YOUR_NEW_BOT_TOKEN_HERE"  # RESET YOUR OLD ONE FIRST
PREFIX = "!"
OWNER_ID = 1363972729266503721
STAFF_ROLE_ID = 1516144879422541904
TICKET_CATEGORY_ID = 1515218779993538760
SALE_LOG_CHANNEL_ID = 1515239155846742076
STOCK_CHANNEL_ID = 1515220498596757555

# ========== DATABASE SETUP ==========
conn = sqlite3.connect('shop.db')
c = conn.cursor()

# Stock table
c.execute("CREATE TABLE IF NOT EXISTS stock (id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT, item_name TEXT, price REAL, credentials TEXT, sold INTEGER DEFAULT 0, supplier_id TEXT)")

# Orders table
c.execute("CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY AUTOINCREMENT, buyer_id TEXT, buyer_name TEXT, item_id INTEGER, item_name TEXT, price REAL, payment_method TEXT, status TEXT DEFAULT pending, created_at TEXT, delivered_at TEXT)")

# Warnings table for automod
c.execute("CREATE TABLE IF NOT EXISTS warnings (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, user_name TEXT, reason TEXT, moderator_id TEXT, timestamp TEXT)")

conn.commit()

# ========== INTENTS & BOT ==========
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix=PREFIX, intents=intents)

# ========== AUTOMOD ==========
BANNED_WORDS = ['nigger', 'faggot', 'retard', 'kys', 'kill yourself']
SPAM_THRESHOLD = 5
SPAM_WINDOW = 5
MESSAGE_LOG = {}

@bot.event
async def on_message(message):
    if message.author.bot:
        return
    
    msg_lower = message.content.lower()
    for word in BANNED_WORDS:
        if word in msg_lower:
            await message.delete()
            await message.channel.send(f"{message.author.mention} Your message was removed for violating server rules.", delete_after=5)
            c.execute("INSERT INTO warnings (user_id, user_name, reason, moderator_id, timestamp) VALUES (?, ?, ?, ?, ?)", (str(message.author.id), message.author.name, f"Banned word: {word}", "AutoMod", datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
            conn.commit()
            return
    
    user_id = str(message.author.id)
    now = datetime.now().timestamp()
    if user_id not in MESSAGE_LOG:
        MESSAGE_LOG[user_id] = []
    MESSAGE_LOG[user_id].append(now)
    MESSAGE_LOG[user_id] = [t for t in MESSAGE_LOG[user_id] if now - t < SPAM_WINDOW]
    if len(MESSAGE_LOG[user_id]) >= SPAM_THRESHOLD:
        await message.channel.send(f"{message.author.mention} Stop spamming!", delete_after=5)
        return
    
    if len(message.mentions) >= 5:
        await message.delete()
        await message.channel.send(f"{message.author.mention} Do not mass mention!", delete_after=5)
        return
    
    if "discord.gg/" in msg_lower or "discord.com/invite/" in msg_lower:
        if not message.author.guild_permissions.manage_messages:
            await message.delete()
            await message.channel.send(f"{message.author.mention} No invite links!", delete_after=5)
            return
    
    await bot.process_commands(message)

# ========== TICKET SYSTEM ==========
class TicketDropdown(Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="Buy Accounts", description="Purchase TikTok, Fortnite, Roblox, Valorant, Discord accounts", emoji="🎮", value="buy_accounts"),
            discord.SelectOption(label="Buy Items", description="Purchase MM2 or ADM items", emoji="🔪", value="buy_items"),
            discord.SelectOption(label="Sell to Us", description="Sell your accounts or items to us", emoji="💰", value="sell_to_us"),
            discord.SelectOption(label="Support", description="General questions or issues", emoji="❓", value="support")
        ]
        super().__init__(placeholder="Select what you need help with...", min_values=1, max_values=1, options=options)
    
    async def callback(self, interaction: discord.Interaction):
        category = interaction.guild.get_channel(TICKET_CATEGORY_ID)
        overwrites = {
            interaction.guild.default_role: discord.PermissionOverwrite(read_messages=False),
            interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
            interaction.guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True)
        }
        staff_role = interaction.guild.get_role(STAFF_ROLE_ID)
        if staff_role:
            overwrites[staff_role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
        channel_name = f"ticket-{interaction.user.name}"
        channel = await category.create_text_channel(channel_name, overwrites=overwrites)
        
        embed = discord.Embed(title='🎫 Ticket Opened', description=f'Category: **{self.values[0].replace("_", " ").title()}**', color=0x5865F2, timestamp=datetime.now())
        embed.add_field(name="Buyer", value=interaction.user.mention, inline=True)
        embed.add_field(name="Status", value="⏳ Awaiting staff", inline=True)
        embed.add_field(name="Payment", value="PayPal / Crypto", inline=False)
        embed.set_footer(text=f"Ticket ID: {channel.id}")
        await channel.send(embed=embed)
        await channel.send(f"{interaction.user.mention} Staff will assist you shortly.\nPlease state what item you want and your preferred payment method.")
        await interaction.response.send_message(f"Ticket created: {channel.mention}", ephemeral=True)

class TicketView(View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketDropdown())

# ========== COMMANDS ==========
@bot.command()
@commands.has_permissions(administrator=True)
async def setup_tickets(ctx):
    embed = discord.Embed(title="🎫 Manual Tickets", description="Need something that is not on the automated shop?\n\n🎮 **Buy Accounts** — Staff-assisted account purchases\n🔪 **Buy Items** — MM2 / ADM item purchases\n💰 **Sell to Us** — Sell your accounts or items\n❓ **Support** — General questions\n\nSelect an option below to open a ticket.", color=0x5865F2)
    embed.set_footer(text="All deals and transactions STRICTLY happen within tickets.")
    await ctx.send(embed=embed, view=TicketView())

@bot.command()
@commands.has_permissions(administrator=True)
async def setup_stock(ctx):
    embed = discord.Embed(title="🛒 CURRENT STOCK", color=0x2ECC71, timestamp=datetime.now())
    categories = ["TikTok", "Fortnite", "Roblox", "Valorant", "MM2", "ADM", "Discord"]
    for cat in categories:
        c.execute("SELECT item_name, price FROM stock WHERE category=? AND sold=0", (cat,))
        items = c.fetchall()
        if items:
            value = "\n".join([f"• {name} — **${price}**" for name, price in items])
        else: value = "*Out of stock*"
        emoji_map = {"TikTok": "📱", "Fortnite": "🎮", "Roblox": "🧱", "Valorant": "🔫", "MM2": "🔪", "ADM": "🐾", "Discord": "💬"}
        emoji = emoji_map.get(cat, "•")
        embed.add_field(name=f"{emoji} {cat.upper()}", value=value, inline=False)
    embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━━", value="🎫 **Open a ticket to purchase**\n💰 **PayPal & Crypto accepted**", inline=False)
    await ctx.send(embed=embed)

@bot.command()
@commands.has_permissions(administrator=True)
async def restock(ctx, category: str, item_name: str, price: float, *, credentials: str):
    c.execute("INSERT INTO stock (category, item_name, price, credentials, supplier_id) VALUES (?, ?, ?, ?, ?)", (category.capitalize(), item_name, price, credentials, str(ctx.author.id)))
    conn.commit()
    embed = discord.Embed(title="📦 Stock Added", description=f"**{item_name}** added to **{category.capitalize()}**", color=0x2ECC71)
    embed.add_field(name="Price", value=f"${price}", inline=True)
    embed.add_field(name="Added by", value=ctx.author.mention, inline=True)
    await ctx.send(embed=embed)

@bot.command()
async def stock(ctx, category: str = None):
    if category:
        c.execute("SELECT item_name, price FROM stock WHERE category=? AND sold=0", (category.capitalize(),))
        items = c.fetchall()
        embed = discord.Embed(title=f"📦 {category.capitalize()} Stock", color=0x3498DB)
        if items:
            for name, price in items:
                embed.add_field(name=name, value=f"${price}", inline=True)
        else: embed.description = "No stock available."
    else:
        c.execute("SELECT category, COUNT(*) FROM stock WHERE sold=0 GROUP BY category")
        counts = c.fetchall()
        embed = discord.Embed(title="📦 Stock Overview", color=0x3498DB)
        for cat, count in counts:
            embed.add_field(name=cat, value=f"{count} items", inline=True)
    await ctx.send(embed=embed)

@bot.command()
@commands.has_permissions(manage_messages=True)
async def deliver(ctx, order_id: int, *, credentials: str = None):
    c.execute("SELECT * FROM orders WHERE id=?", (order_id,))
    order = c.fetchone()
    if not order:
        await ctx.send("Order not found.")
        return
    c.execute("UPDATE orders SET status=delivered, delivered_at=? WHERE id=?", (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), order_id))
    c.execute("UPDATE stock SET sold=1 WHERE id=?", (order[3],))
    conn.commit()
    log_channel = bot.get_channel(SALE_LOG_CHANNEL_ID)
    if log_channel:
        embed = discord.Embed(title="💰 Sale Completed", color=0x2ECC71, timestamp=datetime.now())
        embed.add_field(name="Item", value=order[4], inline=False)
        embed.add_field(name="Sale Price", value=f"${order[5]:.2f} USD", inline=True)
        embed.add_field(name="Buyer", value=f"||{order[2]}||", inline=True)
        embed.add_field(name="Paid With", value=order[6], inline=True)
        embed.add_field(name="Sold At", value=datetime.now().strftime("%B %d, %Y at %I:%M %p"), inline=False)
        embed.set_footer(text="Sold via Rileychuck Shop")
        await log_channel.send(embed=embed)
    buyer = ctx.guild.get_member(int(order[1]))
    if buyer and credentials:
        try:
            await buyer.send(f"Your purchase: **{order[4]}**\n\n{credentials}\n\nThanks for buying!")
            await ctx.send(f"✅ Delivered to {buyer.mention}")
        except:
            await ctx.send("Could not DM buyer. Posting in channel.")
            await ctx.send(f"**Delivery for {buyer.mention}:**\n{credentials}")
    else:
        await ctx.send("✅ Order marked as delivered.")

@bot.command()
@commands.has_permissions(manage_messages=True)
async def close(ctx):
    if "ticket-" in ctx.channel.name:
        await ctx.send("🔒 Closing ticket in 5 seconds...")
        await asyncio.sleep(5)
        await ctx.channel.delete()
    else:
        await ctx.send("This is not a ticket channel.")

# ========== MODERATION COMMANDS ==========
@bot.command()
@commands.has_permissions(kick_members=True)
async def warn(ctx, member: discord.Member, *, reason: str):
    c.execute("INSERT INTO warnings (user_id, user_name, reason, moderator_id, timestamp) VALUES (?, ?, ?, ?, ?)", (str(member.id), member.name, reason, str(ctx.author.id), datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    conn.commit()
    c.execute("SELECT COUNT(*) FROM warnings WHERE user_id=?", (str(member.id),))
    warn_count = c.fetchone()[0]
    embed = discord.Embed(title="⚠️ Warning Issued", color=0xE74C3C)
    embed.add_field(name="User", value=member.mention, inline=True)
    embed.add_field(name="Reason", value=reason, inline=False)
    embed.add_field(name="Total Warnings", value=str(warn_count), inline=True)
    embed.add_field(name="Moderator", value=ctx.author.mention, inline=True)
    await ctx.send(embed=embed)
    if warn_count >= 3:
        await member.kick(reason="3 warnings reached")
        await ctx.send(f"{member.mention} was kicked for reaching 3 warnings.")

@bot.command()
@commands.has_permissions(ban_members=True)
async def ban(ctx, member: discord.Member, *, reason: str = "No reason provided"):
    await member.ban(reason=reason)
    embed = discord.Embed(title="🔨 User Banned", description=f"{member.mention} has been banned.", color=0xE74C3C)
    embed.add_field(name="Reason", value=reason, inline=False)
    embed.add_field(name="Moderator", value=ctx.author.mention, inline=True)
    await ctx.send(embed=embed)

@bot.command()
@commands.has_permissions(kick_members=True)
async def kick(ctx, member: discord.Member, *, reason: str = "No reason provided"):
    await member.kick(reason=reason)
    embed = discord.Embed(title="👢 User Kicked", description=f"{member.mention} has been kicked.", color=0xE67E22)
    embed.add_field(name="Reason", value=reason, inline=False)
    embed.add_field(name="Moderator", value=ctx.author.mention, inline=True)
    await ctx.send(embed=embed)

@bot.command()
@commands.has_permissions(manage_messages=True)
async def purge(ctx, amount: int):
    await ctx.channel.purge(limit=amount + 1)
    msg = await ctx.send(f"🗑️ Deleted {amount} messages.")
    await asyncio.sleep(3)
    await msg.delete()

@bot.command()
@commands.has_permissions(manage_messages=True)
async def slowmode(ctx, seconds: int):
    await ctx.channel.edit(slowmode_delay=seconds)
    if seconds == 0:
        await ctx.send("Slowmode disabled.")
    else:
        await ctx.send(f"⏱️ Slowmode set to {seconds} seconds.")

@bot.command()
async def warnings(ctx, member: discord.Member = None):
    if not member:
        member = ctx.author
    c.execute("SELECT reason, timestamp, moderator_id FROM warnings WHERE user_id=?", (str(member.id),))
    warns = c.fetchall()
    embed = discord.Embed(title=f"⚠️ Warnings for {member.name}", color=0xE74C3C)
    if warns:
        for i, (reason, timestamp, mod_id) in enumerate(warns, 1):
            mod = ctx.guild.get_member(int(mod_id))
            mod_name = mod.mention if mod else "AutoMod"
            embed.add_field(name=f"Warning #{i} — {timestamp}", value=f"Reason: {reason}\nBy: {mod_name}", inline=False)
    else:
        embed.description = "No warnings found."
    await ctx.send(embed=embed)

# ========== ON READY ==========
@bot.event
async def on_ready():
    print(f"✅ Bot logged in as {bot.user}")
    print(f"Bot ID: {bot.user.id}")
    print("------")
    await bot.change_presence(activity=discord.Activity(type=discord.ActivityType.watching, name='for tickets | !help'))

# ========== ERROR HANDLING ==========
@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ You do not have permission to use this command.")
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(f"❌ Missing argument. Usage: `{PREFIX}{ctx.command.name} {ctx.command.signature}`")
    elif isinstance(error, commands.CommandNotFound):
        pass
    else:
        await ctx.send(f"❌ Error: {str(error)}")

# ========== RUN ==========
if __name__ == "__main__":
    bot.run(TOKEN)