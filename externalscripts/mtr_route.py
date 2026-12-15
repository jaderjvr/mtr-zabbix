#!/usr/bin/env python3
"""External check do Zabbix: roda o MTR até um host e informa onde a perda começou.

Uso: mtr_route.py <endereço> [pacotes] [dias_de_retenção] [perda_máxima_%]
Imprime sempre um JSON e termina com código 0, para o erro chegar ao Zabbix.
"""
import base64
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import time
from dataclasses import dataclass

# mtr_image.py fica ao lado do script quando instalado; no repositório, em alertscripts/.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "alertscripts"))
try:
    import mtr_image
except ImportError:
    mtr_image = None

OUTPUT_DIR = os.environ.get("MTR_ROUTE_DIR", "/var/lib/mtr-zabbix")
ADDRESS = re.compile(r"[A-Za-z0-9_.:][A-Za-z0-9_.:-]*")


@dataclass
class Hop:
    n: int
    ip: str
    loss: float
    avg: float
    name: str = ""   # nome DNS do salto, vazio se não houver
    asn: str = ""    # por exemplo "AS15169", vazio se desconhecido
    sent: int = 0    # pacotes enviados (Snt)
    last: float = 0.0
    best: float = 0.0
    worst: float = 0.0
    stdev: float = 0.0


@dataclass
class Result:
    reached: bool
    loss: float
    latency: float
    start: "Hop | None"
    previous_ip: str


NAME_AND_IP = re.compile(r"(?P<name>.+?) \((?P<ip>[^()\s]+)\)")


def split_host(host):
    """O mtr com --show-ips devolve "nome (ip)"; sem nome, "ip (ip)"; sem resposta, "???"."""
    found = NAME_AND_IP.fullmatch(host)
    if not found:
        return host, ""
    ip, name = found["ip"], found["name"]
    return ip, ("" if name == ip else name)


def parse_report(data):
    hops = []
    for h in data["report"]["hubs"]:
        ip, name = split_host(str(h["host"]))
        asn = str(h.get("ASN", ""))
        hops.append(Hop(int(h["count"]), ip, float(h["Loss%"]), float(h["Avg"]),
                        name, "" if "?" in asn else asn,
                        int(h.get("Snt", 0)), float(h.get("Last", 0)), float(h.get("Best", 0)),
                        float(h.get("Wrst", 0)), float(h.get("StDev", 0))))
    return hops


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
        # Destino não respondeu e nenhum salto mostra perda: ela começa depois do último que respondeu.
        start = Hop(last.n + 1, "???", 100.0, 0.0)
        previous_ip = last.ip
    else:
        previous_ip = ""
    return Result(reached, loss, latency, start, previous_ip)


def resolve(address):
    infos = socket.getaddrinfo(address, None, type=socket.SOCK_DGRAM)
    infos.sort(key=lambda info: info[0] != socket.AF_INET)  # IPv4 primeiro
    return infos[0][4][0]


def run_mtr(ip, count):
    proc = subprocess.run(["mtr", "--json", "--show-ips", "--aslookup", "-c", str(count), ip],
                          capture_output=True, text=True, timeout=count + 45)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "mtr terminou com código %d" % proc.returncode)
    return json.loads(proc.stdout)


def render(address, dest_ip, hops, result):
    lines = ["MTR até %s (%s) em %s" % (address, dest_ip, time.strftime("%Y-%m-%d %H:%M:%S %z")),
             "%5s  %-9s %-39s %-34s %7s %5s %7s %7s %7s %7s %6s"
             % ("salto", "asn", "ip", "dns", "perda%", "env", "último", "média", "melhor", "pior", "desv")]
    lines += ["%5d  %-9s %-39s %-34s %7.1f %5d %7.1f %7.1f %7.1f %7.1f %6.1f"
              % (h.n, h.asn or "-", h.ip, h.name or "-", h.loss, h.sent, h.last, h.avg, h.best, h.worst, h.stdev)
              for h in hops]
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
    return {"status": 0, "error": message, "warning": "", "address": address, "time": int(time.time()),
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
        "address": address,
        "time": int(time.time()),
        "dst": {"ip": dest_ip, "loss": result.loss, "latency": result.latency,
                "reached": int(result.reached)},
        "start": {"hop": start.n if start else 0, "ip": start.ip if start else "",
                  "previous_ip": result.previous_ip},
        "hops": [{"hop": h.n, "ip": h.ip, "name": h.name, "asn": h.asn, "loss": h.loss, "latency": h.avg,
                  "sent": h.sent, "last": h.last, "best": h.best, "worst": h.worst, "stdev": h.stdev}
                 for h in hops],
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


def folder_name(address):
    """Nome da pasta do host em OUTPUT_DIR (o script de alerta usa a mesma regra)."""
    return re.sub(r"[^A-Za-z0-9_.-]", "_", address).lstrip(".") or "_"


def save(base, address, text, days):
    path = os.path.join(base, folder_name(address))
    os.makedirs(path, exist_ok=True)
    name = time.strftime("%Y-%m-%d_%H%M%S") + ".txt"
    with open(os.path.join(path, name), "w", encoding="utf-8") as f:
        f.write(text + "\n")
    cleanup(base, days)


def write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, path)  # troca atômica: o script de alerta nunca lê um arquivo pela metade


def store_state(base, address, data, max_loss):
    """Guarda a última coleta (last.json) e a última sem problema (baseline.json).

    O baseline é o "MTR anterior ao problema" mostrado no alerta do Discord.
    """
    path = os.path.join(base, folder_name(address))
    os.makedirs(path, exist_ok=True)
    write_json(os.path.join(path, "last.json"), data)
    if data.get("status") == 1 and data["dst"]["loss"] <= max_loss:
        write_json(os.path.join(path, "baseline.json"), data)


def image_for(data, max_loss):
    """Imagem PNG (base64) da coleta, para o item "MTR: imagem da rota" do Zabbix."""
    if mtr_image is None:
        raise RuntimeError("mtr_image.py não encontrado ao lado do script")
    healthy = data.get("status") == 1 and data["dst"]["loss"] <= max_loss
    heading = "ROTA ATUAL" if healthy else "ROTA ATUAL - COM PROBLEMA"
    accent = mtr_image.GREEN if healthy else mtr_image.RED
    return base64.b64encode(mtr_image.render_report(data, heading, accent)).decode("ascii")


def positive(argv, index, default):
    try:
        value = float(argv[index])
    except (IndexError, ValueError):
        return default
    return int(value) if value > 0 else default


def threshold(argv, index, default):
    try:
        value = float(argv[index])
    except (IndexError, ValueError):
        return default
    return value if value >= 0 else default


def main(argv):
    address = argv[0] if argv else ""
    max_loss = threshold(argv, 3, 5.0)
    data = collect(address, positive(argv, 1, 60))
    try:
        save(OUTPUT_DIR, address, data["report"], positive(argv, 2, 30))
        store_state(OUTPUT_DIR, address, data, max_loss)
    except OSError as exc:
        data["warning"] = "relatório não salvo em disco: %s" % exc
    try:  # depois de gravar o estado: a imagem vai só ao Zabbix, não para os arquivos
        data["image"] = image_for(data, max_loss)
    except Exception as exc:  # a imagem é um extra: nunca derruba a coleta
        previous = data.get("warning")
        data["warning"] = (previous + "; " if previous else "") + "imagem não gerada: %s" % exc
    print(json.dumps(data))  # ASCII puro: independe do locale do servidor
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
