import json
import struct
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ota_keys  # noqa: E402
import ota_publish as op  # noqa: E402


@pytest.fixture(scope="module")
def key(tmp_path_factory):
    k = tmp_path_factory.mktemp("k") / "test-private.pem"
    subprocess.run(["openssl", "genrsa", "-out", str(k), "2048"], check=True, capture_output=True)
    return k


def fake_bin(tmp_path, version="0.7.1"):
    b = tmp_path / "firmware.bin"
    b.write_bytes(b"\xe9" + b"\x00" * 100 + f"fw={version}".encode() + b"\x11" * 1000)
    return b


def test_signed_image_layout_and_manifest(tmp_path, key):
    out = tmp_path / "out"
    m = op.build(fake_bin(tmp_path), "0.7.1", key, "bench", 0, ["esp8266-11001626"], out, "prosefire")
    img = (out / "prosefire-0.7.1.bin.signed").read_bytes()
    raw = fake_bin(tmp_path).read_bytes()
    (n,) = struct.unpack("<L", img[-4:])
    assert n == 256  # RSA-2048
    assert img[:len(raw)] == raw and len(img) == len(raw) + 256 + 4
    pub = op.public_from_private(key)
    assert op.verify_signed(img, pub)
    tampered = bytearray(img)
    tampered[50] ^= 1
    assert not op.verify_signed(bytes(tampered), pub)
    man = json.loads((out / "manifest.json").read_text())
    assert man == m
    assert man["path"] == "/fw/prosefire-0.7.1.bin.signed" and man["size"] == len(img)
    assert man["stage"] == "bench" and man["bench"] == ["esp8266-11001626"]


def test_refuses_wrong_version_or_not_firmware(tmp_path, key):
    with pytest.raises(SystemExit):
        op.build(fake_bin(tmp_path, "0.7.0"), "0.7.1", key, "all", 0, [], tmp_path / "o", "p")
    bad = tmp_path / "bad.bin"
    bad.write_bytes(b"MZ not esp 0.7.1")
    with pytest.raises(SystemExit):
        op.build(bad, "0.7.1", key, "all", 0, [], tmp_path / "o", "p")


def test_unsigned_only_on_bench(tmp_path):
    m = op.build(fake_bin(tmp_path), "0.7.1", None, "bench", 0, ["esp8266-1"], tmp_path / "o", "p", unsigned=True)
    assert "UNSIGNED" in m["path"]
    with pytest.raises(SystemExit):
        op.build(fake_bin(tmp_path), "0.7.1", None, "all", 0, [], tmp_path / "o2", "p", unsigned=True)


def test_cli_guards(tmp_path):
    with pytest.raises(SystemExit):
        op.main(["--env", "dev", "--stage", "bench", "--out", str(tmp_path)])  # bench needs device IDs
    with pytest.raises(SystemExit):
        op.main(["--env", "release", "--stage", "all", "--key", str(tmp_path / "ota-dev-private.pem")])
    with pytest.raises(SystemExit):
        op.main(["--env", "dev", "--stage", "bench", "--bench", "not-an-id"])


def test_version_read_from_config(tmp_path):
    c = tmp_path / "config.h"
    c.write_text('#define FW_VERSION "1.2.3"\n')
    assert op.fw_version(c) == "1.2.3"


def test_key_source_file_is_public_only(key):
    src = ota_keys.cpp_source("otaDevPublicKeyPem", ota_keys.public_pem(key), "note")
    assert "BEGIN PUBLIC KEY" in src and "PRIVATE" not in src
    assert "PROGMEM" in src and "otaDevPublicKeyPem()" in src


def test_release_key_needs_the_founder(capsys):
    assert ota_keys.main(["release"]) == 2
    assert "founder" in capsys.readouterr().out


def test_refuses_a_key_the_firmware_does_not_know(tmp_path, key):
    other = tmp_path / "other-private.pem"
    subprocess.run(["openssl", "genrsa", "-out", str(other), "2048"], check=True, capture_output=True)
    with pytest.raises(SystemExit):
        op.build(fake_bin(tmp_path), "0.7.1", key, "all", 0, [], tmp_path / "o", "p",
                 device_public_pem=op.public_from_private(other))
    assert not (tmp_path / "o" / "manifest.json").exists()
    m = op.build(fake_bin(tmp_path), "0.7.1", key, "all", 0, [], tmp_path / "o", "p",
                 device_public_pem=op.public_from_private(key))
    assert m["stage"] == "all"


# ---- Custom sensor board (ESP32-C3): other signature format, own folder ----

def fake_c3_bin(tmp_path, version="0.8.1", chip_id=5):
    b = tmp_path / "c3.bin"
    b.write_bytes(b"\xe9" + b"\0" * 11 + bytes([chip_id, 0]) + b"\0" * 18 + b"\x32\x54\xcd\xab" + b"\0" * 60
                  + f"fw={version}".encode() + b"\x22" * 1000)
    return b


def test_sensor_board_image_layout_and_manifest(tmp_path, key):
    out = tmp_path / "out"
    m = op.build(fake_c3_bin(tmp_path), "0.8.1", key, "bench", 0, ["esp32-402719235"], out, "prosefire-sensor-board",
                 chip="esp32c3")
    img = (out / "prosefire-sensor-board-0.8.1.bin.signed").read_bytes()
    raw = fake_c3_bin(tmp_path).read_bytes()
    assert img[:len(raw)] == raw and len(img) == len(raw) + 512 and img[-256:] == b"\0" * 256
    assert m["path"] == "/fw/esp32c3/prosefire-sensor-board-0.8.1.bin.signed" and m["size"] == len(img)
    pub = op.public_from_private(key)
    assert op.verify_signed(img, pub, "esp32c3")
    for at in (50, len(raw) + 10):  # firmware or signature changed
        bad = bytearray(img)
        bad[at] ^= 1
        assert not op.verify_signed(bytes(bad), pub, "esp32c3")


def test_each_chip_only_gets_its_own_firmware(tmp_path, key):
    with pytest.raises(SystemExit):
        op.build(fake_c3_bin(tmp_path), "0.8.1", key, "all", 0, [], tmp_path / "o", "p")
    with pytest.raises(SystemExit):
        op.build(fake_bin(tmp_path, "0.8.1"), "0.8.1", key, "all", 0, [], tmp_path / "o", "p", chip="esp32c3")
    with pytest.raises(SystemExit):  # another ESP32 type
        op.build(fake_c3_bin(tmp_path, chip_id=9), "0.8.1", key, "all", 0, [], tmp_path / "o", "p", chip="esp32c3")
    assert not (tmp_path / "o").exists()


def test_sensor_board_cli_guards(tmp_path):
    with pytest.raises(SystemExit, match="esp32-"):
        op.main(["--env", "dev-sensor-board", "--stage", "bench", "--bench", "esp8266-11001626"])
    with pytest.raises(SystemExit, match="esp8266-"):
        op.main(["--env", "dev", "--stage", "bench", "--bench", "esp32-1"])
    with pytest.raises(SystemExit, match="dev key"):
        op.main(["--env", "release-sensor-board", "--stage", "all", "--key", str(tmp_path / "ota-dev-private.pem")])


def test_slot_size_matches_the_partition_table_and_firmware():
    csv = (op.ROOT / "firmware" / "partitions_sensor_board.csv").read_text()
    slots = [ln.split(",")[4].strip() for ln in csv.splitlines() if ln.startswith("app")]
    assert [int(s, 0) for s in slots] == [op.SLOT_SIZE] * 2
    h = (op.ROOT / "firmware/lib/core/src/ota_slots.h").read_text()
    assert "kSlotSize = 0x1D0000" in h and "kSlotSignatureBlock = 512" in h and op.SLOT_SIZE == 0x1D0000
