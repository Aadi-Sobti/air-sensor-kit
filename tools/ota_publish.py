#!/usr/bin/env python3
"""Sign a firmware build and write the OTA manifest that sensors check (OTA = updating sensors over WiFi).

  python3 tools/ota_publish.py --env dev --stage bench --bench esp8266-11001626
  python3 tools/ota_publish.py --env dev --stage canary --canary-percent 10
  python3 tools/ota_publish.py --env dev --stage all
  python3 tools/ota_publish.py --env dev-sensor-board --stage bench --bench esp32-123456789   # custom sensor board

Then deploy Hosting (dev: `firebase deploy --only hosting --project prosefire-dev`; prod: founder only).
Output goes to web/public/fw/ (gitignored; the web build copies it to the site): <name>-<version>.bin.signed and
manifest.json. The custom sensor board (ESP32-C3) has its own folder and manifest, fw/esp32c3/, so neither chip is ever
offered the other's image. Rollout order (firmware spec): bench boards -> canary slice -> all. There is no automatic rollback,
so a version reaches "canary" only after it ran on the bench boards.

Signed image format (ESP8266 Arduino core, tools/signing.py + Updater.cpp): firmware.bin, then the RSA signature
of SHA-256(firmware.bin) (PKCS#1 v1.5, `openssl dgst -sha256 -sign`), then the signature length as a 32-bit
little-endian number. The sensor checks it before it will boot the new image.

ESP32-C3 format (its Arduino core's Updater + our second check, firmware/lib/core/src/ota_slots.h): firmware.bin, then
the RSA-PSS signature (SHA-256, longest salt), then zero bytes up to 512. Same key as the ESP8266 (founder decision
2026-12-23). NOT TESTED ON HARDWARE: no board exists yet.

--unsigned writes an UNSIGNED image (bench stage only), to prove sensors reject it (M9 acceptance).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web" / "public" / "fw"
MAX_IMAGE = 1044464  # max program size of the 4m1m layout (platformio size report)
SLOT_SIZE = 0x1D0000  # ESP32-C3: one update slot (firmware/partitions_sensor_board.csv)
SIG_BLOCK = 512  # ESP32-C3: signature + zero padding
PSS = ["-sigopt", "rsa_padding_mode:pss", "-sigopt", "rsa_pss_saltlen:222"]  # 222 = longest for RSA-2048 + SHA-256
ENVS = {"dev": "esp8266", "release": "esp8266", "dev-sensor-board": "esp32c3", "release-sensor-board": "esp32c3"}
ID_RE = {"esp8266": r"esp8266-\d{1,10}", "esp32c3": r"esp32-\d{1,10}"}


def fw_version(config_h: Path) -> str:
    m = re.search(r'#define\s+FW_VERSION\s+"(\d+\.\d+\.\d+)"', config_h.read_text())
    if not m:
        raise SystemExit("FW_VERSION not found in firmware/src/config.h")
    return m.group(1)


def chip_of(data: bytes) -> str | None:
    """Which chip a firmware.bin is for, from its header (both kinds start with 0xE9)."""
    if len(data) < 48 or data[0] != 0xE9:
        return None
    if data[32:36] == b"\x32\x54\xcd\xab":  # ESP-IDF app description
        return "esp32c3" if data[12:14] == b"\x05\x00" else None  # chip ID 5 = ESP32-C3
    return "esp8266"


def sign_pss(data: bytes, private_key: Path) -> bytes:
    sig = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(private_key), *PSS], input=data, check=True,
                         capture_output=True).stdout
    return data + sig.ljust(SIG_BLOCK, b"\0")


def sign(data: bytes, private_key: Path) -> bytes:
    sig = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(private_key)], input=data, check=True,
                         capture_output=True).stdout
    return data + sig + struct.pack("<L", len(sig))


def public_from_private(private_key: Path) -> bytes:
    return subprocess.run(["openssl", "rsa", "-in", str(private_key), "-pubout"], check=True, capture_output=True).stdout


def verify_signed(image: bytes, public_pem: bytes, chip: str = "esp8266") -> bool:
    """Checks the image the way the sensor will: split off the signature, verify it with the sensor's public key."""
    if chip == "esp32c3":
        body, sig, opts = image[:-SIG_BLOCK], image[-SIG_BLOCK:][:256], PSS
    else:
        (n,) = struct.unpack("<L", image[-4:])
        body, sig, opts = image[:-4 - n], image[-4 - n:-4], []
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "pub.pem").write_bytes(public_pem)
        (Path(d) / "sig").write_bytes(sig)
        r = subprocess.run(["openssl", "dgst", "-sha256", "-verify", str(Path(d) / "pub.pem"), "-signature",
                            str(Path(d) / "sig"), *opts], input=body, capture_output=True)
    return r.returncode == 0


def build(binary: Path, version: str, key: Path | None, stage: str, canary_percent: int, bench: list[str],
          out: Path, name: str, unsigned: bool = False, device_public_pem: bytes | None = None,
          chip: str = "esp8266") -> dict:
    """device_public_pem: the key built into the sensors' firmware (firmware/keys/). The image is verified against IT,
    so a regenerated private key that the firmware doesn't know can't be published by mistake."""
    data = binary.read_bytes()
    if chip_of(data) != chip:
        raise SystemExit(f"{binary} doesn't look like firmware for this board ({chip})")
    if version.encode() not in data:
        raise SystemExit(f"{binary} doesn't contain version {version}: rebuild it after changing FW_VERSION")
    if unsigned:
        if stage != "bench":
            raise SystemExit("--unsigned is a bench-only test")
        image, fname = data, f"{name}-{version}-UNSIGNED-test.bin"
    else:
        image = sign_pss(data, key) if chip == "esp32c3" else sign(data, key)
        pub = device_public_pem if device_public_pem is not None else public_from_private(key)
        if not verify_signed(image, pub, chip):
            raise SystemExit("the signature doesn't match the key built into the firmware (firmware/keys/); "
                             "nothing written. Was the key regenerated without rebuilding the firmware?")
        fname = f"{name}-{version}.bin.signed"
    limit = SLOT_SIZE if chip == "esp32c3" else MAX_IMAGE
    if len(image) > limit:
        raise SystemExit(f"image is {len(image)} bytes, over the {limit}-byte limit")
    folder = "/fw/esp32c3/" if chip == "esp32c3" else "/fw/"  # firmware: core::kSlotImagePrefix
    manifest = {"version": version, "path": f"{folder}{fname}", "size": len(image), "stage": stage,
                "canary_percent": canary_percent, "bench": bench, "sha256": hashlib.sha256(image).hexdigest()}
    out.mkdir(parents=True, exist_ok=True)
    (out / fname).write_bytes(image)
    (out / "manifest.json").write_text(json.dumps(manifest, separators=(",", ":")) + "\n")
    return manifest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env", choices=list(ENVS), required=True, help="which PlatformIO build to publish")
    ap.add_argument("--key", help="private key (default: secrets/ota-dev- or ota-release-private.pem)")
    ap.add_argument("--stage", choices=["bench", "canary", "all"], required=True)
    ap.add_argument("--canary-percent", type=int, default=0)
    ap.add_argument("--bench", nargs="*", default=[], help="device IDs that get bench builds")
    ap.add_argument("--unsigned", action="store_true", help="bench test: publish an UNSIGNED image")
    ap.add_argument("--out", help="default: web/public/fw (sensor board: web/public/fw/esp32c3)")
    args = ap.parse_args(argv)
    if not 0 <= args.canary_percent <= 100:
        raise SystemExit("--canary-percent must be 0..100")
    if args.stage == "bench" and not args.bench:
        raise SystemExit("--stage bench needs --bench <device IDs>")
    chip = ENVS[args.env]
    if any(not re.fullmatch(ID_RE[chip], b) for b in args.bench):
        raise SystemExit("--bench takes this board's device IDs, like "
                         + ("esp32-123456789" if chip == "esp32c3" else "esp8266-11001626"))
    kind = "dev" if args.env.startswith("dev") else "release"
    key = Path(args.key) if args.key else ROOT / "secrets" / f"ota-{kind}-private.pem"
    if kind == "release" and "dev" in key.name:
        raise SystemExit("refusing to sign a release build with the dev key")
    if not args.unsigned and not key.exists():
        raise SystemExit(f"{key} not found (create it with tools/ota_keys.py {kind})")
    version = fw_version(ROOT / "firmware" / "src" / "config.h")
    binary = ROOT / "firmware" / ".pio" / "build" / args.env / "firmware.bin"
    pub_file = ROOT / "firmware" / "keys" / f"ota_{kind}_public.pem"
    if not args.unsigned and not pub_file.exists():
        raise SystemExit(f"{pub_file} not found: the firmware has no key for this build type")
    m = build(binary, version, None if args.unsigned else key, args.stage, args.canary_percent, args.bench,
              Path(args.out) if args.out else OUT / "esp32c3" if chip == "esp32c3" else OUT,
              "prosefire-sensor-board" if chip == "esp32c3" else "prosefire", args.unsigned,
              None if args.unsigned else pub_file.read_bytes(), chip)
    print(f"Wrote {m['path']} ({m['size']} bytes) and manifest.json: version {m['version']}, stage {m['stage']}"
          + (f" {m['canary_percent']}%" if m["stage"] == "canary" else "")
          + (f", bench {', '.join(m['bench'])}" if m["bench"] else ""))
    print("Next: deploy Hosting so sensors see it (dev: firebase deploy --only hosting --project prosefire-dev).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
