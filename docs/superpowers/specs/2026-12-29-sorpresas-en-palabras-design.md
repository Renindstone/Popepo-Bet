# El rendimiento en palabras (Sorpresas y demás)

Aprobado por el dueño el 29-12-2026 («Sí, constrúyelo»).

**Para qué:** que alguien sin estadística entienda Sorpresas. El dueño pidió frases como «un 20 % mejor de lo esperado» o
«en buena racha» en vez de números, sin quitarlos: «si quieren ver más estadísticas, un textito que diga mostrar más
estadísticas avanzadas», y lo mismo en los demás sitios donde el rendimiento solo se ve en números.

**Qué se ve:** primero una frase corta y con qué datos se dice; los números, en un desplegable cerrado al entrar. En
Sorpresas, los avisos del radar, «Por qué falló», Mis apuestas, los contadores de aciertos y el árbitro.

**Reglas de las frases:** solo dicen lo que los datos sostienen. El porcentaje de un equipo compara los puntos que sacó
con los que esperaba la casa; no lo hay con menos de 3 partidos ni con menos de 2 puntos de diferencia, y por encima del
doble se dice «más del doble». Los jugadores no llevan porcentaje. Con pocas apuestas se dice que no se sabe si es
acierto o suerte. Nunca «segura», ni que la racha seguirá, ni que el modelo le gana a la casa.

**Enfoques:** (a) porcentaje sobre los puntos esperados, el elegido, porque se puede explicar en una línea; (b) porcentaje
sobre la puntuación de sorpresa, descartado, porque mezcla resultado, goles y córners y no es un porcentaje; (c) solo
palabras, descartado, porque el dueño pidió el porcentaje.

**No cambia:** probabilidades, confianza, corte ni quién entra en el radar; tampoco la pestaña Estadísticas ni la tabla de
jugadores del partido (son previsiones) ni «Por 90 minutos» (no hay media de su posición).

**Dónde:** qué se puede afirmar, `src/apuestas/services/plain.py`; cómo se dice, `web/src/lib/frases.ts`; el desplegable,
`Avanzadas` en `web/src/components/ui.tsx`. Umbrales y porqué: `docs/es/modelos.md`, sección 8.
