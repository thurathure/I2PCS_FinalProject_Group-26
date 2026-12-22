import flet as ft
from datetime import datetime
from weather import CITIES, DEFAULT_CITY

# =====================================================================
# 1. COLOR AND WEATHER VARIABLES
# =====================================================================
INK = "#0B1318"
TEXT = "#FFFFFF"
MUTED = "#8FA3AE"
ICE = "#CFEFFC"
ICE_DEEP = "#5BB3E0"
AMBER = "#F5B041"
GREEN = "#3DDC84"
RED = "#FF5A5F"
YELLOW = "#F4D35E"
MINT = "#CFF7DE"
MINT_DEEP = "#3DDC84"
NAV_MUTED = "#8FA3AE"

PAD = 20 
GAP_S, GAP_M = 8, 16
RADIUS_CARD = 20

BOLD = ft.FontWeight.BOLD
SEMI = ft.FontWeight.W_600
THIN = ft.FontWeight.W_200

CENTER = ft.Alignment(0, 0)
TOP = ft.Alignment(0, -1)
BOTTOM = ft.Alignment(0, 1)

SKY = {
    "sunny":        ["#1B6FE0", "#6DB8F7"],
    "cloudy":       ["#56697D", "#93A5B8"],
    "dark_cloud":   ["#1F252B", "#3C444C"],
    "rain":         ["#1F3347", "#4F6A82"],
    "thunderstorm": ["#0B1318", "#1B2A33"],
}
CONDITIONS = list(SKY.keys())
# Dynamic weather text colors
LABEL = "#D5E0E8"
ACCENT_TEXT = "#CFEFFC"

# Fixed bottom navigation colors
NAV_MUTED = "#8FA3AE"

# Bluetooth button colors
BUTTON_BG = "#174A70"
BUTTON_TEXT = "#FFFFFF"


def update_text_palette(condition):
    global TEXT, MUTED, LABEL, ACCENT_TEXT

    if condition == "sunny":
        TEXT = "#102A43"
        MUTED = "#334E68"
        LABEL = "#243B53"
        ACCENT_TEXT = "#174A70"
    else:
        TEXT = "#FFFFFF"
        MUTED = "#D5E0E8"
        LABEL = "#C4D2DE"
        ACCENT_TEXT = "#CFEFFC"

WEATHER_TEXT = {
    "sunny":        ("Sunny", "Clear skies today"),
    "cloudy":       ("Cloudy", "Dry for now"),
    "dark_cloud":   ("Overcast", "Rain could arrive soon"),
    "rain":         ("Rain", "Take your umbrella"),
    "thunderstorm": ("Thunderstorm", "Severe weather in your area"),
}

def update_text_palette(condition):
    global TEXT, MUTED

    if condition == "sunny":
        TEXT = "#102A43"
        MUTED = "#334E68"
    else:
        TEXT = "#FFFFFF"
        MUTED = "#D5E0E8"
        

# =====================================================================
# 2. TEMPLATE DESIGN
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

    return ft.Text(
        text.upper(),
        size=10,
        weight=BOLD,
        color=color,
    )

def tint(hex_color, opacity):
    return f"#{round(opacity * 255):02X}{hex_color.lstrip('#')}"

def border(color, width=1):
    side = ft.BorderSide(width, color)
    return ft.Border(top=side, right=side, bottom=side, left=side)

def card(content, on_click=None, bg=None, outline=None, radius=RADIUS_CARD, h=16, v=14):
    return ft.Container(
        content=content,
        padding=ft.Padding(left=h, top=v, right=h, bottom=v),
        bgcolor=bg or tint("#FFFFFF", 0.07),
        border=border(outline or tint("#FFFFFF", 0.10)),
        border_radius=radius,
        on_click=on_click,
    )

def icon_box(icon, color, bg, size=40):
    return ft.Container(
        width=size, height=size, border_radius=12, bgcolor=bg, alignment=CENTER,
        content=ft.Icon(icon, color=color, size=20),
    )

# =====================================================================
# 3. DATA
# =====================================================================
class FakeUmbrella:
    def __init__(self):
        self.locked = True
        self.battery = 82

    def toggle(self):
        self.locked = not self.locked

    def drain(self):
        self.battery = max(0, self.battery - 10)

CONDITION_ICON = {
    "sunny": ft.Icons.WB_SUNNY,
    "cloudy": ft.Icons.CLOUD_QUEUE,
    "dark_cloud": ft.Icons.CLOUD,
    "rain": ft.Icons.WATER_DROP,
    "thunderstorm": ft.Icons.BOLT,
}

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
    "connected": True,
    "banner_visible": True,
    "bluetooth_status": "unknown",
    "bluetooth_message": "Bluetooth has not been checked yet.",
}

# =====================================================================
# 4. SECTIONS
# =====================================================================
def header(state, act):
    _, bat_color = battery_status(state["battery"])
    left = ft.Row(
        [
            icon_box(ft.Icons.UMBRELLA, INK, ICE),
            ft.Column(
                [
                    ft.Text("UmbrellaOS", size=15, weight=BOLD, color=TEXT),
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
            ),
        ],
        spacing=12,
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

    status = ft.Row(
        [
            ft.Container(
                width=44, height=44, border_radius=22, alignment=CENTER,
                bgcolor=tint("#FFFFFF", 0.06),
                border=border(tint("#FFFFFF", 0.12)),
                content=ft.Icon(ft.Icons.LOCK if locked else ft.Icons.LOCK_OPEN, color=ICE if locked else GREEN, size=20),
            ),
            ft.Column(
                [
                    small_label("Smart lock"),
                    ft.Text("Locked" if locked else "Unlocked", size=26, weight=BOLD, color=TEXT),
                ],
                spacing=0,
            ),
        ],
        alignment=ft.MainAxisAlignment.CENTER,
        spacing=12,
    )
    if not connected:
        colors = ["#4A5963", "#34424B"]
    elif locked:
        colors = [ICE, ICE_DEEP]
    else:
        colors = [MINT, MINT_DEEP]
    action = "Unlock" if locked else "Lock"
    hint = "Press to release" if locked else "Press to secure"
    button = ft.Container(
        width=200, height=200, border_radius=100, alignment=CENTER,
        bgcolor=tint("#FFFFFF", 0.04),
        border=border(tint("#FFFFFF", 0.08)),
        content=ft.Container(
            width=164, height=164, border_radius=82, alignment=CENTER,
            gradient=ft.LinearGradient(begin=TOP, end=BOTTOM, colors=colors),
            shadow=ft.BoxShadow(blur_radius=50, color=tint(ICE_DEEP, 0.35), offset=ft.Offset(0, 10)),
            on_click=act["toggle"] if connected else None,
            content=ft.Column(
                [
                    ft.Icon(ft.Icons.LOCK_OPEN if locked else ft.Icons.LOCK, color=INK, size=30),
                    ft.Text(action, size=20, weight=BOLD, color=INK),
                    ft.Text(hint, size=10, color=tint(INK, 0.6)),
                ],
                spacing=4,
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        ),
    )

    pill = card(
        ft.Row(
            [
                ft.Container(width=8, height=8, border_radius=4, bgcolor=GREEN if connected else RED),
                ft.Icon(ft.Icons.BLUETOOTH, size=14, color=MUTED),
                ft.Text("Connected" if connected else "Disconnected", size=11, weight=SEMI, color=TEXT),
            ],
            spacing=8,
            alignment=ft.MainAxisAlignment.CENTER,
            tight=True,
        ),
        radius=999, h=14, v=8,
    )

    return ft.Column(
        [status, gap(GAP_M), button, gap(GAP_M), pill],
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=0,
    )

def advisory_card(state, act):
    # SLOT: weather feature. Shown only for severe weather.
    if state["condition"] != "thunderstorm":
        return None
    return card(
        ft.Row(
            [
                icon_box(ft.Icons.WARNING_AMBER, AMBER, tint(AMBER, 0.15)),
                ft.Column(
                    [
                        small_label("Severe weather advisory", AMBER),
                        ft.Text("Consider staying indoors today for your safety.", size=13, weight=SEMI, color=TEXT),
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
                ft.Text(
                    subtitle,
                    size=12,
                    color=MUTED,
                    text_align=ft.TextAlign.RIGHT,
                ),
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
        return ft.Row([ft.Icon(icon, size=14, color=MUTED), ft.Text(value, size=11, color=MUTED)], spacing=4)

    return card(
        ft.Row(
            [
                ft.Column(
                    [
                        small_label("Local conditions"),
                        ft.Text(
                            rain_headline(state, short=True),
                            size=14, weight=SEMI, color=TEXT,
                        ),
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
    if not state["banner_visible"] or state["condition"] not in ("rain", "thunderstorm"):
        return None
    body = ft.Column(
        [
            ft.Row(
                [
                    ft.Text("UmbrellaOS", size=11, weight=BOLD, color=TEXT),
                    ft.Text("now", size=10, color=MUTED),
                ],
                spacing=8,
            ),
            ft.Text(
                "Rain predicted today — Don’t forget to bring your umbrella!",
                size=12, color=tint("#FFFFFF", 0.8),
            ),
        ],
        spacing=2,
        expand=True,
    )
    return card(
        ft.Row(
            [
                icon_box(ft.Icons.CLOUD, ICE, tint("#FFFFFF", 0.08), size=36),
                body,
                ft.IconButton(ft.Icons.CLOSE, icon_size=16, icon_color=MUTED, on_click=act["close_banner"]),
            ],
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.START,
        ),
        h=12, v=10,
    )

def bottom_nav(state, act):
    tabs = [("control", ft.Icons.HOME, "Control"),
            ("weather", ft.Icons.CLOUD, "Weather"),
            ("device", ft.Icons.SMARTPHONE, "Device")]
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
                    [ft.Icon(icon, size=22, color=color), ft.Text(name, size=10, weight=SEMI, color=color)],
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
            [
                small_label(title, ACCENT_TEXT),
                ft.Text(note, size=13, color=MUTED),
            ],
            spacing=4,
        ),
        outline=tint(ICE, 0.25),
    )

# =====================================================================
# 5. SCREENS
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
                    ft.Icon(
                        CONDITION_ICON[h["condition"]],
                        size=22,
                        color=ACCENT_TEXT,
                    ),
                    ft.Text(
                        f"{h['temp']}°",
                        size=14,
                        weight=BOLD,
                        color=TEXT,
                    ),
                    ft.Text(
                        f"{h['rain_prob']}%",
                        size=11,
                        weight=SEMI,
                        color=ACCENT_TEXT,
                    ),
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
        color = ICE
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
                color=ICE if name == state["city"] else TEXT,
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
        title = "Bluetooth is ON"
        message = "Your phone's Bluetooth is ready."
        color = GREEN
    elif status == "off":
        title = "Bluetooth is OFF"
        message = "Turn on Bluetooth to use your umbrella."
        color = RED
    elif status == "checking":
        title = "Checking Bluetooth..."
        message = "Checking your phone's Bluetooth status."
        color = ICE
    elif status == "unsupported":
        title = "Bluetooth unavailable"
        message = "This phone does not support Bluetooth."
        color = RED
    elif status == "error":
        title = "Bluetooth check failed"
        message = state["bluetooth_message"]
        color = AMBER
    else:
        title = "Bluetooth not checked"
        message = state["bluetooth_message"]
        color = MUTED

    return card(
        ft.Column(
            [
                ft.Row(
                    [
                        icon_box(
                            ft.Icons.BLUETOOTH,
                            color,
                            tint(color, 0.15),
                        ),
                        ft.Column(
                            [
                                small_label("Phone Bluetooth"),
                                ft.Text(
                                    title,
                                    size=16,
                                    weight=BOLD,
                                    color=TEXT,
                                ),
                            ],
                            spacing=3,
                            expand=True,
                        ),
                    ],
                    spacing=12,
                ),
                ft.Text(
                    message,
                    size=12,
                    color=MUTED,
                ),
                ft.Button(
                    "Check again",
                    on_click=act["check_bluetooth"],
                    disabled=(status == "checking"),
                    style=ft.ButtonStyle(
                        color=BUTTON_TEXT,
                        bgcolor=BUTTON_BG,
                    ),
                ),
            ],
            spacing=12,
        ),
        outline=tint(color, 0.30),
    )


def device_screen(state, act):
    message, color = battery_status(state["battery"])
    battery = card(
        ft.Column(
            [
                small_label("Battery"),
                ft.Text(f"{state['battery']}%", size=40, weight=BOLD, color=TEXT),
                ft.ProgressBar(value=state["battery"] / 100, color=color, bgcolor=tint("#FFFFFF", 0.12), bar_height=8),
                ft.Text(message, size=13, weight=SEMI, color=color),
                ft.Text("Replace the non-rechargeable battery when it gets low.", size=11, color=MUTED),
            ],
            spacing=8,
        )
    )
    drain = ft.Button("Drain battery (test)", on_click=act["drain"])
    return with_gaps([
        header(state, act),
        battery,
        drain,
        bluetooth_card(state, act),
    ])


SCREENS = {"control": control_screen, "weather": weather_screen, "device": device_screen}