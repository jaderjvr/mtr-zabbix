# Monitoramento de rota com MTR no Zabbix 7.0

Aprovado na conversa em 2026-12-14 (revisado no mesmo dia: passou a ser por template/host).

## Objetivo
Todo host com o template vinculado tem a rota monitorada: o servidor Zabbix roda MTR até o IP
do host a cada 5 minutos, guarda a saída e informa em qual salto a perda começou.

## Abordagens
1. **External check no template (escolhida).** No 7.0 o timeout é por item (até 600s).
2. Script agendado + `zabbix_sender`: dispensada, exigia lista de destinos fora do Zabbix.
3. MTR no próprio host via Agent: dispensada, o usuário quer a rota do server ao host.

## Desenho
- `mtr_route.py <endereço> <pacotes> <dias>` em `externalscripts`; imprime um JSON.
- Item mestre external (`{HOST.CONN}`, 5m); demais itens dependentes; saltos por descoberta.
- Perda real só quando persiste até o destino. Início = primeiro salto da sequência contínua
  com perda que termina no destino.
- Relatório em texto no Zabbix e em `/var/lib/mtr-zabbix`, apagado após 30 dias.
- Gatilhos: perda no destino (macro, padrão 5%), falha na coleta, sem dados.
- Cada coleta ocupa um poller por cerca de 1 minuto.

## Alerta no Discord (adicionado em 2026-12-15)
- Perda acima do limite ou host indisponível envia ao Discord duas imagens PNG, uma abaixo da outra:
  o último MTR sem problema e o MTR atual.
- `mtr_route.py` guarda `last.json` e `baseline.json` por host (4º argumento: perda máxima).
- `alertscripts/mtr_discord.py` (tipo de mídia Script) lê os dois arquivos, desenha com
  `mtr_image.py` (PNG só com a biblioteca padrão, fonte de pontos, sem acentos) e envia ao webhook.
- O alerta de perda tem a tag `mtr=perda`; a ação do Zabbix filtra por ela. Mídia e ação são
  configuradas uma vez na interface (template não cria ações).
- Alternativas descartadas: Pillow (dependência e fontes variam por distro) e texto em bloco de
  código (o usuário pediu imagem).
