from pathlib import Path

import check_release as cr

INI_OK = """
[env:release]
build_flags =
    -Wall
    -DFW_ENV=\\"release\\"
[env:dev]
build_flags = -DDEV_BUILD=1
"""


def make_fw(tmp_path: Path, ini=INI_OK, main="int x;\n", dev="const char* u = \"http://10.0.0.2\";\n"):
    fw = tmp_path / "firmware"
    (fw / "src" / "dev").mkdir(parents=True)
    (fw / "lib" / "core").mkdir(parents=True)
    (fw / "platformio.ini").write_text(ini)
    (fw / "src" / "main.cpp").write_text(main)
    (fw / "src" / "dev" / "dev.cpp").write_text(dev)
    return fw


def test_clean_tree_passes_and_dev_folder_is_ignored(tmp_path):
    fw = make_fw(tmp_path)
    assert cr.main(["--firmware-dir", str(fw), "--no-bin"]) == 0


def test_dev_flag_in_release_fails(tmp_path):
    fw = make_fw(tmp_path, ini=INI_OK.replace("-Wall", "-Wall -DDEV_BUILD=1", 1))
    assert cr.main(["--firmware-dir", str(fw), "--no-bin"]) == 1


def test_set_insecure_outside_dev_fails(tmp_path, capsys):
    fw = make_fw(tmp_path, main="client.setInsecure();\n")
    assert cr.main(["--firmware-dir", str(fw), "--no-bin"]) == 1
    assert "main.cpp:1" in capsys.readouterr().out


def test_http_url_outside_dev_fails(tmp_path):
    fw = make_fw(tmp_path, main='auto u = "http://example.org";\n')
    assert cr.main(["--firmware-dir", str(fw), "--no-bin"]) == 1


def test_dev_macro_outside_dev_fails(tmp_path):
    fw = make_fw(tmp_path, main="#ifdef DEV_BUILD\n#endif\n")
    assert cr.main(["--firmware-dir", str(fw), "--no-bin"]) == 1


def test_binary_and_elf_check(tmp_path):
    fw = make_fw(tmp_path)
    assert cr.main(["--firmware-dir", str(fw)]) == 1  # missing build outputs
    b = fw / ".pio" / "build" / "release"
    b.mkdir(parents=True)
    (b / "firmware.bin").write_bytes(b"\x00\x01https://ok\x00")
    (b / "firmware.elf").write_bytes(b"\x7fELF..._ZN11WiFiClient7connectEv\x00")
    assert cr.main(["--firmware-dir", str(fw)]) == 0
    (b / "firmware.bin").write_bytes(b"\x00http://bad\x00")
    assert cr.main(["--firmware-dir", str(fw)]) == 1
    (b / "firmware.bin").write_bytes(b"\x00ok\x00")
    # mangled symbol of a linked-in BearSSL::WiFiClientSecure::setInsecure()
    (b / "firmware.elf").write_bytes(b"\x7fELF..._ZN7BearSSL16WiFiClientSecure11setInsecureEv\x00")
    assert cr.main(["--firmware-dir", str(fw)]) == 1


INI_INHERIT = """
[env]
build_flags = {env_flag}
[common]
build_flags = -Wall {common_flag}
[env:release]
extends = common
build_flags =
    ${{common.build_flags}}
    -DFW_ENV=\\"release\\"
"""


def test_dev_flag_inherited_from_common_section_fails(tmp_path):
    fw = make_fw(tmp_path, ini=INI_INHERIT.format(env_flag="", common_flag="-DDEV_BUILD"))
    assert cr.main(["--firmware-dir", str(fw), "--no-bin"]) == 1


def test_dev_flag_in_global_env_section_fails(tmp_path):
    fw = make_fw(tmp_path, ini=INI_INHERIT.format(env_flag="-DFAKE_PMS", common_flag=""))
    assert cr.main(["--firmware-dir", str(fw), "--no-bin"]) == 1


def test_clean_inherited_flags_pass(tmp_path):
    fw = make_fw(tmp_path, ini=INI_INHERIT.format(env_flag="-Os", common_flag="-Wextra"))
    assert cr.main(["--firmware-dir", str(fw), "--no-bin"]) == 0


def test_fake_pms_macro_outside_dev_fails(tmp_path):
    fw = make_fw(tmp_path, main="#if FAKE_PMS\n#endif\n")
    assert cr.main(["--firmware-dir", str(fw), "--no-bin"]) == 1


def test_real_platformio_ini_resolves():
    flags = cr.resolved_flags(cr.ROOT / "firmware" / "platformio.ini")
    assert "-Wall" in flags and "release" in flags and "DEV_" not in flags


def test_only_the_local_setup_ap_address_is_allowed(tmp_path):
    fw = make_fw(tmp_path, main='const char* u = "http://192.168.4.1/";\n')
    assert cr.main(["--firmware-dir", str(fw), "--no-bin"]) == 0
    for bad in ['"http://192.168.4.10/"', '"http://192.168.1.1/"', '"http://example.org"', '"http://192.168.4.1:8080/"']:
        fw2 = make_fw(tmp_path / bad.strip('"').replace("/", "_").replace(":", "_"), main=f"auto u = {bad};\n")
        assert cr.main(["--firmware-dir", str(fw2), "--no-bin"]) == 1, bad
    b = fw / ".pio" / "build" / "release"
    b.mkdir(parents=True)
    (b / "firmware.elf").write_bytes(b"\x7fELF")
    (b / "firmware.bin").write_bytes(b"\x00http://192.168.4.1/\x00")
    assert cr.main(["--firmware-dir", str(fw)]) == 0
    (b / "firmware.bin").write_bytes(b"\x00http://192.168.4.1/\x00http://x.org\x00")
    assert cr.main(["--firmware-dir", str(fw)]) == 1


def test_dev_ota_key_in_release_binary_fails(tmp_path):
    fw = tmp_path / "fw"
    (fw / "keys").mkdir(parents=True)
    (fw / "keys" / "ota_dev_public.pem").write_text(
        "-----BEGIN PUBLIC KEY-----\nAAAAfirstline\nBBBBdistinctivesecondline\nCCCCthird\n-----END PUBLIC KEY-----\n")
    build = tmp_path / "build"
    build.mkdir()
    (build / "firmware.elf").write_bytes(b"elf")
    (build / "firmware.bin").write_bytes(b"\xe9 clean image")
    assert cr.check_bin(build, fw) == []
    (build / "firmware.bin").write_bytes(b"\xe9 ... BBBBdistinctivesecondline ...")
    assert any("DEV OTA" in p for p in cr.check_bin(build, fw))


INI_TWO = INI_OK + """
[board_common]
platform = espressif32@8.0.0
build_flags = {sign}
[env:release-sensor-board]
extends = board_common
build_flags =
    ${{board_common.build_flags}}
    -DFW_ENV=\\"release\\" {extra}
"""


def test_every_release_env_is_checked(tmp_path, capsys):
    ini = INI_TWO.format(sign="-DUPDATE_SIGN=1", extra="")
    fw = make_fw(tmp_path, ini=ini)
    assert cr.release_envs(fw / "platformio.ini") == ["release", "release-sensor-board"]
    assert cr.main(["--firmware-dir", str(fw), "--no-bin"]) == 0
    fw2 = make_fw(tmp_path / "2", ini=INI_TWO.format(sign="-DUPDATE_SIGN=1", extra="-DDEV_BUILD=1"))
    assert cr.main(["--firmware-dir", str(fw2), "--no-bin"]) == 1
    assert "env:release-sensor-board" in capsys.readouterr().out
    # Both builds must exist and be clean, including the file flashed when packing.
    for env in ("release", "release-sensor-board"):
        assert cr.main(["--firmware-dir", str(fw)]) == 1
        b = fw / ".pio" / "build" / env
        b.mkdir(parents=True)
        (b / "firmware.bin").write_bytes(b"ok")
        (b / "firmware.elf").write_bytes(b"\x7fELF")
    assert cr.main(["--firmware-dir", str(fw)]) == 0
    (b / "factory.bin").write_bytes(b"\0http://bad\0")
    assert cr.main(["--firmware-dir", str(fw)]) == 1


def test_esp32_release_without_signed_updates_fails(tmp_path, capsys):
    fw = make_fw(tmp_path, ini=INI_TWO.format(sign="-Wall", extra=""))
    assert cr.main(["--firmware-dir", str(fw), "--no-bin"]) == 1
    assert "UPDATE_SIGN" in capsys.readouterr().out


def test_release_env_is_found_by_its_flag_too(tmp_path):
    ini = INI_OK + '\n[env:kit-2]\nbuild_flags = -DFW_ENV=\\"release\\" -DFAKE_PMS\n'
    fw = make_fw(tmp_path, ini=ini)
    assert cr.release_envs(fw / "platformio.ini") == ["release", "kit-2"]
    assert cr.main(["--firmware-dir", str(fw), "--no-bin"]) == 1


def test_real_release_envs_leave_out_dev_code():
    ini = cr.ROOT / "firmware" / "platformio.ini"
    assert cr.release_envs(ini) == ["release", "release-sensor-board"]
    for env in cr.release_envs(ini):
        assert "-<dev/>" in cr.resolved_option(ini, env, "build_src_filter"), env


def test_one_board_at_a_time(tmp_path):
    fw = make_fw(tmp_path, ini=INI_TWO.format(sign="-DUPDATE_SIGN=1", extra=""))
    b = fw / ".pio" / "build" / "release-sensor-board"
    b.mkdir(parents=True)
    (b / "firmware.bin").write_bytes(b"ok")
    (b / "firmware.elf").write_bytes(b"\x7fELF")
    assert cr.main(["--firmware-dir", str(fw), "--env", "release-sensor-board"]) == 0
    assert cr.main(["--firmware-dir", str(fw), "--env", "release"]) == 1  # not built
    assert cr.main(["--firmware-dir", str(fw), "--env", "dev"]) == 1  # not a release env


def test_ci_builds_and_guards_every_release_env():
    ci = (cr.ROOT / ".github" / "workflows" / "ci.yml").read_text()
    builds = [ln for ln in ci.splitlines() if "pio run -d firmware" in ln]
    guards = [ln for ln in ci.splitlines() if "check_release.py" in ln]
    for env in cr.release_envs(cr.ROOT / "firmware" / "platformio.ini"):
        assert any(f"-e {env} " in ln + " " for ln in builds), env
        assert any(f"--env {env} " in ln + " " for ln in guards), env


def make_elf(sections):
    """A minimal 32-bit ELF: [(name, type, data)] plus the section-name table."""
    import struct
    names, body, heads = b"\0", b"", [(0, 0, 0, 0, 0, 0)]
    for name, kind, data in sections:
        heads.append((len(names), kind, 0, 0, 52 + len(body), len(data)))
        names += name.encode() + b"\0"
        body += data
    heads.append((len(names), 3, 0, 0, 52 + len(body), 0))
    names += b".shstrtab\0"
    heads[-1] = heads[-1][:5] + (len(names),)
    body += names
    head = b"\x7fELF\x01\x01".ljust(16, b"\0") + struct.pack("<HHIIIIIHHHHHH", 2, 243, 1, 0, 0, 52 + len(body), 0, 52,
                                                              0, 0, 40, len(heads), len(heads) - 1)
    return head + body + b"".join(struct.pack("<6I", *h) + b"\0" * 16 for h in heads)


def test_elf_debug_names_are_ignored_but_linked_functions_are_not(tmp_path):
    f = tmp_path / "firmware.elf"
    bad = b"\0_ZN19NetworkClientSecure11setInsecureEv\0"
    f.write_bytes(make_elf([(".symtab", 2, b"\0" * 16), (".strtab", 3, b"\0setup\0"), (".debug_str", 1, bad)]))
    assert cr.scan_file(f, cr.ELF_FORBIDDEN) == []
    f.write_bytes(make_elf([(".symtab", 2, b"\0" * 16), (".strtab", 3, bad), (".debug_str", 1, bad)]))
    assert cr.scan_file(f, cr.ELF_FORBIDDEN)
    f.write_bytes(make_elf([(".text", 1, b"code")]))  # stripped: a linked call couldn't be seen
    assert "symbol table" in cr.scan_file(f, cr.ELF_FORBIDDEN)[0]
