"""Resolve the initial dependency locks inside the pinned Linux Python image."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def resolve(source: str, target: str, *, constraint: str | None = None) -> None:
    with TemporaryDirectory() as directory:
        report = Path(directory) / "resolution.json"
        command = [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--dry-run",
            "--ignore-installed",
            "--only-binary=:all:",
            "--report",
            str(report),
            "-r",
            source,
        ]
        if constraint:
            command += ["-c", constraint]
        subprocess.run(command, check=True)
        packages = json.loads(report.read_text(encoding="utf-8"))["install"]
    pins = [
        f"{package['metadata']['name']}=={package['metadata']['version']}" for package in packages
    ]
    header = f"# Resolved from {source} on Linux using Python {sys.version.split()[0]}.\n"
    Path(target).write_text(
        header + "\n".join(sorted(pins, key=str.lower)) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    runtime_lock = "requirements/requirements.lock"
    resolve("requirements/requirements.in", runtime_lock)
    resolve(
        "requirements/requirements-dev.in",
        "requirements/requirements-dev.lock",
        constraint=runtime_lock,
    )
