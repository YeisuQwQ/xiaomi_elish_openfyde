import argparse
import json
import os
from collections import defaultdict
from pathlib import Path
from stat import S_ISDIR, S_ISREG

from elftools.common.exceptions import ELFError
from elftools.elf.elffile import ELFFile


SONAME = "libbase-core.so"
SCAN_DIRS = ("bin", "sbin", "lib", "lib64", "usr/bin", "usr/sbin", "usr/lib",
             "usr/lib64", "usr/libexec", "opt")
PUBLIC_BINDINGS = {"STB_GLOBAL", "STB_WEAK", "STB_LOOS"}
PUBLIC_VISIBILITIES = {"STV_DEFAULT", "STV_PROTECTED"}


def describe(path, keep_exports=False):
    with path.open("rb") as stream:
        if stream.read(4) != b"\x7fELF":
            return None
        stream.seek(0)
        elf = ELFFile(stream)
        if elf["e_machine"] != "EM_AARCH64" or elf.elfclass != 64:
            return None
        dynamic = elf.get_section_by_name(".dynamic")
        syms = elf.get_section_by_name(".dynsym")
        if dynamic is None or syms is None:
            return None
        needed = []
        soname = None
        for tag in dynamic.iter_tags():
            if tag.entry.d_tag == "DT_NEEDED":
                needed.append(tag.needed)
            elif tag.entry.d_tag == "DT_SONAME":
                soname = tag.soname
        required = set()
        weak = set()
        exports = defaultdict(set)
        for sym in syms.iter_symbols():
            if not sym.name or sym["st_info"]["bind"] not in PUBLIC_BINDINGS:
                continue
            if sym["st_shndx"] == "SHN_UNDEF":
                (weak if sym["st_info"]["bind"] == "STB_WEAK" else required).add(sym.name)
            elif keep_exports and sym["st_other"]["visibility"] in PUBLIC_VISIBILITIES:
                sym_type = sym["st_info"]["type"]
                if sym_type == "STT_LOOS":
                    sym_type = "STT_FUNC"
                size = sym["st_size"] if sym_type in {"STT_OBJECT", "STT_TLS"} else None
                exports[sym.name].add((sym_type, size))
        return needed, soname, required, weak, exports


def inventory(root, original, exports):
    users = {}
    skipped = []
    files = 0
    directories = []
    for rel in SCAN_DIRS:
        path = root / rel
        if path.exists() and S_ISDIR(path.lstat().st_mode):
            directories.append(rel)
    for rel in directories:
        for directory, dirs, names in os.walk(root / rel, onerror=lambda e: skipped.append(str(e))):
            dirs.sort()
            for name in sorted(names):
                path = Path(directory) / name
                try:
                    if not S_ISREG(path.lstat().st_mode) or path == original:
                        continue
                    info = describe(path)
                except (OSError, ELFError) as exc:
                    skipped.append(f"{path.relative_to(root)}: {exc}")
                    continue
                if info is None:
                    continue
                files += 1
                needed, soname, required, weak, _ = info
                if soname == SONAME:
                    continue
                direct = SONAME in needed
                required &= exports
                weak &= exports
                if direct or required or weak:
                    users["/" + str(path.relative_to(root))] = (direct, required, weak)
    return directories, files, users, skipped


def compare(candidate, old, users):
    new = describe(candidate, keep_exports=True)
    if new is None or new[1] != SONAME:
        raise ValueError(f"Not an AArch64 shared library with SONAME {SONAME}: {candidate}")
    old_needed, _, _, _, old_exports = old
    needed, _, _, _, exports = new
    missing = old_exports.keys() - exports.keys()
    changed = {
        name for name in old_exports.keys() & exports.keys()
        if not old_exports[name] & exports[name]
    }
    by_path = {}
    direct_missing, other_missing = set(), set()
    changed_direct = set()
    for path, (direct, required, weak) in sorted(users.items()):
        required_missing = missing & required
        optional_missing = missing & weak
        required_changed = changed & required
        if direct:
            direct_missing.update(required_missing)
            changed_direct.update(required_changed)
        else:
            other_missing.update(required_missing)
        if required_missing or optional_missing or required_changed:
            by_path[path] = {
                "direct": direct,
                "strong_missing": sorted(required_missing),
                "weak_missing": sorted(optional_missing),
                "strong_changed_type_or_size": sorted(required_changed),
            }
    return {
        "library": str(candidate.resolve()),
        "bytes": candidate.stat().st_size,
        "needed": needed,
        "needed_added": sorted(set(needed) - set(old_needed)),
        "needed_removed": sorted(set(old_needed) - set(needed)),
        "export_count": len(exports),
        "exports_missing": sorted(missing),
        "exports_added_count": len(exports.keys() - old_exports.keys()),
        "direct_strong_missing": sorted(direct_missing),
        "direct_strong_changed_type_or_size": sorted(changed_direct),
        "possible_indirect_strong_missing": sorted(other_missing),
        "affected_paths": by_path,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    original = root / "usr/lib64" / SONAME
    old = describe(original, keep_exports=True)
    if old is None or old[1] != SONAME:
        raise SystemExit(f"Invalid reference library: {original}")
    dirs, files, users, skipped = inventory(root, original, old[4].keys())
    report = {
        "root": str(root),
        "reference": str(original),
        "reference_needed": old[0],
        "reference_exports": len(old[4]),
        "scan_directories": dirs,
        "dynamic_aarch64_paths": files,
        "direct_consumer_paths": sum(direct for direct, _, _ in users.values()),
        "skipped": skipped,
        "comparisons": [compare(candidate, old, users) for candidate in args.candidate],
    }
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    print(f"Scanned {files} AArch64 ELF paths, {report['direct_consumer_paths']} direct consumers, {len(skipped)} skipped")
    for item in report["comparisons"]:
        direct_paths = [path for path, data in item["affected_paths"].items()
                        if data["direct"] and data["strong_missing"]]
        print(item["library"])
        print(f"  missing exports: {len(item['exports_missing'])}")
        print(f"  missing strong symbols in direct consumers: {len(item['direct_strong_missing'])} ({len(direct_paths)} paths)")
        print(f"  type or size changes in direct consumers: {len(item['direct_strong_changed_type_or_size'])}")
        print(f"  missing strong symbols in possible indirect consumers: {len(item['possible_indirect_strong_missing'])}")
        for name in item["direct_strong_missing"]:
            print(f"    {name}")


if __name__ == "__main__":
    main()
