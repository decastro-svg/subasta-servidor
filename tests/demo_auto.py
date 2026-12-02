"""
Demo automatica - Servidor de Subasta TCP
Diego Efrain Castro Grajales - IS294
Solo ejecuta: py tests/demo_auto.py
"""
import asyncio
import sys
import time

HOST = "127.0.0.1"
PORT = 9070

def titulo(text):
    print()
    print("\033[33m" + "=" * 65 + "\033[0m")
    print(f"\033[33m  {text}\033[0m")
    print("\033[33m" + "=" * 65 + "\033[0m")
    print()
    time.sleep(2)

def info(text):
    print(f"\033[36m  {text}\033[0m")

def ok(text):
    print(f"\033[32m  {text}\033[0m")

def error(text):
    print(f"\033[31m  {text}\033[0m")

async def enviar(nombre, conexion, comando):
    r, w = conexion
    w.write((comando + "\n").encode())
    await w.drain()
    await asyncio.sleep(0.2)
    respuestas = []
    try:
        while True:
            linea = await asyncio.wait_for(r.readline(), 0.5)
            if not linea:
                break
            texto = linea.decode().strip()
            respuestas.append(texto)
            if texto.startswith(("OK", "ERR", "HIGHEST", "BYE")):
                break
    except asyncio.TimeoutError:
        pass

    for resp in respuestas:
        if resp.startswith("OK") or resp.startswith("HIGHEST"):
            ok(f"[{nombre}] > {comando:20s} < {resp}")
        elif resp.startswith("ERR"):
            error(f"[{nombre}] > {comando:20s} < {resp}")
        elif resp.startswith("NEWBID"):
            info(f"[{nombre}]   broadcast:          < {resp}")
        else:
            print(f"  [{nombre}] > {comando:20s} < {resp}")
    await asyncio.sleep(0.5)
    return respuestas


async def main():
    titulo("SERVIDOR DE SUBASTA TCP - DEMO AUTOMATICA")
    info("Proyecto: subasta-servidor")
    info("Autor:    Diego Efrain Castro Grajales")
    info("Curso:    IS294 Arquitectura Cliente Servidor")
    info("Tech:     Python 3 + asyncio + sockets TCP")
    time.sleep(2)

    # ===== PARTE 1: SERVIDOR + CLIENTES =====
    titulo("PARTE 1: SERVIDOR + 2 CLIENTES INTERACTIVOS")
    info(f"Arrancando servidor en puerto {PORT} (lock=si, duracion=25s)...")
    print()

    servidor = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "server.main",
        "--port", str(PORT), "--duration", "25",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    linea = await asyncio.wait_for(servidor.stdout.readline(), 5)
    ok(f">>> {linea.decode().strip()}")
    await asyncio.sleep(1)

    # Cliente Ana
    print()
    info("--- Cliente ANA se conecta ---")
    ana = await asyncio.open_connection(HOST, PORT)
    await enviar("ana", ana, "NICK ana")
    await enviar("ana", ana, "JOIN reloj")
    await enviar("ana", ana, "BID 500")
    await enviar("ana", ana, "HIGHEST")

    # Cliente Carlos
    print()
    info("--- Cliente CARLOS se conecta y compite ---")
    carlos = await asyncio.open_connection(HOST, PORT)
    await enviar("carlos", carlos, "NICK carlos")
    await enviar("carlos", carlos, "JOIN reloj")
    await enviar("carlos", carlos, "BID 300")
    await enviar("carlos", carlos, "BID 1500")
    await enviar("carlos", carlos, "HIGHEST")

    # Cliente Diego
    print()
    info("--- Cliente DIEGO entra con oferta alta ---")
    diego = await asyncio.open_connection(HOST, PORT)
    await enviar("diego", diego, "NICK diego")
    await enviar("diego", diego, "JOIN reloj")
    await enviar("diego", diego, "BID 3000")
    await enviar("diego", diego, "HIGHEST")

    # Cerrar clientes
    for _, w in [ana, carlos, diego]:
        w.close()

    ok("3 clientes conectados, pujas enviadas, broadcasts recibidos")
    info("Esperando cierre de subasta...")

    try:
        await asyncio.wait_for(servidor.wait(), 30)
    except:
        servidor.terminate()

    await asyncio.sleep(1)

    # ===== PARTE 2: PRUEBA DE CARGA =====
    titulo("PARTE 2: PRUEBA DE CARGA - 50 CLIENTES SIMULTANEOS")
    info("Comando: py tests/load_test.py --clients 50 --slow")
    info("- 50 clientes pujan al mismo tiempo")
    info("- 1 cliente lento que envia media linea y nunca termina")
    info("- El servidor debe expulsar al lento sin afectar a los demas")
    print()

    srv2 = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "server.main",
        "--port", str(PORT), "--duration", "15",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    await asyncio.wait_for(srv2.stdout.readline(), 5)
    ok("Servidor reiniciado (lock=si)")
    await asyncio.sleep(0.5)

    carga = await asyncio.create_subprocess_exec(
        sys.executable, "tests/load_test.py",
        "--port", str(PORT), "--clients", "50", "--slow",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    out = await asyncio.wait_for(carga.communicate(), 60)
    print()
    for linea in out[0].decode().strip().split("\n"):
        l = linea.strip()
        if "CORRECTO" in l and "INCORRECTO" not in l:
            ok(l)
        elif "INCORRECTO" in l:
            error(l)
        elif "lento" in l:
            info(l)
        else:
            print(f"  {l}")
        await asyncio.sleep(0.3)

    try:
        srv2.terminate()
        await srv2.wait()
    except:
        pass

    await asyncio.sleep(2)

    # ===== PARTE 3: CONDICION DE CARRERA =====
    titulo("PARTE 3: CONDICION DE CARRERA - SIN LOCK")
    info("Comando: py -m server.main --no-lock")
    info("- Mismo test de 50 clientes pero SIN asyncio.Lock")
    info("- Demuestra que el Lock es NECESARIO")
    info("- Entre comparar y asignar hay un await que cede control")
    print()

    srv3 = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "server.main",
        "--port", str(PORT), "--duration", "15", "--no-lock",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    linea = await asyncio.wait_for(srv3.stdout.readline(), 5)
    error(f">>> {linea.decode().strip()}")
    await asyncio.sleep(0.5)

    carga2 = await asyncio.create_subprocess_exec(
        sys.executable, "tests/load_test.py",
        "--port", str(PORT), "--clients", "50",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    out2 = await asyncio.wait_for(carga2.communicate(), 60)
    print()
    for linea in out2[0].decode().strip().split("\n"):
        l = linea.strip()
        if "CORRECTO" in l and "INCORRECTO" not in l:
            ok(l)
        elif "INCORRECTO" in l:
            error(l)
        else:
            print(f"  {l}")
        await asyncio.sleep(0.3)

    try:
        srv3.terminate()
        await srv3.wait()
    except:
        pass

    await asyncio.sleep(2)

    # ===== RESUMEN =====
    titulo("RESUMEN DE RESULTADOS")
    ok("Con Lock:    CORRECTO   - el que pujo mas alto SIEMPRE gana")
    error("Sin Lock:   INCORRECTO - dato corrupto por condicion de carrera")
    print()
    info("El asyncio.Lock protege la seccion critica en auction.py")
    info("Entre la comparacion (linea 36) y la asignacion (linea 39)")
    info("hay un await (linea 38) que cede el control al event loop.")
    print()
    print("\033[33m" + "=" * 65 + "\033[0m")
    info("Repositorio: github.com/decastro-svg/subasta-servidor")
    info("Autor: Diego Efrain Castro Grajales")
    info("IS294 - Arquitectura Cliente Servidor - UTP")
    print("\033[33m" + "=" * 65 + "\033[0m")
    print()


if __name__ == "__main__":
    asyncio.run(main())
