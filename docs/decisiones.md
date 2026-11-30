# Decisiones de diseño (escríbelas tú, con tus palabras)

Este documento es lo que vas a defender. Responde cada punto en 3 a 6 líneas, después de leer y
ejecutar el código. Si una respuesta no la entiendes, no la escribas: pregunta o experimenta.

## 1. Modelo de concurrencia
¿Por qué asyncio y no un hilo por conexión ni multiproceso, para esta carga?
Pista para investigar: `server/main.py` y `server/hub.py` (`handle`).

## 2. Head-of-line blocking
¿Qué evita que un cliente lento congele a los demás? ¿Qué pasa con uno que envía media línea?
Pista: `Hub._read_line`, la cola de salida en `server/session.py` y `tests/load_test.py --slow`.

## 3. Estado compartido y condición de carrera
¿Qué datos se comparten? ¿Por qué hace falta el `Lock` si asyncio usa un solo hilo?
Pista: `Auction.bid` y la corrida con `--no-lock`. ¿Dónde está el `await` que lo vuelve necesario?

## 4. Protocolo y flujo de bytes
¿Por qué mensajes de texto por línea? ¿Cómo evitas suponer que una lectura trae un mensaje completo?
Pista: `tests/edge_cases.py` (mensaje partido y dos mensajes en un paquete).

## 5. Ciclo de vida del socket y cierre
¿Qué hacen `SO_REUSEADDR`, `bind`, `listen` y el `backlog`? ¿Qué ocurre con un cliente que se cae
o con `SIGTERM`? Pista: `make_listen_socket`, `Hub.shutdown`, `Session.close`.

## 6. Backpressure y límites
¿Qué ocurre con un cliente que no lee? ¿Y con el cliente número 501?
Pista: `Session.send`, `max_connections` en `server/config.py`.
