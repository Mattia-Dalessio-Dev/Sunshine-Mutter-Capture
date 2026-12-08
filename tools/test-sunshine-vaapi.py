#!/usr/bin/python3

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

from gi.repository import Gio, GLib

ROOT = Path(__file__).resolve().parents[1]
BINARY = ROOT / "workspace/build/sunshine"

BUS = "org.gnome.Mutter.ScreenCast"
SESSION = BUS + ".Session"
STREAM = BUS + ".Stream"

connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
loop = GLib.MainLoop()

session = None
process = None
subscriptions = []
closed = False
result = 1


def call(path, interface, method, parameters=None):
    return connection.call_sync(
        BUS,
        path,
        interface,
        method,
        parameters,
        None,
        Gio.DBusCallFlags.NONE,
        5000,
        None,
    )


def get_object_serial(node):
    for _ in range(20):
        objects = json.loads(
            subprocess.check_output(
                ["pw-dump"],
                text=True,
                timeout=3,
            )
        )

        matches = [
            obj for obj in objects
            if obj.get("id") == node
            and obj.get("type") == "PipeWire:Interface:Node"
        ]

        if len(matches) == 1:
            serial = matches[0]["info"]["props"].get(
                "object.serial"
            )

            if serial is not None:
                return int(serial)

        time.sleep(0.1)

    raise RuntimeError("Cannot identify Mutter PipeWire node")


def poll_process():
    global result

    code = process.poll()

    if code is None:
        return True

    result = code

    print(
        f"Sunshine exit status: {code}",
        flush=True,
    )

    loop.quit()
    return False


def stream_added(*args):
    global process

    if process is not None or closed:
        return

    try:
        node = args[5].unpack()[0]
        serial = get_object_serial(node)

        print(f"Mutter PipeWire node: {node}", flush=True)
        print(f"PipeWire object serial: {serial}", flush=True)

        env = os.environ.copy()

        env.pop("CONFIGURATION_DIRECTORY", None)

        env.update({
            "XDG_CONFIG_HOME": str(config_root),
            "SUNSHINE_MIGRATE_CONFIG": "0",
            "SUNSHINE_MUTTER_TEST_SERIAL": str(serial),
        })

        process = subprocess.Popen(
            [str(BINARY), str(config_file)],
            env=env,
            cwd=BINARY.parent,
        )

        GLib.timeout_add(100, poll_process)

    except Exception as error:
        print(f"ERROR: {error}", flush=True)
        loop.quit()


def session_closed(*args):
    global closed

    closed = True
    print("Mutter closed the session", flush=True)
    loop.quit()


def timed_out():
    print("Diagnostic timed out", flush=True)
    loop.quit()
    return False


with tempfile.TemporaryDirectory(
    prefix="mutter-vaapi-",
    dir=ROOT / "workspace",
) as directory:

    config_root = Path(directory)
    config_dir = config_root / "sunshine"
    config_dir.mkdir()

    config_file = config_dir / "sunshine.conf"

    (config_dir / "apps.json").write_text(
        '{"env": {}, "apps": []}'
    )

    config_file.write_text(
        "capture = mutter\n"
        "encoder = vaapi\n"
        "adapter_name = /dev/dri/renderD128\n"
        "output_name = MutterVirtualTest\n"
        "hevc_mode = 1\n"
        "av1_mode = 1\n"
        "min_log_level = 0\n"
        "system_tray = disabled\n"
        "upnp = disabled\n"
    )

    try:
        input(
            "Press Enter to authorize the local "
            "Mutter + Sunshine VAAPI test..."
        )

        session = call(
            "/org/gnome/Mutter/ScreenCast",
            BUS,
            "CreateSession",
            GLib.Variant("(a{sv})", ({},)),
        ).unpack()[0]

        stream = call(
            session,
            SESSION,
            "RecordVirtual",
            GLib.Variant("(a{sv})", ({
                "cursor-mode": GLib.Variant("u", 1),
            },)),
        ).unpack()[0]

        subscriptions.append(
            connection.signal_subscribe(
                BUS,
                STREAM,
                "PipeWireStreamAdded",
                stream,
                None,
                Gio.DBusSignalFlags.NONE,
                stream_added,
            )
        )

        subscriptions.append(
            connection.signal_subscribe(
                BUS,
                SESSION,
                "Closed",
                session,
                None,
                Gio.DBusSignalFlags.NONE,
                session_closed,
            )
        )

        call(session, SESSION, "Start")

        GLib.timeout_add_seconds(90, timed_out)
        loop.run()

    except KeyboardInterrupt:
        print("Interrupted")

    finally:
        if process is not None and process.poll() is None:
            process.terminate()

            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

        if session and not closed:
            try:
                call(session, SESSION, "Stop")
            except GLib.Error as error:
                print(f"Stop: {error}")

        for subscription in subscriptions:
            connection.signal_unsubscribe(subscription)

        print("Temporary capture session cleaned up")

raise SystemExit(result)
