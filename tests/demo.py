"""Demo completa del servidor de subasta: arranca servidor, dos clientes pujan, y se muestra el resultado."""
import asyncio
import sys

HOST, PORT = "127.0.0.1", 9002

class DemoClient:
    def __init__(self, name):
        self.name = name
        self.r = self.w = None

    async def connect(self):
        self.r, self.w = await asyncio.open_connection(HOST, PORT)
        print(f"  [{self.name}] conectado al servidor")

    async def cmd(self, line):
        self.w.write((line + "\n").encode())
        await self.w.drain()
        resp = []
        while True:
            msg = (await asyncio.wait_for(self.r.readline(), 3)).decode().strip()
            if not msg:
                break
            resp.append(msg)
            if msg.startswith(("OK", "ERR", "HIGHEST", "BYE", "SOLD")):
                break
        for r in resp:
            print(f"  [{self.name}] > {line}  →  {r}")
        return resp[-1] if resp else ""

    async def wait_sold(self):
        while True:
            msg = (await asyncio.wait_for(self.r.readline(), 20)).decode().strip()
            if msg.startswith("SOLD"):
                print(f"  [{self.name}] *** {msg} ***")
                return msg
            elif msg.startswith("NEWBID"):
                print(f"  [{self.name}] (aviso: {msg})")

    async def close(self):
        self.w.close()

async def demo():
    print("=" * 60)
    print("  DEMO: Servidor de Subasta TCP Concurrente con asyncio")
    print("=" * 60)

    # Start server as subprocess
    print("\n[1] Arrancando servidor en puerto", PORT, "con duración 8s...")
    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "server.main",
        "--port", str(PORT), "--duration", "8",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
    )
    line = await asyncio.wait_for(proc.stdout.readline(), 5)
    print(f"  Servidor: {line.decode().strip()}")

    # Client 1: Ana
    print("\n[2] Cliente 'ana' se conecta y puja...")
    ana = DemoClient("ana")
    await ana.connect()
    await ana.cmd("NICK ana")
    await ana.cmd("JOIN reloj")
    await ana.cmd("BID 500")
    await ana.cmd("HIGHEST")

    # Client 2: Carlos
    print("\n[3] Cliente 'carlos' se conecta e intenta superar...")
    carlos = DemoClient("carlos")
    await carlos.connect()
    await carlos.cmd("NICK carlos")
    await carlos.cmd("JOIN reloj")
    await carlos.cmd("BID 300")       # too low
    await carlos.cmd("BID 1500")      # wins
    await carlos.cmd("HIGHEST")

    # Ana checks
    print("\n[4] Ana consulta quién lidera ahora...")
    await ana.cmd("HIGHEST")

    # Wait for SOLD
    print("\n[5] Esperando que termine la subasta (8 s)...")
    sold_ana = asyncio.create_task(ana.wait_sold())
    sold_carlos = asyncio.create_task(carlos.wait_sold())
    await asyncio.gather(sold_ana, sold_carlos)

    print("\n[6] Cerrando clientes...")
    await ana.close()
    await carlos.close()

    # Wait for server to exit
    try:
        await asyncio.wait_for(proc.wait(), 5)
    except asyncio.TimeoutError:
        proc.terminate()

    print("\n" + "=" * 60)
    print("  DEMO COMPLETA — Servidor cerrado correctamente")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(demo())
