#!/bin/sh
# Instalador do MTR Route para Zabbix 7.0 (arquivo único; o script e o template vão embutidos).
#
#   sudo sh install-mtr-zabbix.sh [pasta_externalscripts]   instala no servidor Zabbix
#        sh install-mtr-zabbix.sh --template > template.yaml extrai o template para importar
set -eu

if [ "${1:-}" = "--template" ]; then
    cat <<'MTR_TEMPLATE_EOF'
zabbix_export:
  version: '7.0'
  template_groups:
    - uuid: f6107df3e7a04cf39f3699cf914d9c9a
      name: Templates/MTR
  templates:
    - uuid: 5132a7e9e0654f80822d5121ddc033dc
      template: Template MTR Route
      name: Template MTR Route
      description: |
        O servidor Zabbix roda o MTR até o endereço do host ({HOST.CONN}) a cada 5 minutos.
        Requer mtr_route.py na pasta externalscripts do servidor.
      groups:
        - name: Templates/MTR
      items:
        - uuid: 3a66de99addb4c93b479c50849eb28f6
          name: 'MTR: coleta (JSON)'
          type: EXTERNAL
          key: 'mtr_route.py["{HOST.CONN}","{$MTR.COUNT}","{$MTR.KEEP.DAYS}"]'
          delay: 5m
          timeout: '{$MTR.TIMEOUT}'
          history: 1d
          value_type: TEXT
          tags:
            - tag: component
              value: mtr
        - uuid: 91ac593d792f4211b79b631d606a1fa4
          name: 'MTR: status da coleta'
          type: DEPENDENT
          key: mtr.status
          history: 30d
          valuemap:
            name: MTR status
          preprocessing:
            - type: JSONPATH
              parameters:
                - $.status
          master_item:
            key: 'mtr_route.py["{HOST.CONN}","{$MTR.COUNT}","{$MTR.KEEP.DAYS}"]'
          tags:
            - tag: component
              value: mtr
          triggers:
            - uuid: 45cba4d8526544099b5ecf6e8dbc9822
              expression: 'last(/Template MTR Route/mtr.status)=0 and length(last(/Template MTR Route/mtr.error))>=0'
              name: 'MTR: falha na coleta até {HOST.NAME}'
              opdata: '{ITEM.LASTVALUE2}'
              priority: WARNING
            - uuid: 74542972eddf474d8a65ea622e3de805
              expression: 'nodata(/Template MTR Route/mtr.status,15m)=1'
              name: 'MTR: sem dados de {HOST.NAME} há 15 minutos'
              priority: WARNING
        - uuid: 95dbdd028b23472f900cd7e75c3a4dbc
          name: 'MTR: erro da coleta'
          type: DEPENDENT
          key: mtr.error
          history: 30d
          value_type: TEXT
          preprocessing:
            - type: JSONPATH
              parameters:
                - $.error
          master_item:
            key: 'mtr_route.py["{HOST.CONN}","{$MTR.COUNT}","{$MTR.KEEP.DAYS}"]'
          tags:
            - tag: component
              value: mtr
        - uuid: f539c122825649568a5f2f702c25b0c2
          name: 'MTR: aviso da coleta'
          type: DEPENDENT
          key: mtr.warning
          history: 30d
          value_type: TEXT
          preprocessing:
            - type: JSONPATH
              parameters:
                - $.warning
          master_item:
            key: 'mtr_route.py["{HOST.CONN}","{$MTR.COUNT}","{$MTR.KEEP.DAYS}"]'
          tags:
            - tag: component
              value: mtr
        - uuid: b43ddcfc994f4c8084c3c65cbce229e4
          name: 'MTR: relatório'
          type: DEPENDENT
          key: mtr.report
          history: 30d
          value_type: TEXT
          preprocessing:
            - type: JSONPATH
              parameters:
                - $.report
          master_item:
            key: 'mtr_route.py["{HOST.CONN}","{$MTR.COUNT}","{$MTR.KEEP.DAYS}"]'
          tags:
            - tag: component
              value: mtr
        - uuid: 54a9fb411fd246928b41770fc4c8b82a
          name: 'MTR: salto onde a perda começou (0 = sem perda)'
          type: DEPENDENT
          key: mtr.start.hop
          history: 30d
          preprocessing:
            - type: JSONPATH
              parameters:
                - $.start.hop
              error_handler: DISCARD_VALUE
          master_item:
            key: 'mtr_route.py["{HOST.CONN}","{$MTR.COUNT}","{$MTR.KEEP.DAYS}"]'
          tags:
            - tag: component
              value: mtr
        - uuid: 7b81d1d3c6aa4aaaac34e09241278ac6
          name: 'MTR: IP onde a perda começou'
          type: DEPENDENT
          key: mtr.start.ip
          history: 30d
          value_type: CHAR
          preprocessing:
            - type: JSONPATH
              parameters:
                - $.start.ip
              error_handler: DISCARD_VALUE
          master_item:
            key: 'mtr_route.py["{HOST.CONN}","{$MTR.COUNT}","{$MTR.KEEP.DAYS}"]'
          tags:
            - tag: component
              value: mtr
        - uuid: 1c674ee5886a4bcd87ce03f4d79304e8
          name: 'MTR: latência até o destino'
          type: DEPENDENT
          key: mtr.dst.latency
          history: 30d
          value_type: FLOAT
          units: ms
          preprocessing:
            - type: JSONPATH
              parameters:
                - $.dst.latency
              error_handler: DISCARD_VALUE
          master_item:
            key: 'mtr_route.py["{HOST.CONN}","{$MTR.COUNT}","{$MTR.KEEP.DAYS}"]'
          tags:
            - tag: component
              value: mtr
        - uuid: a31f7c1c3318430394821fe339638c2c
          name: 'MTR: perda até o destino'
          type: DEPENDENT
          key: mtr.dst.loss
          history: 30d
          value_type: FLOAT
          units: '%'
          preprocessing:
            - type: JSONPATH
              parameters:
                - $.dst.loss
              error_handler: DISCARD_VALUE
          master_item:
            key: 'mtr_route.py["{HOST.CONN}","{$MTR.COUNT}","{$MTR.KEEP.DAYS}"]'
          tags:
            - tag: component
              value: mtr
          triggers:
            - uuid: 4114d7d92aec47f6a20022487c09b74c
              expression: 'last(/Template MTR Route/mtr.dst.loss)>{$MTR.LOSS.MAX} and last(/Template MTR Route/mtr.start.hop)>=0 and length(last(/Template MTR Route/mtr.start.ip))>=0'
              name: 'MTR: perda de pacotes até {HOST.NAME}'
              event_name: 'MTR: perda de {ITEM.LASTVALUE1} até {HOST.NAME}, começando no salto {?last(//mtr.start.hop)} ({?last(//mtr.start.ip)})'
              opdata: 'Salto {ITEM.LASTVALUE2} ({ITEM.LASTVALUE3}), perda {ITEM.LASTVALUE1}'
              priority: AVERAGE
      discovery_rules:
        - uuid: 4e9b6a93f7fd47ff80f408ee186dd9a0
          name: 'MTR: saltos da rota'
          type: DEPENDENT
          key: mtr.hops.discovery
          lifetime: 7d
          preprocessing:
            - type: JSONPATH
              parameters:
                - $.hops
              error_handler: DISCARD_VALUE
          master_item:
            key: 'mtr_route.py["{HOST.CONN}","{$MTR.COUNT}","{$MTR.KEEP.DAYS}"]'
          lld_macro_paths:
            - lld_macro: '{#HOP}'
              path: $.hop
          item_prototypes:
            - uuid: 9d35252b68f34aa4bedfbf25e58dfddd
              name: 'MTR: salto {#HOP} - IP'
              type: DEPENDENT
              key: 'mtr.hop.ip[{#HOP}]'
              history: 30d
              value_type: CHAR
              preprocessing:
                - type: JSONPATH
                  parameters:
                    - '$.hops[?(@.hop=={#HOP})].ip.first()'
                  error_handler: DISCARD_VALUE
              master_item:
                key: 'mtr_route.py["{HOST.CONN}","{$MTR.COUNT}","{$MTR.KEEP.DAYS}"]'
              tags:
                - tag: hop
                  value: '{#HOP}'
            - uuid: 9dea9f13f397478483918eeaafa95eca
              name: 'MTR: salto {#HOP} - perda'
              type: DEPENDENT
              key: 'mtr.hop.loss[{#HOP}]'
              history: 30d
              value_type: FLOAT
              units: '%'
              preprocessing:
                - type: JSONPATH
                  parameters:
                    - '$.hops[?(@.hop=={#HOP})].loss.first()'
                  error_handler: DISCARD_VALUE
              master_item:
                key: 'mtr_route.py["{HOST.CONN}","{$MTR.COUNT}","{$MTR.KEEP.DAYS}"]'
              tags:
                - tag: hop
                  value: '{#HOP}'
            - uuid: 7e96e094078f4ab6928528adb02541c3
              name: 'MTR: salto {#HOP} - latência'
              type: DEPENDENT
              key: 'mtr.hop.latency[{#HOP}]'
              history: 30d
              value_type: FLOAT
              units: ms
              preprocessing:
                - type: JSONPATH
                  parameters:
                    - '$.hops[?(@.hop=={#HOP})].latency.first()'
                  error_handler: DISCARD_VALUE
              master_item:
                key: 'mtr_route.py["{HOST.CONN}","{$MTR.COUNT}","{$MTR.KEEP.DAYS}"]'
              tags:
                - tag: hop
                  value: '{#HOP}'
      macros:
        - macro: '{$MTR.COUNT}'
          value: '60'
          description: Pacotes enviados a cada salto por coleta (1 por segundo)
        - macro: '{$MTR.KEEP.DAYS}'
          value: '30'
          description: Dias de retenção dos relatórios em /var/lib/mtr-zabbix
        - macro: '{$MTR.LOSS.MAX}'
          value: '5'
          description: Perda (%) até o destino acima da qual há alerta
        - macro: '{$MTR.TIMEOUT}'
          value: 120s
          description: Tempo limite do item; precisa ser maior que MTR.COUNT + 45 segundos
      valuemaps:
        - uuid: b797a39a040141e6a9664621b0f8ea57
          name: MTR status
          mappings:
            - value: '0'
              newvalue: Falha
            - value: '1'
              newvalue: OK
MTR_TEMPLATE_EOF
    exit 0
fi

DATA=/var/lib/mtr-zabbix
CONF=/etc/zabbix/zabbix_server.conf

die() { echo "ERRO: $*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "rode como root (sudo sh $0)."
id zabbix >/dev/null 2>&1 || die "usuário 'zabbix' não existe. O Zabbix Server está instalado neste sistema? (Em Docker, veja o README.)"

# Pasta dos scripts externos: argumento, ExternalScripts do zabbix_server.conf ou o padrão.
DEST=${1:-}
if [ -z "$DEST" ] && [ -r "$CONF" ]; then
    DEST=$(sed -n 's/^ExternalScripts=//p' "$CONF" | tail -n 1)
fi
DEST=${DEST:-/usr/lib/zabbix/externalscripts}
[ -d "$DEST" ] || die "pasta $DEST não existe. Informe a correta: sh $0 /caminho/externalscripts"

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

cat > "$DEST/mtr_route.py" <<'MTR_SCRIPT_EOF'
#!/usr/bin/env python3
"""External check do Zabbix: roda o MTR até um host e informa onde a perda começou.

Uso: mtr_route.py <endereço> [pacotes] [dias_de_retenção]
Imprime sempre um JSON e termina com código 0, para o erro chegar ao Zabbix.
"""
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import time
from dataclasses import dataclass

OUTPUT_DIR = os.environ.get("MTR_ROUTE_DIR", "/var/lib/mtr-zabbix")
ADDRESS = re.compile(r"[A-Za-z0-9_.:][A-Za-z0-9_.:-]*")


@dataclass
class Hop:
    n: int
    ip: str
    loss: float
    avg: float


@dataclass
class Result:
    reached: bool
    loss: float
    latency: float
    start: "Hop | None"
    previous_ip: str


def parse_report(data):
    return [Hop(int(h["count"]), str(h["host"]), float(h["Loss%"]), float(h["Avg"]))
            for h in data["report"]["hubs"]]


def same_ip(a, b):
    try:
        return ipaddress.ip_address(a) == ipaddress.ip_address(b)
    except ValueError:
        return False


def analyze(hops, dest_ip):
    """Só é perda real a que persiste até o destino.

    O início é o primeiro salto da sequência contínua com perda que termina no
    último salto. Perda isolada no meio do caminho costuma ser limite de ICMP.
    """
    last = hops[-1]
    reached = same_ip(last.ip, dest_ip)
    loss = last.loss if reached else 100.0
    latency = last.avg if reached else 0.0

    first = len(hops)
    while first > 0 and hops[first - 1].loss > 0:
        first -= 1

    start = hops[first] if loss > 0 and first < len(hops) else None
    if start:
        previous_ip = hops[first - 1].ip if first > 0 else ""
    elif not reached:
        previous_ip = last.ip
    else:
        previous_ip = ""
    return Result(reached, loss, latency, start, previous_ip)


def resolve(address):
    infos = socket.getaddrinfo(address, None, type=socket.SOCK_DGRAM)
    infos.sort(key=lambda info: info[0] != socket.AF_INET)  # IPv4 primeiro
    return infos[0][4][0]


def run_mtr(ip, count):
    proc = subprocess.run(["mtr", "-n", "--json", "-c", str(count), ip],
                          capture_output=True, text=True, timeout=count + 45)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "mtr terminou com código %d" % proc.returncode)
    return json.loads(proc.stdout)


def render(address, dest_ip, hops, result):
    lines = ["MTR até %s (%s) em %s" % (address, dest_ip, time.strftime("%Y-%m-%d %H:%M:%S %z")),
             "%5s  %-39s %7s %10s" % ("salto", "ip", "perda%", "média ms")]
    lines += ["%5d  %-39s %7.1f %10.1f" % (h.n, h.ip, h.loss, h.avg) for h in hops]
    if not result.reached:
        lines.append("Destino não alcançado.")
    if result.start:
        after = ", depois de %s" % result.previous_ip if result.previous_ip else ""
        lines.append("Perda iniciou no salto %d (%s)%s" % (result.start.n, result.start.ip, after))
    elif not result.reached:
        lines.append("Último salto a responder: %s" % result.previous_ip)
    else:
        lines.append("Sem perda até o destino.")
    return "\n".join(lines)


def failure(address, message):
    return {"status": 0, "error": message, "warning": "",
            "report": "MTR até %s em %s\nErro: %s"
                      % (address, time.strftime("%Y-%m-%d %H:%M:%S %z"), message)}


def collect(address, count):
    if not ADDRESS.fullmatch(address):
        return failure(address, "endereço inválido: %r" % address)
    try:
        dest_ip = resolve(address)
        hops = parse_report(run_mtr(dest_ip, count))
        if not hops:
            return failure(address, "mtr não retornou nenhum salto")
    except subprocess.TimeoutExpired:
        return failure(address, "mtr excedeu o tempo limite")
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        return failure(address, str(exc))

    result = analyze(hops, dest_ip)
    start = result.start
    return {
        "status": 1,
        "error": "",
        "warning": "",
        "dst": {"ip": dest_ip, "loss": result.loss, "latency": result.latency,
                "reached": int(result.reached)},
        "start": {"hop": start.n if start else 0, "ip": start.ip if start else "",
                  "previous_ip": result.previous_ip},
        "hops": [{"hop": h.n, "ip": h.ip, "loss": h.loss, "latency": h.avg} for h in hops],
        "report": render(address, dest_ip, hops, result),
    }


def cleanup(base, days):
    limit = time.time() - days * 86400
    for root, _, files in os.walk(base):
        for name in files:
            path = os.path.join(root, name)
            try:
                if name.endswith(".txt") and os.path.getmtime(path) < limit:
                    os.remove(path)
            except FileNotFoundError:
                pass  # outra coleta apagou antes


def save(base, address, text, days):
    folder = re.sub(r"[^A-Za-z0-9_.-]", "_", address).lstrip(".") or "_"
    path = os.path.join(base, folder)
    os.makedirs(path, exist_ok=True)
    name = time.strftime("%Y-%m-%d_%H%M%S") + ".txt"
    with open(os.path.join(path, name), "w", encoding="utf-8") as f:
        f.write(text + "\n")
    cleanup(base, days)


def positive(argv, index, default):
    try:
        value = int(argv[index])
    except (IndexError, ValueError):
        return default
    return value if value > 0 else default


def main(argv):
    address = argv[0] if argv else ""
    data = collect(address, positive(argv, 1, 60))
    try:
        save(OUTPUT_DIR, address, data["report"], positive(argv, 2, 30))
    except OSError as exc:
        data["warning"] = "relatório não salvo em disco: %s" % exc
    print(json.dumps(data))  # ASCII puro: independe do locale do servidor
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
MTR_SCRIPT_EOF
chmod 0755 "$DEST/mtr_route.py"
install -d -o zabbix -g zabbix -m 0750 "$DATA"
echo "Script instalado em $DEST/mtr_route.py"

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
rm -rf "$DATA/127.0.0.1"

echo
echo "Instalação concluída."
echo "Próximo passo: importe o template no Zabbix (Coleta de dados > Templates > Importar)."
echo "Para extraí-lo deste arquivo:  sh $0 --template > template_mtr_route.yaml"
