"""Ağa açma ve uzak koşum makinesi kurulumu (aga-acik-baslat.cmd, uzak-makine-baslat.cmd)."""
import dataclasses
import datetime as dt
import getpass
import ipaddress
import os
import socket
import zipfile
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.cli import common, server

CERT = "deploy/certs/sunucu.pem"
KEY = "deploy/certs/sunucu.key"
PACKAGE = "data/uzak-makine.zip"
# Pakete yalnız bunlar girer: .env, data/ (veritabanı, ana anahtar), artifacts/ ve özel anahtar GİRMEZ.
PACKED = ("backend/app", "backend/tap_sdk", "config/tap.yaml", "requirements.lock", "uzak-makine-baslat.cmd")
SOURCE = {".py", ".ini", ".mako", ".html", ".js", ".css", ".svg", ".png", ".jpg", ".yaml", ".txt", ".lock", ".cmd"}
OWN = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Ainan")])  # bu aracın ürettiği sertifikanın adı
BROWSERS = {"1": "chrome", "2": "msedge"}


def local_ip() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("10.255.255.255", 1))  # paket gönderilmez; yalnız çıkış adresi seçilir
            return sock.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def self_made(cert: Path) -> bool:
    loaded = x509.load_pem_x509_certificate(cert.read_bytes())
    return loaded.subject == OWN and loaded.issuer == OWN


def certificate(root: Path, names: list[str]) -> bool:
    """Sertifika yoksa üretir. Kendi ürettiğini süresi dolunca veya adlar değişince yeniler;
    kurumun koyduğu sertifikaya ve anahtara dokunmaz."""
    cert, key_file = root / CERT, root / KEY
    now = dt.datetime.now(dt.timezone.utc)
    if cert.is_file() and key_file.is_file():
        if not self_made(cert):
            return False
        valid_to = x509.load_pem_x509_certificate(cert.read_bytes()).not_valid_after_utc
        if valid_to > now + dt.timedelta(days=7) and set(names) <= set(server.cert_names(cert)):
            return False

    def entry(name: str):
        try:
            return x509.IPAddress(ipaddress.ip_address(name))
        except ValueError:
            return x509.DNSName(name)

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    built = (x509.CertificateBuilder().subject_name(OWN).issuer_name(OWN).public_key(key.public_key())
             .serial_number(x509.random_serial_number())
             .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=825))
             .add_extension(x509.SubjectAlternativeName([entry(n) for n in names]), critical=False)
             .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
             .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
             .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
             .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(key.public_key()), critical=False)
             .add_extension(x509.KeyUsage(True, False, True, False, False, False, False, False, False), critical=True)
             .sign(key, hashes.SHA256()))
    cert.parent.mkdir(parents=True, exist_ok=True)
    cert.write_bytes(built.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    return True


def package(root: Path) -> Path:
    out = root / PACKAGE
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in PACKED:
            top = root / name
            for path in [top] if top.is_file() else sorted(top.rglob("*")):
                inside = path.relative_to(root).parts
                if (path.is_file() and not path.is_symlink() and path.suffix in SOURCE  # anahtar, .env girmez
                        and not any(part.startswith(".") or part == "__pycache__" for part in inside)):
                    archive.write(path, "/".join(inside))
        cert = root / CERT
        if cert.is_file() and self_made(cert):  # kurum sertifikasında uzak makine Windows deposunu kullanır
            archive.writestr(CERT, cert.read_bytes())
    return out


def prepare() -> int:
    """Sertifikayı ve uzak makineye kopyalanacak paketi hazırlar."""
    address = local_ip()
    found = ["localhost", "127.0.0.1", address, socket.gethostname(), *common.load_config().server_names]
    names = list(dict.fromkeys(name.lower() for name in found))  # tarayıcı adı küçük harfle gönderir
    if certificate(common.ROOT, names):
        print("Yeni sertifika üretildi (deploy/certs). Uzak makinelere yeni paketi kopyalayın.")
    out = package(common.ROOT)
    print(f"\nUzak makineye kopyalanacak paket: {out}")
    print(f"Uzak makinede sunucu adresi:      https://{address}:8443")
    print("Anahtar:                          uygulamada Ayarlar > Anahtar oluştur (tür: uzak makine)")
    print("Windows güvenlik duvarı sorarsa yalnız 'Özel ağlar' için izin verin.\n")
    return 0


def remote_machine() -> int:
    """İlk çalıştırmada adres, anahtar ve tarayıcıyı sorup .env dosyasına yazar; sonra ajanı başlatır."""
    asked = {}
    if not os.environ.get("TAP_AGENT_SERVER"):
        address = input("Sunucu adresi (ör. https://192.168.1.35:8443): ").strip().rstrip("/")
        if not address.startswith("https://"):
            raise ValueError("adres https:// ile başlamalı")
        asked["TAP_AGENT_SERVER"] = address
    if not os.environ.get("TAP_AGENT_TOKEN"):
        token = getpass.getpass("Makine anahtarı (yapıştırın, ekranda görünmez): ").strip()
        if not token or any(c.isspace() for c in token):
            raise ValueError("anahtar boş veya hatalı")
        asked["TAP_AGENT_TOKEN"] = token
    if not os.environ.get("TAP_AGENT_BROWSER"):
        asked["TAP_AGENT_BROWSER"] = BROWSERS.get(input("Tarayıcı: 1) Chrome  2) Edge  [1]: ").strip() or "1", "chrome")
    if asked:
        with open(common.ROOT / ".env", "a", encoding="utf-8") as env:
            env.write("".join(f"\n{name}={value}" for name, value in asked.items()) + "\n")
        os.environ.update(asked)
    browser = os.environ["TAP_AGENT_BROWSER"]
    config = dataclasses.replace(common.load_config(), browser_channel=browser)
    ca = common.ROOT / CERT
    print(f"Tarayıcı: {browser}   (ayarı değiştirmek için .env dosyasını düzenleyin)")
    return server.agent(os.environ["TAP_AGENT_SERVER"], 1, str(ca) if ca.is_file() and self_made(ca) else None,
                        config=config)
