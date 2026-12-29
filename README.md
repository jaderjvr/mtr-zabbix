# Template MTR Route para Zabbix 7.0

O servidor Zabbix roda o MTR até o IP de cada host com o template, a cada 5 minutos, e informa
em qual salto a perda de pacotes começou.

Usa **LibreNMS**? Veja [librenms/README.md](librenms/README.md).

## Instalação

Requisito: Zabbix Server 7.0 em Linux e acesso root. Escolha conforme o servidor roda:
**instalado no sistema** (opção A) ou **em Docker Compose** (opção B).

### 1A. Servidor instalado no sistema

```bash
git clone https://github.com/jaderjvr/mtr-zabbix.git
cd mtr-zabbix
sudo ./install.sh
```

Sem `git`: `sudo apt install git` (Debian/Ubuntu) ou `sudo dnf install git` (RHEL/Rocky).

O `install.sh` faz tudo sozinho:
- instala `mtr`, `python3` e o Pillow (`python3-pil`), que desenha as imagens com fonte de verdade (apt, dnf, yum ou apk);
- copia `mtr_route.py` para a pasta `ExternalScripts` e os scripts do alerta (`mtr_discord.py`,
  `mtr_image.py`) para a pasta `AlertScriptsPath`, ambas lidas do `zabbix_server.conf`;
- cria `/var/lib/mtr-zabbix` para os relatórios;
- ajusta a permissão do `mtr-packet` se faltar;
- faz uma coleta de teste e um teste de desenho da imagem como usuário `zabbix`, e termina com
  **"Instalação concluída."**.

Se a pasta de scripts não for a padrão: `sudo ./install.sh /caminho/externalscripts`.
Para atualizar depois: `git pull && sudo ./install.sh`.

### 1B. Servidor em Docker Compose

O `mtr` e o `python3` precisam estar **dentro do contêiner do Zabbix Server**, e pacotes
instalados à mão lá somem quando o contêiner é recriado. Por isso o instalador constrói uma imagem
derivada da que você já usa (com `mtr`, `python3`, o Pillow, a permissão do `mtr-packet`, a fonte e os scripts) e
recria só o serviço do servidor.

```bash
git clone https://github.com/jaderjvr/mtr-zabbix.git
cd mtr-zabbix
sudo ./install-docker.sh
```

O instalador:
- acha sozinho o contêiner do Zabbix Server, o projeto Compose e os arquivos dele (pelos rótulos
  que o Docker guarda). Se houver mais de um servidor: `sudo ./install-docker.sh NOME_DO_CONTEINER`;
- **mostra o que vai fazer e só aplica depois de você confirmar** (`--yes` pula a pergunta);
- **não altera o seu `docker-compose.yml`**: o acréscimo vai em `docker/compose.mtr.yml`;
- recria **somente** o serviço do servidor, que fica fora do ar por alguns segundos;
- guarda os relatórios no volume `mtr-zabbix-data`, que sobrevive a atualizações;
- testa a coleta e o desenho da imagem dentro do contêiner novo.

**Importante:** depois disso, para recriar o servidor (atualizar a imagem do Zabbix, por exemplo)
rode de novo `sudo ./install-docker.sh`. Um `docker compose up` comum usaria a imagem original, sem
o `mtr`. Para atualizar o MTR Route: `git pull && sudo ./install-docker.sh`.

O primeiro salto do MTR será o gateway do Docker (por exemplo `172.x.0.1`): é normal.

**Instalação manual** (stack gerenciado pelo Portainer ou contêiner que não veio do Compose): no
editor do stack, troque a imagem do serviço do servidor por uma construída com
`docker/Dockerfile` (contexto: este repositório) e acrescente o volume:

```yaml
  zabbix-server:                 # o nome do seu serviço
    build:
      context: /caminho/do/clone/mtr-zabbix
      dockerfile: docker/Dockerfile
      args:
        BASE_IMAGE: zabbix/zabbix-server-pgsql:ubuntu-7.0-latest   # a imagem que você usa hoje
    volumes:
      - mtr-zabbix-data:/var/lib/mtr-zabbix
# e, no nível raiz do arquivo:
volumes:
  mtr-zabbix-data:
```

O Portainer precisa construir a partir de um caminho que ele enxergue (stack do tipo "Repository"
apontando para este repositório funciona).

### 2. Na interface web do Zabbix: importar o template

1. Baixe o [template_mtr_route.yaml](https://raw.githubusercontent.com/jaderjvr/mtr-zabbix/main/template_mtr_route.yaml)
   no computador onde você abre o Zabbix (botão direito → Salvar como).
2. **Coleta de dados → Templates → Importar** → escolha o arquivo → **Importar**.

### 3. Vincular aos hosts

Em cada host a monitorar: **Templates → Vincular novos templates → Template MTR Route**.
O host precisa de uma interface com IP ou DNS. Em até 5 minutos os itens `MTR:` aparecem em
**Monitoramento → Dados recentes** (para não esperar, use **Executar agora** no item
"MTR: coleta (JSON)").

## Alertas no Discord (imagem do MTR antes e depois do problema)

Quando um host tem perda acima do limite ou fica indisponível, o Zabbix envia ao canal do Discord
uma mensagem com **duas imagens, uma abaixo da outra**: o último MTR sem problema ("Antes do
problema") e o MTR da coleta em que o problema foi visto ("Agora"), com o salto onde a perda
começou destacado (veja "As imagens" abaixo). Se o host
nunca teve uma coleta saudável, só a imagem "Agora" é enviada, com um aviso.

Configuração, uma vez só (o servidor precisa de saída HTTPS para `discord.com`):

1. **Discord:** no canal, **Editar canal → Integrações → Webhooks → Novo webhook → Copiar URL**.
   Trate a URL como senha: não a coloque no repositório.
2. **Zabbix, importar a mídia:** **Alertas → Tipos de mídia → Importar** → `mediatype_mtr_discord.yaml`.
3. **Zabbix, cadastrar o canal:** em **Usuários → Usuários**, abra o usuário (ou um usuário "NOC"
   dedicado) → aba **Mídia → Adicionar**: tipo **MTR Discord**, **Enviar para** = a URL do webhook.
   O usuário precisa ter permissão de leitura nos hosts, senão o Zabbix não envia.
4. **Zabbix, criar a ação:** **Alertas → Ações → Ações de gatilho → Criar ação**:
   - Condição: **Nome da tag** igual a `mtr` (só o alerta de perda de pacotes tem essa tag)
   - Operação: **Enviar mensagem** ao usuário do passo 3, **Enviar somente para: MTR Discord**

Testar: depois de uma coleta com perda, veja o resultado em **Relatórios → Relatório de ações**.
Para ver as imagens sem enviar nada:

```bash
sudo -u zabbix /usr/lib/zabbix/alertscripts/mtr_discord.py --preview IP_DO_HOST /tmp
```

Gera `/tmp/antes.png` e `/tmp/agora.png` a partir das últimas coletas guardadas.
Indisponibilidade total entra no mesmo alerta (perda de 100%): a imagem "Agora" mostra até
onde a rota chegou.

## Onde ver o resultado (Dados recentes do host)

Cada host fica com poucas linhas, de propósito:

| Item | Conteúdo |
|---|---|
| **MTR: imagem da rota** | a imagem do MTR da última coleta (verde sem problema, vermelha com problema), com todos os saltos; aparece no painel "Rota MTR" do host |
| MTR: relatório | o mesmo relatório em texto |
| MTR: salto / IP onde a perda começou | 0 e vazio quando não há perda |
| MTR: perda / latência até o destino | para gráficos e alertas |
| MTR: status, erro e aviso da coleta | saúde da coleta |
| MTR: coleta (JSON) | dado bruto da coleta, que não fica no histórico |

**Como ver a imagem.** Nos Dados recentes e no Histórico o Zabbix só mostra o texto "valor binário": ele
exibe imagens apenas no widget "Histórico do item" de um painel. O template já traz esse painel pronto:
**Monitoramento → Hosts → clique no host → Painéis → "Rota MTR"**. O painel mostra uma miniatura da
última coleta; clique nela (ou em **Mostrar**) para abrir a imagem inteira. Se você importou o template
sem a opção "Painéis do template", reimporte com ela marcada (vem marcada por padrão).

Para montar à mão num painel seu: widget **Histórico do item** → coluna → item **MTR: imagem da rota**
→ marque **Mostrar miniatura**.

**As imagens.** Cada salto ocupa **uma linha**, em colunas:

```
Salto | ASN | IP | DNS | Perda % | Env. | Último ms | Média ms | Melhor ms | Pior ms | Desv. ms
```

- **ASN e nome DNS:** o coletor chama o `mtr` com `--aslookup` (opção `-z`, mostra o ASN) e
  `--show-ips` (`-b`, mostra o IP e o nome DNS juntos). `-` significa desconhecido (ASN de IP privado,
  por exemplo, ou salto sem nome DNS). O servidor precisa conseguir fazer consultas DNS: o nome vem do
  DNS reverso e o ASN é consultado por DNS num serviço público (padrão do `mtr`).
- **Cores:** o salto onde a perda começou fica com fundo vermelho e a marca `>`; a perda que continua
  até o destino é vermelha; a perda isolada no meio do caminho (limite de respostas do roteador) é amarela.
- **Fonte:** a Selawik, que a própria Microsoft publica com licença aberta (SIL OFL) e é muito parecida com
  a Segoe UI do Windows. Ela vai junto no repositório (`alertscripts/fonts/`). A fonte original do Windows
  não pode ser redistribuída, e por isso não vem aqui.
- **Fonte própria (por exemplo a Segoe UI):** copie o `.ttf` de um Windows seu para o servidor e use um
  destes jeitos. Para o servidor em Docker, o segundo é o mais simples, porque a pasta de dados é um volume.
  1. variáveis de ambiente `MTR_FONT` (normal) e `MTR_FONT_BOLD` (negrito) apontando para os arquivos;
  2. os arquivos `fonts/regular.ttf` e `fonts/bold.ttf` dentro da pasta de dados (`/var/lib/mtr-zabbix`).
- **Sem o Pillow**, o script continua funcionando e desenha com uma fonte de pontos embutida, só em
  maiúsculas e sem acentos (mesmo layout). O instalador avisa qual das duas está em uso.
- Se você ligar os itens por salto, eles incluem também "salto N - ASN" e "salto N - nome DNS".

A imagem é guardada por `{$MTR.IMAGE.KEEP}` (2 dias por padrão, cerca de 14 KB por coleta).

**Itens por salto (IP, perda e latência de cada salto) vêm desligados**, para não encher a tela
(um caminho de 30 saltos viraria 90 linhas). A imagem e o relatório já mostram todos os saltos. Se você
quiser gráficos por salto, defina a macro `{$MTR.HOPS.DETAIL}` no host: `.*` cria os itens de todos os
saltos, `^(1|2|3)$` só dos saltos 1 a 3. Para voltar ao padrão, apague a macro do host. Itens por salto
que já existiam são apagados sozinhos pelo Zabbix em 1 dia depois de desligados.

Cópias dos relatórios ficam em `/var/lib/mtr-zabbix/<endereço>/` por 30 dias, junto com
`last.json` (última coleta) e `baseline.json` (última sem problema, usada no alerta do Discord).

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
| `{$MTR.LOSS.MAX}` | 5 | % de perda para alertar; acima disso a coleta deixa de ser a "anterior ao problema" |
| `{$MTR.TIMEOUT}` | 120s | maior que `MTR.COUNT` + 45 |
| `{$MTR.KEEP.DAYS}` | 30 | retenção dos arquivos |
| `{$MTR.HOPS.DETAIL}` | `^$` | quais saltos ganham itens próprios (`.*` = todos) |
| `{$MTR.IMAGE.KEEP}` | 2d | histórico da imagem da rota |

## Capacidade

Cada coleta ocupa um poller do Zabbix por cerca de 1 minuto. Com 5 pollers (padrão) e intervalo de
5 minutos cabem poucas dezenas de hosts, disputando com outras checagens. Estime
`hosts com o template / 5` pollers extras e ajuste `StartPollers` no `zabbix_server.conf`.

## Testes

```bash
python3 -m unittest discover -s tests
```
