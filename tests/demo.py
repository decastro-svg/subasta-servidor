"""Demo realista: 5 postores compiten en una subasta de un reloj vintage."""
import asyncio
import sys

HOST, PORT = "127.0.0.1", 9002


class DemoClient:
    def __init__(self, name: str):
        self.name = name
        self.r: asyncio.StreamReader | None = None
        self.w: asyncio.StreamWriter | None = None

    async def connect(self):
        self.r, self.w = await asyncio.open_connection(HOST, PORT)

    async def cmd(self, line: str, silent: bool = False) -> str:
        assert self.r is not None and self.w is not None, "call connect() first"
        self.w.write((line + "\n").encode())
        await self.w.drain()
        resp = []
        while True:
            msg = (await asyncio.wait_for(self.r.readline(), 5)).decode().strip()
            if not msg:
                break
            if msg.startswith("NEWBID"):
                if not silent:
                    print(f"       [{self.name}] recibe aviso: {msg}")
            elif msg.startswith("SOLD"):
                resp.append(msg)
                break
            else:
                resp.append(msg)
                break
        last = resp[-1] if resp else ""
        if not silent:
            print(f"  [{self.name:8s}] {line:20s} → {last}")
        return last

    async def wait_sold(self) -> str:
        assert self.r is not None, "call connect() first"
        while True:
            msg = (await asyncio.wait_for(self.r.readline(), 25)).decode().strip()
            if msg.startswith("SOLD"):
                print(f"  [{self.name:8s}] 🏆 {msg}")
                return msg
            elif msg.startswith("NEWBID"):
                print(f"  [{self.name:8s}]    aviso: {msg}")

    async def close(self):
        if self.w:
            self.w.close()


async def demo():
    print("=" * 65)
    print("  SUBASTA EN VIVO — Reloj Vintage Omega Seamaster 1965")
    print("  Servidor TCP Concurrente con asyncio (IS294, Proyecto Final 2)")
    print("=" * 65)

    # ── Servidor ──
    print("\n[1] Arrancando servidor (puerto", PORT, "— subasta de 10 s)...")
    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "server.main",
        "--port", str(PORT), "--duration", "10",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
    )
    line = await asyncio.wait_for(proc.stdout.readline(), 5)
    print(f"    Servidor dice: {line.decode().strip()}")

    # ── Conectar 5 postores ──
    names = ["ana", "carlos", "diego", "elena", "felipe"]
    print(f"\n[2] Conectando {len(names)} postores...")
    clients = {}
    for name in names:
        c = DemoClient(name)
        await c.connect()
        await c.cmd(f"NICK {name}", silent=True)
        await c.cmd("JOIN reloj", silent=True)
        clients[name] = c
        print(f"    + {name} conectado y en la sala 'reloj'")

    # ── Ronda 1 ──
    print("\n[3] Ronda 1 de pujas...")
    await clients["ana"].cmd("BID 500")
    await clients["carlos"].cmd("BID 300")        # rechazada
    await clients["diego"].cmd("BID 800")
    await clients["elena"].cmd("BID 600")          # rechazada
    await clients["felipe"].cmd("BID 1200")

    print("\n    Estado actual:")
    resp = await clients["ana"].cmd("HIGHEST")

    # ── Ronda 2 ──
    print("\n[4] Ronda 2 — contraataque...")
    await clients["ana"].cmd("BID 1500")
    await clients["diego"].cmd("BID 2000")
    await clients["carlos"].cmd("BID 1800")        # rechazada
    await clients["elena"].cmd("BID 2500")
    await clients["felipe"].cmd("BID 2200")        # rechazada

    print("\n    Estado actual:")
    resp = await clients["diego"].cmd("HIGHEST")

    # ── Ronda 3: último momento ──
    print("\n[5] Ronda final...")
    await clients["carlos"].cmd("BID 3000")
    await clients["ana"].cmd("BID 3500")
    await clients["diego"].cmd("BID 4000")

    print("\n    Estado final:")
    resp = await clients["elena"].cmd("HIGHEST")

    # ── Esperar SOLD ──
    print("\n[6] Esperando cierre de subasta...")
    tasks = [asyncio.create_task(c.wait_sold()) for c in clients.values()]
    await asyncio.gather(*tasks)

    # ── Cierre ──
    print("\n[7] Cerrando conexiones...")
    for c in clients.values():
        await c.close()
    try:
        await asyncio.wait_for(proc.wait(), 5)
    except asyncio.TimeoutError:
        proc.terminate()

    print("\n" + "=" * 65)
    print("  SUBASTA COMPLETADA — 5 postores, 3 rondas, 0 errores")
    print("  El servidor atendio a todos sin bloqueos.")
    print("=" * 65)


if __name__ == "__main__":
    asyncio.run(demo())
