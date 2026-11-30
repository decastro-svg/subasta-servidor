"""Cliente interactivo: lo que escribes se envía; lo que llega se imprime con '<'.

Uso: python tests/client.py [host] [puerto]
"""
import socket
import sys
import threading

host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 9000
sock = socket.create_connection((host, port))


def listen() -> None:
    for line in sock.makefile("r", encoding="utf-8"):
        print("<", line.rstrip())
    print("[conexión cerrada por el servidor]")


threading.Thread(target=listen, daemon=True).start()
try:
    for line in sys.stdin:
        sock.sendall(line.encode())
except (KeyboardInterrupt, OSError):
    pass
finally:
    sock.close()
