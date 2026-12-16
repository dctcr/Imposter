"""Inspect the native binaries of a build: the oldest system they can run on (spec §8.3).

macOS: reads every Mach-O file (thin or universal) for its architectures and its
deployment target (``LC_BUILD_VERSION`` or ``LC_VERSION_MIN_MACOSX``). The bundle's
``LSMinimumSystemVersion`` must not be older than the newest deployment target found, and
every file must contain the architecture the build is for.

Linux: reads every ELF file for the glibc symbol versions it needs (``GLIBC_2.x``) and the
shared libraries it links (``DT_NEEDED``). The newest glibc version must not exceed the
documented baseline; libraries linked but not bundled must come from the system.

Compare: checks that an archive extracted elsewhere is the build, file for file: the same
paths, contents (SHA-256), symlinks and executable bits (build, archive, extract, test).

    python tools/inspect_bundle.py macos dist/ImposterGame.app --arch arm64
    python tools/inspect_bundle.py linux dist/ImposterGame --max-glibc 2.35
    python tools/inspect_bundle.py compare dist/ImposterGame extracted/ImposterGame

Exit code 0 if every check holds, 1 if one fails, 2 for a path that can't be inspected.
The standard library only, so it runs before anything is installed.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import os
import plistlib
import re
import struct
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

type Version = tuple[int, ...]

# ---------------------------------------------------------------- Mach-O

FAT_MAGICS = {b"\xca\xfe\xba\xbe": False, b"\xca\xfe\xba\xbf": True}  # value: 64-bit offsets
THIN_MAGICS = {  # value: (byte order, header size)
    b"\xce\xfa\xed\xfe": ("<", 28),
    b"\xcf\xfa\xed\xfe": ("<", 32),
    b"\xfe\xed\xfa\xce": (">", 28),
    b"\xfe\xed\xfa\xcf": (">", 32),
}
MAX_FAT_ARCHES = 32  # more means 0xCAFEBABE began a Java class file, not a universal binary
LC_VERSION_MIN_MACOSX = 0x24
LC_BUILD_VERSION = 0x32
PLATFORM_MACOS = 1
CPU_NAMES = {0x01000007: "x86_64", 0x0100000C: "arm64", 7: "i386", 12: "arm"}


@dataclass(frozen=True)
class MachOSlice:
    """One architecture of a Mach-O file."""

    arch: str
    min_os: Version | None  # None: the file declares no deployment target


def _decode_macos_version(value: int) -> Version:
    return (value >> 16, (value >> 8) & 0xFF, value & 0xFF)


def _read_thin(stream: BinaryIO, offset: int) -> MachOSlice | None:
    stream.seek(offset)
    head = stream.read(32)
    layout = THIN_MAGICS.get(head[:4])
    if layout is None or len(head) < layout[1]:
        return None
    order, header_size = layout
    cputype, ncmds, sizeofcmds = (
        struct.unpack_from(order + "i", head, 4)[0],
        *struct.unpack_from(order + "II", head, 16),
    )
    stream.seek(offset + header_size)
    commands = stream.read(sizeofcmds)
    min_os: Version | None = None
    position = 0
    for _ in range(ncmds):
        if position + 8 > len(commands):
            break
        cmd, cmdsize = struct.unpack_from(order + "II", commands, position)
        if cmd == LC_BUILD_VERSION and position + 16 <= len(commands):
            platform, minos = struct.unpack_from(order + "II", commands, position + 8)
            if platform == PLATFORM_MACOS:
                min_os = _decode_macos_version(minos)
        elif cmd == LC_VERSION_MIN_MACOSX and position + 12 <= len(commands):
            min_os = _decode_macos_version(
                struct.unpack_from(order + "I", commands, position + 8)[0]
            )
        if cmdsize < 8:
            break  # malformed: stop rather than loop forever
        position += cmdsize
    arch = CPU_NAMES.get(cputype & 0xFFFFFFFF, f"cpu-{cputype & 0xFFFFFFFF:#x}")
    return MachOSlice(arch, min_os)


def read_macho(path: Path) -> list[MachOSlice] | None:
    """The slices of a Mach-O file, or ``None`` if it isn't one."""
    with path.open("rb") as stream:
        magic = stream.read(8)
        if magic[:4] in FAT_MAGICS:
            wide = FAT_MAGICS[magic[:4]]
            count = struct.unpack(">I", magic[4:8])[0]
            if not 0 < count <= MAX_FAT_ARCHES:
                return None
            entry = ">iiQQII" if wide else ">iiIII"
            size = struct.calcsize(entry)
            table = stream.read(size * count)
            if len(table) < size * count:
                return None
            slices = []
            for index in range(count):
                offset = struct.unpack_from(entry, table, index * size)[2]
                found = _read_thin(stream, offset)
                if found is not None:
                    slices.append(found)
            return slices or None
        if magic[:4] in THIN_MAGICS:
            found = _read_thin(stream, 0)
            return [found] if found is not None else None
    return None


# ---------------------------------------------------------------- ELF

ELF_MAGIC = b"\x7fELF"
SHT_DYNAMIC = 6
SHT_GNU_VERNEED = 0x6FFFFFFE
DT_NULL, DT_NEEDED, DT_SONAME = 0, 1, 14


@dataclass(frozen=True)
class ElfInfo:
    """What an ELF file needs from the dynamic linker."""

    soname: str | None
    needed: tuple[str, ...]
    versions: tuple[
        tuple[str, str], ...
    ]  # (library, version name), e.g. ("libc.so.6", "GLIBC_2.34")


def _cstring(table: bytes, offset: int) -> str:
    end = table.find(b"\0", offset)
    return table[offset : end if end >= 0 else len(table)].decode("ascii", "replace")


def read_elf(path: Path) -> ElfInfo | None:
    """The dynamic dependencies of an ELF file, or ``None`` if it isn't one."""
    with path.open("rb") as stream:
        ident = stream.read(16)
        if len(ident) < 16 or ident[:4] != ELF_MAGIC or ident[4] not in (1, 2):
            return None
        wide = ident[4] == 2
        order = "<" if ident[5] == 1 else ">"
        header = stream.read(48 if wide else 36)
        if wide:
            shoff, shentsize, shnum = (
                struct.unpack_from(order + "Q", header, 24)[0],
                *struct.unpack_from(order + "HH", header, 42),
            )
            section = order + "IIQQQQIIQQ"
        else:
            shoff, shentsize, shnum = (
                struct.unpack_from(order + "I", header, 16)[0],
                *struct.unpack_from(order + "HH", header, 30),
            )
            section = order + "IIIIIIIIII"
        if shoff == 0 or shnum == 0 or shentsize < struct.calcsize(section):
            return ElfInfo(None, (), ())  # no section table: nothing to read
        stream.seek(shoff)
        table = stream.read(shentsize * shnum)
        sections = [
            struct.unpack_from(section, table, index * shentsize)
            for index in range(len(table) // shentsize)
        ]

        def contents(index: int) -> bytes:
            if not 0 <= index < len(sections):
                return b""
            _name, _type, _flags, _addr, offset, size, *_rest = sections[index]
            stream.seek(offset)
            return stream.read(size)

        soname: str | None = None
        needed: list[str] = []
        versions: list[tuple[str, str]] = []
        for index, (_name, kind, *_middle, link, info, _align, _entsize) in enumerate(sections):
            if kind == SHT_DYNAMIC:
                data, strings = contents(index), contents(link)
                entry = order + ("qQ" if wide else "iI")
                step = struct.calcsize(entry)
                for position in range(0, len(data) - step + 1, step):
                    tag, value = struct.unpack_from(entry, data, position)
                    if tag == DT_NULL:
                        break
                    if tag == DT_NEEDED:
                        needed.append(_cstring(strings, value))
                    elif tag == DT_SONAME:
                        soname = _cstring(strings, value)
            elif kind == SHT_GNU_VERNEED:
                versions.extend(_version_needs(contents(index), contents(link), order, info))
        return ElfInfo(soname, tuple(needed), tuple(versions))


def _version_needs(data: bytes, strings: bytes, order: str, count: int) -> list[tuple[str, str]]:
    """The (library, version) pairs of a ``.gnu.version_r`` section."""
    found: list[tuple[str, str]] = []
    position = 0
    for _ in range(count):
        if position + 16 > len(data):
            break
        _version, aux_count, file_name, aux, next_need = struct.unpack_from(
            order + "HHIII", data, position
        )
        library = _cstring(strings, file_name)
        aux_position = position + aux
        for _ in range(aux_count):
            if aux_position + 16 > len(data):
                break
            name, next_aux = struct.unpack_from(order + "II", data, aux_position + 8)
            found.append((library, _cstring(strings, name)))
            if next_aux == 0:
                break
            aux_position += next_aux
        if next_need == 0:
            break
        position += next_need
    return found


# ---------------------------------------------------------------- reports


def parse_version(text: str) -> Version:
    """``"14.0"`` → ``(14, 0)``; ``"2.35"`` → ``(2, 35)``."""
    if not re.fullmatch(r"\d+(\.\d+)*", text):
        raise argparse.ArgumentTypeError(f"not a version: {text!r}")
    return tuple(int(part) for part in text.split("."))


def show(version: Version | None) -> str:
    """``(14, 0, 0)`` → ``"14.0"`` (trailing zeros dropped after the minor number)."""
    if version is None:
        return "none"
    parts = list(version)
    while len(parts) > 2 and parts[-1] == 0:
        parts.pop()
    return ".".join(str(part) for part in parts)


def _pad(version: Version, length: int = 3) -> Version:
    return version + (0,) * (length - len(version))


def files_in(root: Path) -> Iterator[Path]:
    """Regular files under ``root`` (symlinks are skipped: their targets are listed)."""
    for folder, _dirs, names in os.walk(root):
        for name in sorted(names):
            path = Path(folder, name)
            if not path.is_symlink() and path.is_file():
                yield path


@dataclass
class Report:
    """Lines to print and whether every check passed."""

    lines: list[str] = field(default_factory=list)
    ok: bool = True

    def fail(self, text: str) -> None:
        """Record a failed check."""
        self.ok = False
        self.lines.append(f"FAIL: {text}")

    def say(self, text: str) -> None:
        """Record a finding."""
        self.lines.append(text)


def check_macos(bundle: Path, arch: str | None, allow_newer: Sequence[str] = ()) -> Report:
    """Deployment targets and architectures of every Mach-O file in a ``.app``.

    Args:
        bundle: The ``.app`` folder.
        arch: The architecture every file must contain (``None``: don't check).
        allow_newer: Globs (on the path inside the bundle) of files that may declare a
            deployment target newer than ``LSMinimumSystemVersion``: they are listed, not
            failed, because the build is run on the older system instead (spec §16.5).
    """
    report = Report()
    targets: dict[str, Version | None] = {}
    missing_arch: list[str] = []
    fat: list[str] = []
    for path in files_in(bundle):
        slices = read_macho(path)
        if slices is None:
            continue
        relative = path.relative_to(bundle).as_posix()
        arches = {item.arch for item in slices}
        if arch is not None and arch not in arches:
            missing_arch.append(f"{relative} ({', '.join(sorted(arches))})")
        if len(arches) > 1:
            fat.append(relative)
        chosen = [item for item in slices if arch is None or item.arch == arch] or slices
        declared_targets = [item.min_os for item in chosen if item.min_os is not None]
        targets[relative] = max(declared_targets, key=_pad) if declared_targets else None
    report.say(f"Mach-O files: {len(targets)}")
    if not targets:
        report.fail("no Mach-O files found")
        return report
    tally = Counter(show(version) for version in targets.values())
    ordered = sorted(
        tally.items(), key=lambda item: _pad(parse_version(item[0])) if item[0] != "none" else ()
    )
    report.say(
        "Deployment targets: " + ", ".join(f"macOS {name} x{count}" for name, count in ordered)
    )
    if fat:
        report.say(f"Universal (not thinned) files: {len(fat)}, e.g. {fat[0]}")
    for entry in missing_arch:
        report.fail(f"{entry} has no {arch} code")
    plist = bundle / "Contents" / "Info.plist"
    if not plist.is_file():
        report.fail(f"no Info.plist at {plist}")
        return report
    with plist.open("rb") as stream:
        declared_text = plistlib.load(stream).get("LSMinimumSystemVersion")
    if not isinstance(declared_text, str):
        report.fail("Info.plist has no LSMinimumSystemVersion")
        return report
    declared = _pad(parse_version(declared_text))
    report.say(f"LSMinimumSystemVersion: {declared_text}")
    excepted: list[str] = []
    for relative, version in sorted(targets.items()):
        if version is None or _pad(version) <= declared:
            continue
        if any(fnmatch.fnmatchcase(relative, pattern) for pattern in allow_newer):
            excepted.append(f"{relative} (macOS {show(version)})")
        else:
            report.fail(
                f"{relative} needs macOS {show(version)}, newer than the declared minimum "
                f"{declared_text}: raise LSMinimumSystemVersion and the documented minimum"
            )
    if excepted:
        report.say(
            f"Allowed to declare a newer target ({len(excepted)}; checked by running the build "
            f"on macOS {declared_text[:2]} instead):"
        )
        report.lines.extend(f"  {entry}" for entry in excepted)
    return report


GLIBC_VERSION = re.compile(r"GLIBC_(\d+(?:\.\d+)+)")


def check_linux(root: Path, max_glibc: Version | None) -> Report:
    """The glibc versions and system libraries every ELF file in a folder needs."""
    report = Report()
    infos: dict[str, ElfInfo] = {}
    bundled: set[str] = set()
    for path in files_in(root):
        info = read_elf(path)
        if info is None:
            continue
        relative = path.relative_to(root).as_posix()
        infos[relative] = info
        bundled.add(path.name)
        if info.soname:
            bundled.add(info.soname)
    for folder, _dirs, names in os.walk(root):  # symlinked names count as bundled too
        bundled.update(name for name in names if Path(folder, name).is_symlink())
    report.say(f"ELF files: {len(infos)}")
    if not infos:
        report.fail("no ELF files found")
        return report
    newest: Version | None = None
    newest_file = ""
    private: list[str] = []
    system: dict[str, list[str]] = {}
    for relative, info in sorted(infos.items()):
        for _library, name in info.versions:
            if name == "GLIBC_PRIVATE":
                private.append(relative)
            match = GLIBC_VERSION.fullmatch(name)
            if match:
                version = parse_version(match.group(1))
                if newest is None or version > newest:
                    newest, newest_file = version, relative
        for library in info.needed:
            if library not in bundled:
                system.setdefault(library, []).append(relative)
    report.say(f"Newest glibc symbol version: {show(newest)} ({newest_file})")
    report.say("System libraries needed (not bundled):")
    for library, users in sorted(system.items()):
        report.say(f"  {library}: {len(users)} file(s), e.g. {users[0]}")
    for relative in sorted(set(private)):
        report.fail(f"{relative} needs GLIBC_PRIVATE: a glibc-internal library was bundled")
    if max_glibc is not None and newest is not None and newest > max_glibc:
        report.fail(
            f"{newest_file} needs glibc {show(newest)}, newer than the documented "
            f"baseline {show(max_glibc)}"
        )
    return report


def _entries(root: Path, modes: bool) -> dict[str, str]:
    """Every path under ``root`` with what must survive an archive round trip."""
    found: dict[str, str] = {}
    for folder, dirs, names in os.walk(root):
        for name in [*dirs, *names]:
            path = Path(folder, name)
            relative = path.relative_to(root).as_posix()
            if path.is_symlink():
                found[relative] = f"link -> {os.readlink(path)}"
            elif path.is_dir():
                found[relative] = "folder"
            else:
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                executable = modes and os.access(path, os.X_OK)
                found[relative] = f"{digest}{' executable' if executable else ''}"
    return found


def compare_trees(built: Path, extracted: Path, *, modes: bool = os.name != "nt") -> Report:
    """Whether ``extracted`` holds exactly what ``built`` does (file modes too, off Windows)."""
    report = Report()
    before, after = _entries(built, modes), _entries(extracted, modes)
    files = sum(1 for kind in before.values() if kind != "folder" and not kind.startswith("link"))
    report.say(f"Entries: {len(before)} built, {len(after)} extracted ({files} files hashed)")
    for path in sorted(before.keys() - after.keys()):
        report.fail(f"missing after extraction: {path}")
    for path in sorted(after.keys() - before.keys()):
        report.fail(f"not in the build: {path}")
    for path in sorted(before.keys() & after.keys()):
        if before[path] != after[path]:
            report.fail(f"changed: {path} ({before[path]} -> {after[path]})")
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    sub = parser.add_subparsers(dest="system", required=True)
    mac = sub.add_parser("macos", help="inspect an .app bundle")
    mac.add_argument("path", type=Path)
    mac.add_argument("--arch", choices=["arm64", "x86_64"], help="every file must contain it")
    mac.add_argument(
        "--allow-newer",
        action="append",
        default=[],
        metavar="GLOB",
        help="files that may declare a newer deployment target than LSMinimumSystemVersion",
    )
    linux = sub.add_parser("linux", help="inspect a one-folder build")
    linux.add_argument("path", type=Path)
    linux.add_argument("--max-glibc", type=parse_version, help="the documented glibc baseline")
    same = sub.add_parser("compare", help="compare a build with its extracted archive")
    same.add_argument("path", type=Path, help="the build")
    same.add_argument("extracted", type=Path, help="the same folder, extracted from the archive")
    args = parser.parse_args(argv)
    for folder in (args.path, getattr(args, "extracted", args.path)):
        if not folder.is_dir():
            print(f"not a folder: {folder}", file=sys.stderr)
            return 2
    if args.system == "macos":
        report = check_macos(args.path, args.arch, args.allow_newer)
    elif args.system == "linux":
        report = check_linux(args.path, args.max_glibc)
    else:
        report = compare_trees(args.path, args.extracted)
    print("\n".join(report.lines))
    print("OK" if report.ok else "FAILED")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
