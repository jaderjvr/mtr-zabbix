# Template MTR Route para Zabbix 7.0

O servidor Zabbix roda o MTR até o IP de cada host com o template, a cada 5 minutos, e informa
em qual salto a perda de pacotes começou.

## Instalação

Requisitos: servidor Zabbix 7.0 em Linux (instalado direto no sistema, não em contêiner) e acesso root.

### 1. No servidor Zabbix: clonar e instalar

```bash
git clone https://github.com/jaderjvr/mtr-zabbix.git
cd mtr-zabbix
sudo ./install.sh
```

Sem `git`: `sudo apt install git` (Debian/Ubuntu) ou `sudo dnf install git` (RHEL/Rocky).

O `install.sh` faz tudo sozinho:
- instala `mtr` e `python3` (apt, dnf, yum ou apk);
- copia `mtr_route.py` para a pasta `ExternalScripts` do Zabbix (lida do `zabbix_server.conf`);
- cria `/var/lib/mtr-zabbix` para os relatórios;
- ajusta a permissão do `mtr-packet` se faltar;
- faz uma coleta de teste como usuário `zabbix` e termina com **"Instalação concluída."**.

Se a pasta de scripts não for a padrão: `sudo ./install.sh /caminho/externalscripts`.
Para atualizar depois: `git pull && sudo ./install.sh`.

### 2. Na interface web do Zabbix: importar o template

1. Baixe o [template_mtr_route.yaml](https://raw.githubusercontent.com/jaderjvr/mtr-zabbix/main/template_mtr_route.yaml)
   no computador onde você abre o Zabbix (botão direito → Salvar como).
2. **Coleta de dados → Templates → Importar** → escolha o arquivo → **Importar**.

### 3. Vincular aos hosts

Em cada host a monitorar: **Templates → Vincular novos templates → Template MTR Route**.
O host precisa de uma interface com IP ou DNS. Em até 5 minutos os itens `MTR:` aparecem em
**Monitoramento → Dados recentes** (para não esperar, use **Executar agora** no item
"MTR: coleta (JSON)").

> Se o Zabbix Server roda em Docker, o `install.sh` não serve: `mtr`, `python3` e
> `mtr_route.py` precisam estar dentro da imagem do servidor.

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
