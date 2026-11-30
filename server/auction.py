"""Estado compartido: cada Auction guarda la mejor oferta y la protege con un Lock."""
import asyncio
import contextlib

from .config import Config


class Auction:
    def __init__(self, name: str, cfg: Config):
        self.name = name
        self.cfg = cfg
        self.highest = 0
        self.leader: str | None = None
        self.closed = False
        self.members = set()  # sesiones suscritas a los avisos
        # nullcontext solo existe para demostrar la carrera sin Lock (--no-lock)
        self._lock = asyncio.Lock() if cfg.use_lock else contextlib.nullcontext()
        self._timer = asyncio.create_task(self._close_later())

    def join(self, session) -> None:
        self.members.add(session)

    def leave(self, session) -> None:
        self.members.discard(session)

    def broadcast(self, text: str) -> None:
        """Encola el mensaje a cada miembro. No espera: un cliente lento no frena a otros."""
        for m in list(self.members):
            m.send(text)

    async def bid(self, nick: str, amount: int) -> str:
        """Sección crítica: comparar, guardar y actualizar deben ocurrir sin intercalarse."""
        async with self._lock:
            if self.closed:
                return "ERR auction_closed"
            if amount <= self.highest:
                return f"ERR too_low {self.highest}"
            await asyncio.sleep(self.cfg.store_latency)  # simula guardar la puja
            self.highest, self.leader = amount, nick
            self.broadcast(f"NEWBID {amount} {nick}")
            return "OK"

    async def _close_later(self) -> None:
        await asyncio.sleep(self.cfg.auction_seconds)
        async with self._lock:
            self.closed = True
            self.broadcast(f"SOLD {self.leader or 'NONE'} {self.highest}")

    def cancel(self) -> None:
        self._timer.cancel()


class AuctionHouse:
    """Registro de subastas por nombre."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self._auctions: dict[str, Auction] = {}

    def get_or_create(self, name: str) -> Auction | None:
        """None si se alcanzó el tope de subastas. Sin await: es atómico en asyncio."""
        a = self._auctions.get(name)
        if a is None:
            if len(self._auctions) >= self.cfg.max_auctions:
                return None
            a = self._auctions[name] = Auction(name, self.cfg)
        return a

    def shutdown(self) -> None:
        for a in self._auctions.values():
            a.cancel()
