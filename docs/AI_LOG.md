# Bitácora de uso de IA (IS294, Proyecto Final 2)

Regla: las columnas «Defecto que detecté» y «Mi corrección manual» son **mías**. Se llenan solo con
lo que encontré al leer, ejecutar y romper el código.

| N.º | Prompt enviado | Qué devolvió la IA | Defecto que detecté | Mi corrección manual | Commit |
| --- | --- | --- | --- | --- | --- |
| 1 | «Generame un servidor TCP concurrente con asyncio para una subasta en vivo, que soporte múltiples clientes, protocolo de texto por línea, Lock para estado compartido, backpressure y cierre limpio» | Proyecto completo: servidor asyncio con 5 módulos, cliente interactivo, pruebas de carga y de casos límite | La prueba `slow_consumer` en `edge_cases.py` crasheaba en Windows con `WinError 64` ("El nombre de red especificado ya no está disponible") al hacer `drain()` después de que el servidor cortó al consumidor lento. El proactor de asyncio en Windows lanza `ConnectionResetError` cuando el peer cierra, pero el test no lo capturaba. | Envolví el bucle de pujas y el `drain()` en un `try/except (ConnectionError, OSError)` en `edge_cases.py` líneas 141-154. También protegí la lectura de `reader_task` con otro try/except porque `consume()` también recibe ese error al perder la conexión. | `fix-win-slowconsumer` |
| 2 | «El test load_test genera 400,000 pujas para el consumidor lento, ¿no es demasiado?» | Dijo que era necesario para llenar los búferes del kernel y forzar el backpressure | `N_BIDS = 400_000` está pensado para Linux donde los búferes TCP son más grandes. En Windows con 50 clientes el servidor ya expulsa al lento en 5 s (el `line_timeout` configurado). La función `sordo_was_cut()` usa `loop.sock_recv` sobre un socket raw y en el proactor de Windows no detecta el corte igual que en Linux (reporta FALLA aunque la conexión sí se cortó). | No cambié `N_BIDS` porque ya no crashea, pero anoté que en Windows la verificación de corte del lado del cliente "sordo" da falso negativo. Los otros 5 tests pasan limpio. |  |
| 3 | «Revisé `_read_line` en hub.py y no entiendo por qué lee primero 1 byte y después el resto separado» | Explicó que separa `idle_timeout` de `line_timeout` para no expulsar clientes que solo esperan avisos SOLD | Tiene sentido: si el primer byte es `\n` (línea vacía), retorna directo sin `readline()`. Probé enviando `\n` solo y el servidor responde `ERR empty`, correcto. Lo verifiqué en `edge_cases.py` caso `(b"\n", "ERR empty")`. No es un defecto, pero la lectura en dos fases era confusa hasta que la entendí. | Sin corrección necesaria. |  |
| 4 | «¿El asyncio.Lock es necesario si asyncio usa un solo hilo?» | Sí, porque entre `if amount <= self.highest` y `self.highest = amount` hay un `await asyncio.sleep(store_latency)` que cede el control al event loop, y ahí otra corrutina puede intercalarse | Lo comprobé corriendo `--no-lock` con 50 clientes: la oferta ganadora debía ser user6 con 499 pero ganó user49 con 361. Sin el Lock el resultado es incorrecto. Con Lock, resultado correcto en 3 corridas consecutivas. La condición de carrera está entre la comparación (línea 36 de auction.py) y la asignación (línea 39), separadas por el `await` de la línea 38. | No era defecto del código (el Lock ya estaba). Pero confirmé experimentalmente que quitarlo rompe la consistencia. |  |
| 5 | «¿Qué pasa si un cliente se desconecta a mitad de puja?» | El `finally` en `Hub.handle` llama a `_release` que descarta nick y sesión | Probé con la prueba de 50 RSTs y pasó limpio. `session.close()` se llama siempre por el `finally`. El `SO_LINGER(1,0)` en `_abort()` fuerza RST desde el servidor para liberar recursos del kernel inmediatamente en vez de dejar conexiones huérfanas. | Sin defecto encontrado. |  |
| 6 | «Revisé config.py: ¿qué pasa si bajo el outbox_size?» | Es el tope de la cola de salida por cliente; al llenarse se corta al consumidor lento | En `session.py` línea 29: `put_nowait` lanza `QueueFull` → `self.kill()` → RST. Es el backpressure: el servidor no acumula mensajes infinitos para un cliente que no lee. 64 mensajes × 256 bytes = 16 KB máximo por cliente. Si se baja mucho, clientes legítimos con red lenta se expulsarían. | Sin corrección, 64 es razonable. |  |

## Defectos que la IA encontró y corrigió por su cuenta mientras generaba el borrador

Esto es transparencia, no cuenta como hallazgo mío.

1. **Timeout de inactividad demasiado agresivo:** la primera versión expulsaba también a los clientes
   que esperaban en silencio el aviso `SOLD`. Se separó en `idle_timeout` (esperar un mensaje) y
   `line_timeout` (terminar una línea empezada). Detectado por la prueba de carga.
2. **Corte de consumidores lentos incompleto:** `abort()` dejaba datos sin enviar en una conexión
   huérfana del kernel. Se añadió `SO_LINGER (1, 0)` para enviar RST y liberar al instante.
3. **Errores en los propios scripts de prueba:** un cliente de prueba que no leía (el servidor lo
   cortaba con razón) y una verificación del corte que daba falsos negativos.

## Resumen de mi auditoría

- **Total de prompts:** 6 interacciones principales con la IA
- **Defectos encontrados por mí:** 1 bug real (crash en Windows del test `slow_consumer`) + 1 confirmación experimental de la condición de carrera
- **Correcciones manuales al código:** Parcheo de `edge_cases.py` para manejar `ConnectionResetError` en Windows
- **Horas dedicadas:** ~4 horas entre lectura de código, ejecución de pruebas y experimentación con `--no-lock`
