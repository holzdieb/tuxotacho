# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Download of tachograph cards via a PC/SC smart card reader.

Implements Annex 1B/1C Appendix 7 chapter 3 ("Tachograph cards downloading protocol"):
  * unsigned files: ICC, IC, certificates
  * signed files: SELECT, PERFORM HASH OF FILE, READ BINARY, PSO: COMPUTE DIGITAL SIGNATURE
  * driver card: update LastCardDownload in EF Card_Download (DDP_035)
The result is stored in the standard TLV format (DDP_040..046), i.e. the usual .DDD file.
"""
from __future__ import annotations

from ..i18n import _, N_, table
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

AID_G1 = bytes.fromhex("FF544143484F")      # "\xFFTACHO"
AID_G2 = bytes.fromhex("FF534D524454")      # "\xFFSMRDT"

UNSIGNED_MF = [0x0002, 0x0005]
G1_CERTS = [0xC100, 0xC108]
G1_SIGNED = [0x0501, 0x0520, 0x0502, 0x0503, 0x0504, 0x0505, 0x0506, 0x0507, 0x0508,
             0x050E, 0x0521, 0x0522]
G2_CERTS = [0xC100, 0xC101, 0xC108, 0xC109]
G2_SIGNED = [0x0501, 0x0525, 0x0520, 0x0502, 0x0503, 0x0504, 0x0505, 0x0506, 0x0507, 0x0508,
             0x050E, 0x0521, 0x0522, 0x0523, 0x0524, 0x0526, 0x0527, 0x0528, 0x0529, 0x0530]
# 0x0540 (VU_Configuration) is not part of the card download and is access-protected
MANDATORY = {0x0501, 0x0520, 0x0504}

CHUNK = 0xC8


class CardError(Exception):
    pass


class FileNotFound(CardError):
    pass


class TransmitError(CardError):
    pass


class BadResponse(CardError):
    pass


def log_path():
    from ..paths import cache_dir
    return cache_dir() / "kartenleser.log"


def write_log(lines: list[str]):
    try:
        with open(log_path(), "w", encoding="utf-8") as f:
            f.write(_('TuxoTacho Kartenleser-Protokoll {0:%d.%m.%Y %H:%M:%S}\n').format(datetime.now()))
            f.write("\n".join(lines) + "\n")
    except OSError:
        pass


def list_readers() -> list[str]:
    try:
        from smartcard.System import readers
    except ImportError as e:      # pragma: no cover
        raise CardError(_("pyscard ist nicht installiert (Paket python3-pyscard)")) from e
    try:
        return [str(r) for r in readers()]
    except Exception as e:  # pcscd not running
        raise CardError(_('PC/SC-Dienst nicht erreichbar ({0}). Läuft pcscd?').format(e)
                        if sys.platform != "win32" else
                        _('Smartcard-Dienst nicht erreichbar ({0}).').format(e)) from e


@dataclass
class DownloadResult:
    data: bytes
    generation: int
    files: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    download_marked: dict = field(default_factory=dict)   # "G1"/"G2" -> True/False/str
    timestamp: datetime | None = None


class CardSession:
    def __init__(self, reader_name: str | None = None, connection=None, protocol: str | None = None):
        self.conn = connection
        self.reader_name = reader_name
        self.protocol = protocol          # "T0", "T1" or None (= T0 first, as the card spec prefers)
        self.log: list[str] = []

    # --- low level -----------------------------------------------------
    def connect(self):
        if self.conn is not None:
            return
        from smartcard.System import readers
        from smartcard.Exceptions import NoCardException, CardConnectionException
        rs = readers()
        if not rs:
            raise CardError(_("Kein Kartenleser gefunden"))
        r = next((x for x in rs if self.reader_name is None or str(x) == self.reader_name), None)
        if r is None:
            raise CardError(_("Kartenleser '{0}' nicht gefunden").format(self.reader_name))
        conn = r.createConnection()
        from smartcard.CardConnection import CardConnection
        protos = {"T0": CardConnection.T0_protocol, "T1": CardConnection.T1_protocol}
        order = [self.protocol] if self.protocol else ["T0", "T1"]
        last = None
        for name in order:
            try:
                try:
                    from smartcard.scard import SCARD_SHARE_EXCLUSIVE, SCARD_RESET_CARD
                    conn.connect(protocol=protos[name], mode=SCARD_SHARE_EXCLUSIVE, disposition=SCARD_RESET_CARD)
                except TypeError:
                    conn.connect(protocol=protos[name])
                self.protocol = name
                last = None
                break
            except NoCardException as e:
                raise CardError(_("Keine Karte im Leser")) from e
            except CardConnectionException as e:
                last = e
                self.log.append(_('Verbindung mit {0} fehlgeschlagen: {1}').format(name, e))
                try:
                    conn.disconnect()
                except Exception:
                    pass
        if last is not None:
            raise CardError(friendly_error(last))
        self.conn = conn
        self.log.append(_('Leser: {0}  Protokoll: {1}  ATR: {2}').format(r, self.protocol, bytes(conn.getATR()).hex(' ')))

    def reset(self):
        """Warm reset of the card (re-connect with SCARD_RESET_CARD)."""
        try:
            from smartcard.scard import SCARD_RESET_CARD
            self.conn.reconnect(disposition=SCARD_RESET_CARD)
            self.log.append(_("Karte zurückgesetzt"))
        except Exception as e:  # pragma: no cover
            self.log.append(_('Reset fehlgeschlagen: {0}').format(e))

    def atr(self) -> bytes:
        return bytes(self.conn.getATR())

    def disconnect(self):
        try:
            if self.conn is not None:
                self.conn.disconnect()
        finally:
            self.conn = None

    def _raw(self, apdu):
        try:
            return self.conn.transmit(list(apdu))
        except Exception as e:
            self.log.append(_('> {0}  ÜBERTRAGUNGSFEHLER: {1}').format(bytes(apdu).hex(' '), e))
            raise TransmitError(_('Übertragungsfehler zum Kartenleser ({0})').format(e)) from e

    def transmit(self, apdu: bytes) -> tuple[bytes, int]:
        data, sw1, sw2 = self._raw(apdu)
        data = bytes(data)
        if sw1 not in (0x61, 0x90) and data:
            self.log.append(f"  roh: {data.hex(' ')} {sw1:02x} {sw2:02x}")
        while sw1 == 0x61:                                   # T=0: more data available
            more, sw1, sw2 = self._raw([0x00, 0xC0, 0x00, 0x00, sw2])
            data += bytes(more)
        if sw1 == 0x6C:                                      # wrong Le, retry with correct one
            data, sw1, sw2 = self._raw(list(apdu[:4]) + [sw2])
            data = bytes(data)
        sw = (sw1 << 8) | sw2
        self.log.append(_('> {0}  < {1:04X} ({2} Bytes)').format(apdu.hex(' '), sw, len(data)))
        return data, sw

    def check(self, sw: int, what: str):
        if sw == 0x9000:
            return
        if sw in (0x6A82, 0x6A88):
            raise FileNotFound(_('{0}: Datei nicht vorhanden').format(what))
        raise CardError(_('{0}: Kartenfehler {1:04X}').format(what, sw))

    # --- commands --------------------------------------------------------
    def select_aid(self, aid: bytes) -> bool:
        _d, sw = self.transmit(bytes([0x00, 0xA4, 0x04, 0x0C, len(aid)]) + aid)
        return sw == 0x9000

    def select_mf(self):
        _d, sw = self.transmit(bytes([0x00, 0xA4, 0x00, 0x0C, 0x02, 0x3F, 0x00]))
        return sw == 0x9000

    VALID_SW1 = {0x61, 0x62, 0x63, 0x64, 0x65, 0x67, 0x68, 0x69, 0x6A, 0x6B, 0x6C, 0x6D, 0x6E, 0x6F, 0x90}

    def select_ef(self, fid: int):
        apdu = bytes([0x00, 0xA4, 0x02, 0x0C, 0x02, fid >> 8, fid & 0xFF])
        _d, sw = self.transmit(apdu)
        if (sw >> 8) not in self.VALID_SW1:
            # implausible status word (seen with some readers right after insertion): retry
            time.sleep(0.2)
            _d, sw = self.transmit(apdu)
            if (sw >> 8) not in self.VALID_SW1:
                raise BadResponse(_('SELECT {0:04X}: ungültige Antwort {1:04X} (Protokoll {2})').format(fid, sw, self.protocol))
        self.check(sw, f"SELECT {fid:04X}")

    def read_ef(self) -> bytes:
        out = b""
        offset = 0
        le = CHUNK
        while offset < 0x8000:
            data, sw = self._read(offset, le)
            if sw == 0x6700 and le > 1:
                # card rejects Le beyond the end of file without telling the rest length:
                # binary search for the largest Le that works at this offset
                lo, hi, best = 1, le - 1, None
                while lo <= hi:
                    mid = (lo + hi) // 2
                    d, s2 = self._read(offset, mid)
                    if s2 == 0x9000:
                        best = d
                        lo = mid + 1
                    elif s2 == 0x6700:
                        hi = mid - 1
                    else:
                        data, sw = d, s2
                        break
                else:
                    if best is None:
                        break                       # nothing readable here: end of file
                    data, sw = best, 0x9000
            if sw == 0x9000:
                out += data
                offset += len(data)
                if len(data) < le or not data:
                    break
                continue
            if sw == 0x6282:              # end of file reached before Le bytes
                out += data
                break
            if sw in (0x6B00, 0x6A86) and offset > 0:   # offset beyond end of file
                break
            self.check(sw, _('READ BINARY @{0}').format(offset))
        return out

    def _read(self, offset: int, le: int):
        return self.transmit(bytes([0x00, 0xB0, (offset >> 8) & 0x7F, offset & 0xFF, le]))

    def hash_file(self):
        _d, sw = self.transmit(bytes([0x80, 0x2A, 0x90, 0x00]))
        self.check(sw, _("PERFORM HASH OF FILE"))

    SIG_LEN = {1: [0x80], 2: [0x40, 0x60, 0x80, 0x00]}   # Gen2: ECDSA 256/384/512 bit

    def compute_signature(self, gen: int) -> bytes:
        lens = self.SIG_LEN[gen]
        known = getattr(self, "_sig_le", {}).get(gen)
        if known is not None:
            lens = [known] + [x for x in lens if x != known]
        sw = 0x6700
        for le in lens:
            data, sw = self.transmit(bytes([0x00, 0x2A, 0x9E, 0x9A, le]))
            if sw == 0x9000:
                if not hasattr(self, "_sig_le"):
                    self._sig_le = {}
                self._sig_le[gen] = le
                return data
            if sw != 0x6700:
                break
        self.check(sw, _("PSO: COMPUTE DIGITAL SIGNATURE"))
        return b""

    def update_binary(self, offset: int, data: bytes):
        apdu = bytes([0x00, 0xD6, offset >> 8, offset & 0xFF, len(data)]) + data
        _d, sw = self.transmit(apdu)
        self.check(sw, _("UPDATE BINARY"))

    # --- high level ------------------------------------------------------
    def download(self, mark_download: bool = True, progress=None) -> DownloadResult:
        """Read the complete card; on link problems retry once with the other protocol (T=0/T=1)."""
        fixed = self.protocol or (None if self.conn is None else "given")
        try:
            return self._download(mark_download, progress)
        except (BadResponse, TransmitError) as e:
            if fixed or self.conn is None:
                raise
            other = "T1" if self.protocol == "T0" else "T0"
            self.log.append(_('--- neuer Versuch mit Protokoll {0} ({1})').format(other, e))
            self.disconnect()
            self.protocol = other
            return self._download(mark_download, progress)

    def _download(self, mark_download: bool, progress) -> DownloadResult:
        self.connect()
        out = bytearray()
        files: list[str] = []
        warnings: list[str] = []
        steps = len(UNSIGNED_MF) + len(G1_CERTS) + len(G1_SIGNED) + len(G2_CERTS) + len(G2_SIGNED)
        done = 0

        def tick(label):
            nonlocal done
            done += 1
            if progress:
                progress(min(done, steps), steps, label)

        def tlv(fid, appendix, value):
            out.extend(fid.to_bytes(2, "big") + bytes([appendix]) + len(value).to_bytes(2, "big") + value)

        # common files in MF (after reset the MF is selected). Optional per DDP_035, so never fatal.
        self.select_mf()
        for fid in UNSIGNED_MF:
            tick(f"EF {fid:04X}")
            try:
                self.select_ef(fid)
                tlv(fid, 0x00, self.read_ef())
                files.append(f"{fid:04X}")
            except (BadResponse, TransmitError):
                raise
            except CardError as e:
                warnings.append(_('EF {0:04X} nicht gelesen ({1})').format(fid, e))

        generation = 1
        for gen, aid, certs, signed in ((1, AID_G1, G1_CERTS, G1_SIGNED), (2, AID_G2, G2_CERTS, G2_SIGNED)):
            appendix = 0x00 if gen == 1 else 0x02
            if not self.select_aid(aid):
                if gen == 1:
                    raise CardError(_("Keine Fahrtenschreiberkarte (Tachograph-Anwendung nicht gefunden)"))
                done += len(certs) + len(signed)
                continue
            generation = gen
            for fid in certs:
                tick(_('Zertifikat {0:04X}').format(fid))
                try:
                    self.select_ef(fid)
                    tlv(fid, appendix, self.read_ef())
                    files.append(f"{fid:04X}/G{gen}")
                except FileNotFound:
                    pass
            for fid in signed:
                tick(_('EF {0:04X} (G{1})').format(fid, gen))
                try:
                    self.select_ef(fid)
                except FileNotFound:
                    if fid in MANDATORY:
                        raise
                    continue
                try:
                    self.hash_file()
                    hashed = True
                except CardError as e:
                    hashed = False
                    warnings.append(_('{0:04X}/G{1}: kein Hash ({2})').format(fid, gen, e))
                try:
                    data = self.read_ef()
                except (BadResponse, TransmitError):
                    raise
                except CardError as e:
                    if fid in MANDATORY:
                        raise
                    warnings.append(_('EF {0:04X}/G{1} übersprungen ({2})').format(fid, gen, e))
                    continue
                tlv(fid, appendix, data)
                files.append(f"{fid:04X}/G{gen}")
                if hashed:
                    try:
                        sig = self.compute_signature(gen)
                        tlv(fid, appendix + 1, sig)
                    except CardError as e:
                        warnings.append(_('{0:04X}/G{1}: keine Signatur ({2})').format(fid, gen, e))

        result = DownloadResult(bytes(out), generation, files, warnings)
        result.timestamp = datetime.now(timezone.utc).replace(microsecond=0)
        if mark_download:
            result.download_marked = self.mark_downloaded(result.timestamp, generation)
        return result

    def mark_downloaded(self, when: datetime, generation: int) -> dict:
        """Write LastCardDownload (TimeReal) into EF Card_Download of every application."""
        value = int(when.timestamp()).to_bytes(4, "big")
        res = {}
        for gen, aid in ((1, AID_G1), (2, AID_G2)):
            if gen > generation:
                break
            key = f"G{gen}"
            try:
                if not self.select_aid(aid):
                    res[key] = _("Anwendung nicht gefunden")
                    continue
                self.select_ef(0x050E)
                self.update_binary(0, value)
                res[key] = True
            except CardError as e:
                res[key] = str(e)
        return res


def wait_for_card(reader_name: str | None, timeout: float = 30.0) -> bool:
    """Poll until a card is present (simple helper for the CLI)."""
    end = time.time() + timeout
    while time.time() < end:
        s = CardSession(reader_name)
        try:
            s.connect()
            s.disconnect()
            return True
        except CardError:
            time.sleep(0.5)
    return False


# ---------------------------------------------------------------------------
# Reader status and quick card check (menu "Kartenleser")
PCSC_HINTS = table({
    0x8010000B: N_("Der Kartenleser wird gerade von einem anderen Programm benutzt (z. B. GloboFleet in der "
                "Windows-VM oder ein zweites TuxoTacho-Fenster). Bitte dort schließen und erneut versuchen."),
    0x8010000C: N_("Keine Karte im Leser. Bitte die Fahrerkarte einstecken."),
    0x80100069: N_("Die Karte wurde während des Lesens gezogen. Bitte neu stecken und erneut auslesen."),
    0x80100066: N_("Die Karte antwortet nicht. Bitte Karte ziehen, Chip prüfen und neu stecken."),
    0x80100067: N_("Die Karte ist ohne Strom. Bitte Karte ziehen und neu stecken."),
    0x80100017: N_("Der Kartenleser ist nicht bereit. Meist ist keine Karte gesteckt, die Karte sitzt nicht richtig "
                "oder der Leser ist gerade an die Windows-VM durchgereicht. Bitte Karte ziehen und neu stecken. "
                "Hilft das nicht: Leser kurz abziehen und wieder anstecken oder "
                "„sudo systemctl restart pcscd“ ausführen."),
})


def vm_running() -> bool:
    """True if a QEMU/KVM guest is running (it may have grabbed the USB card reader)."""
    from pathlib import Path
    try:
        for p in Path("/proc").iterdir():
            if p.name.isdigit():
                try:
                    if b"qemu-system" in (p / "cmdline").read_bytes()[:200]:
                        return True
                except OSError:
                    continue
    except OSError:
        pass
    return False


def friendly_error(exc) -> str:
    """Turn a PC/SC exception into a German hint, keeping the raw code for the log."""
    text = str(exc)
    import re
    m = re.search(r"0x([0-9A-Fa-f]{8})", text)
    code = int(m.group(1), 16) if m else getattr(exc, "hresult", None)
    if code is not None and (code & 0xFFFFFFFF) in PCSC_HINTS:
        hint = PCSC_HINTS[code & 0xFFFFFFFF]
        if (code & 0xFFFFFFFF) in (0x80100017, 0x8010000B) and vm_running():
            hint = (_("Eine virtuelle Maschine (KVM/QEMU) läuft gerade. Ist der Kartenleser dort als USB-Gerät "
                    "eingetragen, gehört er der VM und Linux kann ihn nicht benutzen. Bitte den USB-Eintrag in "
                    "der VM entfernen oder die VM herunterfahren. ")) + hint
        return _('{0} (Code 0x{1:08X})').format(hint, code & 0xFFFFFFFF)
    return _('Karte nicht lesbar ({0})').format(text)


def reader_states() -> dict[str, bool]:
    """Map reader name -> card present, without connecting to the card."""
    try:
        from smartcard.scard import (SCardEstablishContext, SCardReleaseContext, SCardListReaders,
                                     SCardGetStatusChange, SCARD_SCOPE_USER, SCARD_STATE_UNAWARE,
                                     SCARD_STATE_PRESENT, SCARD_S_SUCCESS)
    except ImportError as e:  # pragma: no cover
        raise CardError(_("pyscard ist nicht installiert (Paket python3-pyscard)")) from e
    hr, ctx = SCardEstablishContext(SCARD_SCOPE_USER)
    if hr != SCARD_S_SUCCESS:
        raise CardError(_("PC/SC-Dienst nicht erreichbar. Läuft pcscd?"))
    try:
        hr, names = SCardListReaders(ctx, [])
        if hr != SCARD_S_SUCCESS or not names:
            return {}
        hr, states = SCardGetStatusChange(ctx, 0, [(n, SCARD_STATE_UNAWARE) for n in names])
        if hr != SCARD_S_SUCCESS:
            return {n: False for n in names}
        return {name: bool(state & SCARD_STATE_PRESENT) for name, state, _atr in states}
    finally:
        SCardReleaseContext(ctx)


def quick_check(reader_name: str | None, connection=None) -> dict:
    """Read only the identification of the inserted card (no signatures, nothing is written)."""
    from ..binreader import Reader as BinReader, ia5
    from .. import codes
    s = CardSession(reader_name, connection)
    s.connect()
    try:
        info = {"atr": s.atr().hex(" ").upper(), "generation": None}
        if s.select_aid(AID_G2):
            info["generation"] = 2
        if not s.select_aid(AID_G1):
            if info["generation"] is None:
                info["error"] = _("Keine Fahrtenschreiberkarte (keine Tachograph-Anwendung)")
                return info
        else:
            info["generation"] = info["generation"] or 1
        s.select_ef(0x0501)
        app = s.read_ef()
        info["card_type"] = codes.EQUIPMENT.get(app[0], str(app[0])) if app else "?"
        s.select_ef(0x0520)
        r = BinReader(s.read_ef())
        info["issuing_state"] = codes.nation(r.u8())
        info["card_number"] = ia5(r.bytes(16))
        info["authority"] = r.name()
        r.time_real()
        r.time_real()
        info["expiry"] = r.time_real()
        if r.remaining >= 72:
            info["surname"] = r.name()
            info["first_names"] = r.name()
        try:
            s.select_ef(0x050E)
            info["last_download"] = BinReader(s.read_ef()).time_real()
        except CardError:
            info["last_download"] = None
        return info
    finally:
        s.disconnect()
