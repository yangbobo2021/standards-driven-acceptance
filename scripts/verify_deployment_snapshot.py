"""Verify the bytes about to be deployed and hand the launcher the same snapshot."""
from hashlib import sha256
import os
from pathlib import Path, PurePosixPath
import re
import stat
from tempfile import TemporaryDirectory


def checked_manifest(deployment):
    files = {}
    for group in ("artifacts", "configurations"):
        entries = deployment[group]
        if not isinstance(entries, dict) or (group == "artifacts" and not entries):
            raise ValueError(f"provide a deployment {group} digest map")
        for name, expected in entries.items():
            path = PurePosixPath(name)
            if (not path.parts or path.is_absolute() or ".." in path.parts or path.as_posix() != name
                    or "\\" in name or name in files):
                raise ValueError(f"invalid or duplicate deployment path: {name!r}")
            if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
                raise ValueError(f"invalid SHA-256 for {group}/{name}")
            files[name] = (group, expected)
    executables = deployment.get("executables", [])
    if (not isinstance(executables, list) or any(not isinstance(name, str) or name not in deployment["artifacts"]
                                                for name in executables)):
        raise ValueError("executables must name approved artifacts")
    return files, set(executables)


def deployment_files(root):
    for directory, children, files in os.walk(root, onerror=raise_walk_error, followlinks=False):
        here = Path(directory)
        for name in sorted(children + files):
            path = here / name
            mode = path.lstat().st_mode
            if name in children and stat.S_ISDIR(mode):
                continue
            if not stat.S_ISREG(mode):
                raise ValueError(f"deployment inputs must be regular files and directories: {path.relative_to(root)}")
            yield path.relative_to(root).as_posix(), path


def raise_walk_error(error):
    raise error


def copy_checked(source, target, expected, group, name, executable):
    # Hash the copied stream so the launcher receives exactly the bytes checked here.
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    target.parent.mkdir(parents=True, exist_ok=True)
    digest = sha256()
    with os.fdopen(os.open(source, flags), "rb") as incoming, target.open("xb") as outgoing:
        if not stat.S_ISREG(os.fstat(incoming.fileno()).st_mode):
            raise ValueError(f"deployment input is not a regular file: {name}")
        for chunk in iter(lambda: incoming.read(1024 * 1024), b""):
            digest.update(chunk)
            outgoing.write(chunk)
    if digest.hexdigest() != expected:
        raise ValueError(f"{group}/{name}: deployment SHA-256 differs from the reviewed release")
    target.chmod(0o555 if executable else 0o444)


def verify_deployment(source, output, deployment):
    if source is None or output is None:
        raise ValueError("provide --deployment-input and --verified-deployment for the activation path")
    if source.is_symlink() or not source.is_dir():
        raise ValueError("deployment input must be a directory of the actual launch files")
    source = source.resolve()
    parent = output.parent.resolve(strict=True)
    if not output.name or parent.is_relative_to(source):
        raise ValueError("verified deployment must be a fresh path outside the deployment input")
    output = parent / output.name
    files, executable = checked_manifest(deployment)
    actual = dict(deployment_files(source))
    missing, unexpected = sorted(files.keys() - actual.keys()), sorted(actual.keys() - files.keys())
    if missing or unexpected:
        raise ValueError(f"deployment file set differs from the reviewed release; missing={missing!r}, unexpected={unexpected!r}")
    with TemporaryDirectory(prefix="verified-release-", dir=parent) as scratch:
        payload = Path(scratch) / "payload"
        payload.mkdir()
        for name, (group, expected) in files.items():
            copy_checked(actual[name], payload / name, expected, group, name, name in executable)
        output.mkdir(mode=0o700)
        try:
            payload.rename(output / "payload")
        except OSError:
            output.rmdir()
            raise
        for directory, _, _ in os.walk(output / "payload", topdown=False, onerror=raise_walk_error):
            Path(directory).chmod(0o555)
        output.chmod(0o500)
    return output / "payload"
