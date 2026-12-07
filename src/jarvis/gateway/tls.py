"""The gateway's TLS identity: a self-signed certificate pinned by the phone.

No authority vouches for a Mac at home, so trust comes from pairing: the QR
code carries the certificate's SHA-256 fingerprint and the phone accepts that
certificate and no other.
"""

from __future__ import annotations

import datetime
import hashlib
import ssl
from dataclasses import dataclass
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from jarvis.gateway.paths import write_private

CERT_FILE = "cert.pem"
KEY_FILE = "key.pem"
VALIDITY_DAYS = 3650
COMMON_NAME = "Jarvis Gateway"


@dataclass(frozen=True)
class TlsIdentity:
    cert_path: Path
    key_path: Path
    fingerprint: str  # lowercase hex SHA-256 of the DER certificate

    def server_context(self) -> ssl.SSLContext:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(self.cert_path, self.key_path)
        return context


def fingerprint_of(cert_pem: bytes) -> str:
    certificate = x509.load_pem_x509_certificate(cert_pem)
    return hashlib.sha256(certificate.public_bytes(serialization.Encoding.DER)).hexdigest()


def generate(now: datetime.datetime | None = None) -> tuple[bytes, bytes]:
    """A fresh P-256 key and its self-signed certificate, both PEM encoded."""
    now = now if now is not None else datetime.datetime.now(datetime.UTC)
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, COMMON_NAME)])
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=VALIDITY_DAYS))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    key_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    return certificate.public_bytes(serialization.Encoding.PEM), key_pem


def load_or_create(directory: Path) -> TlsIdentity:
    """Reuse the stored identity: replacing it would unpair every phone."""
    cert_path, key_path = directory / CERT_FILE, directory / KEY_FILE
    if cert_path.is_file() and key_path.is_file():
        try:
            return TlsIdentity(cert_path, key_path, fingerprint_of(cert_path.read_bytes()))
        except ValueError:
            pass
    cert_pem, key_pem = generate()
    write_private(key_path, key_pem)
    write_private(cert_path, cert_pem)
    return TlsIdentity(cert_path, key_path, fingerprint_of(cert_pem))
