"""Una Session = un cliente conectado, con su cola de salida acotada."""
import asyncio
import socket
import struct

from .config import Config


class Session:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, cfg: Config):
        self.reader, self.writer, self.cfg = reader, writer, cfg
        self.nick: str | None = None
        self.auction = None
        self.dead = False
        self._closed = False
        self._outbox: asyncio.Queue = asyncio.Queue(maxsize=cfg.outbox_size)
        self._pump_task: asyncio.Task | None = None

    def start(self) -> None:
        self._pump_task = asyncio.create_task(self._pump())

    def send(self, text: str) -> bool:
        """Encola un mensaje. Cola llena = consumidor lento: se corta la conexión."""
        if self.dead:
            return False
        try:
            self._outbox.put_nowait(text)
            return True
        except asyncio.QueueFull:
            self.kill()
            return False

    def _abort(self) -> None:
        """Corte con RST: SO_LINGER (1, 0) descarta lo pendiente y libera el kernel al instante.

        Sin esto, close() deja los datos sin enviar en una conexión huérfana del kernel.
        """
        sock = self.writer.get_extra_info("socket")
        if sock is not None:
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            except OSError:
                pass
        self.writer.transport.abort()

    def kill(self) -> None:
        """Corte inmediato sin esperar al cliente."""
        self.dead = True
        self._abort()
        if self._pump_task and self._pump_task is not asyncio.current_task():
            self._pump_task.cancel()

    async def _pump(self) -> None:
        """Único escritor del socket: vacía la cola respetando un timeout."""
        try:
            while True:
                msg = await self._outbox.get()
                if msg is None:  # señal de cierre ordenado
                    return
                self.writer.write((msg + "\n").encode())
                await asyncio.wait_for(self.writer.drain(), self.cfg.write_timeout)
        except (asyncio.TimeoutError, ConnectionError, OSError):
            self.dead = True
            self._abort()

    async def close(self) -> None:
        """Vacía lo pendiente y cierra el socket. Es idempotente."""
        if self._closed:
            return
        self._closed = True
        if self._pump_task:
            if self.dead:
                self._pump_task.cancel()
            else:
                try:
                    self._outbox.put_nowait(None)
                    await asyncio.wait_for(self._pump_task, self.cfg.write_timeout)
                except (asyncio.QueueFull, asyncio.TimeoutError):
                    self._pump_task.cancel()
        self.writer.close()
        try:
            await self.writer.wait_closed()
        except (ConnectionError, OSError):
            pass
