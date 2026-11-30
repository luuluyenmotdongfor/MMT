"""Generate a local lab CA and a TLS server certificate; never install trust automatically."""
import argparse
from datetime import datetime, timedelta, timezone
import ipaddress
import hashlib
import os
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


def ensure_certificate(folder, lan_ip):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    ca_path, cert_path, key_path = (folder/name for name in ("ca.crt", "server.crt", "server.key"))
    address = ipaddress.ip_address(lan_ip)
    if not address.is_private or address.is_unspecified or address.is_multicast:
        raise ValueError("LAN mode requires a private, concrete IP address.")
    now = datetime.now(timezone.utc)
    if all(p.exists() for p in (ca_path, cert_path, key_path)):
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        names = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        if address in names.get_values_for_type(x509.IPAddress) and cert.not_valid_after_utc > now+timedelta(days=1):
            return ca_path, cert_path, key_path
        raise ValueError("Certificate has a different LAN IP or expired. Move data/tls aside and regenerate; re-trust the new CA.")
    if any(p.exists() for p in (ca_path, cert_path, key_path)):
        raise ValueError("Incomplete TLS files. Move data/tls aside before regenerating.")
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "MMT local coursework CA")])
    ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=5)).not_valid_after(now+timedelta(days=90))
          .add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True)
          .add_extension(x509.KeyUsage(digital_signature=True,content_commitment=False,key_encipherment=False,data_encipherment=False,
              key_agreement=False,key_cert_sign=True,crl_sign=True,encipher_only=None,decipher_only=None),critical=True)
          .sign(ca_key,hashes.SHA256()))
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    cert = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"MMT lab server")]))
            .issuer_name(ca_name).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now-timedelta(minutes=5)).not_valid_after(now+timedelta(days=90))
            .add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost"),x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                x509.IPAddress(address)]),critical=False)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),critical=False)
            .sign(ca_key,hashes.SHA256()))
    # The CA private key isn't retained; no general-purpose signing endpoint exists.
    with key_path.open("xb") as stream:
        os.chmod(key_path, 0o600)
        stream.write(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    ca_path.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    return ca_path, cert_path, key_path


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ip",required=True)
    parser.add_argument("--directory",default=str(Path(__file__).resolve().parents[1]/"data"/"tls"))
    args=parser.parse_args()
    paths=ensure_certificate(args.directory,args.ip)
    print("TLS files ready. Copy only ca.crt to a device that needs to trust this lab.")
    print("CA:",paths[0])
    certificate=x509.load_pem_x509_certificate(paths[1].read_bytes())
    print("MMT_SERVER_CERT_SHA256="+hashlib.sha256(certificate.public_bytes(serialization.Encoding.DER)).hexdigest())


if __name__=="__main__":
    main()
