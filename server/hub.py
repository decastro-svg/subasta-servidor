"""Hub: estado global del servidor y el ciclo de vida de cada cliente."""
import asyncio

from .auction import AuctionHouse
from .config import Config
from .protocol import ProtocolError, parse
from .session import Session


class Hub:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.house = AuctionHouse(cfg)
        self.sessions: set[Session] = set()
        self.nicks: set[str] = set()
        self.tasks: set[asyncio.Task] = set()

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Se ejecuta una vez por conexión. El finally garantiza liberar el socket."""
        task = asyncio.current_task()
        self.tasks.add(task)
        session = Session(reader, writer, self.cfg)
        try:
            if len(self.sessions) >= self.cfg.max_connections:
                writer.write(b"ERR server_busy\n")
                return
            self.sessions.add(session)
            session.start()
            await self._serve(session)
        except (ConnectionError, OSError):
            pass
        finally:
            self._release(session)
            await session.close()
            self.tasks.discard(task)

    async def _serve(self, s: Session) -> None:
        while not s.dead:
            try:
                raw = await self._read_line(s)
            except asyncio.TimeoutError:
                s.send("ERR timeout")
                return
            except (ValueError, asyncio.LimitOverrunError):
                s.send("ERR line_too_long")
                return
            if not raw.endswith(b"\n"):  # EOF: el cliente cerró (vacío o línea a medias)
                return
            try:
                cmd, args = parse(raw)
                if cmd == "QUIT":
                    s.send("BYE quit")
                    return
                reply = await self._dispatch(s, cmd, args)
            except ProtocolError as e:
                reply = f"ERR {e}"
            s.send(reply)

    async def _read_line(self, s: Session) -> bytes:
        """Espera el primer byte con paciencia (idle) y exige terminar la línea pronto.

        Así un cliente que solo espera avisos no se expulsa, pero uno que envía
        media línea y calla (bloquearía su corrutina) sí.
        """
        first = await asyncio.wait_for(s.reader.read(1), self.cfg.idle_timeout)
        if first in (b"", b"\n"):
            return first
        return first + await asyncio.wait_for(s.reader.readline(), self.cfg.line_timeout)

    async def _dispatch(self, s: Session, cmd: str, args: list[str]) -> str:
        if cmd == "NICK":
            if s.nick:
                raise ProtocolError("already_named")
            if args[0] in self.nicks:
                raise ProtocolError("nick_taken")
            s.nick = args[0]
            self.nicks.add(s.nick)
            return "OK"
        if s.nick is None:
            raise ProtocolError("nick_required")
        if cmd == "JOIN":
            if s.auction:
                raise ProtocolError("already_joined")
            auction = self.house.get_or_create(args[0])
            if auction is None:
                raise ProtocolError("too_many_auctions")
            if auction.closed:
                raise ProtocolError("auction_closed")
            auction.join(s)
            s.auction = auction
            return "OK"
        if s.auction is None:
            raise ProtocolError("join_required")
        if cmd == "HIGHEST":
            return f"HIGHEST {s.auction.highest} {s.auction.leader or 'NONE'}"
        return await s.auction.bid(s.nick, int(args[0]))  # cmd == "BID"

    def _release(self, s: Session) -> None:
        self.sessions.discard(s)
        if s.nick:
            self.nicks.discard(s.nick)
        if s.auction:
            s.auction.leave(s)

    async def shutdown(self) -> None:
        """Apagado ordenado: avisa, vacía colas, cierra sockets y espera a los handlers."""
        self.house.shutdown()
        for s in list(self.sessions):
            s.send("BYE server_shutdown")
        await asyncio.gather(*(s.close() for s in list(self.sessions)))
        if self.tasks:
            await asyncio.wait(self.tasks, timeout=self.cfg.write_timeout)
