#!/bin/sh
# Instala o MTR Route num Zabbix Server que roda em Docker Compose (rode na VPS, como root).
#
#   sudo ./install-docker.sh [nome_do_conteiner_do_servidor] [--yes]
#
# Descobre o contêiner do Zabbix Server e o projeto Compose dele, constrói uma imagem derivada
# (com mtr, python3 e os scripts) e recria SOMENTE o serviço do servidor. O seu docker-compose.yml
# não é alterado: o acréscimo vai num arquivo à parte, docker/compose.mtr.yml.
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
OVERRIDE="$HERE/docker/compose.mtr.yml"
ASSUME_YES=0
NAME=

die() { echo "ERRO: $*" >&2; exit 1; }

for arg in "$@"; do
    case $arg in
        --yes|-y) ASSUME_YES=1 ;;
        -*) die "opção desconhecida: $arg" ;;
        *) NAME=$arg ;;
    esac
done

[ "$(id -u)" -eq 0 ] || die "rode como root: sudo ./install-docker.sh"
[ -f "$HERE/docker/Dockerfile" ] || die "execute o instalador de dentro do repositório clonado."
command -v docker >/dev/null 2>&1 || die "docker não encontrado."
docker compose version >/dev/null 2>&1 || die "o plugin 'docker compose' não foi encontrado (docker-compose v1 não é suportado)."

# 1. Contêiner do Zabbix Server
if [ -z "$NAME" ]; then
    CANDIDATES=$(docker ps --format '{{.Names}} {{.Image}}' | awk '$2 ~ /zabbix-server/ {print $1}')
    COUNT=$(printf '%s\n' "$CANDIDATES" | grep -c . || true)
    [ "$COUNT" -ge 1 ] || die "nenhum contêiner do Zabbix Server em execução. Informe o nome: sudo ./install-docker.sh NOME"
    [ "$COUNT" -eq 1 ] || die "mais de um contêiner do Zabbix Server:
$CANDIDATES
Escolha um: sudo ./install-docker.sh NOME"
    NAME=$CANDIDATES
fi
docker inspect "$NAME" >/dev/null 2>&1 || die "contêiner '$NAME' não encontrado."

label() { docker inspect -f "{{ index .Config.Labels \"$1\" }}" "$NAME"; }
PROJECT=$(label com.docker.compose.project)
SERVICE=$(label com.docker.compose.service)
WORKDIR=$(label com.docker.compose.project.working_dir)
FILES=$(label com.docker.compose.project.config_files)
BASE=$(docker inspect -f '{{.Config.Image}}' "$NAME")

if [ -z "$PROJECT" ] || [ -z "$SERVICE" ] || [ -z "$FILES" ]; then
    die "'$NAME' não foi criado pelo Docker Compose. Veja a instalação manual no README (seção Docker)."
fi

# 2. Arquivos do Compose precisam existir neste sistema (stacks do Portainer ficam dentro dele)
set --
OLD_IFS=$IFS
IFS=,
for f in $FILES; do
    IFS=$OLD_IFS
    [ -f "$f" ] || die "o arquivo do Compose '$f' não existe neste sistema. Se o stack é gerenciado pelo Portainer, use a instalação manual no README (seção Docker)."
    set -- "$@" -f "$f"
    IFS=,
done
IFS=$OLD_IFS
set -- "$@" -f "$OVERRIDE"

# 3. Arquivo de acréscimo (não altera o seu docker-compose.yml)
cat > "$OVERRIDE" <<EOF
# Gerado por install-docker.sh. Não edite: rode o instalador de novo.
services:
  $SERVICE:
    image: mtr-zabbix-server:latest
    build:
      context: $HERE
      dockerfile: docker/Dockerfile
      args:
        BASE_IMAGE: $BASE
    volumes:
      - mtr-zabbix-data:/var/lib/mtr-zabbix
volumes:
  mtr-zabbix-data:
EOF

compose() { docker compose -p "$PROJECT" --project-directory "$WORKDIR" "$@"; }

echo "Contêiner:  $NAME (serviço '$SERVICE', projeto '$PROJECT')"
echo "Imagem base: $BASE"
echo
echo "Vai fazer:"
echo "  1. construir uma imagem derivada da base, com mtr, python3 e os scripts do MTR Route;"
echo "  2. recriar SOMENTE o serviço '$SERVICE': o Zabbix Server fica fora do ar por alguns segundos."
echo "Os outros contêineres e o seu docker-compose.yml não são alterados."
echo

if [ "$ASSUME_YES" -ne 1 ]; then
    printf "Aplicar agora? [s/N] "
    read -r ANSWER || ANSWER=
    case $ANSWER in
        s|S|sim|SIM|y|Y) ;;
        *) echo "Cancelado. Nada foi alterado no servidor (só o arquivo $OVERRIDE foi gerado)."; exit 0 ;;
    esac
fi

compose "$@" build "$SERVICE"
compose "$@" up -d --no-deps "$SERVICE"

# 4. Testes dentro do contêiner novo
ID=$(compose "$@" ps -q "$SERVICE")
[ -n "$ID" ] || die "não consegui localizar o contêiner recriado."
for _ in $(seq 1 30); do
    [ "$(docker inspect -f '{{.State.Running}}' "$ID")" = "true" ] && break
    sleep 2
done
[ "$(docker inspect -f '{{.State.Running}}' "$ID")" = "true" ] || die "o contêiner não ficou em execução. Veja: docker logs $ID"

echo "Testando a coleta como usuário zabbix..."
docker exec -u zabbix "$ID" /usr/lib/zabbix/externalscripts/mtr_route.py 127.0.0.1 3 30 | grep -q '"status": 1' \
    || die "a coleta de teste falhou. Veja: docker exec -u zabbix $ID /usr/lib/zabbix/externalscripts/mtr_route.py 127.0.0.1 3"
echo "Testando o desenho das imagens do alerta..."
docker exec -u zabbix "$ID" sh -c \
    'mkdir -p /tmp/p && /usr/lib/zabbix/alertscripts/mtr_discord.py --preview 127.0.0.1 /tmp/p && test -s /tmp/p/agora.png; r=$?; rm -rf /tmp/p /var/lib/mtr-zabbix/127.0.0.1; exit $r' \
    || die "o script de alerta falhou ao gerar a imagem de teste."
BACKEND=$(docker exec -u zabbix -w /usr/lib/zabbix/alertscripts "$ID" python3 -c 'import mtr_image; print(mtr_image.default_backend().name)' 2>/dev/null || true)
if [ "$BACKEND" = "pillow" ]; then
    echo "Imagens: fonte Selawik (com acentos)."
else
    echo "Imagens: fonte de pontos (sem acentos), pois o Pillow não está disponível na imagem."
fi

echo
echo "Instalação concluída."
echo "Próximos passos: importe template_mtr_route.yaml e mediatype_mtr_discord.yaml no Zabbix e"
echo "configure o canal do Discord (README, seção Alertas no Discord)."
echo
echo "IMPORTANTE: daqui em diante, para recriar o servidor use sempre este instalador"
echo "(sudo ./install-docker.sh). Um 'docker compose up' comum usaria a imagem original, sem o mtr."
