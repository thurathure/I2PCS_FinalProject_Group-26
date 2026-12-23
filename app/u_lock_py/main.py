import asyncio
from datetime import datetime

import flet as ft
from UI import *
from flet_ulock_ble import FletUlockBle
import weather


def main(page: ft.Page):
    page.title = "U-Lock"
    page.padding = 0
    page.theme_mode = ft.ThemeMode.DARK
    page.window.width = 400     # phone-sized preview on desktop
    page.window.height = 860

    # ---- layers: sky (back) + app content (front) ----
    bg = ft.Container(expand=True)          # weather background
    fg = ft.Container(expand=True)          # screen content
    root = ft.Container(
        expand=True,
        content=ft.Stack([bg, fg], expand=True),
    )
    shown = {"condition": None}             # which sky is currently drawn

    # ---- bluetooth ----
    ble_ready = False

    def on_ble_channel_open(e):
        nonlocal ble_ready
        ble_ready = True
        print("BLE DataChannel is ready")

        state["bluetooth_status"] = "checking"
        state["bluetooth_message"] = "Checking your phone..."
        render()

        try:
            ble.check_bluetooth()
            print("Initial Bluetooth check requested")
        except Exception as error:
            state["bluetooth_status"] = "error"
            state["bluetooth_message"] = str(error)
            render()
            print(f"Bluetooth check error: {error}")

    ble = FletUlockBle(on_data_channel_open=on_ble_channel_open)
    umbrella = FakeUmbrella()

    def on_check_bluetooth(e):
        if not ble_ready:
            print("BLE DataChannel is not ready yet")
            return

        state["bluetooth_status"] = "checking"
        state["bluetooth_message"] = "Checking your phone..."
        render()

        try:
            ble.check_bluetooth()
            print("Bluetooth state check requested")
        except Exception as error:
            state["bluetooth_status"] = "error"
            state["bluetooth_message"] = str(error)
            render()
            print(f"Bluetooth check error: {error}")

    # ---- render: the screen is a function of the state ----
    def render():
        s = dict(state)
        s["locked"] = umbrella.locked
        s["battery"] = umbrella.battery

        update_text_palette(s["condition"])

        # redraw the sky only when the weather condition changes
        if shown["condition"] != s["condition"]:
            apply_weather_background(bg, s["condition"])
            shown["condition"] = s["condition"]

        body = ft.Column(
            SCREENS[s["tab"]](s, act),
            scroll=ft.ScrollMode.AUTO,
            expand=True,
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        fg.content = ft.Column(
            [
                ft.Container(
                    content=body,
                    expand=True,
                    padding=ft.Padding(left=PAD, top=16, right=PAD, bottom=8),
                ),
                bottom_nav(s, act),
            ],
            spacing=0,
            expand=True,
        )
        page.update()

    # ---- weather: fetch real data from Open-Meteo ----
    async def refresh_weather():
        state["weather_status"] = "loading"
        render()
        try:
            # requests is blocking -> run it in a thread so the UI does not freeze
            data = await asyncio.to_thread(weather.fetch_weather, state["city"])
        except Exception as error:
            state["weather_status"] = "error"
            print(f"Weather error: {error}")
        else:
            state.update(data)
            state["weather_status"] = "ok"
            state["weather_updated"] = datetime.now().strftime("%H:%M")
            state["banner_visible"] = True
        render()

    async def weather_loop():
        while True:
            await refresh_weather()
            await asyncio.sleep(600)    # refresh every 10 minutes

    async def poll_ble_messages():
        while True:
            messages = ble.get_messages()

            for message in messages:
                msg_type = message.get("type")

                if msg_type == "bluetooth_ready":
                    state["bluetooth_status"] = "on"
                    state["bluetooth_message"] = "Your phone's Bluetooth is ready."
                    render()

                elif msg_type == "bluetooth_off":
                    state["bluetooth_status"] = "off"
                    state["bluetooth_message"] = "Turn on Bluetooth to use your umbrella."
                    render()

                elif msg_type == "bluetooth_unsupported":
                    state["bluetooth_status"] = "unsupported"
                    state["bluetooth_message"] = message.get(
                        "message", "Bluetooth is not supported."
                    )
                    render()

                elif msg_type == "error":
                    if state["bluetooth_status"] == "checking":
                        state["bluetooth_status"] = "error"
                        state["bluetooth_message"] = message.get(
                            "message", "An unknown Bluetooth error occurred."
                        )
                        render()

                    print(f"BLE error: {message.get('message')}")

            await asyncio.sleep(0.2)

    # ---- actions: what each tap does (logic) ----
    def on_toggle(e):
        umbrella.toggle()
        render()

    def on_drain(e):
        umbrella.drain()
        render()

    def on_close_banner(e):
        state["banner_visible"] = False
        render()

    def on_refresh(e):
        page.run_task(refresh_weather)

    def on_toggle_picker(e):
        state["picker_open"] = not state["picker_open"]
        render()

    def on_pick_city(city):
        state["city"] = city
        state["location"] = city
        state["picker_open"] = False
        state["hourly"] = []
        render()
        page.run_task(refresh_weather)

    def on_go(tab):
        state["tab"] = tab
        render()

    act = {
        "toggle": on_toggle,
        "drain": on_drain,
        "close_banner": on_close_banner,
        "refresh": on_refresh,
        "toggle_picker": on_toggle_picker,
        "pick_city": on_pick_city,
        "go": on_go,
        "check_bluetooth": on_check_bluetooth,
    }

    page.add(ft.SafeArea(content=root, expand=True))
    page.add(ble)

    page.run_task(poll_ble_messages)
    page.run_task(weather_loop)

    render()


if __name__ == "__main__":
    ft.run(main)