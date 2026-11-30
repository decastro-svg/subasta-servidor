# Subasta en vivo — servidor TCP concurrente (IS294, Proyecto Final 2, Opción A)

Servidor TCP con `asyncio`: varios clientes se unen a una subasta, pujan en tiempo real y el
servidor anuncia al ganador cuando vence el tiempo. Python 3.10 o superior, sin dependencias.

## Cómo ejecutarlo

Abre **terminales** (no doble clic en los `.py`) dentro de esta carpeta.

```text
# Terminal 1: servidor (subasta de 60 s por defecto)
python -m server.main

# Terminales 2 y 3: clientes interactivos
python tests/client.py
```

En cada cliente escribe, una línea por mensaje:

```text
NICK ana
JOIN reloj
BID 100
HIGHEST
QUIT
```

En Windows, si `python` no se reconoce, prueba `py -m server.main`.

## Protocolo (una línea UTF-8 por mensaje, máximo 256 bytes)

| Cliente → servidor | Respuesta |
| --- | --- |
| `NICK <nombre>` | `OK` · `ERR nick_taken` · `ERR bad_name` |
| `JOIN <subasta>` | `OK` · `ERR auction_closed` · `ERR too_many_auctions` |
| `BID <monto>` | `OK` · `ERR too_low <mejor>` · `ERR auction_closed` |
| `HIGHEST` | `HIGHEST <monto> <nombre\|NONE>` |
| `QUIT` | `BYE quit` y cierre |

Avisos a todos los miembros de la subasta: `NEWBID <monto> <nombre>` y `SOLD <nombre\|NONE> <monto>`.
Otros errores: `ERR unknown_command`, `bad_args`, `bad_amount`, `bad_encoding`, `empty`,
`nick_required`, `join_required`, `already_named`, `already_joined`, `line_too_long`, `timeout`,
`server_busy`. Al apagar el servidor: `BYE server_shutdown`.

## Estructura

| Archivo | Responsabilidad |
| --- | --- |
| `server/main.py` | Socket explícito (`bind`/`listen`), señales y apagado ordenado |
| `server/hub.py` | Ciclo de vida de cada cliente, timeouts, despacho de comandos |
| `server/session.py` | Un cliente: cola de salida acotada y cierre seguro del socket |
| `server/auction.py` | Estado compartido de la subasta, `Lock`, temporizador de cierre |
| `server/protocol.py` | Validación de mensajes |
| `server/config.py` | Parámetros (puertos, tiempos, límites) |
| `tests/client.py` | Cliente interactivo |
| `tests/load_test.py` | N clientes pujando a la vez + cliente lento + descriptores |
| `tests/edge_cases.py` | Mensaje partido, línea larga, RST, consumidor lento |

## Pruebas

```text
python -m server.main --duration 10
python tests/load_test.py --clients 100 --slow     # --pid <PID> cuenta descriptores (Linux)
python tests/edge_cases.py --pid <PID>

# Demostrar la condición de carrera: servidor SIN Lock (repite varias veces)
python -m server.main --duration 10 --no-lock
python tests/load_test.py --clients 100
```

## Qué se probó (en Linux, Python 3.13) y qué no

Probado: 100 y 200 clientes pujando a la vez (resultado correcto con `Lock`; incorrecto en 2 de 3
corridas sin `Lock`), cliente lento expulsado a los 5 s sin afectar a los demás, mensaje partido en
dos paquetes, dos mensajes en un paquete, línea de 400 bytes, entradas inválidas, 50 desconexiones
con RST (descriptores 7 → 7), consumidor que no lee (400 000 avisos; el servidor lo corta),
`SIGTERM` con 50 clientes (todos reciben `BYE` y EOF; código de salida 0), tope de conexiones.

**No probado:** Windows y macOS (el código tiene rutas específicas para Windows que nunca se
ejecutaron), varios procesos, IPv6, cargas de miles de clientes, ejecución prolongada.

## Limitaciones conocidas

- Un solo proceso y un solo hilo: no aprovecha varios núcleos.
- Las subastas cerradas se quedan en memoria (tope `max_auctions` = 100).
- Sin autenticación: cualquiera puede usar cualquier nombre libre.
- `store_latency` (5 ms) simula I/O lenta al guardar una puja; no hay base de datos real.
- El conteo de descriptores con `--pid` solo funciona donde exista `/proc` (Linux).
