"""PlatformIO post-build step for the custom sensor board (ESP32-C3): writes factory.bin next to firmware.bin.

Unlike the ESP8266, this chip needs four pieces in flash: bootloader, partition table, update-slot selector and
firmware. factory.bin is all four in one file, to be written at address 0 of an ERASED board by tools/provision.py.
It overwrites the saved identity, so it is only for new boards. WiFi updates use firmware.bin.
"""
from pathlib import Path

Import("env")  # noqa: F821  (provided by PlatformIO)


def merge(target, source, env):
    build = Path(env.subst("$BUILD_DIR"))
    boot_app0 = Path(env.PioPlatform().get_package_dir("framework-arduinoespressif32")) / "tools/partitions/boot_app0.bin"
    parts = [(0x0, build / "bootloader.bin"), (0x8000, build / "partitions.bin"), (0xE000, boot_app0),
             (0x10000, build / "firmware.bin")]
    image = bytearray()
    for offset, path in parts:
        data = path.read_bytes()
        if len(image) > offset:
            raise SystemExit(f"factory.bin: {path.name} at {offset:#x} overlaps the piece before it")
        image += b"\xff" * (offset - len(image)) + data
    (build / "factory.bin").write_bytes(image)
    print(f"Wrote {build / 'factory.bin'} ({len(image)} bytes)")


env.AddPostAction("$BUILD_DIR/firmware.bin", merge)  # noqa: F821
