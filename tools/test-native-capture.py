#!/usr/bin/python3

import signal
import subprocess

from gi.repository import Gio, GLib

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


def poll_process():
    global result

    if process is None:
        return True

    code = process.poll()

    if code is None:
        return True

    result = code
    print(f"GStreamer exit status: {code}", flush=True)
    loop.quit()
    return False


def stream_added(*args):
    global process

    if process is not None or closed:
        return

    node = args[5].unpack()[0]

    print(f"PipeWire node: {node}", flush=True)

    print("=== PipeWire advertised formats ===", flush=True)

    try:
        subprocess.run(
            ["pw-cli", "enum-params", str(node), "EnumFormat"],
            timeout=3,
            check=False,
        )
    except subprocess.TimeoutExpired:
        print("Format enumeration timed out")

    process = subprocess.Popen([
        "gst-launch-1.0",
        "-v",
        "pipewiresrc",
        f"path={node}",
        "num-buffers=5",
        "!",
        "video/x-raw,width=1280,height=720,max-framerate=30/1",
        "!",
        "fakesink",
        "sync=false",
        "silent=false",
    ])

    GLib.timeout_add(100, poll_process)


def session_closed(*args):
    global closed

    closed = True
    print("Mutter closed the capture session", flush=True)
    loop.quit()


def timed_out():
    print("Capture test timed out", flush=True)
    loop.quit()
    return False


try:
    input("Press Enter to authorize this local virtual display test...")

    session = call(
        "/org/gnome/Mutter/ScreenCast",
        BUS,
        "CreateSession",
        GLib.Variant("(a{sv})", ({},)),
    ).unpack()[0]

    print(f"Session: {session}", flush=True)

    stream = call(
        session,
        SESSION,
        "RecordVirtual",
        GLib.Variant("(a{sv})", ({
            "cursor-mode": GLib.Variant("u", 1),
        },)),
    ).unpack()[0]

    print(f"Stream: {stream}", flush=True)

    subscriptions.append(connection.signal_subscribe(
        BUS,
        STREAM,
        "PipeWireStreamAdded",
        stream,
        None,
        Gio.DBusSignalFlags.NONE,
        stream_added,
    ))

    subscriptions.append(connection.signal_subscribe(
        BUS,
        SESSION,
        "Closed",
        session,
        None,
        Gio.DBusSignalFlags.NONE,
        session_closed,
    ))

    call(session, SESSION, "Start")

    print("Native Mutter capture started", flush=True)

    GLib.timeout_add_seconds(20, timed_out)
    loop.run()

except KeyboardInterrupt:
    print("Interrupted")

finally:
    if process is not None and process.poll() is None:
        process.terminate()

        try:
            process.wait(timeout=3)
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

    print("Capture test finished")

raise SystemExit(result)
