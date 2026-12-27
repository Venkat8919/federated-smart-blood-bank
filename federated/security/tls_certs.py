"""
X.509 certificate helper for securing Flower gRPC transport with TLS/mTLS.
Generates ephemeral CA, server (SAN: localhost, 127.0.0.1), and client certs
using `cryptography`. NEVER commit generated .key files to Git!
"""

import datetime
import ipaddress
import os
from typing import Dict

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID


def generate_dev_tls_bundle(out_dir: str, days_valid: int = 30) -> Dict[str, str]:
    """
    Generates a self-signed CA + server certificate + one client certificate in out_dir.
    Returns paths dict: ca_cert, ca_key, server_cert, server_key, client_cert, client_key.
    """
    os.makedirs(out_dir, exist_ok=True)
    now = datetime.datetime.now(datetime.timezone.utc)
    expires = now + datetime.timedelta(days=days_valid)

    # 1. Root CA
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_subject = x509.Name([
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Federated Smart Blood Bank CA"),
        x509.NameAttribute(NameOID.COMMON_NAME, "FSBB-Root-CA"),
    ])
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_subject)
        .issuer_name(ca_subject)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(expires)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(ca_key, hashes.SHA256())
    )

    # 2. Server Certificate (SAN localhost / 127.0.0.1)
    server_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    server_subject = x509.Name([
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Federated Smart Blood Bank"),
        x509.NameAttribute(NameOID.COMMON_NAME, "localhost"),
    ])
    server_cert = (
        x509.CertificateBuilder()
        .subject_name(server_subject)
        .issuer_name(ca_subject)
        .public_key(server_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(expires)
        .add_extension(
            x509.SubjectAlternativeName([
                x509.DNSName("localhost"),
                x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
            ]),
            critical=False,
        )
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(ca_key, hashes.SHA256())
    )

    # 3. Client Certificate (for Envoy/Nginx mTLS termination)
    client_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    client_subject = x509.Name([
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "FSBB Participating Blood Bank"),
        x509.NameAttribute(NameOID.COMMON_NAME, "blood-bank-client"),
    ])
    client_cert = (
        x509.CertificateBuilder()
        .subject_name(client_subject)
        .issuer_name(ca_subject)
        .public_key(client_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(expires)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(ca_key, hashes.SHA256())
    )

    paths = {}
    items = [
        ("ca_cert", "ca.crt", ca_cert.public_bytes(serialization.Encoding.PEM)),
        ("ca_key", "ca.key", ca_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption())),
        ("server_cert", "server.crt", server_cert.public_bytes(serialization.Encoding.PEM)),
        ("server_key", "server.key", server_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption())),
        ("client_cert", "client.crt", client_cert.public_bytes(serialization.Encoding.PEM)),
        ("client_key", "client.key", client_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption())),
    ]
    for dict_key, filename, data in items:
        full_path = os.path.join(out_dir, filename)
        with open(full_path, "wb") as f:
            f.write(data)
        paths[dict_key] = full_path
    return paths
