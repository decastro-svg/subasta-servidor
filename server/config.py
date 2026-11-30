"""Parámetros del servidor. main.py permite cambiarlos por línea de comandos."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    host: str = "127.0.0.1"
    port: int = 9000
    backlog: int = 128             # cola de conexiones pendientes de accept()
    max_line: int = 256            # bytes máximos por mensaje
    max_connections: int = 500     # tope de clientes simultáneos
    idle_timeout: float = 120.0    # segundos sin ningún mensaje (cliente pasivo)
    line_timeout: float = 5.0      # segundos para terminar una línea ya empezada
    write_timeout: float = 5.0     # segundos para vaciar el envío a un cliente
    outbox_size: int = 64          # mensajes pendientes por cliente (backpressure)
    auction_seconds: float = 60.0  # duración de cada subasta
    max_auctions: int = 100        # tope de subastas en memoria
    store_latency: float = 0.005   # simula I/O lenta al guardar una puja (s)
    use_lock: bool = True          # False solo para demostrar la condición de carrera
