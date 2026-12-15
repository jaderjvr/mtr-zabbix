#!/bin/sh
# Gera dist/install-mtr-zabbix.sh juntando o script e o template ao instalador.
set -eu
cd "$(dirname "$0")"
mkdir -p dist
python3 - <<'EOF'
tpl = open("installer/install.sh.in", encoding="utf-8").read()
parts = {"@@SCRIPT@@": "externalscripts/mtr_route.py", "@@TEMPLATE@@": "template_mtr_route.yaml"}
for marker, path in parts.items():
    body = open(path, encoding="utf-8").read().rstrip("\n")
    assert tpl.count(marker) == 1 and marker not in body
    delimiter = "MTR_SCRIPT_EOF" if "SCRIPT" in marker else "MTR_TEMPLATE_EOF"
    assert delimiter not in body
    tpl = tpl.replace(marker, body)
open("dist/install-mtr-zabbix.sh", "w", encoding="utf-8", newline="\n").write(tpl)
EOF
chmod +x dist/install-mtr-zabbix.sh
sh -n dist/install-mtr-zabbix.sh
echo "Gerado: dist/install-mtr-zabbix.sh"
