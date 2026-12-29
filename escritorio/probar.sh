#!/usr/bin/env bash
# Prueba el último paquete en un Fedora 45 limpio (contenedor), como una persona nueva sin claves: instalar, abrir,
# esperar los datos de verdad, guardar una captura y salir sin dejar procesos. Descarga de football-data unos 5 minutos.
# Deja la captura en escritorio/dist/prueba.png.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

RPM="$(ls -t dist/*.rpm | head -1)"
# GTK abre los iconos en una caja (bubblewrap) que un contenedor normal no deja crear, y se cierra: por eso se relajan
# los límites de este contenedor de usar y tirar
podman run --rm --security-opt seccomp=unconfined --security-opt unmask=ALL --security-opt label=disable -v "$PWD/dist:/dist:Z" registry.fedoraproject.org/fedora:45 bash -euo pipefail -c '
  dnf -y -q install "/dist/'"$(basename "$RPM")"'" xorg-x11-server-Xvfb dbus-daemon ImageMagick procps-ng xdotool openbox >/tmp/dnf.log 2>&1 \
    || { tail -30 /tmp/dnf.log; exit 1; }
  useradd -m ana
  cat >/tmp/sesion.sh <<"S"
set -euo pipefail
export DISPLAY=:9 LIBGL_ALWAYS_SOFTWARE=1
Xvfb :9 -screen 0 1280x860x24 >/dev/null 2>&1 &
sleep 1
openbox >/dev/null 2>&1 &  # sin gestor de ventanas no hay X que pulsar
sleep 1
popepo-bet >/tmp/app.log 2>&1 &
APP=$!
D=~/.local/share/com.renindstone.popepobet
estado() { curl -s -m 5 http://127.0.0.1:8010/escritorio/estado || true; }
for _ in $(seq 60); do [[ -n "$(estado)" ]] && break; sleep 1; done
sleep 5; import -window root /tmp/preparando.png
# La X esconde la ventana y la app sigue; abrirla otra vez la enseña
visible() { xdotool search --onlyvisible --name "^Popepo-Bet$" >/dev/null 2>&1; }
visible || { echo "No se ve la ventana"; exit 1; }
xdotool search --onlyvisible --name "^Popepo-Bet$" windowquit; sleep 3
if visible; then echo "La X no escondió la ventana"; exit 1; fi
[[ -n "$(estado)" ]] || { echo "La X cerró la app"; exit 1; }
popepo-bet; sleep 2
visible || { echo "Abrirla otra vez no enseñó la ventana"; exit 1; }
for _ in $(seq 120); do [[ "$(estado)" == *"\"listo\":true"* ]] && break; kill -0 $APP || break; sleep 5; done
[[ "$(estado)" == *"\"listo\":true"* ]] || { echo "No hay datos"; tail -20 "$D"/var/logs/*.log /tmp/app.log; exit 1; }
sleep 20; import -window root /tmp/prueba.png
curl -s "http://127.0.0.1:8010/status" | head -c 600; echo
popepo-bet --salir
for _ in $(seq 30); do pgrep -u ana -f "popepo-bet|apuestas.cli|postgres" >/dev/null || break; sleep 1; done
if pgrep -u ana -af "popepo-bet|apuestas.cli|postgres"; then echo "Quedaron procesos vivos"; exit 1; fi
echo "Bien: datos descargados, la X la deja en segundo plano y ningún proceso vivo al salir"
S
  su ana -c "dbus-run-session bash /tmp/sesion.sh" || { cat /tmp/app.log; exit 1; }
  cp /tmp/preparando.png /tmp/prueba.png /dist/
'
