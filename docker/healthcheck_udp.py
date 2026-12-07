"""Healthcheck del gateway UDP. Un JSON sin token tiene que responder 400."""
import json
import socket
import sys


def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(3)
    try:
        sock.sendto(b'{}', ('127.0.0.1', 9999))
        datos, _direccion = sock.recvfrom(2048)
        cuerpo = json.loads(datos.decode('utf-8'))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return 1
    finally:
        sock.close()
    return 0 if cuerpo.get('estado') == 400 else 1


if __name__ == '__main__':
    sys.exit(main())
