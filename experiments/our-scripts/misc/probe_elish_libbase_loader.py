import argparse
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path


SONAME = "libbase-core.so"
SERVICES = (
    "sbin/cros_sysrq_init",
    "sbin/chromeos_startup",
    "sbin/crash_reporter",
    "sbin/session_manager",
    "usr/bin/bootsplash",
    "usr/bin/backlight_tool",
    "usr/bin/pango-view",
    "sbin/process_killer",
)
MAPPING = re.compile(r"^\s*(\S+)\s*=>\s*(.*?)\s+\(0x[\da-fA-F]+\)\s*$", re.M)
DIAGNOSTIC = re.compile(r"undefined symbol|symbol lookup error|not found|cannot open|cannot load|wrong ELF", re.I)


def probe(root, name, candidate, stage, env):
    runtime = [root / "lib64", root / "usr/lib64", root / "lib", root / "usr/lib"]
    search = ":".join(map(str, ([stage] if stage is not None else []) + runtime))
    command = [
        "qemu-aarch64", "-cpu", "cortex-a76", "-L", str(root),
        "-E", "LD_TRACE_LOADED_OBJECTS=1", "-E", "LD_WARN=yes", "-E", "LD_BIND_NOW=yes",
        str(root / "lib64/ld-linux-aarch64.so.1"), "--inhibit-cache", "--library-path", search,
        str(root / name),
    ]
    try:
        proc = subprocess.run(command, capture_output=True, text=True, errors="replace", env=env, timeout=25)
    except subprocess.TimeoutExpired:
        return {"path": "/" + name, "status": "timeout"}
    output = proc.stdout + proc.stderr
    resolved = dict(MAPPING.findall(output))
    loaded = resolved.get(SONAME)
    expected = candidate.resolve()
    matches = loaded is not None and Path(loaded).resolve() == expected
    external = [value for value in resolved.values()
                if value.startswith("/") and not Path(value).resolve().is_relative_to(root)
                and Path(value).resolve() != expected]
    diagnostics = [line.strip() for line in output.splitlines() if DIAGNOSTIC.search(line)]
    if proc.returncode or diagnostics or external:
        status = "loader_error"
    elif loaded is None:
        status = "no_libbase_dependency" if resolved else "unverified"
    elif not matches:
        status = "wrong_library"
    else:
        status = "ok"
    return {"path": "/" + name, "status": status, "exit_code": proc.returncode,
            "loaded_libbase": loaded, "selected_expected_libbase": matches,
            "external_paths": external, "diagnostics": diagnostics, "trace": output}


def evaluate(root, candidate, original, names, env):
    if candidate == original:
        tests = [probe(root, name, candidate, None, env) for name in names]
    else:
        with tempfile.TemporaryDirectory(prefix="elish-loader-") as temp:
            stage = Path(temp)
            (stage / SONAME).symlink_to(candidate)
            tests = [probe(root, name, candidate, stage, env) for name in names]
    print(candidate)
    for item in tests:
        diag = item.get("diagnostics", [])
        print(f"  {item['status']:22} {item['path']}" + (f" — {diag[0]}" if diag else ""))
    return {"library": str(candidate), "tests": tests}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    original = (root / "usr/lib64" / SONAME).resolve(strict=True)
    (root / "lib64/ld-linux-aarch64.so.1").resolve(strict=True)
    candidates = [original, *(p.resolve(strict=True) for p in args.candidate)]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LD_", "QEMU_"))}
    env.pop("GLIBC_TUNABLES", None)
    env["LC_ALL"] = "C"
    names = [name for name in SERVICES if (root / name).is_file()]
    if not names:
        raise SystemExit("No reference programs found")
    report = {"root": str(root), "cpu": "cortex-a76", "mode": "glibc relocation trace, no program entry points",
              "missing_paths": sorted(set(SERVICES) - set(names)),
              "comparisons": [evaluate(root, p, original, names, env) for p in candidates]}
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
