#!/usr/bin/env python3
"""Alerta do Zabbix para o Discord: o MTR anterior ao problema e o MTR atual, como imagens.

Uso (tipo de mídia "Script" do Zabbix):
    mtr_discord.py <webhook> <nome_do_host> <endereço> <evento> <severidade>
Teste sem enviar nada:
    mtr_discord.py --preview <endereço> <pasta_de_saída>
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mtr_image  # noqa: E402

BASE_DIR = os.environ.get("MTR_ROUTE_DIR", "/var/lib/mtr-zabbix")
WEBHOOK_PREFIXES = ("https://discord.com/api/webhooks/", "https://discordapp.com/api/webhooks/")
USAGE = "Uso: mtr_discord.py <webhook> <host> <endereço> <evento> <severidade>"


def folder_name(address):
    """Mesma regra do mtr_route.py para achar a pasta do host."""
    return re.sub(r"[^A-Za-z0-9_.-]", "_", address).lstrip(".") or "_"


def valid_webhook(url):
    prefixes = list(WEBHOOK_PREFIXES)
    test_base = os.environ.get("MTR_DISCORD_TEST_BASE")  # só para testes automatizados
    if test_base:
        prefixes.append(test_base)
    return any(url.startswith(p) and len(url) > len(p) for p in prefixes)


def load(address):
    """(baseline, atual): cada um é um dict ou None se o arquivo não existir ou estiver ilegível."""
    folder = os.path.join(BASE_DIR, folder_name(address))
    out = []
    for name in ("baseline.json", "last.json"):
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                out.append(json.load(f))
        except (OSError, ValueError):
            out.append(None)
    return tuple(out)


def when(data):
    return time.strftime("%d/%m %H:%M", time.localtime(data["time"])) if data.get("time") else ""


def build_payload(host, address, event, severity, baseline, current):
    content = "**%s**\nHost: %s (%s) · Severidade: %s" % (event, host, address, severity)
    embeds, attachments = [], []
    if baseline:
        embeds.append({"title": "Antes do problema - %s" % when(baseline), "color": 0x57C978,
                       "image": {"url": "attachment://antes.png"}})
        attachments.append({"id": len(attachments), "filename": "antes.png"})
    else:
        content += "\n_Sem MTR anterior registrado para este host._"
    embeds.append({"title": "Agora - %s" % when(current), "color": 0xF05454,
                   "image": {"url": "attachment://agora.png"}})
    attachments.append({"id": len(attachments), "filename": "agora.png"})
    return {"username": "Zabbix MTR", "content": content[:2000], "embeds": embeds,
            "attachments": attachments}


def build_multipart(payload, files):
    boundary = uuid.uuid4().hex
    parts = [b"--%s\r\nContent-Disposition: form-data; name=\"payload_json\"\r\n"
             b"Content-Type: application/json\r\n\r\n" % boundary.encode()
             + json.dumps(payload).encode() + b"\r\n"]
    for i, (name, content) in enumerate(files):
        parts.append(b"--%s\r\nContent-Disposition: form-data; name=\"files[%d]\"; filename=\"%s\"\r\n"
                     b"Content-Type: image/png\r\n\r\n" % (boundary.encode(), i, name.encode())
                     + content + b"\r\n")
    parts.append(b"--%s--\r\n" % boundary.encode())
    return b"".join(parts), "multipart/form-data; boundary=" + boundary


def post(url, body, content_type, attempts=3):
    """Envia ao webhook. Respeita o limite de taxa do Discord (HTTP 429). Nunca cita a URL nos erros."""
    last = "sem resposta"
    for attempt in range(attempts):
        request = urllib.request.Request(url, body, {"Content-Type": content_type,
                                                     "User-Agent": "mtr-zabbix"})
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.status
        except urllib.error.HTTPError as exc:
            if exc.code != 429:
                raise RuntimeError("Discord respondeu HTTP %d" % exc.code) from None
            try:
                wait = float(json.load(exc).get("retry_after", 1))
            except (ValueError, AttributeError):
                wait = 1.0
            last = "Discord limitou a taxa de envio (HTTP 429)"
            if attempt < attempts - 1:
                time.sleep(min(wait, 10))
        except (urllib.error.URLError, OSError) as exc:
            last = "falha de rede: %s" % getattr(exc, "reason", exc)
            if attempt < attempts - 1:
                time.sleep(2)
    raise RuntimeError(last)


def images(baseline, current):
    files = []
    if baseline:
        files.append(("antes.png", mtr_image.render_report(baseline, "ANTES DO PROBLEMA", mtr_image.GREEN)))
    files.append(("agora.png", mtr_image.render_report(current, "AGORA - PROBLEMA DETECTADO", mtr_image.RED)))
    return files


def preview(address, out_dir):
    baseline, current = load(address)
    if not current:
        print("Sem coleta salva para %s em %s" % (address, BASE_DIR), file=sys.stderr)
        return 1
    for name, content in images(baseline, current):
        with open(os.path.join(out_dir, name), "wb") as f:
            f.write(content)
    return 0


def main(argv):
    if argv[:1] == ["--preview"]:
        if len(argv) != 3:
            print("Uso: mtr_discord.py --preview <endereço> <pasta>", file=sys.stderr)
            return 2
        return preview(argv[1], argv[2])
    if len(argv) < 5:
        print(USAGE, file=sys.stderr)
        return 2
    url, host, address, event, severity = argv[:5]
    if not valid_webhook(url):
        print("Webhook inválido: use a URL https://discord.com/api/webhooks/... no campo 'Enviar para' da mídia.",
              file=sys.stderr)
        return 1
    baseline, current = load(address)
    if not current:
        print("Sem coleta salva para %s em %s" % (address, BASE_DIR), file=sys.stderr)
        return 1
    body, content_type = build_multipart(build_payload(host, address, event, severity, baseline, current),
                                         images(baseline, current))
    try:
        post(url, body, content_type)
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
