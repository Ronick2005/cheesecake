#!/bin/bash
# Builds dist/cheesecake-install.sh: the installer with the server, ch and the dashboard inside, so
# the home server needs neither uv nor Node.js. Needs uv and npm on the machine that builds.
set -euo pipefail
cd "$(dirname "$0")/.."

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p dist

(cd frontend && npm ci --silent && npm run --silent build)
cp -r frontend/dist "$work/web"
uv build --quiet --wheel --all-packages --out-dir "$work/wheels"
rm -f "$work/wheels/.gitignore"
# Exact versions and checksums of everything the server depends on, from uv.lock.
uv export --quiet --package cheesecake-server --no-dev --no-emit-workspace \
  --no-header --format requirements-txt --output-file "$work/requirements.txt"

{
  cat installer/install.sh
  echo "payload() {"
  echo "  base64 -d <<'PAYLOAD'"
  tar -C "$work" --sort=name --owner=0 --group=0 --mtime=@0 --mode='u=rwX,go=rX' -c requirements.txt web wheels |
    gzip -9n | base64 -w 100
  echo "PAYLOAD"
  echo "}"
  echo
  echo 'main "$@"'
} > dist/cheesecake-install.sh
echo "Built dist/cheesecake-install.sh"
