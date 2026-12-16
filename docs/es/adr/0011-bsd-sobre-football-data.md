# ADR 0011: BSD sobre football-data

[English](../../adr/0011-bsd-sobre-football-data.md) · **Español**

**Estado:** aceptada (16-12-2026, decisión del dueño)

## Contexto

FotMob daba el calendario, las alineaciones, las bajas y los jugadores. El 15-12-2026 cerró su API a los programas y negó el permiso. football-data.co.uk sigue funcionando, pero solo tiene resultados, estadísticas y cuotas de las ligas.

## Decisión

- **football-data es la base.** Crea los partidos de las nueve ligas y trae las cuotas de bet365. No depende de ninguna otra fuente.
- **Bzzoiro Sports Data (BSD) añade** calendario, alineaciones, bajas, jugadores y copas con su API oficial y una clave gratuita. Se engancha a los partidos de football-data.
- **La fuente de detalle se puede cambiar**: la elige `pipeline.detail_source()` y el guardado recibe `source`. Otra necesita un módulo que llene las mismas clases, una columna con su id en `match` y un id en `Competition`.
- **Lo viejo caduca** si la fuente falla (`store.expire_stale`): las alineaciones probables a las 48 h y las bajas a los 7 días.

## Consecuencias

- Si BSD desaparece, como FotMob, el análisis de goles, 1X2 y hándicap sigue.
- BSD permite 7.500 peticiones al día: el historial se limita a 2.000 partidos diarios para que nunca falten peticiones para las alineaciones del día.
- BSD no dice de dónde salen sus datos. Descartadas: Opta (contratos de empresa), API-Football gratis (sin la temporada actual) y Sportmonks (de pago).
