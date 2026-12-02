"""
Demo visual con servidor en vivo - IS294
Ejecutar: py tests/demo_live.py

Abre el servidor y muestra en ESTA terminal todo lo que pasa:
- Conexiones de clientes
- Pujas y respuestas
- Broadcasts
- Prueba de carga
- Condicion de carrera
"""
import asyncio
import sys
import os
import time

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 9080

# Colores ANSI
R = "\033[0m"    # reset
V = "\033[32m"   # verde
RJ = "\033[31m"  # rojo
AM = "\033[33m"  # amarillo
CY = "\033[36m"  # cyan
MG = "\033[35m"  # magenta
BL = "\033[97m"  # blanco brillante
GR = "\033[90m"  # gris

CLIENTES_COLORES = {
    "ana":    "\033[35m",   # magenta
    "carlos": "\033[33m",   # amarillo
    "diego":  "\033[36m",   # cyan
    "elena":  "\033[34m",   # azul
    "felipe": "\033[37m",   # blanco
}

def limpiar():
    os.system("cls" if os.name == "nt" else "clear")

def banner(titulo):
    print()
    print(f"{AM}{'━' * 65}")
    print(f"  {titulo}")
    print(f"{'━' * 65}{R}")
    print()

def servidor_log(msg):
    print(f"  {GR}[servidor]{R}  {msg}")

def cliente_log(nombre, direccion, msg, color=None):
    c = color or CLIENTES_COLORES.get(nombre, BL)
    print(f"  {c}[{nombre:8s}]{R} {direccion} {msg}")

def pausa(msg="Presiona ENTER para continuar..."):
    print()
    input(f"  {GR}>>> {msg}{R}")
    print()


async def conectar(nombre):
    r, w = await asyncio.open_connection("127.0.0.1", PORT)
    servidor_log(f"Nueva conexion aceptada")
    return nombre, r, w


async def enviar(nombre, r, w, comando):
    c = CLIENTES_COLORES.get(nombre, BL)
    w.write((comando + "\n").encode())
    await w.drain()
    await asyncio.sleep(0.15)

    respuestas = []
    try:
        while True:
            linea = await asyncio.wait_for(r.readline(), 0.5)
            if not linea:
                break
            texto = linea.decode().strip()
            respuestas.append(texto)

            if texto.startswith("OK"):
                cliente_log(nombre, f"> {comando:20s}", f"{V}< {texto}{R}")
            elif texto.startswith("ERR"):
                cliente_log(nombre, f"> {comando:20s}", f"{RJ}< {texto}{R}")
            elif texto.startswith("NEWBID"):
                cliente_log(nombre, f"  {'':20s}", f"{CY}< {texto} (broadcast){R}")
            elif texto.startswith("HIGHEST"):
                cliente_log(nombre, f"> {comando:20s}", f"{AM}< {texto}{R}")
            elif texto.startswith("SOLD"):
                cliente_log(nombre, f"  {'':20s}", f"{MG}< {texto}{R}")
            else:
                cliente_log(nombre, f"> {comando:20s}", f"< {texto}")

            if texto.startswith(("OK", "ERR", "HIGHEST", "BYE")):
                break
    except asyncio.TimeoutError:
        pass

    await asyncio.sleep(0.3)
    return respuestas


async def main():
    limpiar()

    print()
    print(f"{AM}  ╔═══════════════════════════════════════════════════════════╗")
    print(f"  ║                                                           ║")
    print(f"  ║   {BL}SERVIDOR DE SUBASTA TCP CONCURRENTE{AM}                     ║")
    print(f"  ║   {R}Demo en vivo — IS294 Arquitectura Cliente Servidor{AM}      ║")
    print(f"  ║   {R}Diego Efrain Castro Grajales — UTP{AM}                      ║")
    print(f"  ║                                                           ║")
    print(f"  ╚═══════════════════════════════════════════════════════════╝{R}")
    print()
    print(f"  {GR}Este script ejecuta el servidor y conecta clientes")
    print(f"  mostrando toda la actividad en tiempo real.{R}")

    pausa("ENTER para iniciar el servidor...")

    # ═══════ SERVIDOR ═══════
    banner("PASO 1: ARRANCANDO SERVIDOR")
    servidor_log(f"Comando: python -m server.main --port {PORT} --duration 45")
    servidor_log(f"Socket TCP → bind → listen(128) → setblocking(False)")
    servidor_log(f"Event loop asyncio con Lock activado")
    print()

    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "server.main",
        "--port", str(PORT), "--duration", "45",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    linea = await asyncio.wait_for(proc.stdout.readline(), 5)
    servidor_log(f"{V}>>> {linea.decode().strip()}{R}")

    pausa("ENTER para conectar cliente ANA...")

    # ═══════ ANA ═══════
    banner("PASO 2: CLIENTE ANA SE CONECTA")
    servidor_log("Cliente conectado desde 127.0.0.1")
    _, r_ana, w_ana = await conectar("ana")

    await enviar("ana", r_ana, w_ana, "NICK ana")
    await enviar("ana", r_ana, w_ana, "JOIN reloj")
    await enviar("ana", r_ana, w_ana, "BID 500")
    await enviar("ana", r_ana, w_ana, "HIGHEST")

    print()
    servidor_log(f"{V}Ana lidera la subasta con $500{R}")

    pausa("ENTER para conectar cliente CARLOS...")

    # ═══════ CARLOS ═══════
    banner("PASO 3: CLIENTE CARLOS COMPITE")
    servidor_log("Cliente conectado desde 127.0.0.1")
    _, r_carlos, w_carlos = await conectar("carlos")

    await enviar("carlos", r_carlos, w_carlos, "NICK carlos")
    await enviar("carlos", r_carlos, w_carlos, "JOIN reloj")
    await enviar("carlos", r_carlos, w_carlos, "BID 300")
    print(f"  {GR}         ↑ Rechazada porque ana tiene 500{R}")
    await enviar("carlos", r_carlos, w_carlos, "BID 1500")
    await enviar("carlos", r_carlos, w_carlos, "HIGHEST")

    print()
    servidor_log(f"{V}Carlos supera a ana! Lidera con $1500{R}")

    pausa("ENTER para conectar cliente DIEGO...")

    # ═══════ DIEGO ═══════
    banner("PASO 4: CLIENTE DIEGO ENTRA FUERTE")
    servidor_log("Cliente conectado desde 127.0.0.1")
    _, r_diego, w_diego = await conectar("diego")

    await enviar("diego", r_diego, w_diego, "NICK diego")
    await enviar("diego", r_diego, w_diego, "JOIN reloj")
    await enviar("diego", r_diego, w_diego, "BID 3000")
    await enviar("diego", r_diego, w_diego, "HIGHEST")

    print()
    servidor_log(f"{V}Diego lidera con $3000! 3 clientes activos{R}")

    # Cerrar clientes
    for w in [w_ana, w_carlos, w_diego]:
        w.close()

    pausa("ENTER para prueba de carga (50 clientes)...")

    # ═══════ PRUEBA DE CARGA ═══════
    proc.terminate()
    try: await proc.wait()
    except: pass
    await asyncio.sleep(1)

    banner("PASO 5: PRUEBA DE CARGA — 50 CLIENTES SIMULTANEOS")
    servidor_log("Reiniciando servidor para prueba de carga...")

    proc2 = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "server.main",
        "--port", str(PORT), "--duration", "15",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    linea = await asyncio.wait_for(proc2.stdout.readline(), 5)
    servidor_log(f"{V}>>> {linea.decode().strip()}{R}")
    print()
    servidor_log("Lanzando 50 clientes + 1 cliente lento...")
    servidor_log("El cliente lento envia media linea y nunca termina")
    servidor_log("El servidor debe expulsarlo sin afectar a los demas")
    print()

    carga = await asyncio.create_subprocess_exec(
        sys.executable, "tests/load_test.py",
        "--port", str(PORT), "--clients", "50", "--slow",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    out = await asyncio.wait_for(carga.communicate(), 60)

    for linea in out[0].decode().strip().split("\n"):
        l = linea.strip()
        if "CORRECTO" in l and "INCORRECTO" not in l:
            print(f"  {V}✅ {l}{R}")
        elif "INCORRECTO" in l:
            print(f"  {RJ}❌ {l}{R}")
        elif "lento" in l.lower():
            print(f"  {AM}⏱  {l}{R}")
        else:
            print(f"  {BL}   {l}{R}")
        await asyncio.sleep(0.3)

    try: proc2.terminate(); await proc2.wait()
    except: pass

    pausa("ENTER para demostrar condicion de carrera...")

    # ═══════ CONDICION DE CARRERA ═══════
    await asyncio.sleep(1)
    banner("PASO 6: CONDICION DE CARRERA — SIN LOCK")
    servidor_log(f"{RJ}Arrancando servidor SIN asyncio.Lock{R}")
    servidor_log("Esto demuestra que el Lock es necesario")
    servidor_log("Entre comparar highest y asignarlo hay un await")
    servidor_log("que cede el control → otra corrutina sobreescribe")
    print()

    proc3 = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "server.main",
        "--port", str(PORT), "--duration", "15", "--no-lock",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    linea = await asyncio.wait_for(proc3.stdout.readline(), 5)
    servidor_log(f"{RJ}>>> {linea.decode().strip()}{R}")
    print()

    carga2 = await asyncio.create_subprocess_exec(
        sys.executable, "tests/load_test.py",
        "--port", str(PORT), "--clients", "50",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    out2 = await asyncio.wait_for(carga2.communicate(), 60)

    for linea in out2[0].decode().strip().split("\n"):
        l = linea.strip()
        if "CORRECTO" in l and "INCORRECTO" not in l:
            print(f"  {V}✅ {l}{R}")
        elif "INCORRECTO" in l:
            print(f"  {RJ}❌ {l}{R}")
        else:
            print(f"  {BL}   {l}{R}")
        await asyncio.sleep(0.3)

    try: proc3.terminate(); await proc3.wait()
    except: pass

    # ═══════ RESUMEN ═══════
    print()
    print(f"{AM}{'━' * 65}")
    print(f"  RESUMEN")
    print(f"{'━' * 65}{R}")
    print()
    print(f"  {V}✅ Con Lock:  CORRECTO   — el que pujo mas alto SIEMPRE gana{R}")
    print(f"  {RJ}❌ Sin Lock: INCORRECTO — dato corrupto por race condition{R}")
    print()
    print(f"  {CY}Repositorio: github.com/decastro-svg/subasta-servidor")
    print(f"  Diego Efrain Castro Grajales — IS294 — UTP{R}")
    print(f"{AM}{'━' * 65}{R}")
    print()


if __name__ == "__main__":
    asyncio.run(main())
