# Template MTR para Zabbix 7.0: Implementation Plan

**Spec:** `docs/superpowers/specs/2026-12-14-mtr-zabbix-design.md`

**Restrições:** Zabbix 7.0, Python 3 só com biblioteca padrão, textos em português, sem commits (não é repositório git).

## Tarefas
1. `externalscripts/mtr_route.py` + `tests/test_mtr_route.py` (testes primeiro):
   `parse_report`, `analyze`, `resolve`, `collect(address, count) -> dict`, `render`, `save`, `main`.
   JSON: `status`, `error`, `warning`, `dst{ip,loss,latency,reached}`, `start{hop,ip,previous_ip}`,
   `hops[{hop,ip,loss,latency}]`, `report`.
2. `template_mtr_route.yaml`, `install.sh`, `README.md`.
3. Testes unitários, execução local e teste num Zabbix 7.0 real.

## Casos que precisam de teste
Destino inalcançável; DNS falho, mtr ausente ou sem permissão; perda isolada no meio;
endereço começando com `-`; pasta de saída sem permissão de escrita.
