import discord
from discord.ext import commands
from discord.ui import Button, View, Select
from datetime import date
import asyncio, json, os, re

# ── Config ────────────────────────────────────────────────────────
TOKEN        = os.environ.get("TOKEN", "TWOJ_TOKEN_TUTAJ")
OWNERS       = {"._kef1r_.", "an0rw"}
CREATED_DATE = date.today().strftime("%d.%m.%Y")
TICKET_CATEGORY_NAME = "🎫 Zamówienia"   # kategoria na tickety
KOSZYK_CHANNEL_NAME  = "🛒koszyk"        # kanał koszyka

C_GRAY  = 0x2B2D31
C_GREEN = 0x57F287
C_RED   = 0xED4245
C_GOLD  = 0xFFD700
C_BLUE  = 0x5865F2

DATA_FILE = "vapes.json"

# ── Emotki dla smaków ─────────────────────────────────────────────
SMAK_EMOJI = {
    "mango":      "🥭", "truskawka": "🍓", "melon":    "🍈",
    "arbuz":      "🍉", "ananas":    "🍍", "banan":    "🍌",
    "winogrono":  "🍇", "jabłko":   "🍎", "cytryna":  "🍋",
    "brzoskwinia":"🍑", "malina":    "🍒", "kokos":    "🥥",
    "mięta":      "🌿", "mint":      "🌿", "ice":      "🧊",
    "kiwi":       "🥝", "pomarańcz":"🍊", "cherry":   "🍒",
    "peach":      "🍑", "watermelon":"🍉", "grape":    "🍇",
    "lemon":      "🍋", "strawberry":"🍓", "apple":    "🍎",
    "blueberry":  "🫐", "jagoda":    "🫐", "borówka":  "🫐",
    "cola":       "🥤", "energy":    "⚡", "guma":     "🍬",
    "bubble":     "🫧", "passion":   "🌺", "tropical": "🌴",
    "wata":       "🍭", "lód":       "🧊", "cool":     "🧊",
}

def smak_emoji(smak: str) -> str:
    s = smak.lower()
    for key, emoji in SMAK_EMOJI.items():
        if key in s:
            return emoji
    return "🍬"


def load_vapes():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_vapes(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

vapes = load_vapes()
_next_id = max((int(k) for k in vapes.keys()), default=0) + 1

def next_id():
    global _next_id
    nid = str(_next_id)
    _next_id += 1
    return nid

# Koszyki użytkowników: {user_id: [{vid, nazwa, smak, cena}]}
carts: dict[int, list] = {}

# ── Setup ─────────────────────────────────────────────────────────
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

def is_owner(ctx):
    return ctx.author.name in OWNERS or str(ctx.author) in OWNERS

def E(desc="", color=C_GRAY):
    e = discord.Embed(description=desc, color=color)
    e.set_footer(text=f"1razówkowicze  ·  {CREATED_DATE}")
    return e

def stan_info(stan):
    s = stan.lower()
    if "brak" in s or "niedostępn" in s:
        return 0xED4245, "🔴  BRAK"
    if "mało" in s or "ostatni" in s:
        return 0xFEE75C, "🟡  MAŁO"
    return 0x57F287, "🟢  DOSTĘPNY"

def make_embed(vid, v, page=0, total=1):
    color, badge = stan_info(v.get("stan", ""))
    smaki = v.get("smaki", [])
    cena  = v.get("cena", "—")
    smaki_str = "\n".join(f"{smak_emoji(s)}  {s}" for s in smaki) if smaki else "—"
    e = discord.Embed(color=color)
    e.set_author(name=f"1razówkowicze  ·  Produkt {page}/{total}")
    e.title = v["nazwa"].upper().strip()
    if v.get("opis"):
        e.description = f"*{v['opis']}*\n\u200b"
    e.add_field(name="🍬  SMAKI", value=smaki_str, inline=False)
    e.add_field(name="\u200b", value="\u200b", inline=False)
    e.add_field(name="📦  DOSTĘPNOŚĆ", value=f"**{badge}**", inline=True)
    e.add_field(name="💰  CENA",       value=f"**{cena}**",  inline=True)
    e.add_field(name="🆔  ID",         value=f"**#{vid}**",  inline=True)
    if v.get("obraz", "").startswith("http"):
        e.set_image(url=v["obraz"])
    e.set_footer(text=f"1razówkowicze  ·  !smaki {v['nazwa']} żeby zamówić")
    return e

# ── Panel Views ───────────────────────────────────────────────────
class PanelView(View):
    def __init__(self, items, page=0):
        super().__init__(timeout=180)
        self.items = items
        self.page  = page
        self._refresh()

    def _refresh(self):
        self.clear_items()
        if self.page > 0:
            b = Button(label="◀  POPRZEDNI", style=discord.ButtonStyle.blurple)
            b.callback = self.prev
            self.add_item(b)
        if self.page < len(self.items) - 1:
            b = Button(label="NASTĘPNY  ▶", style=discord.ButtonStyle.blurple)
            b.callback = self.nxt
            self.add_item(b)

    def current(self):
        vid, v = self.items[self.page]
        return make_embed(vid, v, self.page + 1, len(self.items))

    async def prev(self, i):
        self.page -= 1; self._refresh()
        await i.response.edit_message(embed=self.current(), view=self)

    async def nxt(self, i):
        self.page += 1; self._refresh()
        await i.response.edit_message(embed=self.current(), view=self)


# ── Smaki View z koszykiem ────────────────────────────────────────
class SmakiView(View):
    def __init__(self, vid, vape):
        super().__init__(timeout=120)
        self.vid   = vid
        self.vape  = vape
        self.selected: list[str] = []
        smaki = vape.get("smaki", [])

        if smaki:
            # Select z możliwością wielokrotnego wyboru (max 25)
            opts = [
                discord.SelectOption(
                    label=s[:100],
                    value=s[:100],
                    emoji=smak_emoji(s)
                )
                for s in smaki[:25]
            ]
            sel = Select(
                placeholder="🍬 Wybierz smak(i)...",
                options=opts,
                min_values=1,
                max_values=min(len(smaki), 5),
                custom_id=f"sel_{vid}"
            )
            sel.callback = self._select
            self.add_item(sel)

        # Przycisk "Dodaj do koszyka"
        add_btn = Button(label="🛒  Dodaj do koszyka", style=discord.ButtonStyle.green, custom_id=f"add_{vid}")
        add_btn.callback = self._add_to_cart
        self.add_item(add_btn)

    async def _select(self, inter: discord.Interaction):
        self.selected = inter.data["values"]
        await inter.response.send_message(
            f"✅ Wybrano: **{', '.join(self.selected)}**\nKliknij **Dodaj do koszyka** żeby kontynuować.",
            ephemeral=True
        )

    async def _add_to_cart(self, inter: discord.Interaction):
        if not self.selected:
            await inter.response.send_message("❗ Najpierw wybierz smak z listy!", ephemeral=True)
            return

        uid = inter.user.id
        if uid not in carts:
            carts[uid] = []

        cena = self.vape.get("cena", "—")
        for smak in self.selected:
            carts[uid].append({
                "vid":   self.vid,
                "nazwa": self.vape["nazwa"],
                "smak":  smak,
                "cena":  cena
            })

        items_str = "\n".join(f"• **{self.vape['nazwa']}** — {smak_emoji(s)} {s}" for s in self.selected)

        e = discord.Embed(
            title="🛒  Dodano do koszyka!",
            description=f"{items_str}\n\nKliknij **🎫 Zamów** na panelu żeby złożyć zamówienie.",
            color=C_GREEN
        )
        e.set_footer(text="1razówkowicze")
        await inter.response.send_message(embed=e, ephemeral=True)
        self.selected = []

# ── Koszyk View z zakupem ─────────────────────────────────────────
class KoszykPanelView(View):
    """Stały panel na kanale - każdy widzi, każdy może kliknąć dla siebie."""
    def __init__(self):
        super().__init__(timeout=None)  # nie wygasa

    @discord.ui.button(label="🛒  Pokaż mój koszyk", style=discord.ButtonStyle.blurple, custom_id="show_cart")
    async def show_cart(self, inter: discord.Interaction, button: Button):
        uid  = inter.user.id
        cart = carts.get(uid, [])
        if not cart:
            await inter.response.send_message(
                embed=E("🛒 Twój koszyk jest **pusty**!\nDodaj produkty przez `!smaki <nazwa>`.", C_GRAY),
                ephemeral=True
            )
            return
        items_str = "\n".join(
            f"{smak_emoji(i['smak'])}  **{i['nazwa']}** — {i['smak']}  |  💰 {i['cena']}"
            for i in cart
        )
        e = discord.Embed(
            title="🛒  TWÓJ KOSZYK",
            description=f"{items_str}\n\n**Łącznie:** {len(cart)} szt.",
            color=C_BLUE
        )
        e.set_footer(text="1razówkowicze  ·  Kliknij 'Zamów' żeby złożyć zamówienie")
        # Daj przycisk do zamówienia tylko tej osobie
        await inter.response.send_message(embed=e, view=ZamowView(uid), ephemeral=True)

    @discord.ui.button(label="🎫  Zamów", style=discord.ButtonStyle.green, custom_id="order_btn")
    async def order_btn(self, inter: discord.Interaction, button: Button):
        uid  = inter.user.id
        cart = carts.get(uid, [])
        if not cart:
            await inter.response.send_message(
                embed=E("❗ Twój koszyk jest pusty! Dodaj produkty przez `!smaki <nazwa>`.", C_RED),
                ephemeral=True
            )
            return
        await _open_ticket(inter, uid)


class ZamowView(View):
    """Prywatny widok z przyciskiem zamówienia."""
    def __init__(self, user_id: int):
        super().__init__(timeout=60)
        self.user_id = user_id

    @discord.ui.button(label="🎫  Złóż zamówienie", style=discord.ButtonStyle.green)
    async def order(self, inter: discord.Interaction, button: Button):
        if inter.user.id != self.user_id:
            await inter.response.send_message("❗ To nie twój koszyk!", ephemeral=True)
            return
        await _open_ticket(inter, self.user_id)

    @discord.ui.button(label="🗑️  Wyczyść koszyk", style=discord.ButtonStyle.red)
    async def clear(self, inter: discord.Interaction, button: Button):
        if inter.user.id != self.user_id:
            await inter.response.send_message("❗ To nie twój koszyk!", ephemeral=True)
            return
        carts[self.user_id] = []
        await inter.response.edit_message(embed=E("🗑️  Koszyk wyczyszczony.", C_RED), view=None)


async def _open_ticket(inter: discord.Interaction, user_id: int):
    """Otwiera ticket zamówienia."""
    cart   = carts.get(user_id, [])
    guild  = inter.guild
    member = inter.user

    category = discord.utils.get(guild.categories, name=TICKET_CATEGORY_NAME)
    if not category:
        try:
            category = await guild.create_category(TICKET_CATEGORY_NAME)
        except Exception:
            await inter.response.send_message("❗ Nie mogę stworzyć kategorii. Sprawdź uprawnienia bota.", ephemeral=True)
            return

    ticket_name = f"zamowienie-{member.name}"
    existing = discord.utils.get(guild.text_channels, name=ticket_name)
    if existing:
        await inter.response.send_message(
            f"❗ Masz już otwarty ticket: {existing.mention}", ephemeral=True
        )
        return

    overwrites = {
        guild.default_role: discord.PermissionOverwrite(read_messages=False),
        member: discord.PermissionOverwrite(read_messages=True, send_messages=True),
        guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True),
    }
    for m in guild.members:
        if m.name in OWNERS:
            overwrites[m] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

    try:
        ticket_ch = await guild.create_text_channel(
            ticket_name, category=category, overwrites=overwrites,
            topic=f"Zamówienie od {member}"
        )
    except Exception as e:
        await inter.response.send_message(f"❗ Błąd: {e}", ephemeral=True)
        return

    cart_copy = list(cart)
    carts[user_id] = []

    items_str = "\n".join(
        f"{smak_emoji(i['smak'])}  **{i['nazwa']}** — {i['smak']}  |  💰 {i['cena']}"
        for i in cart_copy
    )

    e = discord.Embed(
        title="🎫  NOWE ZAMÓWIENIE",
        description=(
            f"Hej {member.mention}! Twój ticket jest gotowy.\n\n"
            f"**Twój koszyk:**\n{items_str}\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "Aby dokończyć zamówienie podaj:\n\n"
            "**1.** 📦 Forma dostawy:\n"
            "   `InPost Paczkomat` — 15 zł\n"
            "   `InPost Kurier`\n"
            "   `DPD`\n"
            "   `DHL`\n"
            "   `Orlen Paczka`\n"
            "   `Za pobraniem` — ok. 20 zł\n\n"
            "**2.** 📍 Numer paczkomatu lub adres dostawy\n"
            "**3.** 📧 Adres e-mail\n"
            "**4.** 📱 Numer telefonu\n"
            "**5.** 💳 Metoda płatności:\n"
            "   `KOD BLIK`\n"
            "   `Paysafecard`\n"
            "   `Gotówką za pobraniem`\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "Właściciel odezwie się wkrótce! 🙏"
        ),
        color=C_GOLD
    )
    e.set_footer(text=f"1razówkowicze  ·  {CREATED_DATE}")
    await ticket_ch.send(content=f"{member.mention}", embed=e, view=CloseTicketView())
    await inter.response.send_message(
        embed=E(f"✅ Ticket otwarty: {ticket_ch.mention}\nWpisz tam swoje dane!", C_GREEN),
        ephemeral=True
    )


class CloseTicketView(View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🔒  Zamknij ticket", style=discord.ButtonStyle.red, custom_id="close_ticket")
    async def close(self, inter: discord.Interaction, button: Button):
        await inter.response.send_message("🔒 Zamykam za 5 sekund...")
        await asyncio.sleep(5)
        await inter.channel.delete()

# ── Events ────────────────────────────────────────────────────────
@bot.event
async def on_ready():
    print(f"[VapeBot] OK: {bot.user}")
    await bot.change_presence(activity=discord.Game(name="🛒 Sklep | !panel"))
    # Rejestruj persistent views żeby działały po restarcie
    bot.add_view(KoszykPanelView())
    bot.add_view(CloseTicketView())
    print("[VapeBot] Persistent views zarejestrowane.")


# ── Komendy ───────────────────────────────────────────────────────
@bot.command(name="panel")
async def panel(ctx):
    items = list(vapes.items())
    if not items:
        await ctx.send(embed=E("📭 Brak produktów w ofercie.")); return
    view = PanelView(items)
    await ctx.send(embed=view.current(), view=view)


@bot.command(name="smaki")
async def smaki_cmd(ctx, *, nazwa=None):
    if not nazwa:
        await ctx.send(embed=E("Użycie: `!smaki <nazwa produktu>`", C_GRAY)); return
    found_id, found = None, None
    for vid, v in vapes.items():
        if nazwa.lower() in v["nazwa"].lower():
            found_id, found = vid, v; break
    if not found:
        await ctx.send(embed=E(f"❌ Nie znaleziono: **{nazwa}**\nUżyj `!lista` żeby zobaczyć produkty.", C_RED)); return

    dostepny = "brak" not in found.get("stan","").lower()
    e = make_embed(found_id, found)
    e.set_footer(text="1razówkowicze  ·  Wybierz smak i dodaj do koszyka 🛒")

    if dostepny and found.get("smaki"):
        await ctx.send(embed=e, view=SmakiView(found_id, found))
    else:
        e2 = make_embed(found_id, found)
        e2.add_field(name="⚠️", value="Produkt niedostępny.", inline=False)
        await ctx.send(embed=e2)


@bot.command(name="koszyk")
async def koszyk(ctx):
    if not is_owner(ctx):
        await ctx.send(embed=E("✖  Brak uprawnień.", C_RED)); return
    e = discord.Embed(
        title="🛒  PANEL ZAMÓWIEŃ",
        description=(
            "Dodaj produkty do koszyka przez `!smaki <nazwa>`.\n\n"
            "**🛒 Pokaż koszyk** — sprawdź co masz w koszyku\n"
            "**🎫 Zamów** — złóż zamówienie i otwórz ticket"
        ),
        color=C_BLUE
    )
    e.set_footer(text="1razówkowicze  ·  Każdy widzi swój własny koszyk")
    await ctx.send(embed=e, view=KoszykPanelView())


@bot.command(name="dodaj")
async def dodaj(ctx, *, args=None):
    if not is_owner(ctx):
        await ctx.send(embed=E("✖  Brak uprawnień.", C_RED)); return
    if not args:
        await ctx.send(embed=E(
            "**Format:**\n```\n!dodaj - nazwa - opis - smak1, smak2 - stan - cena\n```\n"
            "Dołącz zdjęcie jako załącznik.\n\n"
            "**Przykład:**\n```\n!dodaj - Enoys P36000 - Super jednorazówka - Mango, Truskawka, Ananas Ice - Dostępny - 25zł\n```",
            C_GOLD
        ))
        return

    parts = [p.strip() for p in args.split(" - ") if p.strip()]
    if len(parts) < 4:
        await ctx.send(embed=E("❗ Min: `nazwa - opis - smaki - stan`", C_RED)); return

    data = {
        "nazwa": parts[0],
        "opis":  parts[1],
        "smaki": [s.strip() for s in parts[2].split(",") if s.strip()],
        "stan":  parts[3],
        "cena":  parts[4] if len(parts) >= 5 else "—",
        "obraz": ctx.message.attachments[0].url if ctx.message.attachments else ""
    }
    vid = next_id()
    vapes[vid] = data
    save_vapes(vapes)
    e = make_embed(vid, data)
    e.set_author(name="1razówkowicze  ·  ✅ Nowy produkt dodany!")
    await ctx.send(embed=e)


@bot.command(name="usun")
async def usun(ctx, vid=None):
    if not is_owner(ctx): await ctx.send(embed=E("✖  Brak uprawnień.", C_RED)); return
    if not vid or vid not in vapes: await ctx.send(embed=E(f"❗ Brak ID `{vid}`", C_RED)); return
    nazwa = vapes[vid]["nazwa"]
    del vapes[vid]; save_vapes(vapes)
    await ctx.send(embed=E(f"🗑️  Usunięto **{nazwa}** (`#{vid}`)", C_RED))


@bot.command(name="edytuj")
async def edytuj(ctx, vid=None, pole=None, *, wartosc=None):
    if not is_owner(ctx): await ctx.send(embed=E("✖  Brak uprawnień.", C_RED)); return
    if not vid or vid not in vapes: await ctx.send(embed=E("❗ `!edytuj <ID> <pole> <wartość>`")); return
    if pole not in ("nazwa","opis","stan","cena","obraz","smaki"): await ctx.send(embed=E("❗ Pola: `nazwa opis stan cena obraz smaki`")); return
    if not wartosc: await ctx.send(embed=E("❗ Podaj wartość.")); return
    vapes[vid][pole] = [s.strip() for s in wartosc.splitlines() if s.strip()] if pole == "smaki" else wartosc.strip()
    save_vapes(vapes)
    await ctx.send(embed=E(f"✅  Zaktualizowano `{pole}` w **{vapes[vid]['nazwa']}**", C_GREEN))


@bot.command(name="lista")
async def lista(ctx):
    if not vapes: await ctx.send(embed=E("📭 Brak produktów.")); return
    e = discord.Embed(title="🛒  OFERTA", color=0x2B2D31)
    e.set_author(name="1razówkowicze")
    lines = []
    for vid, v in vapes.items():
        _, badge = stan_info(v.get("stan",""))
        em = badge.split()[0]
        lines.append(f"{em}  **{v['nazwa']}**  ·  💰 {v.get('cena','—')}  ·  `#{vid}`")
    e.description = "\n".join(lines)
    e.set_footer(text="!panel — szczegóły  ·  !smaki <nazwa> — zamów")
    await ctx.send(embed=e)


@bot.command(name="help")
async def help_cmd(ctx):
    e = discord.Embed(title="1razówkowicze  ·  Komendy", color=C_GOLD)
    e.add_field(name="🛒  Dla kupujących", value=(
        "`!panel` — Przeglądaj wszystkie produkty\n"
        "`!lista` — Skrócona lista produktów ze stanem\n"
        "`!smaki <nazwa>` — Wybierz smaki i dodaj do koszyka"
    ), inline=False)
    if is_owner(ctx):
        e.add_field(name="⚙️  Owner", value=(
            "`!koszyk` — Wyślij panel zamówień na kanał\n"
            "`!dodaj` — Pokaż format dodawania produktu\n"
            "`!dodaj - nazwa - opis - smaki - stan - cena` + załącz zdjęcie\n"
            "`!usun <ID>` — Usuń produkt po ID\n"
            "`!edytuj <ID> <pole> <wartość>` — Edytuj pole produktu\n"
            "   Pola: `nazwa` `opis` `stan` `cena` `obraz` `smaki`"
        ), inline=False)
    e.set_footer(text=f"1razówkowicze  ·  {CREATED_DATE}")
    await ctx.send(embed=e)


@bot.command(name="faq")
async def faq(ctx):
    if not is_owner(ctx):
        await ctx.send(embed=E("✖  Brak uprawnień.", C_RED)); return

    e = discord.Embed(title="❓  FAQ – Najczęściej zadawane pytania", color=C_GOLD)

    e.add_field(name="🚚  Dostawa", value=(
        "📦 Czas realizacji: zazwyczaj **2–3 dni robocze**\n"
        "🌍 Wysyłka możliwa również **za granicę**\n\n"
        "➡️ Dostępne formy wysyłki:\n"
        "▫️ InPost Paczkomat – **15 zł**\n"
        "▫️ InPost Kurier\n"
        "▫️ DPD\n"
        "▫️ DHL\n"
        "▫️ Orlen Paczka\n"
        "▫️ Przesyłka za pobraniem – **ok. 20 zł**\n\n"
        "⚠️ Vinted jest obecnie **tymczasowo niedostępne**."
    ), inline=False)

    e.add_field(name="👤  Zamówienia i bezpieczeństwo", value=(
        "⚠️ Wszystkie zamówienia składamy **TYLKO** u <@1029041322088218736>\n"
        "💬 Jeśli masz jakiekolwiek pytania przed zakupem, śmiało pisz na **PRIV**."
    ), inline=False)

    e.add_field(name="📦  Hurt / większe ilości", value=(
        "💬 W sprawie hurtu pisz na **PRIV** do <@1029041322088218736>\n"
        "🔥 Od **4 sztuk** zaczyna się mini hurt (stałe zniżki)\n"
        "📈 Przy większych ilościach ceny ustalane są indywidualnie – wszystko jest do dogadania."
    ), inline=False)

    e.add_field(name="💳  Metody płatności", value=(
        "✔️ KOD BLIK\n"
        "✔️ Paysafecard\n"
        "✔️ Gotówką za pobraniem\n\n"
        "💡 Przy płatności **BLIK** lub **Paysafecard**:\n"
        "➡️ Płatność z góry, następnie wysyłka\n"
        "📦 Możliwość wysyłki na paczkomat, punkt odbioru lub pod wskazany adres"
    ), inline=False)

    e.add_field(name="🛠️  Gwarancja / wymiana", value=(
        "⚠️ Zdarzają się wadliwe sztuki (bardzo rzadko, ale może się zdarzyć).\n"
        "✔️ Jeśli produkt nie działa:\n"
        "📸 Wyślij **film lub zdjęcie** pokazujące problem\n"
        "✅ Po zweryfikowaniu zgłoszenia otrzymasz **wymianę produktu**\n"
        "🔁 Każda sytuacja rozpatrywana jest indywidualnie – zależy nam na uczciwym rozwiązaniu problemu."
    ), inline=False)

    e.add_field(name="📩  Masz inne pytania?", value=(
        "Śmiało pisz na **PRIV** do <@1029041322088218736> 🤝🔥💨\n"
        "Pomoc w wyborze smaków, sprzętu, większych zamówień i wszystkich innych kwestiach związanych z ofertą."
    ), inline=False)

    e.set_footer(text=f"1razówkowicze  ·  {CREATED_DATE}")
    await ctx.send(embed=e)


@bot.event
async def on_command_error(ctx, error):
    if not isinstance(error, commands.CommandNotFound):
        print(f"[Error] {error}")


bot.run(TOKEN)
