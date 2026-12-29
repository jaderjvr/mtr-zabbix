#!/bin/sh
# Instala o MTR Route num LibreNMS que roda em Docker Compose (rode no servidor, como root).
#
#   sudo ./librenms/install.sh [--yes]     instala ou atualiza
#   sudo ./librenms/install.sh --webhook   grava o webhook do Discord (pede a URL sem mostrá-la)
#
# Não altera o seu docker-compose.yml: o acréscimo vai em librenms/compose.mtr.yml.
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/.." && pwd)
OVERRIDE="$HERE/compose.mtr.yml"
ASSUME_YES=0
WEBHOOK_ONLY=0

die() { echo "ERRO: $*" >&2; exit 1; }

for arg in "$@"; do
    case $arg in
        --yes|-y) ASSUME_YES=1 ;;
        --webhook) WEBHOOK_ONLY=1 ;;
        *) die "opção desconhecida: $arg" ;;
    esac
done

[ "$(id -u)" -eq 0 ] || die "rode como root: sudo ./librenms/install.sh"
command -v docker >/dev/null 2>&1 || die "docker não encontrado."
docker compose version >/dev/null 2>&1 || die "o plugin 'docker compose' não foi encontrado."

label() { docker inspect -f "{{ index .Config.Labels \"$2\" }}" "$1"; }

# 1. Contêiner principal e dispatcher
MAIN=
DISPATCHER=
for c in $(docker ps --format '{{.Names}}'); do
    case $(label "$c" com.docker.compose.service) in
        librenms) MAIN=$c ;;
        dispatcher) DISPATCHER=$c ;;
    esac
done
[ -n "$MAIN" ] || die "não achei o serviço 'librenms' do Docker Compose em execução."

DATA=$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}' "$MAIN")
if [ -z "$DATA" ] || [ ! -d "$DATA" ]; then
    die "não achei a pasta montada em /data."
fi
OWNER="$(docker exec "$MAIN" id -u librenms):$(docker exec "$MAIN" id -g librenms)"

if [ "$WEBHOOK_ONLY" -eq 1 ]; then
    printf "Cole a URL do webhook do Discord e tecle Enter (ela não aparece na tela): "
    stty -echo 2>/dev/null || true
    read -r URL || URL=
    stty echo 2>/dev/null || true
    echo
    case $URL in
        https://discord.com/api/webhooks/?*|https://discordapp.com/api/webhooks/?*) ;;
        *) die "isso não parece uma URL de webhook do Discord. Nada foi gravado." ;;
    esac
    mkdir -p "$DATA/mtr-route"
    (umask 077; printf '%s\n' "$URL" > "$DATA/mtr-route/webhook")
    chown -R "$OWNER" "$DATA/mtr-route"
    echo "Webhook gravado em $DATA/mtr-route/webhook."
    exit 0
fi

PROJECT=$(label "$MAIN" com.docker.compose.project)
WORKDIR=$(label "$MAIN" com.docker.compose.project.working_dir)
FILES=$(label "$MAIN" com.docker.compose.project.config_files)

set --
OLD_IFS=$IFS
IFS=,
for f in $FILES; do
    IFS=$OLD_IFS
    if [ "$f" != "$OVERRIDE" ]; then   # o acréscimo de uma instalação anterior é refeito
        [ -f "$f" ] || die "o arquivo do Compose '$f' não existe neste sistema."
        set -- "$@" -f "$f"
    fi
    IFS=,
done
IFS=$OLD_IFS

compose() { docker compose -p "$PROJECT" --project-directory "$WORKDIR" "$@"; }
# a imagem base é a do SEU compose, não a que está rodando (que pode já ser a derivada)
command -v python3 >/dev/null 2>&1 || die "python3 não encontrado no servidor."
# ("config --images" também listaria o banco e o redis, que são dependências)
BASE=$(compose "$@" config --format json | python3 -c 'import json,sys; print(json.load(sys.stdin)["services"]["librenms"]["image"])')
[ -n "$BASE" ] || die "não consegui descobrir a imagem do serviço librenms."

SERVICES=librenms
[ -n "$DISPATCHER" ] && SERVICES="librenms dispatcher"

{
    echo "# Gerado por librenms/install.sh. Não edite: rode o instalador de novo."
    echo "services:"
    echo "  librenms:"
    echo "    image: mtr-librenms:latest"
    echo "    build:"
    echo "      context: $HERE"
    echo "      args:"
    echo "        BASE_IMAGE: $BASE"
    if [ -n "$DISPATCHER" ]; then
        echo "  dispatcher:"
        echo "    image: mtr-librenms:latest"
        echo "    pull_policy: never"
    fi
} > "$OVERRIDE"

echo "Projeto:     $PROJECT ($SERVICES)"
echo "Imagem base: $BASE"
echo "Pasta /data: $DATA"
echo
echo "Vai fazer:"
echo "  1. copiar o plugin check_mtr_route para $DATA/monitoring-plugins;"
echo "  2. construir uma imagem derivada da base, com o Pillow e a página MTR Route;"
echo "  3. recriar: $SERVICES. A interface e a coleta do LibreNMS param por alguns instantes."
echo
if [ "$ASSUME_YES" -ne 1 ]; then
    printf "Aplicar agora? [s/N] "
    read -r ANSWER || ANSWER=
    case $ANSWER in
        s|S|sim|SIM|y|Y) ;;
        *) echo "Cancelado. Nada foi alterado no LibreNMS (só o arquivo $OVERRIDE foi gerado)."; exit 0 ;;
    esac
fi

# 2. Arquivos do plugin (o LibreNMS cria o link em /usr/lib/monitoring-plugins quando o contêiner inicia)
LIB="$DATA/monitoring-plugins/mtr_route_lib"
mkdir -p "$LIB/fonts" "$DATA/mtr-route"
install -m 0755 "$HERE/check_mtr_route" "$DATA/monitoring-plugins/check_mtr_route"
install -m 0644 "$REPO/externalscripts/mtr_route.py" "$REPO/alertscripts/mtr_image.py" \
    "$REPO/alertscripts/mtr_discord.py" "$LIB/"
install -m 0644 "$REPO"/alertscripts/fonts/* "$LIB/fonts/"
chown -R "$OWNER" "$DATA/mtr-route"

compose "$@" -f "$OVERRIDE" build librenms
# shellcheck disable=SC2086
compose "$@" -f "$OVERRIDE" up -d --no-deps --force-recreate $SERVICES

# 3. Testes
echo "Aguardando o LibreNMS subir..."
for c in $SERVICES; do
    ID=$(compose "$@" -f "$OVERRIDE" ps -q "$c")
    for _ in $(seq 1 60); do
        docker exec "$ID" test -x /usr/lib/monitoring-plugins/check_mtr_route 2>/dev/null && break
        sleep 3
    done
    docker exec "$ID" test -x /usr/lib/monitoring-plugins/check_mtr_route \
        || die "o plugin não apareceu no contêiner '$c'. Veja: docker logs $ID"
    BACKEND=$(docker exec -u librenms -w /data/monitoring-plugins/mtr_route_lib "$ID" \
        python3 -B -c 'import mtr_image; print(mtr_image.default_backend().name)' 2>/dev/null || true)
    echo "  $c: plugin instalado; imagens com ${BACKEND:-?}."
done

echo
echo "Instalação concluída."
echo "Falta: sudo ./librenms/install.sh --webhook e adicionar o serviço 'mtr_route' aos equipamentos"
echo "(veja librenms/README.md)."
echo "As coletas aparecem na interface em Plugins > MTR Route."
echo "Depois de um 'docker compose pull', rode este instalador de novo."
