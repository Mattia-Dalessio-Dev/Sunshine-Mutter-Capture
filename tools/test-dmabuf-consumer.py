#!/usr/bin/python3

import sys
import gi

gi.require_version("Gst", "1.0")
gi.require_version("GstAllocators", "1.0")

from gi.repository import Gst, GstAllocators

Gst.init(None)

node = int(sys.argv[1])

pipeline = Gst.parse_launch(
    f"pipewiresrc path={node} always-copy=false ! "
    "video/x-raw(memory:DMABuf),"
    "format=DMA_DRM,drm-format=XR24,"
    "width=1280,height=720,max-framerate=30/1 ! "
    "appsink name=sink sync=false max-buffers=2 drop=true"
)

sink = pipeline.get_by_name("sink")
result = 1

try:
    pipeline.set_state(Gst.State.PLAYING)

    sample = sink.emit(
        "try-pull-sample",
        8 * Gst.SECOND,
    )

    if sample is None:
        bus = pipeline.get_bus()
        message = bus.pop_filtered(Gst.MessageType.ERROR)

        if message:
            error, debug = message.parse_error()
            print("GStreamer error:", error)
            print("Debug:", debug)

        raise RuntimeError("No sample received")

    buffer = sample.get_buffer()

    print("=== Negotiated caps ===")
    print(sample.get_caps().to_string())

    print("=== Buffer memory ===")
    print("Buffer size:", buffer.get_size())
    print("Memory blocks:", buffer.n_memory())

    checks = []

    for index in range(buffer.n_memory()):
        memory = buffer.peek_memory(index)
        dmabuf = GstAllocators.is_dmabuf_memory(memory)

        checks.append(dmabuf)

        print(f"Memory {index}: DMA-BUF={dmabuf}")

    if checks and all(checks):
        print("PASS: Received DMA-BUF-backed framebuffer")
        result = 0
    else:
        print("FAIL: Frame is not entirely DMA-BUF-backed")

finally:
    pipeline.set_state(Gst.State.NULL)

raise SystemExit(result)
