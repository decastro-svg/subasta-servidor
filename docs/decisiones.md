# Decisiones de diseño

## 1. Modelo de concurrencia

Elegí asyncio (event loop con corrutinas) en vez de un hilo por conexión o multiproceso por varias
razones:

- Para una subasta en vivo la carga es **I/O-bound**: los clientes pasan la mayor parte del tiempo
  esperando (leyendo avisos o escribiendo pujas), no haciendo cálculos pesados. asyncio es ideal
  para esto porque una sola corrutina "duerme" sin consumir recursos mientras espera datos del socket
  y el event loop atiende a otro cliente.
- Un hilo por conexión crearía 500 hilos (el `max_connections`) con sus stacks de ~1 MB cada uno.
  Además, en CPython el GIL impide paralelismo real de CPU, así que no ganaría nada con hilos para
  I/O que asyncio no dé ya.
- Multiproceso sería útil si hubiera cálculo pesado (no lo hay) y complicaría la sincronización del
  estado compartido (la subasta) porque habría que usar memoria compartida o pipes entre procesos.

En `main.py` se ve: `asyncio.start_server(hub.handle, sock=sock)` crea una corrutina por cliente
dentro del mismo hilo y event loop.

## 2. Head-of-line blocking

Dos mecanismos evitan que un cliente lento congele a los demás:

1. **Lectura en dos fases** (`Hub._read_line`): primero espera el primer byte con `idle_timeout`
   (120 s), y si empieza una línea, le da solo `line_timeout` (5 s) para completarla. Si un cliente
   envía media línea y se queda callado, se expulsa a los 5 s sin afectar a nadie. Lo comprobé con
   `load_test.py --slow`: el cliente que envía `NIC` sin `\n` fue expulsado en exactamente 5.0 s.

2. **Cola de salida acotada** (`Session._pump`): cada cliente tiene su propia `asyncio.Queue(64)`.
   El método `send()` encola sin esperar (`put_nowait`), y la corrutina `_pump` escribe al socket
   de forma independiente. Si la cola se llena (el cliente no lee), se corta con RST. Así un cliente
   "sordo" no frena al `broadcast()` de la subasta.

## 3. Estado compartido y condición de carrera

Los datos compartidos son:
- `Auction.highest` y `Auction.leader` (la mejor oferta actual)
- `Auction.members` (sesiones suscritas)
- `Hub.nicks` (nicks registrados)

Aunque asyncio usa un solo hilo, el `Lock` es necesario en `Auction.bid()` porque entre la
comparación `if amount <= self.highest` (línea 36) y la asignación `self.highest = amount` (línea 39)
hay un `await asyncio.sleep(store_latency)` (línea 38) que simula guardar la puja en disco.
Ese `await` cede el control al event loop, y otra corrutina puede entrar a `bid()` con un monto
menor, ver un `highest` viejo, y sobreescribirlo después.

Lo demostré corriendo `--no-lock` con 50 clientes: la puja ganadora debía ser 499 pero ganó 361.
Con Lock, resultado correcto en todas las corridas.

## 4. Protocolo y flujo de bytes

Se usa texto plano UTF-8 con un mensaje por línea (`\n` como delimitador) por estas razones:
- Simple de depurar: puedo conectarme con `telnet` o `netcat` y ver los mensajes directamente.
- Fácil de parsear: `readline()` de asyncio maneja la fragmentación de TCP automáticamente.
- Tamaño acotado: `max_line = 256` bytes por mensaje evita que un cliente malicioso llene la memoria.

TCP es un stream de bytes, no de mensajes. No se puede asumir que un `recv()` trae exactamente un
mensaje completo. Las pruebas de `edge_cases.py` lo demuestran:
- **Mensaje partido:** envía `NI` y luego `CK ana\n` en dos paquetes separados → el servidor los
  junta y responde `OK`.
- **Dos mensajes en un paquete:** envía `NICK pareja\nJOIN sala\n` de golpe → el servidor los separa
  y responde `OK` a cada uno.

## 5. Ciclo de vida del socket y cierre

En `main.py`, `make_listen_socket()`:
- `SO_REUSEADDR` (Linux) / `SO_EXCLUSIVEADDRUSE` (Windows): permite reusar el puerto inmediatamente
  después de cerrar el servidor, sin esperar el `TIME_WAIT` de TCP. En Windows se usa
  `SO_EXCLUSIVEADDRUSE` porque `SO_REUSEADDR` dejaría que otro proceso robe el mismo puerto.
- `bind(host, port)`: asocia el socket a la dirección.
- `listen(backlog=128)`: marca el socket como pasivo y define la cola de conexiones pendientes del
  kernel.
- `setblocking(False)`: necesario para que asyncio maneje el socket con su event loop.

Al apagar con `SIGTERM` o Ctrl+C:
1. `stop.set()` despierta la corrutina principal
2. `server.close()` deja de aceptar nuevas conexiones
3. `hub.shutdown()` envía `BYE server_shutdown` a todos y cierra sus sockets
4. `server.wait_closed()` espera que las corrutinas de handle terminen

Si un cliente se cae sin aviso (RST), el `finally` en `Hub.handle` siempre libera nick, subasta y
socket. Lo verifiqué con 50 desconexiones abruptas.

## 6. Backpressure y límites

**Cliente que no lee:** la cola `outbox` tiene 64 slots. Cuando se llena, `Session.send()` llama
a `kill()` que hace RST inmediato (`SO_LINGER 1,0`). El servidor no gasta memoria infinita en un
cliente muerto.

**Cliente número 501:** `Hub.handle()` chequea `len(self.sessions) >= max_connections` antes de
aceptar. Si se pasa del tope, le manda `ERR server_busy` y cierra la conexión. El servidor no se
degrada bajo conexiones excesivas.

**Límite de subastas:** `max_auctions = 100`. Si se crean más de 100, `get_or_create()` retorna
`None` y el cliente recibe `ERR too_many_auctions`.
