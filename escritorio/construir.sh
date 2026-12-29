#!/usr/bin/env bash
# Construye el paquete de Fedora en escritorio/dist/ a partir del último commit (docs/instalacion.md, «App de escritorio»).
# Todo pasa en un contenedor de Podman: no instala nada en la PC. Como parte de `git archive`, no pueden entrar .env,
# var/ ni cambios sin commit.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

command -v podman >/dev/null || { echo "Falta podman: sudo dnf install podman" >&2; exit 1; }
VERSION="$(git show HEAD:pyproject.toml | sed -n 's/^version = "\(.*\)"/\1/p')"
CONF="$(git show HEAD:escritorio/tauri.conf.json | sed -n 's/^  "version": "\(.*\)",/\1/p')"
if [[ "$VERSION" != "$CONF" ]]; then
  echo "La versión de pyproject.toml ($VERSION) y la de escritorio/tauri.conf.json ($CONF) no coinciden" >&2; exit 1
fi
if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
  echo "Aviso: hay cambios sin commit y no entran en el paquete" >&2
fi

podman build -q -t popepo-escritorio -f escritorio/Containerfile escritorio >/dev/null
mkdir -p escritorio/dist

# shellcheck disable=SC2016 - se expande dentro del contenedor
git archive HEAD | podman run --rm -i -v "$PWD/escritorio/dist:/salida:Z" \
  -v popepo-cargo:/root/.cargo -v popepo-target:/target -v popepo-npm:/root/.npm -v popepo-pip:/root/.cache/pip \
  -e CARGO_TARGET_DIR=/target -e NEXT_TELEMETRY_DISABLED=1 popepo-escritorio bash -euo pipefail -c '
    mkdir /obra && cd /obra && tar x
    carga=escritorio/carga
    mkdir -p $carga/app

    echo "1/4 Panel"
    (cd web && npm ci --no-audit --no-fund --loglevel=error && POPEPO_ESCRITORIO=1 npm run build >/tmp/web.log 2>&1) \
      || { tail -40 /tmp/web.log; exit 1; }
    mv web/out $carga/panel

    echo "2/4 Librerías de Python"
    python3 -c "import tomllib; print(*tomllib.load(open(\"pyproject.toml\", \"rb\"))[\"project\"][\"dependencies\"], sep=\"\n\")" >/tmp/deps
    pip install --quiet --root-user-action=ignore --only-binary=:all: --target $carga/libs \
      -c escritorio/restricciones.txt -r /tmp/deps
    rm -rf $carga/libs/bin
    find $carga/libs -type d -name tests -prune -exec rm -rf {} +

    echo "3/4 Programa"
    mv src migrations $carga/app/
    # /usr no se puede escribir: sin esto Python compilaría todo en cada apertura
    python3 -m compileall -q -j 0 --invalidation-mode unchecked-hash $carga/app $carga/libs || true

    echo "4/4 Ventana y paquete"
    cd escritorio
    tauri build --bundles rpm -- --locked >/tmp/tauri.log 2>&1 || { tail -40 /tmp/tauri.log; exit 1; }
    cp /target/release/bundle/rpm/*.rpm /salida/
  '

RPM="escritorio/dist/Popepo-Bet-$VERSION-1.x86_64.rpm"
[[ -f "$RPM" ]] || { echo "No se creó $RPM" >&2; exit 1; }
if rpm -qlp "$RPM" | grep -E '/\.env$|/var/|\.dump$|claves\.env|\.sql$'; then
  echo "El paquete lleva archivos que no debe (arriba)" >&2; rm "$RPM"; exit 1
fi
echo "Listo: $RPM ($(du -h "$RPM" | cut -f1))"
