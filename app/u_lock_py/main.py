
import asyncio
from datetime import datetime

import flet as ft

from UI import *
from flet_ulock_ble import FletUlockBle
from lock_controller import LockController
import weather


def main(page: ft.Page):
    page.title = "U-Lock"
    page.padding = 0
    page.theme_mode = ft.ThemeMode.DARK
    page.window.width = 400
    page.window.height = 860

    bg = ft.Container(expand=True)
    fg = ft.Container(expand=True)

    # --------------------------------------------------
    # STARTUP SPLASH SCREEN
    # --------------------------------------------------

    splash = ft.Container(
        expand=True,
        bgcolor="#101D35",
        alignment=ft.Alignment.CENTER,
        content=ft.Column(
            [
                ft.Image(
                    src="assets/splash.png",
                    width=200,
                    height=200,
                    fit="contain",
                ),
                ft.Text(
                    "U-LOCK",
                    size=26,
                    weight=ft.FontWeight.BOLD,
                    color="#FFFFFF",
                ),
                ft.Text(
                    "SMART UMBRELLA SYSTEM",
                    size=10,
                    color="#8AADB5",
                    weight=ft.FontWeight.W_500,
                ),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=12,
        ),
    )

    root = ft.Container(
    expand=True,
    content=ft.Stack(
        [bg, fg, splash],
        expand=True,
        ),
    )

    shown = {"condition": None}

    # --------------------------------------------------
    # BLUETOOTH AND CONTROLLER
    # --------------------------------------------------

    ble_ready = False

    lock_controller = LockController()

    # Keep the existing battery simulation temporarily.
    umbrella = FakeUmbrella()

    # Initialize BLE-related UI state.
    state.update({
        "connected": False,
        "devices": [],
        "scan_status": "idle",
        "selected_device_name": None,
        "connection_message": "Connect to your U-Lock.",
        "locked": None,
        "lock_status_known": False,
        "pending_command": None,
    })

    # --------------------------------------------------
    # RENDER
    # --------------------------------------------------

    def render():
        s = dict(state)

        # Real connection and lock state come from LockController.
        status = lock_controller.get_status()

        s["connected"] = status["connected"]
        s["devices"] = status["devices"]
        s["locked"] = status["locked"]
        s["lock_status_known"] = status["locked"] is not None
        s["pending_command"] = status["pending_command"]
        s["selected_device_name"] = status["device_name"]

        # Battery remains simulated for now.
        s["battery"] = umbrella.battery

        update_text_palette(s["condition"])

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
                    padding=ft.Padding(
                        left=PAD,
                        top=16,
                        right=PAD,
                        bottom=8,
                    ),
                ),
                bottom_nav(s, act),
            ],
            spacing=0,
            expand=True,
        )

        page.update()

    # --------------------------------------------------
    # BLUETOOTH CHANNEL
    # --------------------------------------------------

    def on_ble_channel_open(e):
        nonlocal ble_ready

        ble_ready = True

        print("[BLE] DataChannel is ready.")

        state["bluetooth_status"] = "checking"
        state["bluetooth_message"] = "Checking your phone..."

        render()

        try:
            ble.check_bluetooth()
            print("[BLE] Initial Bluetooth check requested.")

        except Exception as error:
            state["bluetooth_status"] = "error"
            state["bluetooth_message"] = str(error)
            render()

            print(f"[BLE] Bluetooth check error: {error}")

    # Register the callback after defining it.
    # Register the callback during initialization.
    ble = FletUlockBle(
        on_data_channel_open=on_ble_channel_open
    )

    # --------------------------------------------------
    # BLUETOOTH STATUS CHECK
    # --------------------------------------------------

    def on_check_bluetooth(e):
        if not ble_ready:
            print("[BLE] DataChannel is not ready.")
            return

        state["bluetooth_status"] = "checking"
        state["bluetooth_message"] = "Checking your phone..."

        render()

        try:
            ble.check_bluetooth()

        except Exception as error:
            state["bluetooth_status"] = "error"
            state["bluetooth_message"] = str(error)
            render()

            print(f"[BLE] Bluetooth check error: {error}")

    # --------------------------------------------------
    # SCANNING
    # --------------------------------------------------

    def on_scan(e):
        if not ble_ready:
            state["connection_message"] = (
                "Bluetooth connection interface is not ready."
            )
            render()
            return

        if state.get("bluetooth_status") != "on":
            state["connection_message"] = (
                "Please turn on Bluetooth before scanning."
            )
            render()
            return

        try:
            lock_controller.start_scan()

            state["devices"] = []
            state["scan_status"] = "scanning"
            state["connection_message"] = (
                "Searching for nearby U-Lock devices..."
            )

            render()

            # Dart enforces a maximum of 10 unique devices
            # and a maximum scan duration of 3 seconds.
            ble.scan(timeout=3)

            print("[BLE] Scan requested.")

        except Exception as error:
            lock_controller.set_error(error)

            state["scan_status"] = "error"
            state["connection_message"] = str(error)

            render()

            print(f"[BLE] Scan error: {error}")

    # --------------------------------------------------
    # CONNECT
    # --------------------------------------------------

    def on_connect(device_id):
        if not ble_ready:
            return

        try:
            # Validate the selected device.
            lock_controller.start_connection(device_id)

            state["scan_status"] = "idle"
            state["connection_message"] = (
                f"Connecting to {lock_controller.device_name}..."
            )

            render()

            # Actual connection is performed by Flutter.
            ble.connect(device_id)

            print(
                f"[BLE] Connection requested: "
                f"{lock_controller.device_name}"
            )

        except Exception as error:
            lock_controller.connection_failed(str(error))

            state["connection_message"] = str(error)

            render()

            print(f"[BLE] Connection error: {error}")

    # --------------------------------------------------
    # DISCONNECT
    # --------------------------------------------------

    def on_disconnect(e):
        if not ble_ready:
            return

        state["connection_message"] = "Disconnecting..."
        render()

        try:
            # Wait for the disconnected event from Dart
            # before resetting the controller.
            ble.disconnect()

            print("[BLE] Disconnect requested.")

        except Exception as error:
            state["connection_message"] = str(error)
            render()

            print(f"[BLE] Disconnect error: {error}")

    # --------------------------------------------------
    # LOCK / UNLOCK
    # --------------------------------------------------

    def on_toggle(e):
        try:
            # Determine the command using the
            # actual ESP32 state.
            command = lock_controller.prepare_toggle_command()

            # Mark the command pending before sending it.
            command = lock_controller.mark_command_pending(command)

            state["connection_message"] = (
                f"Sending {command} command..."
            )

            render()

            ble.write(command)

            print(f"[BLE] Command sent: {command}")

        except Exception as error:
            lock_controller.set_error(error)

            state["connection_message"] = str(error)

            render()

            print(f"[BLE] Lock command error: {error}")

    # --------------------------------------------------
    # BATTERY SIMULATION
    # --------------------------------------------------

    def on_drain(e):
        umbrella.drain()
        render()

    # --------------------------------------------------
    # WEATHER AND NAVIGATION ACTIONS
    # --------------------------------------------------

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

    # --------------------------------------------------
    # WEATHER
    # --------------------------------------------------

    async def refresh_weather():
        state["weather_status"] = "loading"
        render()

        try:
            data = await asyncio.to_thread(
                weather.fetch_weather,
                state["city"],
            )

        except Exception as error:
            state["weather_status"] = "error"
            print(f"[WEATHER] Error: {error}")

        else:
            state.update(data)
            state["weather_status"] = "ok"
            state["weather_updated"] = datetime.now().strftime("%H:%M")
            state["banner_visible"] = True

        render()

    async def weather_loop():
        while True:
            await refresh_weather()
            await asyncio.sleep(600)

    # --------------------------------------------------
    # BLE MESSAGE POLLING
    # --------------------------------------------------

    async def poll_ble_messages():
        while True:
            messages = ble.get_messages()

            for message in messages:
                msg_type = message.get("type")

                print(f"[BLE] Received event: {msg_type}")

                # --------------------------------------
                # BLUETOOTH STATUS
                # --------------------------------------

                if msg_type == "bluetooth_ready":
                    state["bluetooth_status"] = "on"
                    state["bluetooth_message"] = (
                        "Your phone's Bluetooth is ready."
                    )

                    render()

                elif msg_type == "bluetooth_off":
                    state["bluetooth_status"] = "off"
                    state["bluetooth_message"] = (
                        "Turn on Bluetooth to use your umbrella."
                    )

                    # Dart cleans up the connection when Bluetooth
                    # turns off. Synchronize Python as well.
                    lock_controller.disconnect()

                    state["connection_message"] = (
                        "Bluetooth is turned off."
                    )

                    render()

                elif msg_type == "bluetooth_unsupported":
                    state["bluetooth_status"] = "unsupported"
                    state["bluetooth_message"] = message.get(
                        "message",
                        "Bluetooth is not supported.",
                    )

                    render()

                # --------------------------------------
                # SCANNING
                # --------------------------------------

                elif msg_type == "scan_started":
                    state["scan_status"] = "scanning"
                    state["connection_message"] = (
                        "Searching for U-Lock devices..."
                    )

                    render()

                elif msg_type == "device_found":
                    device_id = message.get("device_id")
                    name = message.get("name", "")
                    rssi = message.get("rssi", 0)

                    lock_controller.add_device(
                        device_id,
                        name,
                        rssi,
                    )

                    state["devices"] = lock_controller.get_devices()

                    render()

                elif msg_type == "scan_complete":
                    lock_controller.finish_scan()

                    state["scan_status"] = "complete"

                    devices = lock_controller.get_devices()

                    ulock_devices = [
                        device
                        for device in devices
                        if device["is_ulock"]
                    ]

                    if ulock_devices:
                        state["connection_message"] = (
                            f"Found {len(ulock_devices)} U-Lock device(s)."
                        )
                    else:
                        state["connection_message"] = (
                            "Scan complete. No U-Lock devices found."
                        )

                    render()

                # --------------------------------------
                # CONNECTION
                # --------------------------------------

                elif msg_type == "connected":
                    device_id = message.get("device_id")
                    device_name = message.get("device_name")

                    lock_controller.connection_succeeded(
                        device_id=device_id,
                        device_name=device_name,
                    )

                    state["connection_message"] = (
                        f"Connected to {device_name or 'U-Lock'}."
                    )

                    render()

                elif msg_type == "connection_failed":
                    error = message.get(
                        "message",
                        "Connection failed.",
                    )

                    lock_controller.connection_failed(error)

                    state["connection_message"] = error

                    render()

                elif msg_type == "disconnected":
                    lock_controller.disconnect()

                    state["connection_message"] = (
                        "U-Lock disconnected."
                    )

                    render()

                # --------------------------------------
                # ESP32 NOTIFICATIONS
                # --------------------------------------

                elif msg_type == "notification":
                    notification = message.get("data", "")

                    accepted = lock_controller.process_notification(
                        notification
                    )

                    if accepted:
                        state["connection_message"] = (
                            f"Lock status updated: {notification}"
                        )

                    render()

                # --------------------------------------
                # COMMAND WRITING
                # --------------------------------------

                elif msg_type == "write_success":
                    command = message.get("command", "")

                    state["connection_message"] = (
                        f"{command} command sent. "
                        "Waiting for ESP32 confirmation..."
                    )

                    render()

                elif msg_type == "write_failed":
                    error = message.get(
                        "message",
                        "Command could not be sent.",
                    )

                    lock_controller.command_write_failed(error)

                    state["connection_message"] = error

                    render()

                # --------------------------------------
                # GENERAL ERRORS
                # --------------------------------------

                elif msg_type == "error":
                    error = message.get(
                        "message",
                        "An unknown Bluetooth error occurred.",
                    )

                    lock_controller.set_error(error)

                    if state["bluetooth_status"] == "checking":
                        state["bluetooth_status"] = "error"
                        state["bluetooth_message"] = error

                    state["connection_message"] = error

                    render()

                    print(f"[BLE] Error: {error}")

            await asyncio.sleep(0.2)

    # --------------------------------------------------
    # ACTION DICTIONARY
    # --------------------------------------------------

    act = {
        "toggle": on_toggle,
        "drain": on_drain,
        "close_banner": on_close_banner,
        "refresh": on_refresh,
        "toggle_picker": on_toggle_picker,
        "pick_city": on_pick_city,
        "go": on_go,

        "check_bluetooth": on_check_bluetooth,
        "scan": on_scan,
        "connect": on_connect,
        "disconnect": on_disconnect,
    }

    # --------------------------------------------------
    # HIDE SPLASH SCREEN AFTER 1 SECOND
    # --------------------------------------------------

    async def hide_splash():
        await asyncio.sleep(2)

        splash.visible = False
        render()
    # --------------------------------------------------
    # START APPLICATION
    # --------------------------------------------------

    page.add(ft.SafeArea(content=root, expand=True))
    page.add(ble)

    # Show the initial UI underneath the splash.
    render()

    # Start BLE polling and weather loading immediately.
    page.run_task(poll_ble_messages)
    page.run_task(weather_loop)

    # Keep the logo visible for approximately one second.
    page.run_task(hide_splash)


if __name__ == "__main__":
    ft.run(main)
