import random
from datetime import datetime

import flet as ft

try:
    import flet.canvas as cv
except Exception:      # versi Flet tanpa canvas
    cv = None

from weather import CITIES, DEFAULT_CITY

# =====================================================================
# 1. COLORS, SIZES, WEATHER TABLES
# =====================================================================
INK = "#0B1318"
TEXT = "#FFFFFF"
MUTED = "#D5E0E8"
LABEL = "#C4D2DE"
ACCENT_TEXT = "#CFEFFC"
CARD_BG = "#12FFFFFF"       # white 7%
CARD_BORDER = "#1AFFFFFF"   # white 10%
LOGO_U = "#FFFFFF"
LOGO_LOCK = "#CFEFFC"
LOGO_ARC = "#CFEFFC"

ICE = "#CFEFFC"
ICE_DEEP = "#5BB3E0"
AMBER = "#F5B041"
GREEN = "#3DDC84"
RED = "#FF5A5F"
YELLOW = "#F4D35E"
MINT = "#CFF7DE"
MINT_DEEP = "#3DDC84"

NAV_MUTED = "#8FA3AE"       # bottom nav colour (does not change with weather)
BUTTON_BG = "#174A70"
BUTTON_TEXT = "#FFFFFF"

PAD = 20
GAP_S, GAP_M = 8, 16
RADIUS_CARD = 20

BOLD = ft.FontWeight.BOLD
SEMI = ft.FontWeight.W_600
THIN = ft.FontWeight.W_200
HEAVY = ft.FontWeight.W_900

CENTER = ft.Alignment(0, 0)
TOP = ft.Alignment(0, -1)
BOTTOM = ft.Alignment(0, 1)

SKY = {
    "sunny":        ["#58B6F5", "#D6EEFF"],
    "cloudy":       ["#3E4F61", "#71859A"],
    "dark_cloud":   ["#1F252B", "#3C444C"],
    "rain":         ["#1F3347", "#4F6A82"],
    "thunderstorm": ["#0B1318", "#1B2A33"],
}
CONDITIONS = list(SKY.keys())

WEATHER_TEXT = {
    "sunny":        ("Sunny", "Clear skies today"),
    "cloudy":       ("Cloudy", "Dry for now"),
    "dark_cloud":   ("Overcast", "Rain could arrive soon"),
    "rain":         ("Rain", "Take your umbrella"),
    "thunderstorm": ("Thunderstorm", "Severe weather in your area"),
}

CONDITION_ICON = {
    "sunny": ft.Icons.WB_SUNNY,
    "cloudy": ft.Icons.CLOUD_QUEUE,
    "dark_cloud": ft.Icons.CLOUD,
    "rain": ft.Icons.WATER_DROP,
    "thunderstorm": ft.Icons.BOLT,
}


def update_text_palette(condition):
    """Dark text on the bright sunny sky, light text on every other sky."""
    global TEXT, MUTED, LABEL, ACCENT_TEXT, CARD_BG, CARD_BORDER, LOGO_U, LOGO_LOCK, LOGO_ARC

    if condition == "sunny":
        TEXT = "#102A43"
        MUTED = "#334E68"
        LABEL = "#243B53"
        ACCENT_TEXT = "#0F4C81"
        CARD_BG = "#73FFFFFF"       # white 45%: cards stand out on the bright sky
        CARD_BORDER = "#B3FFFFFF"
        LOGO_U = "#0B3A5E"
        LOGO_LOCK = "#1B6FE0"
        LOGO_ARC = "#1B6FE0"
    else:
        TEXT = "#FFFFFF"
        MUTED = "#D5E0E8"
        LABEL = "#C4D2DE"
        ACCENT_TEXT = "#CFEFFC"
        CARD_BG = "#12FFFFFF"
        CARD_BORDER = "#1AFFFFFF"
        LOGO_U = "#FFFFFF"
        LOGO_LOCK = "#CFEFFC"
        LOGO_ARC = "#CFEFFC"


# =====================================================================
# 2. HELPERS
# =====================================================================
def battery_status(percent):
    if percent == 0:
        return "Change your battery", RED
    elif percent <= 20:
        return "Replace the battery soon", AMBER
    elif percent <= 40:
        return "Battery is getting low", YELLOW
    else:
        return "Battery is healthy", GREEN


def gap(height):
    return ft.Container(height=height)


def with_gaps(items, height=GAP_M):
    out = []
    for item in items:
        if item is None:
            continue
        if out:
            out.append(gap(height))
        out.append(item)
    return out


def small_label(text, color=None):
    if color is None:
        color = LABEL
    return ft.Text(text.upper(), size=10, weight=BOLD, color=color)


def tint(hex_color, opacity):
    """'#RRGGBB' + opacity (0-1) -> '#AARRGGBB' (Flet puts alpha first)."""
    return f"#{round(opacity * 255):02X}{hex_color.lstrip('#')}"


def border(color, width=1):
    side = ft.BorderSide(width, color)
    return ft.Border(top=side, right=side, bottom=side, left=side)


def card(content, on_click=None, bg=None, outline=None, radius=RADIUS_CARD, h=16, v=14):
    return ft.Container(
        content=content,
        padding=ft.Padding(left=h, top=v, right=h, bottom=v),
        bgcolor=bg or CARD_BG,
        border=border(outline or CARD_BORDER),
        border_radius=radius,
        on_click=on_click,
    )


def icon_box(icon, color, bg, size=40):
    return ft.Container(
        width=size, height=size, border_radius=12, bgcolor=bg, alignment=CENTER,
        content=ft.Icon(icon, color=color, size=20),
    )


# =====================================================================
# 3. LOGO  ("U-Lock" with an umbrella arc above it)
# =====================================================================
LOGO_SERIF = "Georgia"   # font serif untuk kata "Lock" (lihat catatan font di bawah)


def umbrella_arc(width=40, color=None):
    """Lengkung payung: bulan sabit tebal di tengah, runcing di ujung,
    dengan ujung payung kecil di tengah bawah."""
    color = color or LOGO_ARC
    if cv is None:
        return ft.Icon(ft.Icons.UMBRELLA, color=color, size=width * 0.6)
    h = width * 0.38
    tip = h * 0.30
    return cv.Canvas(
        width=width,
        height=h + tip,
        shapes=[
            # kanopi (bulan sabit)
            cv.Path(
                elements=[
                    cv.Path.MoveTo(x=0, y=h),
                    cv.Path.QuadraticTo(cp1x=width / 2, cp1y=-h * 0.9, x=width, y=h),
                    cv.Path.QuadraticTo(cp1x=width / 2, cp1y=0, x=0, y=h),
                    cv.Path.Close(),
                ],
                paint=ft.Paint(color=color, style=ft.PaintingStyle.FILL),
            ),
            # ujung payung (segitiga kecil di tengah bawah)
            cv.Path(
                elements=[
                    cv.Path.MoveTo(x=width / 2 - width * 0.05, y=h * 0.45),
                    cv.Path.LineTo(x=width / 2, y=h * 0.5 + tip),
                    cv.Path.LineTo(x=width / 2 + width * 0.05, y=h * 0.45),
                    cv.Path.Close(),
                ],
                paint=ft.Paint(color=color, style=ft.PaintingStyle.FILL),
            ),
        ],
    )


def ulock_logo(size=28):
    """Logo U-Lock: lengkung payung di atas, 'U-' putih tebal miring,
    'Lock' biru muda serif miring."""
    return ft.Column(
        [
            ft.Container(
                umbrella_arc(width=size * 1.55),
                padding=ft.Padding(left=size * 0.05, top=0, right=0, bottom=0),
            ),
            ft.Text(
                spans=[
                    ft.TextSpan(
                        "U-",
                        style=ft.TextStyle(size=size, weight=HEAVY, italic=True, color=LOGO_U),
                    ),
                    ft.TextSpan(
                        "Lock",
                        style=ft.TextStyle(
                            size=size * 1.05, weight=SEMI, italic=True,
                            color=LOGO_LOCK, font_family=LOGO_SERIF,
                        ),
                    ),
                ],
            ),
        ],
        spacing=0,
        tight=True,
    )


# =====================================================================
# 4. WEATHER BACKGROUNDS (gradient + sun / clouds / rain / lightning)
# =====================================================================
BG_W, BG_H = 420, 860   # design size; layers are clipped to the real screen


def _sun(x, y, size):
    return ft.Container(
        left=x, top=y, width=size, height=size, border_radius=size,
        gradient=ft.RadialGradient(colors=["#FFFFFF", "#FFF3B0", "#FFD54F"]),
        shadow=ft.BoxShadow(blur_radius=60, spread_radius=12, color=tint("#FFE082", 0.45)),
    )


def _cloud(x, y, w, color="#FFFFFF", opacity=0.5):
    """Awan berombak: dasar pipih + 3 gundukan, tepi dilembutkan dengan shadow."""
    h = w * 0.55
    c = tint(color, opacity)
    soft = ft.BoxShadow(blur_radius=w * 0.18, spread_radius=1, color=tint(color, opacity * 0.6))

    def part(px, py, pw, ph):
        return ft.Container(left=px, top=py, width=pw, height=ph, bgcolor=c,
                            border_radius=max(pw, ph), shadow=soft)

    return ft.Container(
        left=x, top=y, width=w, height=h,
        content=ft.Stack([
            part(0, h * 0.45, w, h * 0.5),                       # dasar
            part(w * 0.10, h * 0.25, w * 0.30, w * 0.30),        # gundukan kiri
            part(w * 0.32, 0, w * 0.42, w * 0.42),               # gundukan tengah
            part(w * 0.60, h * 0.22, w * 0.30, w * 0.30),        # gundukan kanan
        ]),
    )


def _rain(count, length, opacity, seed=1):
    rnd = random.Random(seed)   # fixed seed -> same drops every time
    return [
        ft.Container(
            left=rnd.randint(-20, BG_W),
            top=rnd.randint(-20, BG_H),
            width=1.5,
            height=length * rnd.uniform(0.7, 1.3),
            bgcolor=tint("#FFFFFF", opacity * rnd.uniform(0.6, 1.0)),
            border_radius=2,
            rotate=ft.Rotate(angle=0.25),
        )
        for _ in range(count)
    ]


def _bolt(x, y, size):
    return ft.Icon(ft.Icons.BOLT, size=size, color=tint("#FFF59D", 0.18), left=x, top=y)


def _decor(condition):
    if condition == "sunny":
        return [
            _sun(262, -26, 130),
            _cloud(14, 128, 120, "#FFFFFF", 0.85),
            _cloud(250, 232, 92, "#FFFFFF", 0.70),
            _cloud(-24, 640, 130, "#FFFFFF", 0.55),
        ]
    if condition == "cloudy":
        return [
            _cloud(-20, 40, 190, "#FFFFFF", 0.22),
            _cloud(200, 150, 170, "#FFFFFF", 0.20),
            _cloud(10, 560, 150, "#FFFFFF", 0.14),
        ]
    if condition == "dark_cloud":
        return [
            _cloud(-30, 20, 230, "#0B1318", 0.40),
            _cloud(180, 120, 220, "#0B1318", 0.35),
            _cloud(0, 560, 170, "#FFFFFF", 0.06),
        ]
    if condition == "rain":
        return [
            _cloud(-30, 0, 240, "#0B1318", 0.40),
            _cloud(170, 90, 230, "#0B1318", 0.35),
        ] + _rain(60, 22, 0.25, seed=1)
    # thunderstorm
    return [
        _cloud(-30, -10, 250, "#000000", 0.50),
        _cloud(160, 70, 240, "#000000", 0.45),
        _bolt(230, 110, 150),
        _bolt(30, 330, 100),
    ] + _rain(90, 26, 0.28, seed=2)


def apply_weather_background(bg, condition):
    """Fill the `bg` Container with the sky for this condition."""
    bg.gradient = ft.LinearGradient(begin=TOP, end=BOTTOM, colors=SKY[condition])
    bg.clip_behavior = ft.ClipBehavior.HARD_EDGE
    bg.content = ft.Stack(_decor(condition), expand=True)


# =====================================================================
# 5. DATA
# =====================================================================
class FakeUmbrella:
    # SLOT: the real Bluetooth class replaces this one.
    # Keep the same names (locked, battery, toggle) and the screens won't change.
    def __init__(self):
        self.locked = True
        self.battery = 82

    def toggle(self):
        self.locked = not self.locked

    def drain(self):
        self.battery = max(0, self.battery - 10)


state = {
    "tab": "control",
    "condition": "cloudy",
    "temp": "--",
    "city": DEFAULT_CITY,
    "location": DEFAULT_CITY,
    "wind": "--",
    "humidity": "--",
    "rain_time": None,
    "raining_now": False,
    "rain_until": None,
    "rain_chance": 0,
    "hourly": [],
    "weather_status": "loading",   # loading | ok | error
    "weather_updated": "",
    "picker_open": False,
    "connected": False,
    "banner_visible": True,
    "bluetooth_status": "unknown",
    "bluetooth_message": "Bluetooth has not been checked yet.",
}


# =====================================================================
# 6. SECTIONS
# =====================================================================
def header(state, act):
    _, bat_color = battery_status(state["battery"])
    left = ft.Column(
        [
            ulock_logo(size=22),
            ft.Container(
                on_click=act["toggle_picker"],
                content=ft.Row(
                    [
                        ft.Text(state["location"], size=12, color=MUTED),
                        ft.Icon(ft.Icons.CHEVRON_RIGHT, size=14, color=MUTED),
                    ],
                    spacing=0,
                ),
            ),
        ],
        spacing=2,
    )
    battery_pill = card(
        ft.Row(
            [
                ft.Text(f"{state['battery']}%", size=13, weight=BOLD, color=TEXT),
                ft.Icon(ft.Icons.BATTERY_FULL, size=16, color=bat_color),
            ],
            spacing=6,
        ),
        radius=14, h=12, v=8,
    )
    return ft.Row(
        [left, battery_pill],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )


def lock_section(state, act):
    locked = state["locked"]
    connected = state["connected"]
    lock_known = locked is not None

    # -------------------------------------------------
    # 1. STATUS LABEL AND SMALL LOCK ICON
    # -------------------------------------------------
    if not connected:
        status_text = "Disconnected"
        status_color = MUTED
        status_icon = ft.Icons.LOCK
        status_icon_color = "#626B73"

    elif not lock_known:
        status_text = "Checking status..."
        status_color = MUTED
        status_icon = ft.Icons.HOURGLASS_EMPTY
        status_icon_color = MUTED

    elif locked is True:
        status_text = "Locked"
        status_color = ICE
        status_icon = ft.Icons.LOCK
        status_icon_color = ICE

    else:
        status_text = "Unlocked"
        status_color = MINT
        status_icon = ft.Icons.LOCK_OPEN
        status_icon_color = MINT

    status = ft.Row(
        [
            ft.Container(
                width=44,
                height=44,
                border_radius=22,
                alignment=CENTER,
                bgcolor=tint("#FFFFFF", 0.06),
                border=border(tint("#FFFFFF", 0.12)),
                content=ft.Icon(
                    status_icon,
                    color=status_icon_color,
                    size=20,
                ),
            ),
            ft.Column(
                [
                    small_label("Smart lock"),
                    ft.Text(
                        status_text,
                        size=26,
                        weight=BOLD,
                        color=status_color,
                    ),
                ],
                spacing=0,
            ),
        ],
        alignment=ft.MainAxisAlignment.CENTER,
        spacing=12,
    )

    # -------------------------------------------------
    # 2. LARGE LOCK WIDGET COLORS
    # -------------------------------------------------
    if not connected:
        colors = ["#343A40", "#252A30"]
        main_icon_color = "#626B73"
        action = "Unavailable"
        hint = ""

    elif not lock_known:
        colors = ["#4A5963", "#34424B"]
        main_icon_color = MUTED
        action = "Checking..."
        hint = ""

    elif locked is True:
        colors = [ICE, ICE_DEEP]
        main_icon_color = INK
        action = "Unlock"
        hint = "Press to release"

    else:
        colors = [MINT, MINT_DEEP]
        main_icon_color = INK
        action = "Lock"
        hint = "Press to secure"

    # -------------------------------------------------
    # 3. LARGE LOCK BUTTON
    # -------------------------------------------------
    button_content = [
        ft.Icon(
            ft.Icons.LOCK if not connected or locked is True
            else ft.Icons.LOCK_OPEN,
            color=main_icon_color,
            size=30,
        ),
        ft.Text(
            action,
            size=20,
            weight=BOLD,
            color=main_icon_color,
        ),
    ]

    # Only show the hint when connected and lock status is known.
    if hint:
        button_content.append(
            ft.Text(
                hint,
                size=10,
                color=tint(INK, 0.6),
            )
        )

    button = ft.Container(
        width=200,
        height=200,
        border_radius=100,
        alignment=CENTER,
        bgcolor=tint("#FFFFFF", 0.04),
        border=border(tint("#FFFFFF", 0.08)),
        content=ft.Container(
            width=164,
            height=164,
            border_radius=82,
            alignment=CENTER,
            gradient=ft.LinearGradient(
                begin=TOP,
                end=BOTTOM,
                colors=colors,
            ),
            shadow=ft.BoxShadow(
                blur_radius=50,
                color=tint(
                    ICE_DEEP if connected else "#626B73",
                    0.25,
                ),
                offset=ft.Offset(0, 10),
            ),
            on_click=(
                act["toggle"]
                if connected and lock_known
                else None
            ),
            content=ft.Column(
                button_content,
                spacing=4,
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        ),
    )

    # -------------------------------------------------
    # 4. BLUETOOTH CONNECTION PILL
    # -------------------------------------------------
    pill = card(
        ft.Row(
            [
                ft.Container(
                    width=8,
                    height=8,
                    border_radius=4,
                    bgcolor=GREEN if connected else RED,
                ),
                ft.Icon(
                    ft.Icons.BLUETOOTH,
                    size=14,
                    color=MUTED,
                ),
                ft.Text(
                    "Connected" if connected else "Disconnected",
                    size=11,
                    weight=SEMI,
                    color=TEXT,
                ),
            ],
            spacing=8,
            alignment=ft.MainAxisAlignment.CENTER,
            tight=True,
        ),
        radius=999,
        h=14,
        v=8,
    )

    return ft.Column(
        [
            status,
            gap(GAP_M),
            button,
            gap(GAP_M),
            pill,
        ],
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=0,
    )


def advisory_card(state, act):
    # Shown only for severe weather.
    if state["condition"] != "thunderstorm":
        return None
    return card(
        ft.Row(
            [
                icon_box(ft.Icons.WARNING_AMBER, AMBER, tint(AMBER, 0.15)),
                ft.Column(
                    [
                        small_label("Severe weather advisory", AMBER),
                        ft.Text("Consider staying indoors today for your safety.",
                                size=13, weight=SEMI, color=TEXT),
                    ],
                    spacing=2,
                    expand=True,
                ),
                ft.Icon(ft.Icons.CHEVRON_RIGHT, color=MUTED, size=18),
            ],
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bg=tint(AMBER, 0.10), outline=tint(AMBER, 0.30),
    )


def weather_summary(state, act):
    """Big temperature on the left, condition title + subtitle on the right.
    Tap the left side to refresh the weather."""
    title, subtitle = WEATHER_TEXT[state["condition"]]
    status = state["weather_status"]
    if status == "loading":
        label = "Updating..."
    elif status == "error":
        label = "Offline · tap to retry"
    else:
        label = f"Updated · {state['weather_updated']}"

    left = ft.Container(
        on_click=act["refresh"],
        content=ft.Column(
            [
                small_label(label, MUTED),
                ft.Text(f"{state['temp']}°", size=72, weight=THIN, color=TEXT),
            ],
            spacing=0,
        ),
    )
    right = ft.Column(
        [
            ft.Text(title, size=15, weight=BOLD, color=TEXT),
            ft.Text(subtitle, size=11, color=MUTED, text_align=ft.TextAlign.RIGHT),
        ],
        spacing=2,
        horizontal_alignment=ft.CrossAxisAlignment.END,
    )
    return ft.Row(
        [left, right],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.END,
    )


def rain_headline(state, short=False):
    if state["raining_now"]:
        text = "Raining now"
        if state["rain_until"]:
            text += f" · until about {state['rain_until']}"
        return text
    if state["rain_time"]:
        return (f"Rain expected around {state['rain_time']}" if short
                else f"Rain likely around {state['rain_time']}")
    return "No rain expected soon" if short else "No rain expected in the next 12 hours"


def conditions_card(state, act):
    def stat(icon, value):
        return ft.Row(
            [ft.Icon(icon, size=14, color=MUTED), ft.Text(value, size=11, color=MUTED)],
            spacing=4,
        )

    return card(
        ft.Row(
            [
                ft.Column(
                    [
                        small_label("Local conditions"),
                        ft.Text(rain_headline(state, short=True), size=14, weight=SEMI, color=TEXT),
                    ],
                    spacing=2,
                    expand=True,
                ),
                stat(ft.Icons.AIR, f"{state['wind']} km/h"),
                stat(ft.Icons.WATER_DROP, f"{state['humidity']}%"),
                ft.Icon(ft.Icons.CHEVRON_RIGHT, color=MUTED, size=18),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )


def rain_banner(state, act):
    rain_likely = (
        state["condition"] in ("rain", "thunderstorm")
        or state["raining_now"]
        or state["rain_time"]
    )
    if not state["banner_visible"] or not rain_likely:
        return None
    body = ft.Column(
        [
            ft.Row(
                [
                    ft.Text("U-Lock", size=11, weight=BOLD, color=TEXT),
                    ft.Text("now", size=10, color=MUTED),
                ],
                spacing=8,
            ),
            ft.Text(
                "Rain predicted today — Don’t forget to bring your umbrella!",
                size=12, color=MUTED,
            ),
        ],
        spacing=2,
        expand=True,
    )
    return card(
        ft.Row(
            [
                icon_box(ft.Icons.CLOUD, ACCENT_TEXT, tint(ACCENT_TEXT, 0.15), size=36),
                body,
                ft.IconButton(ft.Icons.CLOSE, icon_size=16, icon_color=MUTED,
                              on_click=act["close_banner"]),
            ],
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.START,
        ),
        h=12, v=10,
    )


def bottom_nav(state, act):
    tabs = [
        ("control", ft.Icons.HOME, "Control"),
        ("weather", ft.Icons.CLOUD, "Weather"),
        ("device", ft.Icons.SMARTPHONE, "Device"),
    ]
    items = []
    for key, icon, name in tabs:
        on = state["tab"] == key
        color = ICE if on else NAV_MUTED
        items.append(
            ft.Container(
                on_click=lambda e, k=key: act["go"](k),
                padding=ft.Padding(left=18, top=8, right=18, bottom=8),
                border_radius=16,
                bgcolor=tint(ICE, 0.12) if on else None,
                content=ft.Column(
                    [ft.Icon(icon, size=22, color=color),
                     ft.Text(name, size=10, weight=SEMI, color=color)],
                    spacing=2,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            )
        )
    return ft.Container(
        padding=ft.Padding(left=PAD, top=8, right=PAD, bottom=12),
        bgcolor=tint(INK, 0.55),
        border=ft.Border(top=ft.BorderSide(1, tint("#FFFFFF", 0.08))),
        content=ft.Row(items, alignment=ft.MainAxisAlignment.SPACE_AROUND),
    )


def placeholder_card(title, note):
    return card(
        ft.Column(
            [small_label(title, ACCENT_TEXT), ft.Text(note, size=13, color=MUTED)],
            spacing=4,
        ),
        outline=tint(ICE, 0.25),
    )


def hourly_card(state, act):
    hours = state["hourly"]
    if not hours:
        return placeholder_card("Hourly forecast", "Loading forecast...")

    def cell(h):
        return ft.Container(
            width=56,
            content=ft.Column(
                [
                    ft.Text(h["time"], size=11, color=MUTED),
                    ft.Icon(CONDITION_ICON[h["condition"]], size=22, color=ACCENT_TEXT),
                    ft.Text(f"{h['temp']}°", size=14, weight=BOLD, color=TEXT),
                    ft.Text(f"{h['rain_prob']}%", size=11, weight=SEMI, color=ACCENT_TEXT),
                ],
                spacing=6,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

    return card(
        ft.Column(
            [
                small_label("Next 12 hours"),
                ft.Row([cell(h) for h in hours], scroll=ft.ScrollMode.AUTO, spacing=4),
            ],
            spacing=10,
        )
    )


def rain_card(state, act):
    if state["weather_status"] != "ok" and not state["hourly"]:
        return placeholder_card("Rain prediction", "Loading rain prediction...")
    title = rain_headline(state)
    if state["raining_now"] or state["rain_time"]:
        advice = "Take your umbrella with you."
        color = ACCENT_TEXT
    else:
        advice = "You can leave the umbrella at home."
        color = GREEN
    return card(
        ft.Column(
            [
                small_label("Rain prediction", color),
                ft.Text(title, size=15, weight=BOLD, color=TEXT),
                ft.Text(f"Highest chance: {state['rain_chance']}%", size=12, color=MUTED),
                ft.Text(advice, size=12, color=MUTED),
            ],
            spacing=4,
        ),
        outline=tint(color, 0.30),
    )


def city_picker(state, act):
    if not state["picker_open"]:
        return None
    items = [
        ft.Container(
            on_click=lambda e, c=name: act["pick_city"](c),
            padding=ft.Padding(left=4, top=10, right=4, bottom=10),
            content=ft.Text(
                name, size=13,
                weight=BOLD if name == state["city"] else None,
                color=ACCENT_TEXT if name == state["city"] else TEXT,
            ),
        )
        for name in CITIES
    ]
    return card(
        ft.Column(
            [
                small_label("Choose city"),
                ft.Column(items, scroll=ft.ScrollMode.AUTO, height=220, spacing=0),
            ],
            spacing=8,
        )
    )


def bluetooth_card(state, act):
    status = state["bluetooth_status"]

    if status == "on":
        title, message, color = "Bluetooth is ON", "Your phone's Bluetooth is ready.", GREEN
    elif status == "off":
        title, message, color = "Bluetooth is OFF", "Turn on Bluetooth to use your umbrella.", RED
    elif status == "checking":
        title, message, color = "Checking Bluetooth...", "Checking your phone's Bluetooth status.", ACCENT_TEXT
    elif status == "unsupported":
        title, message, color = "Bluetooth unavailable", "This phone does not support Bluetooth.", RED
    elif status == "error":
        title, message, color = "Bluetooth check failed", state["bluetooth_message"], AMBER
    else:
        title, message, color = "Bluetooth not checked", state["bluetooth_message"], MUTED

    return card(
        ft.Column(
            [
                ft.Row(
                    [
                        icon_box(ft.Icons.BLUETOOTH, color, tint(color, 0.15)),
                        ft.Column(
                            [
                                small_label("Phone Bluetooth"),
                                ft.Text(title, size=16, weight=BOLD, color=TEXT),
                            ],
                            spacing=3,
                            expand=True,
                        ),
                    ],
                    spacing=12,
                ),
                ft.Text(message, size=12, color=MUTED),
                ft.Button(
                    "Check again",
                    on_click=act["check_bluetooth"],
                    disabled=(status == "checking"),
                    style=ft.ButtonStyle(color=BUTTON_TEXT, bgcolor=BUTTON_BG),
                ),
            ],
            spacing=12,
        ),
        outline=tint(color, 0.30),
    )


def device_connection_card(state, act):
    connected = state.get("connected", False)
    scan_status = state.get("scan_status", "idle")
    devices = state.get("devices", [])
    bluetooth_status = state.get("bluetooth_status", "unknown")

    selected_name = state.get("selected_device_name", "U-Lock")
    connection_message = state.get("connection_message", "")

    # Keep only U-Lock devices
    ulock_devices = [
        device for device in devices
        if "U-LOCK" in device.get("name", "").upper()
    ]

    # Sort devices by signal strength
    ulock_devices.sort(
        key=lambda device: device.get("rssi", -100),
        reverse=True
    )

    # Already connected
    if connected:
        return card(
            ft.Column(
                [
                    ft.Row(
                        [
                            icon_box(
                                ft.Icons.BLUETOOTH_CONNECTED,
                                GREEN,
                                tint(GREEN, 0.15)
                            ),
                            ft.Column(
                                [
                                    small_label("DEVICE CONNECTION"),
                                    ft.Text(
                                        "Successfully connected",
                                        size=16,
                                        weight=BOLD,
                                        color=TEXT
                                    ),
                                ],
                                spacing=3,
                                expand=True,
                            ),
                        ],
                        spacing=12,
                    ),

                    ft.Text(
                        selected_name,
                        size=14,
                        weight=BOLD,
                        color=GREEN
                    ),

                    ft.Text(
                        "Your umbrella is connected.",
                        size=12,
                        color=MUTED
                    ),

                    ft.Button(
                        "Disconnect",
                        on_click=act["disconnect"],
                        style=ft.ButtonStyle(
                            color=BUTTON_TEXT,
                            bgcolor=BUTTON_BG
                        ),
                    ),
                ],
                spacing=12,
            ),
            outline=tint(GREEN, 0.30),
        )

    # Not connected
    content = [
        ft.Row(
            [
                icon_box(
                    ft.Icons.BLUETOOTH,
                    ACCENT_TEXT,
                    tint(ACCENT_TEXT, 0.15)
                ),
                ft.Column(
                    [
                        small_label("DEVICE CONNECTION"),
                        ft.Text(
                            "Connect Your U-Lock",
                            size=16,
                            weight=BOLD,
                            color=TEXT
                        ),
                    ],
                    spacing=3,
                    expand=True,
                ),
            ],
            spacing=12,
        ),

        ft.Text(
            connection_message or
            "Find your U-Lock device to connect your umbrella.",
            size=12,
            color=MUTED
        ),

        ft.Button(
            "Scanning..." if scan_status == "scanning"
            else "Find Bluetooth Devices",
            on_click=act["scan"],
            disabled=(
                scan_status == "scanning"
                or scan_status == "connecting"
                or bluetooth_status != "on"
            ),
            style=ft.ButtonStyle(
                color=BUTTON_TEXT,
                bgcolor=BUTTON_BG
            ),
        ),
    ]

    # Show discovered devices
    for device in ulock_devices:
        device_name = device.get("name", "Unknown device")
        device_id = (
            device.get("device_id")
            or device.get("id")
        )
        rssi = device.get("rssi", -100)

        if rssi >= -60:
            signal = "Strong signal"
        elif rssi >= -75:
            signal = "Good signal"
        else:
            signal = "Weak signal"

        content.append(
            card(
                ft.Row(
                    [
                        icon_box(
                            ft.Icons.BLUETOOTH,
                            ACCENT_TEXT,
                            tint(ACCENT_TEXT, 0.15)
                        ),

                        ft.Column(
                            [
                                ft.Text(
                                    device_name,
                                    size=14,
                                    weight=BOLD,
                                    color=TEXT
                                ),
                                ft.Text(
                                    f"{signal} ({rssi} dBm)",
                                    size=11,
                                    color=MUTED
                                ),
                            ],
                            spacing=3,
                            expand=True,
                        ),

                        ft.Button(
                            "Connecting..."
                            if scan_status == "connecting"
                            else "Connect",
                            on_click=lambda e, did=device_id:
                                act["connect"](did),
                            disabled=(
                                scan_status == "connecting"
                                or not device_id
                            ),
                            style=ft.ButtonStyle(
                                color=BUTTON_TEXT,
                                bgcolor=BUTTON_BG
                            ),
                        ),
                    ],
                    spacing=10,
                )
            )
        )

    # No devices found
    if scan_status == "complete" and not ulock_devices:
        content.append(
            ft.Text(
                "No U-Lock device found. Make sure your umbrella is powered on and nearby.",
                size=12,
                color=AMBER
            )
        )

    return card(
        ft.Column(content, spacing=12),
        outline=tint(ACCENT_TEXT, 0.30),
    )


def device_screen(state, act):
    battery = state["battery"]

    return ft.Column(
        [
            header(state, act),

            card(
                ft.Column(
                    [
                        small_label("BATTERY STATUS"),
                        ft.Text(
                            f"{battery}%",
                            size=28,
                            weight=BOLD,
                            color=TEXT
                        ),
                        ft.ProgressBar(
                            value=max(0, min(100, battery)) / 100
                        ),
                        ft.Text(
                            battery_status(battery),
                            size=12,
                            color=MUTED
                        ),
                    ],
                    spacing=10,
                )
            ),

            ft.Button(
                "Drain battery (test)",
                on_click=act["drain"],
                style=ft.ButtonStyle(
                    color=BUTTON_TEXT,
                    bgcolor=BUTTON_BG
                ),
            ),

            bluetooth_card(state, act),

            device_connection_card(state, act),
        ],
        spacing=16,
        scroll=ft.ScrollMode.AUTO,
    )


# =====================================================================
# 7. SCREENS (each returns a list of sections)
# =====================================================================
def control_screen(state, act):
    return with_gaps([
        header(state, act),
        city_picker(state, act),
        weather_summary(state, act),
        rain_banner(state, act),
        lock_section(state, act),
        advisory_card(state, act),
        conditions_card(state, act),
    ])


def weather_screen(state, act):
    return with_gaps([
        header(state, act),
        city_picker(state, act),
        weather_summary(state, act),
        hourly_card(state, act),
        rain_card(state, act),
        conditions_card(state, act),
    ])

def device_screen(state, act):
    message, color = battery_status(state["battery"])

    battery = card(
        ft.Column(
            [
                small_label("Battery"),
                ft.Text(
                    f"{state['battery']}%",
                    size=40,
                    weight=BOLD,
                    color=TEXT
                ),
                ft.ProgressBar(
                    value=state["battery"] / 100,
                    color=color,
                    bgcolor=tint("#FFFFFF", 0.12),
                    bar_height=8
                ),
                ft.Text(
                    message,
                    size=13,
                    weight=SEMI,
                    color=color
                ),
                ft.Text(
                    "Replace the non-rechargeable battery when it gets low.",
                    size=11,
                    color=MUTED
                ),
            ],
            spacing=8,
        )
    )

    drain = ft.Button(
        "Drain battery (test)",
        on_click=act["drain"]
    )

    return with_gaps([
        header(state, act),
        battery,
        drain,
        bluetooth_card(state, act),
        device_connection_card(state, act),  # ADD THIS
    ])


SCREENS = {"control": control_screen, "weather": weather_screen, "device": device_screen}