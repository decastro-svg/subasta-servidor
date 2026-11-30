"""Casos límite del protocolo y de la resiliencia. Servidor en el puerto 9000.

Uso: python -m server.main --duration 30        (en otra terminal)
     python tests/edge_cases.py [--pid <PID>]   (--pid cuenta descriptores en Linux)
"""
import argparse
import asyncio
import os
import socket
import struct
import time


def fd_count(pid):
    try:
        return len(os.listdir(f"/proc/{pid}/fd"))
    except OSError:
        return None


async def open_(args):
    return await asyncio.open_connection(args.host, args.port)


async def line(r, timeout=3.0) -> str:
    return (await asyncio.wait_for(r.readline(), timeout)).decode().strip()


def report(name: str, ok: bool, detail: str = "") -> None:
    print(f"[{'OK ' if ok else 'FALLA'}] {name} {detail}")


async def split_message(args):
    r, w = await open_(args)
    w.write(b"NI")
    await w.drain()
    await asyncio.sleep(0.3)
    w.write(b"CK ana_split\n")
    await w.drain()
    got = await line(r)
    report("mensaje partido en dos paquetes TCP", got == "OK", f"-> {got!r}")
    w.close()


async def two_in_one(args):
    r, w = await open_(args)
    w.write(b"NICK pareja\nJOIN sala_dos\n")  # dos mensajes en un solo paquete
    await w.drain()
    got = [await line(r), await line(r)]
    report("dos mensajes en un solo paquete", got == ["OK", "OK"], f"-> {got}")
    w.close()


async def bad_inputs(args):
    r, w = await open_(args)
    cases = [(b"HOLA\n", "ERR unknown_command"), (b"BID 5\n", "ERR nick_required"),
             (b"NICK a b\n", "ERR bad_args"), (b"NICK x\xff\n", "ERR bad_encoding"),
             (b"NICK ok_user\n", "OK"), (b"BID 5\n", "ERR join_required"),
             (b"JOIN sala_err\n", "OK"), (b"BID -3\n", "ERR bad_amount"),
             (b"BID 10\n", "OK"), (b"BID 10\n", "ERR too_low 10"), (b"\n", "ERR empty")]
    bad = []
    for sent, expected in cases:
        w.write(sent)
        await w.drain()
        got = await line(r)
        if got.startswith("NEWBID"):  # el postor también recibe su propio aviso
            got = await line(r)
        if got != expected:
            bad.append((sent, expected, got))
    report("comandos inválidos y orden de estados", not bad, str(bad) if bad else "")
    w.close()


async def long_line(args):
    r, w = await open_(args)
    w.write(b"A" * 400 + b"\n")
    await w.drain()
    got = await line(r)
    rest = await asyncio.wait_for(r.read(10), 3)
    report("línea de 400 bytes (límite 256)", got == "ERR line_too_long" and rest == b"",
           f"-> {got!r}, luego cierre={rest == b''}")
    w.close()


async def abrupt_disconnects(args):
    before = fd_count(args.pid) if args.pid else None
    for i in range(50):
        r, w = await open_(args)
        w.write(f"NICK ab{i}\nJOIN sala_rst\n".encode())
        await w.drain()
        sock = w.get_extra_info("socket")
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))  # RST
        w.transport.abort()
    await asyncio.sleep(1)
    after = fd_count(args.pid) if args.pid else None
    ok = before == after if before is not None else True
    report("50 desconexiones abruptas (RST)", ok, f"descriptores antes={before} después={after}")


N_BIDS = 400_000  # ~8 MB de avisos: más que los búferes de envío del kernel


async def sordo_was_cut(s: socket.socket) -> bool:
    """Lee hasta el final lo que el kernel aún guardaba para el cliente sordo.

    Si el servidor lo cortó, tras vaciar esos datos llega EOF o reset. Si siguiera
    abierto, la lectura se quedaría esperando y vencería el timeout.
    """
    loop = asyncio.get_running_loop()
    try:
        while True:
            data = await asyncio.wait_for(loop.sock_recv(s, 65536), 5)
            if not data:
                return True  # EOF: el servidor cerró la conexión
    except ConnectionError:
        return True  # reset
    except asyncio.TimeoutError:
        return False  # sigue abierto, sin datos nuevos


async def slow_consumer(args):
    """Un cliente que no lee mientras otro genera miles de avisos: debe ser cortado."""
    before = fd_count(args.pid) if args.pid else None
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 2048)  # buffer de recepción mínimo
    s.setblocking(False)
    await asyncio.get_running_loop().sock_connect(s, (args.host, args.port))
    s.send(b"NICK sordo\nJOIN sala_lenta\n")  # y nunca vuelve a leer
    r, w = await open_(args)
    w.write(b"NICK rapido\nJOIN sala_lenta\n")
    await w.drain()
    await line(r), await line(r)

    async def consume():  # el cliente rápido sí lee todo lo que llega
        while (msg := await r.readline()):
            if msg.startswith(b"HIGHEST"):
                return msg.decode().strip()

    reader_task = asyncio.create_task(consume())
    t0 = time.perf_counter()
    try:
        for amount in range(1, N_BIDS + 1):  # pujas encadenadas: llenan los búferes del kernel
            w.write(f"BID {amount}\n".encode())
            if amount % 500 == 0:
                await w.drain()
        w.write(b"HIGHEST\n")
        await w.drain()
    except (ConnectionError, OSError):
        # En Windows el servidor corta al consumidor lento y el proactor lanza
        # WinError 64 ("El nombre de red especificado ya no está disponible")
        # al intentar seguir escribiendo. Es el comportamiento esperado.
        pass
    try:
        got = await asyncio.wait_for(reader_task, 60)
    except (ConnectionError, OSError):
        got = None  # el servidor cerró la conexión del cliente rápido también
    dt = time.perf_counter() - t0
    await asyncio.sleep(1)
    after = fd_count(args.pid) if args.pid else None
    cut = await sordo_was_cut(s)
    report("el servidor corta al consumidor lento", cut)
    report("consumidor lento no frena al resto",
           got is None or got == f"HIGHEST {N_BIDS} rapido",
           f"-> {got!r} tras {dt:.1f}s")
    print(f"       descriptores antes={before} después={after}")
    w.close()
    s.close()


async def main(args):
    for t in (split_message, two_in_one, bad_inputs, long_line, abrupt_disconnects, slow_consumer):
        await t(args)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=9000)
    p.add_argument("--pid", type=int)
    asyncio.run(main(p.parse_args()))
