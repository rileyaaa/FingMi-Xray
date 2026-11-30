#!/usr/bin/env python3
"""Owned loopback certificate fixtures only; NOT an Xray/Core/TOFU test.

Default: generate ephemeral certificates, exercise strict reference TLS and
exact leaf-fingerprint controls on one loopback listener, delete all keys.
--prepare: create a NEW private directory for a subsequent authorized test.
No network downloads, external endpoints, system trust changes, or proxying.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import tempfile
import threading

NAME = 'fingmi-cert.invalid'
WRONG_NAME = 'wrong-cert.invalid'
TIMEOUT = 5


def openssl(*args):
    subprocess.run(['openssl', *map(str, args)], check=True,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.PIPE, timeout=30)


def fingerprint(path):
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(path.read_text('ascii'))).hexdigest()


def prepare(root):
    root.mkdir(mode=0o700, parents=False, exist_ok=False)
    root.chmod(0o700)  # Do not inherit a parent directory setgid bit.
    for ca in ('trusted', 'unknown'):
        openssl('req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-sha256',
                '-days', '2', '-subj', '/CN=FingMi fixture ' + ca,
                '-addext', 'basicConstraints=critical,CA:TRUE,pathlen:0',
                '-addext', 'keyUsage=critical,keyCertSign,cRLSign',
                '-keyout', root / (ca + '.key'), '-out', root / (ca + '.pem'))
    leaves = {'A': ('trusted', NAME), 'B': ('trusted', NAME),
              'C': ('unknown', NAME), 'W': ('trusted', WRONG_NAME)}
    result = {'scope': 'OWNED_CERTIFICATE_FIXTURE_ONLY_NOT_XRAY',
              'server_name': NAME, 'leaf_sha256': {}}
    for index, (label, (ca, name)) in enumerate(leaves.items(), 1):
        ext = root / (label + '.ext')
        ext.write_text('basicConstraints=critical,CA:FALSE\n'
                       'keyUsage=critical,digitalSignature,keyEncipherment\n'
                       'extendedKeyUsage=serverAuth\n'
                       'subjectKeyIdentifier=hash\n'
                       'authorityKeyIdentifier=keyid,issuer\n'
                       'subjectAltName=DNS:' + name + '\n', encoding='ascii')
        openssl('req', '-new', '-newkey', 'rsa:2048', '-nodes', '-sha256',
                '-subj', '/CN=' + name, '-keyout', root / (label + '.key'),
                '-out', root / (label + '.csr'))
        openssl('x509', '-req', '-in', root / (label + '.csr'), '-sha256',
                '-days', '2', '-CA', root / (ca + '.pem'), '-CAkey', root / (ca + '.key'),
                '-set_serial', str(index), '-extfile', ext, '-out', root / (label + '.pem'))
        ext.unlink()
        (root / (label + '.csr')).unlink()
        result['leaf_sha256'][label] = fingerprint(root / (label + '.pem'))
    if len(set(result['leaf_sha256'].values())) != len(leaves):
        raise RuntimeError('fixture certificates are not distinct')
    # CA keys are never needed by the server and must not survive preparation.
    for ca in ('trusted', 'unknown'):
        (root / (ca + '.key')).unlink()
    (root / 'fixture.json').write_text(json.dumps(result, indent=2) + '\n', encoding='ascii')
    return result


def exercise(listener, root, label, expected_pin=None):
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.minimum_version = ssl.TLSVersion.TLSv1_2
    # Each control uses a new handshake; avoid post-handshake ticket writes.
    server.num_tickets = 0
    server.load_cert_chain(root / (label + '.pem'), root / (label + '.key'))
    client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client.minimum_version = ssl.TLSVersion.TLSv1_2
    client.load_verify_locations(cafile=root / 'trusted.pem')
    assert client.verify_mode == ssl.CERT_REQUIRED and client.check_hostname
    observed = {}

    def peer():
        try:
            raw, addr = listener.accept()
            with raw:
                raw.settimeout(TIMEOUT)
                assert addr[0] == '127.0.0.1'
                with server.wrap_socket(raw, server_side=True) as conn:
                    observed['peer_tls'] = True
                    observed['application_bytes'] = len(conn.recv(1))
                    if observed['application_bytes'] == 1:
                        conn.sendall(b'K')
                    conn.unwrap().close()
        except ssl.SSLError:
            observed['peer_tls'] = False
            observed['application_bytes'] = 0
        except Exception as error:
            observed['peer_error'] = type(error).__name__

    thread = threading.Thread(target=peer)
    thread.start()
    result = {}
    try:
        with socket.create_connection(listener.getsockname(), timeout=TIMEOUT) as raw:
            with client.wrap_socket(raw, server_hostname=NAME) as conn:
                result['observed_sha256'] = hashlib.sha256(conn.getpeercert(binary_form=True)).hexdigest()
                if expected_pin is not None and result['observed_sha256'] != expected_pin:
                    # Reference check for fixture suitability only. Never send
                    # application data to a different leaf, even under same CA.
                    result['result'] = 'REFERENCE_LEAF_MISMATCH'
                else:
                    conn.sendall(b'Q')
                    assert conn.recv(1) == b'K'
                    result['result'] = 'REFERENCE_TLS_OK'
                conn.unwrap().close()
    except ssl.SSLCertVerificationError as error:
        result.update(result='REFERENCE_CERT_VERIFY_REJECTED', verify_code=error.verify_code)
    finally:
        thread.join(TIMEOUT * 2)
        assert not thread.is_alive() and 'peer_error' not in observed, observed
    return dict(result, **observed)


def selftest():
    with tempfile.TemporaryDirectory(prefix='fingmi-certificate-fixture-') as tmp:
        root = Path(tmp) / 'certs'
        manifest = prepare(root)
        pins = manifest['leaf_sha256']
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.settimeout(TIMEOUT)
            listener.bind(('127.0.0.1', 0))
            listener.listen(1)
            cases = [('trusted-A', 'A', None, 'REFERENCE_TLS_OK', 1),
                     ('same-CA-B-unpinned-control', 'B', None, 'REFERENCE_TLS_OK', 1),
                     ('exact-leaf-A', 'A', pins['A'], 'REFERENCE_TLS_OK', 1),
                     ('rotated-B', 'B', pins['A'], 'REFERENCE_LEAF_MISMATCH', 0),
                     ('unknown-CA-C', 'C', None, 'REFERENCE_CERT_VERIFY_REJECTED', 0),
                     ('wrong-name-W', 'W', None, 'REFERENCE_CERT_VERIFY_REJECTED', 0),
                     ('restore-A', 'A', pins['A'], 'REFERENCE_TLS_OK', 1)]
            for name, leaf, pin, wanted, count in cases:
                result = exercise(listener, root, leaf, pin)
                assert result['result'] == wanted and result['application_bytes'] == count, (name, result)
                if 'observed_sha256' in result:
                    assert result['observed_sha256'] == pins[leaf], (name, result)
                if leaf == 'C':
                    assert result['verify_code'] == 20, result
                if leaf == 'W':
                    assert result['verify_code'] == 62, result
                print(json.dumps(dict(case=name, **result), sort_keys=True), flush=True)
        print('PASS_XRAY_CERTIFICATE_FIXTURE_REFERENCE_7_NOT_CORE_NOT_ANDROID_NOT_TOFU', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare', type=Path, help='new private directory; generated test keys stay local')
    args = parser.parse_args()
    os.umask(0o077)
    if args.prepare is None:
        selftest()
    else:
        parent = args.prepare.absolute().parent
        if parent.resolve(strict=True) != parent or not parent.is_dir() or parent.stat().st_uid != os.getuid():
            parser.error('prepare parent must be an owned real directory')
        if args.prepare.exists() or args.prepare.is_symlink():
            parser.error('prepare destination already exists')
        print(json.dumps(prepare(args.prepare.absolute()), sort_keys=True))


if __name__ == '__main__':
    main()
