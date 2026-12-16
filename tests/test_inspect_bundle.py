from __future__ import annotations

import os
import plistlib
import struct
from pathlib import Path

import pytest

import inspect_bundle as ib

ARM64, X86_64 = 0x0100000C, 0x01000007


def _encode(version: tuple[int, int, int]) -> int:
    return (version[0] << 16) | (version[1] << 8) | version[2]


def macho(
    cpu: int,
    *,
    build: tuple[int, int, int] | None = None,
    version_min: tuple[int, int, int] | None = None,
    platform: int = 1,
) -> bytes:
    """A thin 64-bit little-endian Mach-O header with the given load commands."""
    commands = b""
    if build is not None:
        commands += struct.pack("<6I", 0x32, 24, platform, _encode(build), _encode((26, 0, 0)), 0)
    if version_min is not None:
        commands += struct.pack("<4I", 0x24, 16, _encode(version_min), 0)
    count = (build is not None) + (version_min is not None)
    return struct.pack("<IiiIIIII", 0xFEEDFACF, cpu, 0, 6, count, len(commands), 0, 0) + commands


def fat(*slices: bytes) -> bytes:
    """A universal binary holding the slices."""
    header = struct.pack(">II", 0xCAFEBABE, len(slices))
    start = 4096
    table, body = b"", b""
    for item in slices:
        cpu = struct.unpack_from("<i", item, 4)[0]
        table += struct.pack(">iiIII", cpu, 0, start + len(body), len(item), 12)
        body += item
    return header + table + b"\0" * (start - len(header) - len(table)) + body


def elf(
    needed: tuple[str, ...],
    versions: tuple[str, ...],
    *,
    soname: str | None = None,
    library: str = "libc.so.6",
) -> bytes:
    """A 64-bit little-endian ELF shared object with .dynstr, .dynamic and .gnu.version_r."""
    strings = b"\0"
    offsets: dict[str, int] = {}
    for text in (*needed, *versions, library, *([soname] if soname else [])):
        if text not in offsets:
            offsets[text] = len(strings)
            strings += text.encode() + b"\0"
    dynamic = b"".join(struct.pack("<qQ", 1, offsets[name]) for name in needed)
    if soname:
        dynamic += struct.pack("<qQ", 14, offsets[soname])
    dynamic += struct.pack("<qQ", 0, 0)
    verneed = struct.pack("<HHIII", 1, len(versions), offsets[library], 16, 0)
    for index, name in enumerate(versions):
        last = index == len(versions) - 1
        verneed += struct.pack("<IHHII", 0, 0, index + 2, offsets[name], 0 if last else 16)
    body_start = 64
    dynstr_at = body_start
    dynamic_at = dynstr_at + len(strings)
    verneed_at = dynamic_at + len(dynamic)
    shoff = verneed_at + len(verneed)
    sections = [
        struct.pack("<IIQQQQIIQQ", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
        struct.pack("<IIQQQQIIQQ", 0, 3, 0, 0, dynstr_at, len(strings), 0, 0, 1, 0),
        struct.pack("<IIQQQQIIQQ", 0, 6, 0, 0, dynamic_at, len(dynamic), 1, 0, 8, 16),
        struct.pack(
            "<IIQQQQIIQQ",
            0,
            0x6FFFFFFE,
            0,
            0,
            verneed_at,
            len(verneed),
            1,
            1 if versions else 0,
            4,
            0,
        ),
    ]
    ident = b"\x7fELF" + bytes([2, 1, 1]) + b"\0" * 9
    header = ident + struct.pack(
        "<HHIQQQIHHHHHH", 3, 62, 1, 0, 0, shoff, 0, 64, 0, 0, 64, len(sections), 0
    )
    return header + strings + dynamic + verneed + b"".join(sections)


def write(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def app_bundle(root: Path, minimum: str | None = "14.4") -> Path:
    bundle = root / "Game.app"
    info: dict[str, object] = {"CFBundleName": "Game"}
    if minimum is not None:
        info["LSMinimumSystemVersion"] = minimum
    write(bundle / "Contents" / "Info.plist", plistlib.dumps(info))
    write(bundle / "Contents" / "MacOS" / "Game", macho(ARM64, version_min=(10, 13, 0)))
    write(bundle / "Contents" / "Frameworks" / "QtCore", macho(ARM64, build=(14, 4, 0)))
    write(bundle / "Contents" / "Resources" / "icon.icns", b"icns not a binary")
    return bundle


# ---------------------------------------------------------------- Mach-O reading


def test_reads_build_version_and_version_min(tmp_path: Path) -> None:
    built = write(tmp_path / "a", macho(ARM64, build=(14, 4, 0)))
    legacy = write(tmp_path / "b", macho(X86_64, version_min=(10, 13, 0)))
    bare = write(tmp_path / "c", macho(ARM64))
    assert ib.read_macho(built) == [ib.MachOSlice("arm64", (14, 4, 0))]
    assert ib.read_macho(legacy) == [ib.MachOSlice("x86_64", (10, 13, 0))]
    assert ib.read_macho(bare) == [ib.MachOSlice("arm64", None)]


def test_ignores_other_platforms(tmp_path: Path) -> None:
    ios = write(tmp_path / "ios", macho(ARM64, build=(17, 0, 0), platform=2))
    assert ib.read_macho(ios) == [ib.MachOSlice("arm64", None)]


def test_reads_every_slice_of_a_universal_binary(tmp_path: Path) -> None:
    path = write(
        tmp_path / "fat",
        fat(macho(X86_64, build=(14, 4, 0)), macho(ARM64, build=(26, 0, 0))),
    )
    assert ib.read_macho(path) == [
        ib.MachOSlice("x86_64", (14, 4, 0)),
        ib.MachOSlice("arm64", (26, 0, 0)),
    ]


@pytest.mark.parametrize(
    "data",
    [
        b"\xca\xfe\xba\xbe\x00\x00\x00\x34rest of a Java class file",
        b"\xcf\xfa\xed\xfe",  # truncated header
        b"MZ\x90\x00",  # a Windows executable
        b"",
    ],
)
def test_other_files_are_not_macho(tmp_path: Path, data: bytes) -> None:
    assert ib.read_macho(write(tmp_path / "x", data)) is None


# ---------------------------------------------------------------- ELF reading


def test_reads_needed_libraries_soname_and_versions(tmp_path: Path) -> None:
    path = write(
        tmp_path / "libgame.so",
        elf(("libc.so.6", "libfoo.so.1"), ("GLIBC_2.34", "GLIBC_2.17"), soname="libgame.so.1"),
    )
    info = ib.read_elf(path)
    assert info == ib.ElfInfo(
        "libgame.so.1",
        ("libc.so.6", "libfoo.so.1"),
        (("libc.so.6", "GLIBC_2.34"), ("libc.so.6", "GLIBC_2.17")),
    )


@pytest.mark.parametrize("data", [b"\x7fELF\x03", b"#!/bin/sh\n", b""])
def test_other_files_are_not_elf(tmp_path: Path, data: bytes) -> None:
    assert ib.read_elf(write(tmp_path / "x", data)) is None


def test_elf_without_sections_has_no_dependencies(tmp_path: Path) -> None:
    header = b"\x7fELF" + bytes([2, 1, 1]) + b"\0" * 9 + b"\0" * 48
    assert ib.read_elf(write(tmp_path / "x", header)) == ib.ElfInfo(None, (), ())


# ---------------------------------------------------------------- Linux check


def linux_build(root: Path, versions: tuple[str, ...]) -> Path:
    build = root / "Game"
    write(build / "Game", elf(("libc.so.6", "libfoo.so.1", "libGL.so.1"), versions))
    write(build / "_internal" / "libfoo.so.1", elf(("libc.so.6",), ("GLIBC_2.17",)))
    write(build / "_internal" / "data.json", b"{}")
    return build


def test_linux_reports_newest_glibc_and_system_libraries(tmp_path: Path) -> None:
    report = ib.check_linux(linux_build(tmp_path, ("GLIBC_2.34", "GLIBC_2.2.5")), (2, 35))
    assert report.ok
    text = "\n".join(report.lines)
    assert "Newest glibc symbol version: 2.34 (Game)" in text
    assert "  libGL.so.1: 1 file(s), e.g. Game" in text
    assert "  libc.so.6: 2 file(s)" in text
    assert "libfoo.so.1:" not in text  # bundled


def test_linux_fails_above_the_baseline(tmp_path: Path) -> None:
    report = ib.check_linux(linux_build(tmp_path, ("GLIBC_2.38",)), (2, 35))
    assert not report.ok
    assert report.lines[-1] == (
        "FAIL: Game needs glibc 2.38, newer than the documented baseline 2.35"
    )


def test_linux_fails_on_glibc_private(tmp_path: Path) -> None:
    report = ib.check_linux(linux_build(tmp_path, ("GLIBC_PRIVATE",)), None)
    assert not report.ok
    assert any("GLIBC_PRIVATE" in line for line in report.lines)


def test_linux_fails_without_binaries(tmp_path: Path) -> None:
    write(tmp_path / "readme.txt", b"hello")
    assert not ib.check_linux(tmp_path, None).ok


# ---------------------------------------------------------------- macOS check


def test_macos_passes_when_nothing_needs_a_newer_system(tmp_path: Path) -> None:
    report = ib.check_macos(app_bundle(tmp_path), "arm64")
    assert report.ok, report.lines
    assert "Deployment targets: macOS 10.13 x1, macOS 14.4 x1" in report.lines
    assert "LSMinimumSystemVersion: 14.4" in report.lines


def test_macos_fails_when_a_file_needs_a_newer_system(tmp_path: Path) -> None:
    bundle = app_bundle(tmp_path)
    write(bundle / "Contents" / "Frameworks" / "QtGui", macho(ARM64, build=(15, 0, 0)))
    report = ib.check_macos(bundle, "arm64")
    assert not report.ok
    assert any("Contents/Frameworks/QtGui needs macOS 15.0" in line for line in report.lines)


def test_macos_lists_allowed_exceptions_instead_of_failing(tmp_path: Path) -> None:
    bundle = app_bundle(tmp_path)
    binding = bundle / "Contents" / "Frameworks" / "PySide6" / "QtCore.abi3.so"
    write(binding, fat(macho(ARM64, build=(26, 0, 0)), macho(X86_64, build=(26, 0, 0))))
    report = ib.check_macos(bundle, "arm64", ["*/PySide6/*.abi3.so"])
    assert report.ok, report.lines
    assert "  Contents/Frameworks/PySide6/QtCore.abi3.so (macOS 26.0)" in report.lines
    assert any(line.startswith("Universal (not thinned) files: 1") for line in report.lines)


def test_macos_fails_on_a_missing_architecture(tmp_path: Path) -> None:
    bundle = app_bundle(tmp_path)
    write(bundle / "Contents" / "Frameworks" / "intel.dylib", macho(X86_64, build=(11, 0, 0)))
    report = ib.check_macos(bundle, "arm64")
    assert not report.ok
    assert "FAIL: Contents/Frameworks/intel.dylib (x86_64) has no arm64 code" in report.lines


def test_macos_checks_only_the_target_architecture_slice(tmp_path: Path) -> None:
    bundle = tmp_path / "Game.app"
    write(bundle / "Contents" / "Info.plist", plistlib.dumps({"LSMinimumSystemVersion": "14.4"}))
    universal = fat(macho(X86_64, build=(10, 13, 0)), macho(ARM64, build=(15, 0, 0)))
    write(bundle / "Contents" / "MacOS" / "Game", universal)
    assert ib.check_macos(bundle, "x86_64").ok
    report = ib.check_macos(bundle, "arm64")
    assert not report.ok
    assert "FAIL: Contents/MacOS/Game needs macOS 15.0" in report.lines[-1]


def test_macos_fails_without_a_declared_minimum(tmp_path: Path) -> None:
    report = ib.check_macos(app_bundle(tmp_path, minimum=None), "arm64")
    assert not report.ok
    assert report.lines[-1] == "FAIL: Info.plist has no LSMinimumSystemVersion"


def test_macos_fails_without_binaries_or_info_plist(tmp_path: Path) -> None:
    assert not ib.check_macos(tmp_path, None).ok
    write(tmp_path / "Contents" / "MacOS" / "Game", macho(ARM64, build=(14, 0, 0)))
    report = ib.check_macos(tmp_path, None)
    assert not report.ok
    assert report.lines[-1].startswith("FAIL: no Info.plist")


# ---------------------------------------------------------------- command line


def test_main_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bundle = app_bundle(tmp_path)
    assert ib.main(["macos", str(bundle), "--arch", "arm64"]) == 0
    assert capsys.readouterr().out.endswith("OK\n")
    assert ib.main(["macos", str(bundle), "--arch", "x86_64"]) == 1
    assert capsys.readouterr().out.endswith("FAILED\n")
    assert ib.main(["linux", str(tmp_path / "missing")]) == 2


@pytest.mark.parametrize(
    ("text", "expected"), [("14.4", (14, 4)), ("2.35", (2, 35)), ("26", (26,))]
)
def test_parse_and_show_versions(text: str, expected: tuple[int, ...]) -> None:
    assert ib.parse_version(text) == expected
    assert ib.show((*expected, 0, 0)) == (text if "." in text else f"{text}.0")


def test_rejects_malformed_versions() -> None:
    with pytest.raises(Exception, match="not a version"):
        ib.parse_version("14.x")
    assert ib.show(None) == "none"


# ---------------------------------------------------------------- archive round trip


def build_tree(root: Path) -> Path:
    write(root / "Game" / "Game", b"\x7fELF binary")
    (root / "Game" / "Game").chmod(0o755)
    write(root / "Game" / "_internal" / "data.json", b"{}")
    (root / "Game" / "empty").mkdir()
    return root / "Game"


def test_an_identical_copy_passes(tmp_path: Path) -> None:
    built = build_tree(tmp_path / "a")
    extracted = build_tree(tmp_path / "b")
    report = ib.compare_trees(built, extracted)
    assert report.ok, report.lines
    assert report.lines == ["Entries: 4 built, 4 extracted (2 files hashed)"]


def test_missing_extra_and_changed_files_fail(tmp_path: Path) -> None:
    built = build_tree(tmp_path / "a")
    extracted = build_tree(tmp_path / "b")
    (extracted / "_internal" / "data.json").write_bytes(b"{ }")
    (extracted / "empty").rmdir()
    write(extracted / "stray.txt", b"x")
    report = ib.compare_trees(built, extracted)
    assert not report.ok
    failures = [line for line in report.lines if line.startswith("FAIL")]
    assert failures[0] == "FAIL: missing after extraction: empty"
    assert failures[1] == "FAIL: not in the build: stray.txt"
    assert failures[2].startswith("FAIL: changed: _internal/data.json")


@pytest.mark.skipif(os.name == "nt", reason="Windows files have no executable bit")
def test_a_lost_executable_bit_fails_off_windows(tmp_path: Path) -> None:
    built = build_tree(tmp_path / "a")
    extracted = build_tree(tmp_path / "b")
    (extracted / "Game").chmod(0o644)
    assert not ib.compare_trees(built, extracted, modes=True).ok
    assert ib.compare_trees(built, extracted, modes=False).ok


def test_compare_from_the_command_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    built = build_tree(tmp_path / "a")
    assert ib.main(["compare", str(built), str(build_tree(tmp_path / "b"))]) == 0
    assert capsys.readouterr().out.endswith("OK\n")
    assert ib.main(["compare", str(built), str(tmp_path / "missing")]) == 2
