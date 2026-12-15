# Imagem do Zabbix Server com o MTR Route embutido.
# Construída pelo install-docker.sh a partir da imagem que você já usa (BASE_IMAGE).
# Contexto de build: a raiz do repositório.
ARG BASE_IMAGE=zabbix/zabbix-server-pgsql:ubuntu-7.0-latest
FROM ${BASE_IMAGE}

USER root
RUN set -eu; \
    if command -v apt-get >/dev/null 2>&1; then \
        apt-get update; \
        DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends mtr-tiny python3 python3-pil libcap2-bin; \
        rm -rf /var/lib/apt/lists/*; \
    elif command -v apk >/dev/null 2>&1; then \
        apk add --no-cache mtr python3 py3-pillow libcap-utils; \
    else \
        echo "A imagem base não tem apt nem apk." >&2; exit 1; \
    fi; \
    # o usuário zabbix (não-root) precisa de permissão para abrir sockets raw
    PACKET=$(command -v mtr-packet || ls /usr/sbin/mtr-packet /usr/bin/mtr-packet 2>/dev/null | head -n 1); \
    setcap cap_net_raw+ep "$PACKET"; \
    mkdir -p /var/lib/mtr-zabbix; \
    chown 1997:1997 /var/lib/mtr-zabbix

COPY --chmod=0755 externalscripts/mtr_route.py /usr/lib/zabbix/externalscripts/mtr_route.py
COPY --chmod=0644 alertscripts/mtr_image.py /usr/lib/zabbix/externalscripts/mtr_image.py
COPY --chmod=0644 alertscripts/fonts/ /usr/lib/zabbix/externalscripts/fonts/
COPY --chmod=0755 alertscripts/mtr_discord.py /usr/lib/zabbix/alertscripts/mtr_discord.py
COPY --chmod=0644 alertscripts/mtr_image.py /usr/lib/zabbix/alertscripts/mtr_image.py
COPY --chmod=0644 alertscripts/fonts/ /usr/lib/zabbix/alertscripts/fonts/
# COPY --chmod aplica 0644 também às pastas; sem o "x" o usuário zabbix não consegue entrar nelas
RUN chmod 0755 /usr/lib/zabbix/externalscripts/fonts /usr/lib/zabbix/alertscripts/fonts

USER 1997
