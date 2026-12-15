# Template MTR Route para Zabbix 7.0

O servidor Zabbix roda o MTR até o IP de cada host com o template, a cada 5 minutos, e informa
em qual salto a perda de pacotes começou.

## Instalação (no servidor Zabbix, Linux)

Tudo vem num arquivo só: `dist/install-mtr-zabbix.sh` (gerado por `./build.sh`).

1. Envie para a VPS e rode como root:

   ```bash
   scp dist/install-mtr-zabbix.sh usuario@IP_DA_VPS:/tmp/
   ssh -t usuario@IP_DA_VPS 'sudo sh /tmp/install-mtr-zabbix.sh'
   ```

   Ele instala `mtr` e `python3` (apt, dnf, yum ou apk), copia o script para a pasta
   `ExternalScripts` do Zabbix, cria `/var/lib/mtr-zabbix`, ajusta a permissão do `mtr-packet`
   se preciso e faz uma coleta de teste. Pode ser rodado de novo para atualizar.
   Se a pasta não for a padrão: `sh install-mtr-zabbix.sh /caminho/externalscripts`.
2. Extraia o template do próprio instalador (ou use `template_mtr_route.yaml`):
   `sh install-mtr-zabbix.sh --template > template_mtr_route.yaml`
3. No Zabbix: **Coleta de dados → Templates → Importar**.
4. Vincule o **Template MTR Route** aos hosts. O host precisa de uma interface com IP ou DNS.

Se o servidor Zabbix roda em contêiner, o instalador não serve: `mtr`, `python3` e o script
precisam estar dentro da imagem.

## Onde ver o resultado (Dados recentes do host)

| Item | Conteúdo |
|---|---|
| MTR: relatório | saída completa de cada coleta |
| MTR: salto onde a perda começou | 0 quando não há perda |
| MTR: IP onde a perda começou | `???` se o salto não responde |
| MTR: perda / latência até o destino | para gráficos |
| MTR: salto N - IP, perda, latência | um conjunto por salto |

Cópias dos relatórios ficam em `/var/lib/mtr-zabbix/<endereço>/` por 30 dias.

## Como a perda é interpretada

Um roteador intermediário pode mostrar perda só por limitar as respostas ICMP. Por isso só conta a
perda que **persiste até o destino**, e o início é o primeiro salto dessa sequência contínua.
Limitação: se um salto com limite de ICMP estiver colado antes do início real, ele será apontado.
Confira o relatório antes de acionar a operadora.

Se o destino bloqueia ICMP, a perda aparecerá como 100%.

## Ajustes (macros no host ou template)

| Macro | Padrão | Uso |
|---|---|---|
| `{$MTR.COUNT}` | 60 | pacotes por coleta |
| `{$MTR.LOSS.MAX}` | 5 | % de perda para alertar |
| `{$MTR.TIMEOUT}` | 120s | maior que `MTR.COUNT` + 45 |
| `{$MTR.KEEP.DAYS}` | 30 | retenção dos arquivos |

## Capacidade

Cada coleta ocupa um poller do Zabbix por cerca de 1 minuto. Com 5 pollers (padrão) e intervalo de
5 minutos cabem poucas dezenas de hosts, disputando com outras checagens. Estime
`hosts com o template / 5` pollers extras e ajuste `StartPollers` no `zabbix_server.conf`.

## Testes

```bash
python3 -m unittest discover -s tests
```
