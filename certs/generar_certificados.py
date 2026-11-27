"""
Genera los certificados HTTPS de la intranet de la clínica (sin mkcert ni openssl).

  1. Una CA propia "Heroes del Corazon - CA Intranet" (se crea una sola vez y se reutiliza).
  2. Un certificado de servidor firmado por esa CA para las IP/nombres indicados.

Uso (desde la raíz del proyecto):
    backend\\venv\\Scripts\\python.exe certs\\generar_certificados.py 172.16.16.154 [más IPs o nombres]

Archivos que quedan en certs/ (ignorados por git):
    ca.crt          -> se instala en cada PC de la clínica como "Entidad de certificación raíz de confianza"
    ca.key          -> PRIVADA: no sale de este servidor
    servidor.crt    -> lo usa Vite (HTTPS)
    servidor.key    -> PRIVADA: lo usa Vite (HTTPS)

Si cambia la IP del servidor, se vuelve a ejecutar con la nueva IP: la CA se conserva y
los equipos que ya la instalaron no necesitan hacer nada.
"""
import datetime
import ipaddress
import sys
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

DIR = Path(__file__).resolve().parent
CA_CRT, CA_KEY = DIR / "ca.crt", DIR / "ca.key"
SRV_CRT, SRV_KEY = DIR / "servidor.crt", DIR / "servidor.key"
ORG = "Heroes del Corazon"


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def _write_key(path, key):
    path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )


def load_or_create_ca():
    if CA_CRT.exists() and CA_KEY.exists():
        key = serialization.load_pem_private_key(CA_KEY.read_bytes(), password=None)
        return x509.load_pem_x509_certificate(CA_CRT.read_bytes()), key

    key = rsa.generate_private_key(public_exponent=65537, key_size=4096)
    name = x509.Name([
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, ORG),
        x509.NameAttribute(NameOID.COMMON_NAME, f"{ORG} - CA Intranet"),
    ])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(_now() - datetime.timedelta(days=1))
        .not_valid_after(_now() + datetime.timedelta(days=3650))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, key_cert_sign=True, crl_sign=True,
                content_commitment=False, key_encipherment=False, data_encipherment=False,
                key_agreement=False, encipher_only=False, decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA256())
    )
    _write_key(CA_KEY, key)
    CA_CRT.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    print(f"CA nueva creada: {CA_CRT}")
    return cert, key


def create_server_cert(hosts, ca_cert, ca_key):
    sans = []
    for host in hosts:
        try:
            sans.append(x509.IPAddress(ipaddress.ip_address(host)))
        except ValueError:
            sans.append(x509.DNSName(host))

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    cert = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, ORG),
            x509.NameAttribute(NameOID.COMMON_NAME, hosts[0]),
        ]))
        .issuer_name(ca_cert.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(_now() - datetime.timedelta(days=1))
        # 825 días: límite que aceptan Chrome/Edge/Firefox/Safari para CAs privadas.
        .not_valid_after(_now() + datetime.timedelta(days=825))
        .add_extension(x509.SubjectAlternativeName(sans), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, key_encipherment=True, content_commitment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=False,
                crl_sign=False, encipher_only=False, decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False
        )
        .sign(ca_key, hashes.SHA256())
    )
    _write_key(SRV_KEY, key)
    SRV_CRT.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    print(f"Certificado de servidor: {SRV_CRT}")
    print(f"  válido para: {', '.join(hosts)}")
    print(f"  vence: {cert.not_valid_after_utc:%Y-%m-%d}")


if __name__ == "__main__":
    extra = sys.argv[1:]
    if not extra:
        sys.exit("Indica la IP del servidor, ej: generar_certificados.py 172.16.16.154")
    hosts = list(dict.fromkeys([*extra, "localhost", "127.0.0.1"]))
    ca_cert, ca_key = load_or_create_ca()
    create_server_cert(hosts, ca_cert, ca_key)
