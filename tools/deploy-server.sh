#!/usr/bin/env bash
# Run on the VPS that already hosts PRODяк.
set -Eeuo pipefail

root=/opt/prodyak
revision=${1:-}
repo=https://codeload.github.com/lerowegr/prodyak/tar.gz
if [[ ! "$revision" =~ ^[0-9a-f]{40}$ ]]; then
  echo 'Укажите полный SHA коммита PRODяк.' >&2
  exit 2
fi

cd "$root"
exec 9>deploy.lock
flock -n 9 || { echo 'Уже идёт другая выкладка PRODяк.' >&2; exit 1; }
read -r previous port < deployed
[[ "$previous" =~ ^[0-9a-f]{40}$ && "$port" =~ ^[1-9][0-9]{4}$ ]]
(( port <= 65535 ))
test -f "releases/$previous/compose.yaml"
test -f "releases/$previous/live.yaml"
test -s data/episode.sqlite3

compose() {
  local rev=$1
  shift
  EPISODE_DIR="$root/data" PORT="$port" BIND_HOST=0.0.0.0 \
    docker compose -p prodyak-live \
      -f "$root/releases/$rev/compose.yaml" \
      -f "$root/releases/$rev/live.yaml" "$@"
}

if [[ ! -d "releases/$revision" ]]; then
  stage=$(mktemp -d "$root/releases/.incoming.XXXXXXXX")
  trap 'rm -rf -- "$stage"' EXIT
  curl -fsSL --retry 2 "$repo/$revision" | tar -xz --strip-components=1 -C "$stage"
  test -f "$stage/compose.yaml"
  printf 'services:\n  game:\n    image: prodyak-live:%s\n' "$revision" > "$stage/live.yaml"
  mv "$stage" "releases/$revision"
  trap - EXIT
fi

compose "$revision" build game

release="$root/releases/$revision"
python3 "$release/tools/sync_episode.py" "$release/episode" "$root/data"

rollback() {
  local status=$?
  trap - EXIT
  if (( status != 0 )); then
    echo 'Выкладка прервалась. Возвращаю предыдущую версию.' >&2
    compose "$previous" up -d --no-build --wait --wait-timeout 90 ||
      echo 'Автоматический возврат не удался.' >&2
  fi
  exit "$status"
}
trap rollback EXIT

compose "$revision" up -d --no-build --wait --wait-timeout 90
base="http://127.0.0.1:$port"
curl --noproxy '*' -fsS --max-time 10 "$base/health" >/dev/null
curl --noproxy '*' -fsS --max-time 10 "$base/screen" >/dev/null
curl --noproxy '*' -fsS --max-time 10 "$base/api/state" |
  python3 -c '
import json, sys

state = json.load(sys.stdin)
assert state["role"] == "screen" and state["questions"], "Пакет выпуска не загрузился"
'
for clip in "$release"/episode/clips/*.mp4; do
  curl --noproxy '*' -fsS --max-time 10 --range 0-31 "$base/clips/${clip##*/}" >/dev/null
done

printf '%s %s\n' "$revision" "$port" > deployed.tmp
mv deployed.tmp deployed
trap - EXIT

printf 'Готово. Проверены игра и все MP4 из выпуска.\n'
printf 'Экран зала: http://82.22.38.111:%s/screen\n' "$port"
printf 'Пульт Ксюши: http://82.22.38.111:%s/host\n' "$port"
