"""Prueba de carga: N clientes pujan a la vez por la misma subasta.

Verifica: (1) la oferta ganadora es la mayor enviada, (2) todos reciben el mismo SOLD,
(3) un cliente lento (media línea y silencio) no frena a los demás y es expulsado,
(4) opcional --pid: descriptores abiertos del servidor antes y después (solo Linux).

Uso (servidor con duración corta):
    python -m server.main --duration 10 --line-timeout 5
    python tests/load_test.py --clients 100 --slow --pid <PID del servidor>
"""
import argparse
import asyncio
import os
import random
import statistics
import time


def fd_count(pid):
    """Cantidad de descriptores abiertos del proceso (solo donde exista /proc)."""
    try:
        return len(os.listdir(f"/proc/{pid}/fd"))
    except OSError:
        return None


class Client:
    def __init__(self, reader, writer):
        self.r, self.w = reader, writer
        self.sold = None

    async def rpc(self, line: str) -> str:
        """Envía una línea y devuelve la respuesta directa (ignora avisos NEWBID/SOLD)."""
        self.w.write((line + "\n").encode())
        await self.w.drain()
        while True:
            msg = (await self.r.readline()).decode().strip()
            if not msg:
                return "EOF"
            if msg.startswith("SOLD"):
                self.sold = msg
            elif not msg.startswith("NEWBID"):
                return msg

    async def wait_sold(self, timeout: float) -> None:
        while self.sold is None:
            msg = await asyncio.wait_for(self.r.readline(), timeout)
            if msg.decode().startswith("SOLD"):
                self.sold = msg.decode().strip()
            elif not msg:
                return

    async def close(self) -> None:
        self.w.close()
        try:
            await self.w.wait_closed()
        except OSError:
            pass


async def connect_and_join(i: int, args) -> Client:
    c = Client(*await asyncio.open_connection(args.host, args.port))
    assert await c.rpc(f"NICK user{i}") == "OK"
    assert await c.rpc(f"JOIN {args.auction}") == "OK"
    return c


async def timed_bid(c: Client, amount: int) -> float:
    t0 = time.perf_counter()
    await c.rpc(f"BID {amount}")
    return time.perf_counter() - t0


async def slow_client(args) -> None:
    """Envía media línea y calla; el servidor debe expulsarlo por timeout."""
    r, w = await asyncio.open_connection(args.host, args.port)
    w.write(b"NIC")  # sin \n: línea incompleta
    await w.drain()
    t0 = time.perf_counter()
    try:
        data = await asyncio.wait_for(r.read(100), args.slow_wait)
        print(f"[lento] expulsado tras {time.perf_counter() - t0:.1f}s; el servidor dijo: {data!r}")
    except asyncio.TimeoutError:
        print(f"[lento] NO fue expulsado en {args.slow_wait}s  <-- revisar --line-timeout del servidor")
    w.close()


async def main(args) -> int:
    fds_before = fd_count(args.pid) if args.pid else None
    slow = asyncio.create_task(slow_client(args)) if args.slow else None

    clients = await asyncio.gather(*(connect_and_join(i, args) for i in range(args.clients)))
    amounts = random.sample(range(1, args.clients * 10), args.clients)
    t0 = time.perf_counter()
    lat = await asyncio.gather(*(timed_bid(c, a) for c, a in zip(clients, amounts)))
    print(f"{args.clients} pujas simultáneas en {time.perf_counter() - t0:.2f}s")
    q = statistics.quantiles(lat, n=20)
    print(f"latencia de puja: p50={statistics.median(lat)*1000:.0f} ms  "
          f"p95={q[18]*1000:.0f} ms  max={max(lat)*1000:.0f} ms")

    await asyncio.gather(*(c.wait_sold(args.wait) for c in clients))
    solds = {c.sold for c in clients}
    expected = f"SOLD user{amounts.index(max(amounts))} {max(amounts)}"
    print(f"mayor oferta enviada : {expected}")
    print(f"avisos SOLD distintos: {solds}")
    ok = solds == {expected}
    print("RESULTADO:", "CORRECTO" if ok else "INCORRECTO (condición de carrera o aviso perdido)")

    await asyncio.gather(*(c.close() for c in clients))
    if slow:
        await slow
    if args.pid:
        await asyncio.sleep(1)
        print(f"descriptores del servidor: antes={fds_before}  después={fd_count(args.pid)}")
    return 0 if ok else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=9000)
    p.add_argument("--clients", type=int, default=100)
    p.add_argument("--auction", default="reloj")
    p.add_argument("--wait", type=float, default=30, help="espera máxima del aviso SOLD")
    p.add_argument("--slow", action="store_true", help="añade un cliente lento")
    p.add_argument("--slow-wait", type=float, default=15)
    p.add_argument("--pid", type=int, help="PID del servidor para contar descriptores")
    raise SystemExit(asyncio.run(main(p.parse_args())))
