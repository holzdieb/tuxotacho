# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Archive sync with a WebDAV cloud (Nextcloud, ownCloud and any other WebDAV server).

Files are only added, never deleted or overwritten: new downloads go up, files that another
computer put into the cloud come down. The archive file names contain the download time, so
equal names mean equal files.
"""
from __future__ import annotations

import base64
import logging
import ssl
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from .i18n import _

log = logging.getLogger("tuxotacho.cloud")

SUBFOLDERS = ("Fahrer", "Fahrzeuge")
TIMEOUT = 60
DAV = "{DAV:}"


class CloudError(Exception):
    pass


def dav_url(server: str, user: str) -> str:
    """WebDAV base URL. A bare Nextcloud/ownCloud address gets the usual files path added."""
    server = server.strip()
    if "://" not in server:
        server = "https://" + server
    parts = urllib.parse.urlsplit(server)
    path = parts.path.rstrip("/")
    if path in ("", "/nextcloud", "/owncloud", "/cloud"):
        path += "/remote.php/dav/files/" + urllib.parse.quote(user)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path + "/", "", ""))


@dataclass
class SyncResult:
    uploaded: list[str] = field(default_factory=list)
    downloaded: list[str] = field(default_factory=list)

    def summary(self) -> str:
        return _("Cloud: {0} hochgeladen, {1} heruntergeladen").format(len(self.uploaded), len(self.downloaded))


class Dav:
    def __init__(self, server: str, user: str, password: str, folder: str = "TuxoTacho"):
        if not server or not user:
            raise CloudError(_("Cloud-Adresse und Benutzername fehlen."))
        self.base = dav_url(server, user)
        self.folder = folder.strip("/") or "TuxoTacho"
        token = base64.b64encode(f"{user}:{password}".encode()).decode()
        self.auth = "Basic " + token
        self.ctx = ssl.create_default_context()

    # --- low level ---------------------------------------------------------------
    def url(self, rel: str) -> str:
        return self.base + "/".join(urllib.parse.quote(p) for p in rel.strip("/").split("/") if p)

    def request(self, method: str, rel: str, data: bytes | None = None, headers: dict | None = None):
        req = urllib.request.Request(self.url(rel), data=data, method=method)
        req.add_header("Authorization", self.auth)
        req.add_header("User-Agent", "TuxoTacho")
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT, context=self.ctx) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
        except urllib.error.URLError as e:
            raise CloudError(_("Cloud nicht erreichbar: {0}").format(e.reason)) from e
        except OSError as e:
            raise CloudError(_("Cloud nicht erreichbar: {0}").format(e)) from e

    def check(self, status: int, what: str):
        if status in (401, 403):
            raise CloudError(_("Anmeldung an der Cloud fehlgeschlagen. Benutzername und App-Passwort prüfen."))
        if status >= 400:
            raise CloudError(_("Cloud meldet Fehler {0} bei {1}.").format(status, what))

    def listing(self, rel: str) -> dict[str, bool] | None:
        """Entries of a folder: name -> is folder. None if the folder does not exist."""
        body = (b'<?xml version="1.0"?><d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/></d:prop>'
                b'</d:propfind>')
        status, data = self.request("PROPFIND", rel + "/", body,
                                    {"Depth": "1", "Content-Type": "application/xml; charset=utf-8"})
        if status == 404:
            return None
        self.check(status, rel or "/")
        own = urllib.parse.urlsplit(self.url(rel + "/")).path.rstrip("/")
        out = {}
        for resp in ET.fromstring(data).iter(DAV + "response"):
            href = resp.findtext(DAV + "href") or ""
            path = urllib.parse.unquote(urllib.parse.urlsplit(href).path).rstrip("/")
            if path == urllib.parse.unquote(own):
                continue
            is_dir = resp.find(f".//{DAV}resourcetype/{DAV}collection") is not None
            out[path.rsplit("/", 1)[-1]] = is_dir
        return out

    def mkdirs(self, rel: str):
        done = ""
        for part in rel.strip("/").split("/"):
            done = f"{done}/{part}" if done else part
            status, _b = self.request("MKCOL", done)
            if status not in (201, 405):     # 405: exists already
                self.check(status, done)

    def put(self, rel: str, data: bytes):
        status, _b = self.request("PUT", rel, data, {"Content-Type": "application/octet-stream"})
        self.check(status, rel)

    def get(self, rel: str) -> bytes:
        status, data = self.request("GET", rel)
        self.check(status, rel)
        return data

    # --- high level --------------------------------------------------------------
    def test(self) -> str:
        if self.listing("") is None:
            raise CloudError(_("Die WebDAV-Adresse {0} gibt es nicht.").format(self.base))
        self.mkdirs(self.folder)
        return _("Verbindung in Ordnung. Das Archiv wird in {0} abgelegt.").format(self.url(self.folder))

    def sync(self, root: Path) -> SyncResult:
        res = SyncResult()
        self.mkdirs(self.folder)
        for sub in SUBFOLDERS:
            remote_sub = f"{self.folder}/{sub}"
            remote_keys = self.listing(remote_sub)
            if remote_keys is None:
                self.mkdirs(remote_sub)
                remote_keys = {}
            local_sub = root / sub
            local_keys = {p.name for p in local_sub.iterdir() if p.is_dir()} if local_sub.is_dir() else set()
            for key in sorted(local_keys | {k for k, d in remote_keys.items() if d}):
                rdir = f"{remote_sub}/{key}"
                remote = self.listing(rdir) if key in remote_keys else None
                if remote is None:
                    self.mkdirs(rdir)
                    remote = {}
                remote_files = {n for n, d in remote.items() if not d and n.upper().endswith(".DDD")}
                ldir = local_sub / key
                local_files = {p.name for p in ldir.glob("*") if p.suffix.upper() == ".DDD"} if ldir.is_dir() else set()
                for name in sorted(local_files - remote_files):
                    self.put(f"{rdir}/{name}", (ldir / name).read_bytes())
                    res.uploaded.append(f"{sub}/{key}/{name}")
                for name in sorted(remote_files - local_files):
                    data = self.get(f"{rdir}/{name}")
                    ldir.mkdir(parents=True, exist_ok=True)
                    tmp = ldir / (name + ".part")
                    tmp.write_bytes(data)
                    tmp.replace(ldir / name)
                    res.downloaded.append(f"{sub}/{key}/{name}")
        log.info("%s", res.summary())
        return res


def from_config(cfg: dict) -> Dav | None:
    c = cfg.get("cloud") or {}
    if not c.get("enabled") or not c.get("server"):
        return None
    return Dav(c.get("server", ""), c.get("user", ""), c.get("password", ""), c.get("folder", "TuxoTacho"))
