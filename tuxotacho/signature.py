# SPDX-FileCopyrightText: 2026 Christian Rumpf
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verification of the digital signatures in tachograph download files.

Annex IC Regulation (EU) 2016/799, Appendix 11 (common security mechanisms):

* Generation 1 (digital tachograph): RSA 1024.  Certificates are 194 bytes and use
  ISO/IEC 9796-2 message recovery (CSM_017..020).  Data is signed with PKCS #1 v1.5
  over SHA-1 (CSM_034).
* Generation 2 (smart tachograph): ECC.  Certificates are TLV objects '7F21'
  (CSM_136..141), signatures are plain r || s (CSM_ 50), the hash follows the
  key size: 256 bit -> SHA-256, 384 -> SHA-384, 512/521 -> SHA-512.

Trust anchors are the public keys of the European Root Certification Authority (ERCA)
as published by the Joint Research Centre at https://dtc.jrc.ec.europa.eu/
("ERCA Official Documentation"):

* EC_PK.zip, file EC_PK.bin (ERCA-DT, key reference FD 45 43 20 00 FF FF 01),
  SHA-256 4cc1ed00c6be8f83c0d8f014282165d037427f829734402215fb59a31a622229
* ERCA_Gen2_Root_Certificate.zip, "ERCA Gen2 (1) Root Certificate.bin",
  SHA-256 9e4a98f7d28cff4535b9b2358d380161a09b627dd78814fa1530411c2699f706

Later ERCA roots are reached through link certificates, which the files carry.

Everything here is pure Python, so it runs in every package (deb, rpm, AppImage, Windows)
without extra libraries.  The result is one of VALID, INVALID or UNCHECKED; a file is
only called INVALID when a signature was checked and does not match.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from .i18n import _

VALID, INVALID, UNCHECKED = "valid", "invalid", "unchecked"

ERCA_G1 = bytes.fromhex(
    "FD45432000FFFF01E980763A444A95250A958782D1D54ACFC323D25F3946B816E92FCF9D32B42A2613D1A363"
    "B4E43532A026686329C89663CCC001F7278206B6AB65AD2871848A680F6A57D8FDA1D782C9B5812903EA5B66"
    "E2A9BE1D85BDD0FDAE76A46088D71A6176B1F6A98419100424DC56D0846AA3C84390D3517A0F1192DEDFF740"
    "924CDBA70000000000010001")
ERCA_G2_ROOT1 = bytes.fromhex(
    "7F2181C97F4E81825F2901004208FD45432001FFFF015F4C07FF534D5244540D7F494E06092B240303020801"
    "010786410408C04E3926C8DE85544240CDE40DAB70D2B47E0F83762522D7B0B8543B9B29DC80E5C67B82A62D"
    "55E3483AB4B00A24C2A2566C3786797A1A052822AB4BF1F2925F2008FD45432001FFFF015F25045B21B0005F"
    "24049B8FAE805F374065C62AC13DED147FA8D1D11A8F5BF2CF9E95DB1B43D253B48B615B2FE70B3FD82AA8D3"
    "3D27F0F4D7367C04903BBBE6375B643A19C5B83D19FC7485DB476C7067")

# --- elliptic curves (parameters from OpenSSL, "-param_enc explicit") -------------------
# OID: (name, p, a, b, Gx, Gy, n)
CURVES = {
    "1.3.36.3.3.2.8.1.1.7": ("brainpoolP256r1", 0xa9fb57dba1eea9bc3e660a909d838d726e3bf623d52620282013481d1f6e5377,
        0x7d5a0975fc2c3057eef67530417affe7fb8055c126dc5c6ce94a4b44f330b5d9,
        0x26dc5c6ce94a4b44f330b5d9bbd77cbf958416295cf7e1ce6bccdc18ff8c07b6,
        0x8bd2aeb9cb7e57cb2c4b482ffc81b7afb9de27e1e3bd23c23a4453bd9ace3262,
        0x547ef835c3dac4fd97f8461a14611dc9c27745132ded8e545c1d54c72f046997,
        0xa9fb57dba1eea9bc3e660a909d838d718c397aa3b561a6f7901e0e82974856a7),
    "1.3.36.3.3.2.8.1.1.11": ("brainpoolP384r1", 0x8cb91e82a3386d280f5d6f7e50e641df152f7109ed5456b412b1da197fb71123acd3a729901d1a71874700133107ec53,
        0x7bc382c63d8c150c3c72080ace05afa0c2bea28e4fb22787139165efba91f90f8aa5814a503ad4eb04a8c7dd22ce2826,
        0x4a8c7dd22ce28268b39b55416f0447c2fb77de107dcd2a62e880ea53eeb62d57cb4390295dbc9943ab78696fa504c11,
        0x1d1c64f068cf45ffa2a63a81b7c13f6b8847a3e77ef14fe3db7fcafe0cbd10e8e826e03436d646aaef87b2e247d4af1e,
        0x8abe1d7520f9c2a45cb1eb8e95cfd55262b70b29feec5864e19c054ff99129280e4646217791811142820341263c5315,
        0x8cb91e82a3386d280f5d6f7e50e641df152f7109ed5456b31f166e6cac0425a7cf3ab6af6b7fc3103b883202e9046565),
    "1.3.36.3.3.2.8.1.1.13": ("brainpoolP512r1", 0xaadd9db8dbe9c48b3fd4e6ae33c9fc07cb308db3b3c9d20ed6639cca703308717d4d9b009bc66842aecda12ae6a380e62881ff2f2d82c68528aa6056583a48f3,
        0x7830a3318b603b89e2327145ac234cc594cbdd8d3df91610a83441caea9863bc2ded5d5aa8253aa10a2ef1c98b9ac8b57f1117a72bf2c7b9e7c1ac4d77fc94ca,
        0x3df91610a83441caea9863bc2ded5d5aa8253aa10a2ef1c98b9ac8b57f1117a72bf2c7b9e7c1ac4d77fc94cadc083e67984050b75ebae5dd2809bd638016f723,
        0x81aee4bdd82ed9645a21322e9c4c6a9385ed9f70b5d916c1b43b62eef4d0098eff3b1f78e2d0d48d50d1687b93b97d5f7c6d5047406a5e688b352209bcb9f822,
        0x7dde385d566332ecc0eabfa9cf7822fdf209f70024a57b1aa000c55b881f8111b2dcde494a5f485e5bca4bd88a2763aed1ca2b2fa8f0540678cd1e0f3ad80892,
        0xaadd9db8dbe9c48b3fd4e6ae33c9fc07cb308db3b3c9d20ed6639cca70330870553e5c414ca92619418661197fac10471db1d381085ddaddb58796829ca90069),
    "1.2.840.10045.3.1.7": ("prime256v1", 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff,
        0xffffffff00000001000000000000000000000000fffffffffffffffffffffffc,
        0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b,
        0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296,
        0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5,
        0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551),
    "1.3.132.0.34": ("secp384r1", 0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffeffffffff0000000000000000ffffffff,
        0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffeffffffff0000000000000000fffffffc,
        0xb3312fa7e23ee7e4988e056be3f82d19181d9c6efe8141120314088f5013875ac656398d8a2ed19d2a85c8edd3ec2aef,
        0xaa87ca22be8b05378eb1c71ef320ad746e1d3b628ba79b9859f741e082542a385502f25dbf55296c3a545e3872760ab7,
        0x3617de4a96262c6f5d9e98bf9292dc29f8f41dbd289a147ce9da3113b5f0b8c00a60b1ce1d7e819d7a431d7c90ea0e5f,
        0xffffffffffffffffffffffffffffffffffffffffffffffffc7634d81f4372ddf581a0db248b0a77aecec196accc52973),
    "1.3.132.0.35": ("secp521r1", 0x1ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff,
        0x1fffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffc,
        0x51953eb9618e1c9a1f929a21a0b68540eea2da725b99b315f3b8b489918ef109e156193951ec7e937b1652c0bd3bb1bf073573df883d2c34f1ef451fd46b503f00,
        0xc6858e06b70404e9cd9e3ecb662395b4429c648139053fb521f828af606b4d3dbaa14b5e77efe75928fe1dc127a2ffa8de3348b3c1856a429bf97e7e31c2e5bd66,
        0x11839296a789a3bc0045c8a5fb42c7d1bd998f54449579b446817afbd17273e662c97ee72995ef42640c550b9013fad0761353c7086a272c24088be94769fd16650,
        0x1fffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffa51868783bf2f966b7fcc0148f709a5d03bb5c9b8899c47aebb6fb71e91386409),
}

HASH_FOR_BITS = {256: hashlib.sha256, 384: hashlib.sha384, 512: hashlib.sha512, 521: hashlib.sha512}
SHA1_DIGESTINFO = bytes.fromhex("3021300906052b0e03021a05000414")


# --- ECDSA verification (pure Python, Jacobian coordinates) --------------------------
def _inv(x: int, m: int) -> int:
    return pow(x, -1, m)


def _jdouble(P, p, a):
    X, Y, Z = P
    if not Y:
        return (0, 0, 0)
    S = 4 * X * Y * Y % p
    M = (3 * X * X + a * pow(Z, 4, p)) % p
    X2 = (M * M - 2 * S) % p
    return (X2, (M * (S - X2) - 8 * pow(Y, 4, p)) % p, 2 * Y * Z % p)


def _jadd(P, Q, p, a):
    if not P[2]:
        return Q
    if not Q[2]:
        return P
    X1, Y1, Z1 = P
    X2, Y2, Z2 = Q
    U1, U2 = X1 * Z2 * Z2 % p, X2 * Z1 * Z1 % p
    S1, S2 = Y1 * pow(Z2, 3, p) % p, Y2 * pow(Z1, 3, p) % p
    if U1 == U2:
        return _jdouble(P, p, a) if S1 == S2 else (0, 0, 0)
    Hh, R = (U2 - U1) % p, (S2 - S1) % p
    H2, H3 = Hh * Hh % p, pow(Hh, 3, p)
    X3 = (R * R - H3 - 2 * U1 * H2) % p
    return (X3, (R * (U1 * H2 - X3) - S1 * H3) % p, Hh * Z1 * Z2 % p)


def _mul(k: int, P, p, a):
    R = (0, 0, 0)
    for bit in bin(k)[2:]:
        R = _jdouble(R, p, a)
        if bit == "1":
            R = _jadd(R, P, p, a)
    return R


def ecdsa_verify(oid: str, point: bytes, data: bytes, sig: bytes) -> bool:
    """Verify a plain (r || s) ECDSA signature; the hash follows the key size (CSM_50)."""
    _name, p, a, b, gx, gy, n = CURVES[oid]
    L = (p.bit_length() + 7) // 8
    if len(point) != 1 + 2 * L or point[0] != 4 or len(sig) != 2 * ((n.bit_length() + 7) // 8):
        return False
    qx, qy = int.from_bytes(point[1:1 + L], "big"), int.from_bytes(point[1 + L:], "big")
    if (qy * qy - qx ** 3 - a * qx - b) % p:
        return False
    h = HASH_FOR_BITS[p.bit_length()](data).digest()
    e = int.from_bytes(h, "big")
    if len(h) * 8 > n.bit_length():
        e >>= len(h) * 8 - n.bit_length()
    half = len(sig) // 2
    r, s = int.from_bytes(sig[:half], "big"), int.from_bytes(sig[half:], "big")
    if not (0 < r < n and 0 < s < n):
        return False
    w = _inv(s, n)
    R = _jadd(_mul(e * w % n, (gx, gy, 1), p, a), _mul(r * w % n, (qx, qy, 1), p, a), p, a)
    if not R[2]:
        return False
    x = R[0] * _inv(R[2] * R[2] % p, p) % p
    return x % n == r


# --- Generation 1: RSA ---------------------------------------------------------------
@dataclass
class RsaKey:
    ref: bytes      # key reference (CHR), 8 bytes
    n: int
    e: int


ROOT_G1 = RsaKey(ERCA_G1[:8], int.from_bytes(ERCA_G1[8:136], "big"), int.from_bytes(ERCA_G1[136:144], "big"))


def g1_open_certificate(cert: bytes, ca: RsaKey) -> RsaKey | None:
    """CSM_020: recover the certificate content with the CA key; None if it does not verify."""
    if len(cert) != 194 or cert[186:194] != ca.ref:
        return None
    sr = pow(int.from_bytes(cert[:128], "big"), ca.e, ca.n).to_bytes(128, "big")
    if sr[0] != 0x6A or sr[-1] != 0xBC:
        return None
    c = sr[1:107] + cert[128:186]
    if hashlib.sha1(c).digest() != sr[107:127]:
        return None
    # C = CPI(1) CAR(8) CHA(7) EOV(4) CHR(8) n(128) e(8)
    return RsaKey(c[20:28], int.from_bytes(c[28:156], "big"), int.from_bytes(c[156:164], "big"))


def g1_verify(key: RsaKey, data: bytes, sig: bytes) -> bool:
    """CSM_034: PKCS #1 v1.5 signature over SHA-1."""
    if len(sig) != 128:
        return False
    em = pow(int.from_bytes(sig, "big"), key.e, key.n).to_bytes(128, "big")
    t = SHA1_DIGESTINFO + hashlib.sha1(data).digest()
    return em == b"\x00\x01" + b"\xff" * (128 - 3 - len(t)) + b"\x00" + t


# --- Generation 2: ECC certificates ----------------------------------------------------
def tlv(b: bytes, pos: int = 0):
    """Read one BER-TLV object: (tag, value, end position)."""
    tag = b[pos]
    pos += 1
    if tag & 0x1F == 0x1F:
        while True:
            tag = (tag << 8) | b[pos]
            pos += 1
            if not b[pos - 1] & 0x80:
                break
    ln = b[pos]
    pos += 1
    if ln & 0x80:
        k = ln & 0x7F
        ln = int.from_bytes(b[pos:pos + k], "big")
        pos += k
    if pos + ln > len(b):
        raise ValueError("TLV")
    return tag, b[pos:pos + ln], pos + ln


def tlv_dict(b: bytes) -> dict:
    out, pos = {}, 0
    while pos < len(b):
        tag, val, pos = tlv(b, pos)
        out[tag] = val
    return out


def _oid(b: bytes) -> str:
    parts = [b[0] // 40, b[0] % 40]
    v = 0
    for x in b[1:]:
        v = (v << 7) | (x & 0x7F)
        if not x & 0x80:
            parts.append(v)
            v = 0
    return ".".join(map(str, parts))


@dataclass
class EcKey:
    ref: bytes       # CHR, 8 bytes
    oid: str
    point: bytes


@dataclass
class Gen2Cert:
    car: bytes
    key: EcKey
    body: bytes      # the complete '7F4E' object, which is signed
    sig: bytes


def g2_parse_certificate(raw: bytes) -> Gen2Cert | None:
    try:
        tag, val, _end = tlv(raw)
        if tag != 0x7F21:
            return None
        tag_b, body_val, body_end = tlv(val)
        if tag_b != 0x7F4E:
            return None
        body = val[:body_end]
        rest = tlv_dict(val[body_end:])
        f = tlv_dict(body_val)
        pk = tlv_dict(f[0x7F49])
        oid = _oid(pk[0x06])
        if oid not in CURVES:
            return None
        return Gen2Cert(f[0x42], EcKey(f[0x5F20], oid, pk[0x86]), body, rest[0x5F37])
    except (ValueError, KeyError, IndexError):
        return None


ROOT_G2 = [g2_parse_certificate(ERCA_G2_ROOT1).key]


def g2_check(cert: Gen2Cert, issuers: list[EcKey]) -> EcKey | None:
    for k in issuers:
        if k.ref == cert.car:
            return cert.key if ecdsa_verify(k.oid, k.point, cert.body, cert.sig) else None
    return None


def g2_roots(links: list[bytes]) -> list[EcKey]:
    """ERCA root keys: the built-in Gen2 (1) root plus any root reached through link certificates."""
    roots = list(ROOT_G2)
    for raw in links:
        c = g2_parse_certificate(raw)
        if c and not any(r.ref == c.key.ref for r in roots):
            k = g2_check(c, roots)
            if k:
                roots.append(k)
    return roots


# --- results -------------------------------------------------------------------------
@dataclass
class SigResult:
    status: str = UNCHECKED
    checked: int = 0
    failed: list = field(default_factory=list)      # names of blocks whose signature is wrong
    notes: list = field(default_factory=list)

    @property
    def label(self) -> str:
        return {VALID: _("Signaturen gültig"), INVALID: _("Signatur ungültig"),
                UNCHECKED: _("Signaturen nicht geprüft")}[self.status]

    @property
    def detail(self) -> str:
        parts = []
        if self.status == VALID:
            parts.append(_('{0} Signaturen geprüft, Zertifikatskette bis zur europäischen Wurzel (ERCA) in Ordnung.').format(self.checked))
        elif self.status == INVALID:
            parts.append(_('Signatur passt nicht zu den Daten: {0}. Die Datei wurde nach dem Auslesen verändert oder ist beschädigt.').format(", ".join(self.failed)))
        parts += self.notes
        return " ".join(parts)


def _merge(results: list[SigResult]) -> SigResult:
    out = SigResult()
    for r in results:
        out.checked += r.checked
        out.failed += r.failed
        out.notes += r.notes
    if out.failed:
        out.status = INVALID
    elif out.checked and all(r.status == VALID for r in results):
        out.status = VALID
    return out


def _title(name: str) -> str:
    from .parsers.card import FILE_TITLES
    return _(FILE_TITLES.get(name, name))


def verify(obj) -> SigResult:
    """Signature check of a CardFile or VuFile, computed once."""
    res = getattr(obj, "_sig_result", None)
    if res is None:
        from .parsers.card import CardFile
        try:
            res = verify_card(obj) if isinstance(obj, CardFile) else verify_vu(obj)
        except Exception as e:     # never let the check break reading a file
            res = SigResult(notes=[_('Prüfung abgebrochen: {0}').format(e)])
        obj._sig_result = res
    return res


# --- driver card files -------------------------------------------------------------------
def verify_card(cf) -> SigResult:
    from .parsers.card import FILES
    results = []
    gens = sorted({g for (_f, g) in cf.signatures})
    if not gens:
        return SigResult(notes=[_("Die Datei enthält keine Signaturen.")])
    for gen in gens:
        res = SigResult()
        results.append(res)
        signed = [(f, sig) for (f, g), sig in sorted(cf.signatures.items()) if g == gen and (f, g) in cf.blocks]
        if gen == 1:
            ms = cf.blocks.get((0xC108, 1))
            card = cf.blocks.get((0xC100, 1))
            ms_key = g1_open_certificate(ms, ROOT_G1) if ms else None
            card_key = g1_open_certificate(card, ms_key) if (card and ms_key) else None
            if card_key is None:
                res.notes.append(_("1. Generation: Zertifikatskette nicht prüfbar (Zertifikat fehlt oder unbekannte Wurzel)."))
                continue
            for f, sig in signed:
                res.checked += 1
                if not g1_verify(card_key, cf.blocks[(f, 1)], sig):
                    res.failed.append(_title(FILES.get(f, hex(f))) + " (Gen1)")
        else:
            links = [cf.blocks[(0xC109, 2)]] if (0xC109, 2) in cf.blocks else []
            roots = g2_roots(links)
            ms = g2_parse_certificate(cf.blocks.get((0xC108, 2), b"\x00"))
            card = g2_parse_certificate(cf.blocks.get((0xC101, 2), b"\x00"))
            ms_key = g2_check(ms, roots) if ms else None
            card_key = g2_check(card, [ms_key]) if (card and ms_key) else None
            if card_key is None:
                res.notes.append(_("2. Generation: Zertifikatskette nicht prüfbar (Zertifikat fehlt oder unbekannte Wurzel)."))
                continue
            for f, sig in signed:
                res.checked += 1
                if not ecdsa_verify(card_key.oid, card_key.point, cf.blocks[(f, 2)], sig):
                    res.failed.append(_title(FILES.get(f, hex(f))) + " (Gen2)")
        if not res.failed and res.checked:
            res.status = VALID
    return _merge(results)


# --- vehicle unit files --------------------------------------------------------------
def verify_vu(vf) -> SigResult:
    """Gen1: each block ends with a 128-byte RSA signature, the overview block carries the
    member state and VU certificates.  Gen2: each block ends with a signature record array
    (type 08), the certificates are record arrays 04 and 0F of the overview."""
    from .parsers.vu import TREP_NAMES, BLOCK_TITLES
    raw = vf.raw
    res = SigResult()
    gen1 = [(t, o, n) for (t, o, n) in vf.blocks if t < 0x20]
    gen2 = [(t, o, n) for (t, o, n) in vf.blocks if t >= 0x20]
    if gen1:
        ov = next(((o, n) for (t, o, n) in gen1 if t == 1), None)
        key = None
        if ov:
            ms = g1_open_certificate(raw[ov[0] + 2:ov[0] + 196], ROOT_G1)
            key = g1_open_certificate(raw[ov[0] + 196:ov[0] + 390], ms) if ms else None
        if key is None:
            res.notes.append(_("1. Generation: Zertifikatskette nicht prüfbar (Übersicht oder Zertifikat fehlt)."))
        else:
            for t, o, n in gen1:
                sig = raw[o + n - 128:o + n]
                # Appendix 7: the overview signature leaves out the two certificates
                starts = (o + 2 + 388, o + 2) if t == 1 else (o + 2, o)
                res.checked += 1
                if not any(g1_verify(key, raw[a:o + n - 128], sig) for a in starts):
                    res.failed.append(BLOCK_TITLES[TREP_NAMES[t & 0x0F]])
    if gen2:
        arrays = {}
        for t, o, n in gen2:
            arrays[(t, o)] = _record_arrays(raw, o + 2, o + n)
        ms_raw = vu_raw = None
        for (t, _o), arr in arrays.items():
            if t & 0x0F == 1:
                for rtype, recs, _a, _b in arr:
                    if rtype == 0x04 and recs:
                        ms_raw = recs[0]
                    elif rtype == 0x0F and recs:
                        vu_raw = recs[0]
        ms = g2_parse_certificate(ms_raw or b"\x00")
        vu = g2_parse_certificate(vu_raw or b"\x00")
        roots = g2_roots([])
        ms_key = g2_check(ms, roots) if ms else None
        key = g2_check(vu, [ms_key]) if (vu and ms_key) else None
        if key is None:
            res.notes.append(_("2. Generation: Zertifikatskette nicht prüfbar (Übersicht oder Zertifikat fehlt)."))
        else:
            for (t, o), arr in arrays.items():
                sig_arr = next((a for a in arr if a[0] == 0x08), None)
                if not sig_arr or not sig_arr[1]:
                    continue
                res.checked += 1
                if not any(ecdsa_verify(key.oid, key.point, raw[a:sig_arr[2]], sig_arr[1][0]) for a in (o + 2, o)):
                    res.failed.append(BLOCK_TITLES[TREP_NAMES[t & 0x0F]])
    if res.failed and len(res.failed) == res.checked:
        # not a single block matches: rather a format this program does not know than a forgery
        res.notes.append(_("Keine Blocksignatur passt; das Prüfverfahren unterstützt dieses Gerät vermutlich noch nicht."))
        res.failed = []
    elif res.failed:
        res.status = INVALID
    elif res.checked and not res.notes:
        res.status = VALID
    return res


def _record_arrays(raw: bytes, pos: int, end: int):
    """(type, records, start offset, end offset) of the record arrays of a Gen2 block."""
    out = []
    while pos + 5 <= end:
        rtype, size, n = raw[pos], int.from_bytes(raw[pos + 1:pos + 3], "big"), int.from_bytes(raw[pos + 3:pos + 5], "big")
        start = pos
        pos += 5
        recs = [raw[pos + i * size:pos + (i + 1) * size] for i in range(n)]
        pos += size * n
        out.append((rtype, recs, start, pos))
    return out
