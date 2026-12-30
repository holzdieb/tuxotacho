# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Look for a newer version on GitHub (formerly Codeberg) and install it.

Kinds of installation:
- "source": install.sh with an editable pip install. The program files live in a folder the
  user can write to, so the new source archive is unpacked over it.
- "deb" / "rpm": installed from the package. The package of the release is downloaded and
  installed with apt/dnf/zypper through pkexec (the desktop asks for the password).
- "appimage": the AppImage file is replaced by the new one.
- "windows": the frozen Windows build; the setup.exe of the release is downloaded and run
  silently, it closes the old program and starts the new one.
- "system": anything else; the .deb is only downloaded and opened.
After every successful update the program restarts itself.
"""
from __future__ import annotations

from .i18n import _

import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import __version__

REPO = os.environ.get("TUXOTACHO_REPO", "holzdieb/tuxotacho")
GITHUB_API = os.environ.get("TUXOTACHO_UPDATE_API", "https://api.github.com")
GITHUB = "https://github.com"
SERVER = os.environ.get("TUXOTACHO_UPDATE_SERVER", "https://codeberg.org")   # old home, fallback only
TIMEOUT = 15


class UpdateError(Exception):
    pass


@dataclass
class Release:
    version: str
    tag: str
    page: str
    source_url: str
    deb_url: str = ""
    notes: str = ""
    appimage_url: str = ""
    rpm_url: str = ""
    exe_url: str = ""


def parse_version(v: str) -> tuple:
    nums = re.findall(r"\d+", v or "")
    return tuple(int(n) for n in nums[:3]) if nums else (0,)


CA_FILES = ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt",
            "/etc/ssl/ca-bundle.pem", "/etc/ssl/cert.pem")


def _ssl_context():
    """The system's CA certificates; the Python inside the AppImage does not know where they are."""
    import ssl
    ctx = ssl.create_default_context()
    if not ctx.get_ca_certs():
        for f in CA_FILES:
            if os.path.isfile(f):
                ctx.load_verify_locations(f)
                break
    return ctx


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": f"TuxoTacho/{__version__}"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_ssl_context()) as r:
            return r.read()
    except OSError as e:
        raise UpdateError(_("Update-Server nicht erreichbar: {0}").format(e)) from e


def latest_release() -> Release | None:
    """Newest release on GitHub; Codeberg only if GitHub cannot be reached."""
    try:
        return _latest_github()
    except UpdateError:
        return _latest_codeberg()


def _asset(r: dict, ext: str) -> str:
    return next((a.get("browser_download_url", "") for a in r.get("assets") or []
                 if a.get("name", "").endswith(ext)), "")


def _latest_github() -> Release | None:
    api = f"{GITHUB_API}/repos/{REPO}"
    found: list[Release] = []
    try:
        rels = json.loads(_get(f"{api}/releases?per_page=20"))
    except ValueError:
        rels = []
    for r in rels if isinstance(rels, list) else []:
        if r.get("draft") or r.get("prerelease"):
            continue
        tag = r.get("tag_name", "")
        found.append(Release(tag.lstrip("v"), tag, r.get("html_url", ""),
                             f"{GITHUB}/{REPO}/archive/refs/tags/{tag}.tar.gz", _asset(r, ".deb"), r.get("body", ""),
                             _asset(r, ".AppImage"), _asset(r, ".rpm"), _asset(r, "-setup.exe")))
    if not found:
        return None
    return max(found, key=lambda r: parse_version(r.version))


def _latest_codeberg() -> Release | None:
    api = f"{SERVER}/api/v1/repos/{REPO}"
    found: list[Release] = []
    try:
        rels = json.loads(_get(f"{api}/releases?limit=20"))
    except ValueError:
        rels = []
    for r in rels or []:
        if r.get("draft") or r.get("prerelease"):
            continue
        tag = r.get("tag_name", "")
        found.append(Release(tag.lstrip("v"), tag, r.get("html_url", ""),
                             f"{SERVER}/{REPO}/archive/{tag}.tar.gz", _asset(r, ".deb"), r.get("body", ""),
                             _asset(r, ".AppImage"), _asset(r, ".rpm"), _asset(r, "-setup.exe")))
    if not found:
        try:
            tags = json.loads(_get(f"{api}/tags?limit=50"))
        except ValueError:
            tags = []
        for t in tags or []:
            tag = t.get("name", "")
            if re.match(r"v?\d+\.\d+", tag):
                found.append(Release(tag.lstrip("v"), tag, f"{SERVER}/{REPO}/src/tag/{tag}",
                                     f"{SERVER}/{REPO}/archive/{tag}.tar.gz"))
    if not found:
        return None
    return max(found, key=lambda r: parse_version(r.version))


def newer(rel: Release | None) -> bool:
    return rel is not None and parse_version(rel.version) > parse_version(__version__)


def source_dir() -> Path | None:
    """Folder of an editable/source installation that we may overwrite, else None."""
    root = Path(__file__).resolve().parent.parent
    if (root / "pyproject.toml").is_file() and os.access(root, os.W_OK):
        return root
    return None


def _quiet(cmd: list[str]) -> bool:
    try:
        return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def package_type() -> str:
    """"deb" or "rpm" if TuxoTacho was installed from that package, else ""."""
    if shutil.which("dpkg-query") and _quiet(["dpkg-query", "-W", "-f=${Status}", "tuxotacho"]):
        return "deb"
    if shutil.which("rpm") and _quiet(["rpm", "-q", "tuxotacho"]):
        return "rpm"
    return ""


def windows_install_dir() -> Path | None:
    """Folder of the Windows setup installation (TuxoTacho.exe next to the bundled Python)."""
    import sys
    root = Path(sys.prefix).resolve().parent
    return root if (root / "TuxoTacho.exe").is_file() else None


def install_mode() -> str:
    import sys
    if sys.platform == "win32":
        return "windows" if windows_install_dir() else "source"
    if os.environ.get("APPIMAGE"):
        return "appimage"
    if source_dir() is not None:
        return "source"
    return package_type() or "system"


def install_appimage(rel: Release) -> Path:
    """Replace the running AppImage file by the new one (takes effect after a restart)."""
    target = Path(os.environ["APPIMAGE"])
    if not rel.appimage_url:
        raise UpdateError(_("Zu dieser Version gibt es kein AppImage."))
    if not os.access(target.parent, os.W_OK):
        raise UpdateError(_("Der Programmordner ist nicht beschreibbar."))
    tmp = target.with_name(target.name + ".neu")
    tmp.write_bytes(_get(rel.appimage_url))
    os.chmod(tmp, 0o755)
    os.replace(tmp, target)
    return target


def install_source(rel: Release, target: Path | None = None) -> Path:
    """Unpack the release's source archive over the installation folder."""
    target = target or source_dir()
    if target is None:
        raise UpdateError(_("Der Programmordner ist nicht beschreibbar."))
    data = _get(rel.source_url)
    try:
        tf = tarfile.open(fileobj=io.BytesIO(data), mode="r:gz")
    except tarfile.TarError as e:
        raise UpdateError(_("Download beschädigt: {0}").format(e)) from e
    with tf:
        members = tf.getmembers()
        names = [m.name for m in members]
        if not names or "pyproject.toml" not in {n.split("/", 1)[-1] for n in names}:
            raise UpdateError(_("Das Archiv enthält kein TuxoTacho."))
        for m in members:
            parts = m.name.split("/", 1)
            if len(parts) < 2 or not parts[1]:
                continue
            rel_path = Path(parts[1])
            if rel_path.is_absolute() or ".." in rel_path.parts or not (m.isfile() or m.isdir()):
                continue
            dest = target / rel_path
            if m.isdir():
                dest.mkdir(parents=True, exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            src = tf.extractfile(m)
            if src is None:
                continue
            tmp = dest.with_name(dest.name + ".neu")
            tmp.write_bytes(src.read())
            os.chmod(tmp, 0o755 if m.mode & 0o111 else 0o644)
            os.replace(tmp, dest)
    return target


def _download(url: str) -> Path:
    path = Path(tempfile.mkdtemp(prefix="tuxotacho-update-")) / url.rsplit("/", 1)[-1]
    path.write_bytes(_get(url))
    return path


def download_deb(rel: Release) -> Path:
    if not rel.deb_url:
        raise UpdateError(_("Zu dieser Version gibt es kein .deb-Paket."))
    return _download(rel.deb_url)


def package_command(kind: str, path: Path) -> list[str]:
    """Command that installs the downloaded package as root."""
    if kind == "deb":
        if shutil.which("apt-get"):
            return ["apt-get", "install", "-y", "--allow-downgrades", str(path)]
        return ["dpkg", "-i", str(path)]
    if shutil.which("dnf"):
        return ["dnf", "install", "-y", str(path)]
    if shutil.which("zypper"):
        return ["zypper", "--non-interactive", "install", "--allow-unsigned-rpm", str(path)]
    return ["rpm", "-U", "--replacepkgs", str(path)]


def install_package(rel: Release, kind: str) -> Path:
    """Download the .deb/.rpm of the release and install it via pkexec."""
    url = rel.deb_url if kind == "deb" else rel.rpm_url
    if not url:
        raise UpdateError(_("Zu dieser Version gibt es kein .{0}-Paket.").format(kind))
    if not shutil.which("pkexec"):
        raise UpdateError(_("pkexec fehlt – das Paket kann nicht automatisch installiert werden."))
    path = _download(url)
    try:
        res = subprocess.run(["pkexec"] + package_command(kind, path), capture_output=True, text=True,
                             timeout=900)
    except (OSError, subprocess.SubprocessError) as e:
        raise UpdateError(_("Installation nicht möglich: {0}").format(e)) from e
    if res.returncode in (126, 127) and not res.stdout:
        raise UpdateError(_("Installation abgebrochen (keine Berechtigung erteilt)."))
    if res.returncode != 0:
        tail = (res.stderr or res.stdout).strip().splitlines()[-5:]
        raise UpdateError(_("Installation fehlgeschlagen:\n{0}\n\nDas Paket liegt hier: {1}").format(
            "\n".join(tail), path))
    return path


def install(rel: Release) -> Path:
    """Install the release in the way TuxoTacho is installed. Raises UpdateError."""
    mode = install_mode()
    if mode == "appimage":
        return install_appimage(rel)
    if mode == "source":
        return install_source(rel)
    if mode in ("deb", "rpm"):
        return install_package(rel, mode)
    if mode == "windows":
        if not rel.exe_url:
            raise UpdateError(_("Zu dieser Version gibt es kein Windows-Setup."))
        return _download(rel.exe_url)
    return download_deb(rel)
