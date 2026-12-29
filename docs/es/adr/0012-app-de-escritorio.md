# ADR 0012: app de escritorio con sus propios datos

[English](../../adr/0012-app-de-escritorio.md) · **Español**

**Estado:** aceptada (29-12-2026, decisión del dueño); en prueba en la PC del dueño

## Contexto

Usar Popepo-Bet exige terminal, PostgreSQL, Python y Node. El dueño quiere una app instalable que algún día pueda usar gente que no sabe de tecnología. Primero la prueba él en Fedora Workstation 45. Los amigos con Windows vendrán después, tras pedir permiso a football-data: su web dice que los datos son para particulares, no para productos de entrenamiento con bots o IA.

## Decisión

- **Tauri 2 para la ventana** y el icono junto al reloj. Descartadas: una ventana con Python (pywebview), con un lenguaje menos pero sin actualización propia para más adelante; y Electron, que lleva un navegador entero.
- **Un solo proceso de Python** (`apuestas escritorio`) maneja PostgreSQL, la API y el worker. Se detiene cuando Tauri cierra su entrada estándar, también si Tauri muere.
- **El panel se exporta como archivos fijos** y lo sirve la API desde el mismo origen. Sin Node en la PC del usuario. `is_local` no cambia.
- **PostgreSQL se queda**, en un cluster aparte. SQLite obligaría a mantener dos bases.
- **En Fedora, PostgreSQL y Python son los del sistema**, como dependencias del paquete, y así reciben sus actualizaciones de seguridad.
- **La app tiene sus propios datos y es la que descarga.** Empieza con una copia de los de localhost, cuyo worker se apaga. Si descargaran las dos se pasarían los cupos de BSD (7.500 peticiones al día) y de OddsPapi (250 al mes). Se descartó compartir la base: un cambio a medias en localhost podría romper la app.
- **Ningún paquete lleva datos descargados ni claves.**

## Consecuencias

- Los datos de localhost se quedan en el día de la copia, y lo que se registra en una no aparece en la otra.
- El servidor MCP del proyecto apunta a la app, que tiene que estar abierta.
- Una actualización de Fedora que cambie la versión mayor de PostgreSQL o de Python necesita un paquete nuevo, y la de PostgreSQL, además, convertir los datos.
- Hay un poco de Rust que mantener.
- Hacer clic en el icono siempre abre el menú: en Linux, Tauri no avisa de los clics.
