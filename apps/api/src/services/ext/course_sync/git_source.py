"""Fetch a public HTTPS Git repository without inheriting local Git credentials."""

import ipaddress
import os
import re
import signal
import socket
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from .parser import SourceSnapshot, SyncError, read_directory, relative_path

HOST = re.compile(
    r"(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z][a-zA-Z0-9-]{0,62}"
)
REPO_PATH = re.compile(r"(?:/[a-zA-Z0-9_.~-]+)+/?")
BRANCH = re.compile(r"[a-zA-Z0-9_][a-zA-Z0-9_./-]{0,254}")
CLONE_TIMEOUT = 90


def validate_git_url(url: str) -> str:
    if (
        len(url) > 2048
        or not url.startswith("https://")
        or any(char.isspace() or ord(char) < 32 or char in "\\" for char in url)
    ):
        raise SyncError("Repository URL must use HTTPS")
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        raise SyncError("Invalid HTTPS repository URL") from exc
    host = parsed.hostname or ""
    if (
        not HOST.fullmatch(host)
        or parsed.netloc.lower() not in {host, f"{host}:443"}
        or not REPO_PATH.fullmatch(parsed.path)
        or parsed.query
        or parsed.fragment
        or "?" in url
        or "#" in url
        or any(part in {".", ".."} for part in parsed.path.split("/"))
    ):
        raise SyncError(
            "Use a public HTTPS repository URL without credentials, query, or fragment"
        )
    return host


def _public_address(host: str) -> str:
    try:
        records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise SyncError("Could not resolve the repository host") from exc
    addresses = [ipaddress.ip_address(record[4][0]) for record in records]
    if not addresses or any(
        not address.is_global
        or address.is_multicast
        or address.is_reserved
        or address.is_loopback
        or address.is_link_local
        or address.is_unspecified
        for address in addresses
    ):
        raise SyncError("Repository host must resolve to public addresses")
    address = min(addresses, key=lambda value: value.version)
    return f"[{address}]" if address.version == 6 else str(address)


def read_git(
    url: str, branch: str | None = None, subdir: str | None = None
) -> SourceSnapshot:
    host = validate_git_url(url)
    if branch is not None and (
        not BRANCH.fullmatch(branch)
        or ".." in branch
        or any(
            part in {"", "."} or part.startswith(".") or part.endswith(".lock")
            for part in branch.split("/")
        )
        or branch.endswith(".")
    ):
        raise SyncError("Invalid Git branch name")
    relative = relative_path(subdir) if subdir else None

    with TemporaryDirectory(prefix="learnhouse-course-sync-") as workspace:
        checkout = Path(workspace) / "checkout"
        # Pin the validated address so the HTTPS client cannot resolve a different
        # target. Redirects, alternate protocols and inherited Git config are disabled.
        address = _public_address(host)
        options = [
            "git",
            "-c",
            f"http.curloptResolve={host}:443:{address}",
            "-c",
            "http.followRedirects=false",
            "-c",
            "http.sslVerify=true",
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            "credential.helper=",
            "clone",
            "--depth",
            "1",
            "--single-branch",
            "--no-tags",
            "--template=",
        ]
        if branch is not None:
            options.extend(["--branch", branch])
        env = {
            "PATH": os.defpath,
            "HOME": workspace,
            "XDG_CONFIG_HOME": workspace,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_ALLOW_PROTOCOL": "https",
        }
        try:
            with subprocess.Popen(
                [*options, "--", url, str(checkout)],
                cwd=workspace,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            ) as process:
                try:
                    if process.wait(timeout=CLONE_TIMEOUT):
                        raise SyncError(
                            "Git clone failed. Check the public repository URL and branch."
                        )
                except subprocess.TimeoutExpired as exc:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait()
                    raise SyncError("Git clone timed out") from exc
        except OSError as exc:
            raise SyncError("Git is unavailable on the server") from exc

        root = checkout
        if relative:
            for part in relative.parts:
                if part.startswith("."):
                    raise SyncError("Invalid repository subdirectory")
                root /= part
                if root.is_symlink():
                    raise SyncError(
                        "Repository subdirectory must not use symbolic links"
                    )
        return read_directory(root)
