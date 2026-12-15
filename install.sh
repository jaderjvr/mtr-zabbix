#!/bin/sh
# Instala o MTR Route no servidor Zabbix 7.0 (rode neste servidor, como root).
#
#   sudo ./install.sh [pasta_externalscripts]
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
DATA=/var/lib/mtr-zabbix
CONF=/etc/zabbix/zabbix_server.conf

die() { echo "ERRO: $*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "rode como root: sudo ./install.sh"
[ -f "$HERE/externalscripts/mtr_route.py" ] || die "execute o instalador de dentro do repositório clonado."
id zabbix >/dev/null 2>&1 || die "usuário 'zabbix' não existe. O Zabbix Server está instalado neste sistema? (Em Docker, veja o README.)"

# Pasta dos scripts externos: argumento, ExternalScripts do zabbix_server.conf ou o padrão.
DEST=${1:-}
if [ -z "$DEST" ] && [ -r "$CONF" ]; then
    DEST=$(sed -n 's/^ExternalScripts=//p' "$CONF" | tail -n 1)
fi
DEST=${DEST:-/usr/lib/zabbix/externalscripts}
[ -d "$DEST" ] || die "pasta $DEST não existe. Informe a correta: sudo ./install.sh /caminho/externalscripts"

# Dependências
if ! command -v mtr >/dev/null 2>&1 || ! command -v python3 >/dev/null 2>&1; then
    echo "Instalando mtr e python3..."
    if command -v apt-get >/dev/null 2>&1; then
        apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq mtr-tiny python3
    elif command -v dnf >/dev/null 2>&1; then
        dnf install -y -q mtr python3
    elif command -v yum >/dev/null 2>&1; then
        yum install -y -q mtr python3
    elif command -v apk >/dev/null 2>&1; then
        apk add --no-cache mtr python3
    else
        die "gerenciador de pacotes não reconhecido. Instale 'mtr' e 'python3' manualmente."
    fi
fi

# Pillow desenha as imagens com fonte de verdade. Sem ele o alerta continua funcionando, com a fonte de pontos.
if ! python3 -c "import PIL" >/dev/null 2>&1; then
    echo "Instalando o Pillow (fonte de verdade nas imagens)..."
    if command -v apt-get >/dev/null 2>&1; then
        DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3-pil
    elif command -v dnf >/dev/null 2>&1; then
        dnf install -y -q python3-pillow
    elif command -v yum >/dev/null 2>&1; then
        yum install -y -q python3-pillow
    elif command -v apk >/dev/null 2>&1; then
        apk add --no-cache py3-pillow
    else
        false
    fi || echo "AVISO: não consegui instalar o Pillow; as imagens usarão a fonte de pontos (sem acentos)."
fi

install -m 0755 "$HERE/externalscripts/mtr_route.py" "$DEST/mtr_route.py"
install -m 0644 "$HERE/alertscripts/mtr_image.py" "$DEST/mtr_image.py"
install -d -m 0755 "$DEST/fonts"
install -m 0644 "$HERE"/alertscripts/fonts/* "$DEST/fonts/"
install -d -o zabbix -g zabbix -m 0750 "$DATA"
echo "Script instalado em $DEST/mtr_route.py"

# Scripts de alerta (Discord): AlertScriptsPath do zabbix_server.conf ou o padrão.
ALERTS=
[ -r "$CONF" ] && ALERTS=$(sed -n 's/^AlertScriptsPath=//p' "$CONF" | tail -n 1)
ALERTS=${ALERTS:-/usr/lib/zabbix/alertscripts}
[ -d "$ALERTS" ] || die "pasta $ALERTS não existe. Veja AlertScriptsPath no zabbix_server.conf e crie-a (mkdir -p) ou ajuste o arquivo."
install -m 0755 "$HERE/alertscripts/mtr_discord.py" "$ALERTS/mtr_discord.py"
install -m 0644 "$HERE/alertscripts/mtr_image.py" "$ALERTS/mtr_image.py"
install -d -m 0755 "$ALERTS/fonts"
install -m 0644 "$HERE"/alertscripts/fonts/* "$ALERTS/fonts/"
echo "Alerta Discord instalado em $ALERTS"

check() {
    su -s /bin/sh zabbix -c "$DEST/mtr_route.py 127.0.0.1 3 30" 2>/dev/null | grep -q '"status": 1'
}

echo "Testando como usuário zabbix..."
if ! check; then
    # Sem permissão para sockets raw: dá a capacidade ao mtr-packet e tenta de novo.
    PACKET=$(command -v mtr-packet 2>/dev/null || ls /usr/sbin/mtr-packet /usr/bin/mtr-packet 2>/dev/null | head -n 1 || true)
    if [ -n "$PACKET" ] && command -v setcap >/dev/null 2>&1; then
        echo "Ajustando permissão de $PACKET (cap_net_raw)..."
        setcap cap_net_raw+ep "$PACKET"
    fi
    check || die "a coleta de teste falhou. Veja o erro com: su -s /bin/sh zabbix -c '$DEST/mtr_route.py 127.0.0.1 3'"
fi

echo "Testando o desenho das imagens do alerta..."
TMP=$(mktemp -d)
chown zabbix "$TMP"
su -s /bin/sh zabbix -c "'$ALERTS/mtr_discord.py' --preview 127.0.0.1 '$TMP'" \
    && [ -s "$TMP/agora.png" ] || { rm -rf "$TMP"; die "o script de alerta falhou ao gerar a imagem de teste."; }
rm -rf "$TMP" "$DATA/127.0.0.1"
BACKEND=$(su -s /bin/sh zabbix -c "cd '$ALERTS' && python3 -c 'import mtr_image; print(mtr_image.default_backend().name)'" 2>/dev/null || true)
if [ "$BACKEND" = "pillow" ]; then
    echo "Imagens: fonte Selawik (com acentos)."
else
    echo "Imagens: fonte de pontos (sem acentos). Instale o Pillow (python3-pil / python3-pillow / py3-pillow) para a fonte de verdade."
fi

echo
echo "Instalação concluída."
echo "Próximos passos: importe template_mtr_route.yaml e mediatype_mtr_discord.yaml no Zabbix"
echo "e configure o canal do Discord (veja o README, seção Alertas no Discord)."
