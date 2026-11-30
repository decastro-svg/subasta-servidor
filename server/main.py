"""Arranque: socket explícito, asyncio, señales y apagado ordenado.

Uso: python -m server.main [--port 9000] [--duration 60] [--idle 120] [--line-timeout 5] [--no-lock]
"""
import argparse
import asyncio
import signal
import socket
import sys
from dataclasses import replace

from .config import Config
from .hub import Hub


def make_listen_socket(cfg: Config) -> socket.socket:
    """Ciclo de vida explícito: socket -> opciones -> bind -> listen -> no bloqueante."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform == "win32":
        # En Windows SO_REUSEADDR permite que DOS procesos usen el mismo puerto;
        # SO_EXCLUSIVEADDRUSE es la opción segura equivalente.
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((cfg.host, cfg.port))
    sock.listen(cfg.backlog)
    sock.setblocking(False)
    return sock


def install_signals(stop: asyncio.Event) -> None:
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows no soporta add_signal_handler
            signal.signal(sig, lambda *_: loop.call_soon_threadsafe(stop.set))


async def run(cfg: Config) -> None:
    hub = Hub(cfg)
    sock = make_listen_socket(cfg)
    server = await asyncio.start_server(hub.handle, sock=sock, limit=cfg.max_line)
    stop = asyncio.Event()
    install_signals(stop)
    print(f"escuchando en {cfg.host}:{cfg.port} (lock={'si' if cfg.use_lock else 'NO'})", flush=True)
    await stop.wait()
    print("apagando: sin nuevas conexiones, cerrando clientes...", flush=True)
    server.close()  # deja de aceptar y cierra el socket de escucha
    await hub.shutdown()
    try:
        await asyncio.wait_for(server.wait_closed(), timeout=cfg.write_timeout)
    except asyncio.TimeoutError:
        pass
    print("servidor detenido", flush=True)


def parse_args() -> Config:
    p = argparse.ArgumentParser(description="Servidor de subasta en vivo (asyncio)")
    p.add_argument("--host", default=Config.host)
    p.add_argument("--port", type=int, default=Config.port)
    p.add_argument("--duration", type=float, default=Config.auction_seconds, help="segundos por subasta")
    p.add_argument("--idle", type=float, default=Config.idle_timeout, help="segundos sin mensajes")
    p.add_argument("--line-timeout", type=float, default=Config.line_timeout, help="segundos para terminar una línea")
    p.add_argument("--max-conn", type=int, default=Config.max_connections)
    p.add_argument("--store-latency", type=float, default=Config.store_latency)
    p.add_argument("--no-lock", action="store_true", help="SOLO para demostrar la condición de carrera")
    a = p.parse_args()
    return replace(Config(), host=a.host, port=a.port, auction_seconds=a.duration,
                   idle_timeout=a.idle, line_timeout=a.line_timeout, max_connections=a.max_conn,
                   store_latency=a.store_latency, use_lock=not a.no_lock)


if __name__ == "__main__":
    try:
        asyncio.run(run(parse_args()))
    except KeyboardInterrupt:
        pass
