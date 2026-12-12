#!/usr/bin/env bash
# Run from the Mac that holds the episode pack. The target needs Linux and Docker Compose.
set -euo pipefail

usage() {
  cat <<'HELP'
Выкладка PRODяк с этого компьютера на сервер
  SSH_TARGET=root@сервер ./tools/deploy.sh
  SSH_TARGET=root@сервер ./tools/deploy.sh --key ~/.ssh/ключ_сервера
  SSH_TARGET=root@сервер ./tools/deploy.sh --key ~/.ssh/ключ_сервера --port 18780
  SSH_TARGET=root@сервер ./tools/deploy.sh --episode-only  # обновить карточки и видео

SSH_TARGET задаёт адрес в формате user@host. PUBLIC_HOST нужен, только если
игра открывается снаружи по другому адресу.
При первом запуске выбирается свободный TCP-порт 18765–18864.
При повторном запуске сохраняются порт, игровая база и код ведущей.
--port задаёт порт игры (10000–65535). Порт SSH определяется конфигурацией OpenSSH.
На сервере нужны Bash, Docker с Compose v2+, Python 3, curl, tar и flock;
пользователю нужен доступ к Docker и каталогу /opt/prodyak.
HELP
}
fail() { printf '%s\n' "$*" >&2; exit 1; }

target=${SSH_TARGET:-}
deploy_root=${DEPLOY_ROOT:-/opt/prodyak}
[[ -n "$target" ]] || fail 'Укажите SSH_TARGET=user@server.'
public_host=${PUBLIC_HOST:-${target#*@}}
port=auto
mode=release
ssh_args=(-o ConnectTimeout=10 -o NumberOfPasswordPrompts=1 -o ServerAliveInterval=20)
while (($#)); do
  case "$1" in
    --help|-h) usage; exit 0 ;;
    --episode-only) mode=episode; shift ;;
    --key) [[ -f ${2:-} ]] || fail 'Укажите путь к существующему SSH-ключу.'
           ssh_args+=(-o IdentitiesOnly=yes -i "$2"); shift 2 ;;
    --port) [[ ${2:-} =~ ^[1-9][0-9]{4}$ ]] && (( $2 <= 65535 )) ||
              fail 'Порт игры должен быть целым числом от 10000 до 65535.'
            port=$2; shift 2 ;;
    *) usage >&2; exit 2 ;;
  esac
done
[[ "$deploy_root" =~ ^/[a-zA-Z0-9_./-]+$ && "$deploy_root" != / ]] || fail 'Некорректный DEPLOY_ROOT.'
umask 077
repo=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
rev=$(git -C "$repo" rev-parse HEAD)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$repo"
if [[ "$mode" == release ]]; then git archive --format=tar "$rev" > "$tmp/code.tar"; fi
cp tools/sync_episode.py "$tmp/"
printf '%s\n' "$mode" > "$tmp/mode"
printf '%s\n' "$rev" > "$tmp/revision"
printf '%s\n' "$port" > "$tmp/port"
printf '%s\n' "$deploy_root" > "$tmp/destination"

# Only the editorial pack and its media travel with the source archive.
python3 - "$tmp/episode" <<'PY'
import json
import re
import shutil
import sys
from pathlib import Path

from app.game import clip_id

src, dest = Path("data"), Path(sys.argv[1])
pack = src / "pack.json"
if not pack.is_file() or pack.is_symlink():
    sys.exit("Нужен локальный data/pack.json с пакетом выпуска.")
episode = json.loads(pack.read_bytes())
cards = episode["questions"]
if not cards:
    sys.exit("Пакет выпуска пуст.")
required_clips = {f"{clip}.mp4" for q in cards if (clip := clip_id(q))}
missing = sorted(name for name in required_clips
                 if not (src / "clips" / name).is_file() or not (src / "clips" / name).stat().st_size)
if missing:
    sys.exit("Подготовьте MP4 в data/clips: " + ", ".join(missing))
dest.mkdir(mode=0o700)
shutil.copyfile(pack, dest / "pack.json")
images = {q["image"] for q in cards if q.get("image")}
images.update(f["answer_image"] for f in episode.get("finals", []) if f.get("answer_image"))
for folder, names, pattern in [
    ("media", images, r"[a-f0-9]{24}\.(jpeg|png|gif|webp)"),
    ("clips", {p.name for p in (src / "clips").glob("*.mp4")}, r"[A-Za-z0-9_-]{11}\.mp4"),
]:
    (dest / folder).mkdir()
    for name in sorted(names):
        path = src / folder / name
        if not re.fullmatch(pattern, name) or path.is_symlink() or not path.is_file() or path.parent.is_symlink():
            sys.exit(f"Проверьте файл {folder}/{name}")
        shutil.copyfile(path, dest / folder / name)
print(f"К отправке: {len(cards)} карточек.", flush=True)
PY

cat > "$tmp/install.sh" <<'REMOTE'
#!/usr/bin/env bash
set -euo pipefail
umask 077
stage=$PWD
root=$(cat destination)
rev=$(cat revision)
requested=$(cat port)
project=prodyak-live
for cmd in docker python3 curl flock tar; do command -v "$cmd" >/dev/null || { echo "На сервере нужен $cmd" >&2; exit 1; }; done
docker info >/dev/null
docker compose version
mkdir -p "$root/releases"
exec 9>"$root/deploy.lock"
flock -n 9 || { echo 'Уже идёт другая выкладка PRODяк.' >&2; exit 1; }

previous=''
previous_port=''
if [[ -f "$root/deployed" ]]; then
  read -r previous previous_port < "$root/deployed"
  [[ "$previous" =~ ^[a-f0-9]{40}$ && "$previous_port" =~ ^[1-9][0-9]{4}$ && -f "$root/releases/$previous/compose.yaml" ]] ||
    { echo 'Проверьте сохранённую версию в deployed.' >&2; exit 1; }
elif [[ -n $(docker ps -aq --filter "label=com.docker.compose.project=$project") ]]; then
  echo "Проект Docker $project уже существует без записи об этой установке." >&2; exit 1
fi

if [[ $(cat mode) == episode ]]; then
  [[ -n "$previous" ]] || { echo 'Сначала нужна первичная установка.' >&2; exit 1; }
  python3 "$stage/sync_episode.py" "$stage/episode" "$root/data"
  curl --noproxy '*' -fsS --max-time 8 "http://127.0.0.1:$previous_port/health" >/dev/null
  for clip in "$stage"/episode/clips/*.mp4; do
    [[ -f "$clip" ]] || continue
    curl --noproxy '*' -fsS --range 0-15 --max-time 8 "http://127.0.0.1:$previous_port/clips/${clip##*/}" >/dev/null
  done
  printf 'PRODYAK_PORT=%s\n' "$previous_port"
  exit 0
fi

release="$root/releases/$rev"
if [[ ! -d "$release" ]]; then
  pending=$(mktemp -d "$root/releases/.build.XXXXXXXX")
  tar -xf "$stage/code.tar" -C "$pending"
  cat > "$pending/live.yaml" <<YAML
services:
  game:
    image: prodyak-live:$rev
YAML
  mv "$pending" "$release"
fi

# Compose reads an explicit release and a persistent episode directory on every invocation.
compose() {
  local revision=$1 game_port=$2
  shift 2
  EPISODE_DIR="$root/data" PORT="$game_port" BIND_HOST=0.0.0.0 docker compose \
    -p "$project" -f "$root/releases/$revision/compose.yaml" -f "$root/releases/$revision/live.yaml" "$@"
}
port=$(python3 - "$requested" "$previous_port" "${SSH_CONNECTION:-}" <<'PY'
import json
import socket
import subprocess
import sys
requested, previous, connection = sys.argv[1:]
ssh_port = int(connection.split()[-1]) if connection else 22
choices = [int(requested)] if requested != "auto" else ([int(previous)] if previous else range(18765,18865))
# Docker can publish through NAT even when no userspace socket appears in ss.
ids = subprocess.check_output(["docker", "ps", "-q"], text=True).split()
published = set()
if ids:
    ports = subprocess.check_output(["docker", "inspect", "--format", "{{json .NetworkSettings.Ports}}", *ids], text=True)
    for mapping in ports.splitlines():
        for bindings in (json.loads(mapping) or {}).values():
            published.update(int(b["HostPort"]) for b in bindings or [])
for port in choices:
    if port == ssh_port or not 10000 <= port <= 65535:
        continue
    if str(port) == previous:
        print(port)
        break
    if port in published:
        continue
    with socket.socket() as sock:
        try:
            sock.bind(("0.0.0.0",port))
        except OSError:
            continue
    print(port)
    break
else:
    sys.exit("Нет свободного порта в выбранном диапазоне.")
PY
)
if ! docker image inspect "prodyak-live:$rev" >/dev/null 2>&1; then
  compose "$rev" "$port" build game
fi

if [[ ! -e "$root/data" ]]; then
  seed=$(mktemp -d "$root/.episode.XXXXXXXX")
  cp -R "$stage/episode/." "$seed/"
  mv "$seed" "$root/data"
elif [[ ! -s "$root/data/episode.sqlite3" && ! -s "$root/data/pack.json" ]]; then
  echo "В $root/data нет базы или пакета. Проверьте каталог перед выкладкой." >&2; exit 1
fi

# After a failed update put the previously verified image back on its original port.
recover() {
  local status=$?
  trap - EXIT
  if (( status != 0 )); then
    if [[ -n "$previous" ]]; then
      echo "Восстанавливаю предыдущую версию $previous." >&2
      compose "$previous" "$previous_port" up --no-build -d --wait --wait-timeout 90 ||
        echo 'Автоматический возврат не удался. Проверьте docker compose logs.' >&2
    else
      compose "$rev" "$port" down || true
    fi
  fi
  exit "$status"
}
trap recover EXIT
compose "$rev" "$port" up --no-build -d --wait --wait-timeout 90
url="http://127.0.0.1:$port"
curl --noproxy '*' -fsS --max-time 8 "$url/health" >/dev/null
curl --noproxy '*' -fsS --max-time 8 "$url/screen" >/dev/null
curl --noproxy '*' -fsS --max-time 8 "$url/api/state" | python3 -c '
import json,sys
s=json.load(sys.stdin)
if s.get("role") != "screen" or not s.get("questions"):
    sys.exit("Пакет игры не загрузился.")
print("На сервере доступно карточек:", len(s["questions"]))
'
printf '%s %s\n' "$rev" "$port" > "$root/deployed.tmp"
mv "$root/deployed.tmp" "$root/deployed"
trap - EXIT
printf 'PRODYAK_PORT=%s\n' "$port"
REMOTE

printf 'Отправляю версию %.12s на %s…\n' "$rev" "$target"
# One authenticated SSH connection carries both the release and the install command.
payload=(episode install.sh sync_episode.py revision port destination mode)
if [[ "$mode" == release ]]; then payload+=(code.tar); fi
LC_ALL=C COPYFILE_DISABLE=1 tar -C "$tmp" -cf - "${payload[@]}" |
  ssh "${ssh_args[@]}" -- "$target" 'set -eu; umask 077; stage=$(mktemp -d); trap '\''rm -rf -- "$stage"'\'' EXIT; cd "$stage"; tar -xf -; bash ./install.sh' |
  tee "$tmp/result"
port=$(sed -n 's/^PRODYAK_PORT=\([0-9][0-9]*\)$/\1/p' "$tmp/result")
[[ "$port" =~ ^[1-9][0-9]{4}$ ]] || fail 'Сервер не подтвердил порт игры.'
url="http://$public_host:$port"
if ! curl --noproxy '*' -fsS --max-time 8 --retry 2 "$url/api/state" | python3 -c '
import json,sys
s=json.load(sys.stdin)
sys.exit(0 if s.get("role")=="screen" and s.get("questions") else 1)
' || ! curl --noproxy '*' -fsS --max-time 8 "$url/screen" >/dev/null; then
  fail "Игра запущена на сервере, но с этого компьютера $url недоступен. Проверьте входящий TCP/$port у провайдера."
fi
printf '\nСтудия: %s/\nЭкран зала: %s/screen\nПульт ведущей: %s/host\n' "$url" "$url" "$url"
printf 'Получить код ведущей через SSH: '
printf '%q ' ssh "${ssh_args[@]}" "$target" "cat $deploy_root/data/host.key"
printf '\n'
