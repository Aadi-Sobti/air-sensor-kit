#!/usr/bin/env python3
"""Release-build guard (run in CI after building every release env: `release` for v1 kits, `release-sensor-board` for
the custom sensor board; any env named release* or built with FW_ENV="release" is checked).

Fails if release firmware could contain dev-only behavior:
  1. the resolved build_flags of a release env (incl. [env] and ${section.option} references) contain a
     DEV_ or FAKE_PMS flag, or an ESP32 release env lacks UPDATE_SIGN (its updater would accept unsigned updates),
  2. a source file compiled into release (firmware/src except src/dev/, firmware/lib) mentions
     setInsecure, http://, or a DEV_ / FAKE_PMS macro,
  3. a built release firmware.bin (or the sensor board's factory.bin) contains "http://", or firmware.elf's symbols contain setInsecure
     (a flashed .bin carries no symbol names, so the ELF is the only place a linked-in call shows up).
     Debug sections are skipped: they name every function a header declares, linked in or not.
     Both skipped with --no-bin. The ELF check also covers third-party libraries.
Dev-only code must live in firmware/src/dev/, which the release env excludes.

Allowlist: exactly "http://192.168.4.1/", the sensor's own setup access point (captive-portal redirect). It is
served by the device to a phone joined to the device's WPA2 setup network; no data goes over the internet, and
HTTPS is impossible there (no certificate for a local IP, no internet to validate one).
"""
from __future__ import annotations

import argparse
import configparser
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWED_HTTP = "http://192.168.4.1/"
SRC_FORBIDDEN = re.compile(r"setInsecure|http://(?!192\.168\.4\.1/)|\bDEV_[A-Z0-9_]*|\bFAKE_PMS\b")
FLAG_FORBIDDEN = re.compile(r"DEV_|FAKE_PMS")
BIN_FORBIDDEN = (b"http://",)
ELF_FORBIDDEN = (b"setInsecure",)
REF_RE = re.compile(r"\$\{([^.}]+)\.([^}]+)\}")
SIGN_FLAG = re.compile(r"-D\s*UPDATE_SIGN\b")
RELEASE_FLAG = re.compile(r"""FW_ENV=[\\"']*release\b""")
SRC_EXTS = {".c", ".cpp", ".h", ".hpp", ".ino"}


def resolved_option(ini: Path, env: str, option: str) -> str:
    """An option of [env:<env>] as PlatformIO sees it: [env] base + `extends` + ${sect.opt} expansion."""
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.read(ini)

    def get(section: str, option: str, depth: int = 0) -> str:
        if depth > 10:
            raise ValueError("platformio.ini: reference loop")
        if cp.has_option(section, option):
            raw = cp.get(section, option)
        elif cp.has_option(section, "extends"):
            raw = "\n".join(get(s.strip(), option, depth + 1) for s in cp.get(section, "extends").split(","))
        else:
            raw = ""
        return REF_RE.sub(lambda m: get(m.group(1), m.group(2), depth + 1), raw)

    section = f"env:{env}"
    own = get(section, option)
    base = get("env", option) if cp.has_section("env") and section != "env" else ""
    return base + "\n" + own


def resolved_flags(ini: Path, env: str = "release") -> str:
    return resolved_option(ini, env, "build_flags")


def release_envs(ini: Path) -> list[str]:
    """Every env that builds release firmware, by name or by flag, so a new one can't be forgotten here."""
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.read(ini)
    envs = [s[4:] for s in cp.sections() if s.startswith("env:")]
    found = [e for e in envs if e.startswith("release") or RELEASE_FLAG.search(resolved_flags(ini, e))]
    return found or ["release"]


def check_flags(ini: Path) -> list[str]:
    problems = []
    for env in release_envs(ini):
        flags = resolved_flags(ini, env)
        m = FLAG_FORBIDDEN.search(flags)
        if m:
            problems.append(f"{ini}: resolved [env:{env}] build_flags contain '{m.group(0)}'")
        if "espressif32" in resolved_option(ini, env, "platform") and not SIGN_FLAG.search(flags):
            problems.append(f"{ini}: [env:{env}] lacks -DUPDATE_SIGN: its updater would accept unsigned updates")
    return problems


def release_sources(fw: Path):
    for base in (fw / "src", fw / "lib"):
        if not base.exists():
            continue
        for p in sorted(base.rglob("*")):
            if p.suffix in SRC_EXTS and (fw / "src" / "dev") not in p.parents:
                yield p


def check_sources(fw: Path) -> list[str]:
    problems = []
    for p in release_sources(fw):
        for n, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            m = SRC_FORBIDDEN.search(line)
            if m:
                problems.append(f"{p.relative_to(fw.parent)}:{n}: '{m.group(0)}' outside src/dev/")
    return problems


def without_debug_info(elf: bytes) -> bytes:
    """A 32-bit little-endian ELF with its .debug* sections blanked. Anything else is returned unchanged, so a file this
    can't read is scanned in full. Fails if there is no symbol table, because then nothing would show up."""
    if len(elf) < 52 or elf[:6] != b"\x7fELF\x01\x01":
        return elf
    shoff, = struct.unpack_from("<I", elf, 32)
    size, count, names_at = struct.unpack_from("<HHH", elf, 46)
    heads = [struct.unpack_from("<6I", elf, shoff + i * size) for i in range(count)]
    names = heads[names_at][4]
    if not any(h[1] == 2 for h in heads):  # SHT_SYMTAB
        raise ValueError("no symbol table")
    out = bytearray(elf)
    for name, _type, _flags, _addr, offset, length in heads:
        if elf[names + name:names + name + 6] == b".debug":
            out[offset:offset + length] = bytes(length)
    return bytes(out)


def scan_file(path: Path, needles) -> list[str]:
    if not path.exists():
        return [f"{path} not found: build it first (pio run -d firmware -e {path.parent.name})"]
    data = path.read_bytes()
    try:
        data = without_debug_info(data)
    except (ValueError, struct.error, IndexError) as e:
        return [f"{path}: can't be checked ({e})"]
    data = data.replace(ALLOWED_HTTP.encode(), b"")
    return [f"{path}: contains {s.decode()!r}" for s in needles if s in data]


def dev_key_marker(fw: Path) -> bytes | None:
    """A distinctive line of the dev OTA public key: a release build must never trust the dev key (M9)."""
    pem = fw / "keys" / "ota_dev_public.pem"
    if not pem.exists():
        return None
    lines = [ln for ln in pem.read_text().splitlines() if ln and not ln.startswith("-----")]
    return lines[1].encode() if len(lines) > 2 else None


def check_bin(build_dir: Path, fw: Path | None = None) -> list[str]:
    problems = scan_file(build_dir / "firmware.bin", BIN_FORBIDDEN) + \
        scan_file(build_dir / "firmware.elf", ELF_FORBIDDEN)
    factory = build_dir / "factory.bin"  # sensor board only: firmware.bin + bootloader etc., flashed when packing
    if factory.exists():
        problems += scan_file(factory, BIN_FORBIDDEN)
    marker = dev_key_marker(fw) if fw else None
    for binf in (build_dir / "firmware.bin", factory):
        if marker and binf.exists() and marker in binf.read_bytes():
            problems.append(f"{binf}: contains the DEV OTA signing key (release builds must not trust it)")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--firmware-dir", default=str(ROOT / "firmware"))
    ap.add_argument("--no-bin", action="store_true", help="skip the built-binary check")
    ap.add_argument("--env", action="append", help="check only this env's built files (repeatable; CI builds the two "
                                                   "boards in separate jobs). Flags and sources are always all checked.")
    args = ap.parse_args(argv)
    fw = Path(args.firmware_dir)
    known = release_envs(fw / "platformio.ini")
    envs = args.env or known
    problems = check_flags(fw / "platformio.ini") + check_sources(fw)
    problems += [f"--env {e}: not a release env" for e in envs if e not in known]
    if not args.no_bin:
        for env in envs:
            problems += check_bin(fw / ".pio" / "build" / env, fw)
    if problems:
        print("[release-guard] FAIL")
        for p in problems:
            print("  " + p)
        return 1
    print("[release-guard] OK: no DEV_/FAKE_PMS flags, setInsecure, http://, or dev OTA key in: "
          + ", ".join(envs) + (" (built files not checked)" if args.no_bin else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
