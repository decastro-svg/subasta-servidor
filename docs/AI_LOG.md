# Bitácora de uso de IA (IS294, Proyecto Final 2)

Regla: las columnas «Defecto que detecté» y «Mi corrección manual» son **tuyas**. Se llenan solo con
lo que encuentres tú al leer, ejecutar y romper el código. Si no encuentras nada en una entrada,
déjala vacía y escribe por qué (qué revisaste).

| N.º | Prompt enviado | Qué devolvió la IA | Defecto que detecté | Mi corrección manual | Commit |
| --- | --- | --- | --- | --- | --- |
| 1 | «puedes generar el proyecto inicial para probar y avanzar» (entrega el 1-12-26) | Proyecto completo: servidor asyncio, cliente, pruebas de carga y de casos límite, README | _(tuyo)_ | _(tuyo)_ | |
| 2 | | | | | |

## Defectos que la IA encontró y corrigió por su cuenta mientras generaba el borrador

Esto es transparencia, no cuenta como hallazgo tuyo. Pruébalos tú para entenderlos.

1. **Timeout de inactividad demasiado agresivo:** la primera versión expulsaba también a los clientes
   que esperaban en silencio el aviso `SOLD`. Se separó en `idle_timeout` (esperar un mensaje) y
   `line_timeout` (terminar una línea empezada). Detectado por la prueba de carga.
2. **Corte de consumidores lentos incompleto:** `abort()` dejaba datos sin enviar en una conexión
   huérfana del kernel. Se añadió `SO_LINGER (1, 0)` para enviar RST y liberar al instante.
3. **Errores en los propios scripts de prueba:** un cliente de prueba que no leía (el servidor lo
   cortaba con razón) y una verificación del corte que daba falsos negativos.

## Cómo auditar (sin lista de errores: los hallazgos deben ser tuyos)

1. Lee cada archivo de `server/` línea por línea y escribe en un papel qué hace cada `await`.
2. Ejecuta todo lo del README y compara con lo que esperabas.
3. Rómpelo a propósito: desconecta clientes a mitad de puja, cambia un timeout, quita un `finally`,
   mata el servidor con Ctrl+C con clientes conectados, repite la prueba con `--no-lock`.
4. Anota cada hallazgo aquí con el archivo y la línea.
