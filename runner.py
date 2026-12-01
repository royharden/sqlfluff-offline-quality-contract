"""Versioned offline SQLFluff consumer contract; no database execution."""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
PRS = re.compile(r"^L:\s*(\d+)\s*\| P:\s*(\d+)\s*\|\s*PRS\s*\| (.+)$", re.M)


def load_manifest(path: Path, fixture_dir: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or set(data) != {"version", "fixtures"}
            or type(data["version"]) is not int or data["version"] != 1
            or not isinstance(data["fixtures"], list) or not data["fixtures"]):
        raise ValueError("invalid manifest schema/version")
    root = fixture_dir.resolve(strict=True)
    seen = set()
    entries = []
    for entry in data["fixtures"]:
        if (not isinstance(entry, dict)
                or set(entry) != {"id", "file", "dialect", "expected"}
                or any(not isinstance(v, str) or not v for v in entry.values())):
            raise ValueError("invalid fixture schema")
        if entry["id"] in seen:
            raise ValueError("duplicate fixture ID")
        seen.add(entry["id"])
        if entry["expected"] not in {"clean", "parse_error"}:
            raise ValueError("unsupported expected classification")
        if entry["dialect"] != "ansi":
            raise ValueError("unsupported dialect (only ansi is configured)")
        relative = Path(entry["file"])
        if relative.is_absolute() or relative.drive or ".." in relative.parts:
            raise ValueError("fixture path must be relative without traversal")
        resolved = (root / relative).resolve(strict=True)
        if not resolved.is_relative_to(root) or not resolved.is_file():
            raise ValueError("fixture path escapes root or is not a file")
        entries.append({**entry, "path": resolved})
    return sorted(entries, key=lambda e: e["id"])


def check_dependency() -> None:
    pin = json.loads((ROOT / "pin.json").read_text(encoding="utf-8"))
    dist = importlib.metadata.distribution("sqlfluff")
    archive = ROOT / "pinned-source.zip"
    if (dist.version != "4.4.0" or hashlib.sha256(archive.read_bytes()).hexdigest()
            != pin["archive_sha256"]):
        raise ValueError("SQLFluff installation does not match pinned archive")
    with zipfile.ZipFile(archive) as source:
        for name in source.namelist():
            if name.startswith("src/sqlfluff/") and name.endswith((".py", ".cfg")):
                if source.read(name) != Path(dist.locate_file(name[4:])).read_bytes():
                    raise ValueError("installed SQLFluff differs from pinned source")


def parse_sql(sql: str, dialect: str) -> dict:
    command = [sys.executable, "-I", str(ROOT / "offline_cli.py"), "parse", "-",
               "--dialect", dialect, "--templater", "raw", "--ignore-local-config",
               "--library-path", "none", "--disable-noqa", "--nocolor"]
    try:
        result = subprocess.run(command, input=sql, text=True, encoding="utf-8",
                                capture_output=True, timeout=30, cwd=ROOT)
    except (OSError, subprocess.TimeoutExpired):
        return {"observed": "configuration_error", "exit_status": None, "diagnostics": []}
    diagnostics = [{"code": "PRS", "line": int(line), "position": int(pos),
                    "description": desc} for line, pos, desc in PRS.findall(result.stdout)]
    observed = "configuration_error"
    if result.returncode == 1 and diagnostics and not result.stderr:
        observed = "parse_error"
    elif result.returncode == 0 and not diagnostics and not result.stderr:
        observed = "clean"
    return {"observed": observed, "exit_status": result.returncode,
            "diagnostics": diagnostics}


def run(manifest: Path, fixture_dir: Path) -> tuple[dict, int]:
    try:
        entries = load_manifest(manifest, fixture_dir)
        check_dependency()
        records = []
        for entry in entries:
            result = parse_sql(entry["path"].read_text(encoding="utf-8"), entry["dialect"])
            records.append({"id": entry["id"], "expected": entry["expected"], **result,
                            "match": entry["expected"] == result["observed"]})
        return {"version": 1, "records": records}, int(any(not r["match"] for r in records))
    except (ValueError, OSError, KeyError, importlib.metadata.PackageNotFoundError):
        return {"version": 1, "records": [], "error": "configuration_error"}, 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=ROOT / "manifest.json")
    parser.add_argument("--fixtures", type=Path, default=ROOT / "fixtures")
    args = parser.parse_args()
    report, status = run(args.manifest, args.fixtures)
    print(json.dumps(report, sort_keys=True, indent=2))
    return status


if __name__ == "__main__":
    sys.exit(main())
