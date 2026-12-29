# MTR Route no LibreNMS

Para cada equipamento com o serviço `mtr_route`, o LibreNMS roda o MTR até o IP dele a cada ciclo de
verificações (5 minutos) e mostra em qual salto a perda começou. Quando a perda passa do limite, o canal
do Discord recebe duas imagens (rota **antes** e **agora**); quando normaliza, recebe outro aviso.

Requisito: LibreNMS em Docker Compose (imagem oficial `librenms/librenms`), com o serviço `librenms`
e, se houver, o `dispatcher`.

## 1. Instalar no servidor

```bash
git clone https://github.com/jaderjvr/mtr-zabbix.git
```

```bash
cd mtr-zabbix && sudo ./librenms/install.sh
```

O instalador mostra o que vai fazer e pede confirmação. Ele copia o plugin para a pasta
`monitoring-plugins` do `/data`, constrói uma imagem derivada com o Pillow e recria os serviços
`librenms` e `dispatcher` (parada curta). O seu `docker-compose.yml` não é alterado.

Depois de um `docker compose pull` (ou um `up` sem o instalador), rode o instalador de novo. Sem isso o
plugin continua funcionando, mas as imagens saem com a fonte de pontos.

## 2. Canal do Discord

1. No Discord: **Editar canal → Integrações → Webhooks → Novo webhook → Copiar URL**.
   Trate a URL como senha.
2. No servidor:

```bash
sudo ./librenms/install.sh --webhook
```

Cole a URL e tecle Enter. Ela não aparece na tela e fica em `<pasta do /data>/mtr-route/webhook`.

## 3. Cadastrar os equipamentos

O equipamento precisa já existir no LibreNMS. Para cada um que deve ser monitorado:

**Menu de engrenagens → Services (`/services`) → Add Service**

| Campo | Valor |
|---|---|
| Device | o equipamento |
| Name | `MTR` |
| Check Type | `mtr_route` |
| Remote Host | em branco (usa o endereço do equipamento) |
| Parameters | opcional, por exemplo `-c 5 --name "Link principal"` |

Parâmetros: `-c` perda (%) que dispara o alerta (padrão 5); `-w` perda que deixa em aviso;
`-n` pacotes por teste (padrão 60); `--name` nome que aparece no Discord.

A primeira resposta é "aguardando a primeira coleta". O resultado aparece no ciclo seguinte.

## Como funciona

- A coleta leva cerca de 1 minuto e roda em segundo plano. A tela do LibreNMS mostra a última coleta
  pronta (um ciclo de atraso); o Discord é avisado assim que a coleta termina.
- O alerta sai só na mudança (começou a perda / normalizou). Se o envio falhar, é tentado de novo.
- O envio ao Discord é feito pelo próprio plugin: **não respeita manutenções nem silenciamentos do
  LibreNMS**. Para parar os avisos de um equipamento, desative o serviço.
- Relatórios, estado e log: `<pasta do /data>/mtr-route/` (o log é `mtr_route.log`).
- Os gráficos de perda, latência e número de saltos ficam na página do serviço.
- A imagem da rota vai só para o Discord; a interface do LibreNMS mostra o texto e os gráficos.

## Ver as coletas na interface

No menu do LibreNMS: **Overview → Plugins → MTR Route**.

- A primeira tela lista todos os destinos com a última coleta: resultado, latência, saltos, onde a perda começou e as 12 últimas coletas (verde sem perda, amarelo até 5%, vermelho acima de 5%).
- Clicando num destino aparece a rota salto a salto, com o início da perda destacado, e as 48 coletas anteriores para abrir.
- O histórico da página guarda 7 dias e começa a contar quando esta versão é instalada. Os relatórios em texto continuam guardados por 30 dias na pasta `mtr-route`.
- Só usuários com permissão de leitura global veem a página.

Para atualizar uma instalação existente: `git pull && sudo ./librenms/install.sh`.


## Salto 1 (gateway do Docker) com perda

Com vários destinos coletando ao mesmo tempo, o salto 1 (por exemplo `172.18.0.1`) pode aparecer com `???` ou perda alta. Os destinos não são afetados: o Linux limita a cerca de 1 por segundo, por origem, a resposta ICMP "tempo excedido" que o gateway envia, e todos os MTRs saem do mesmo contêiner. Para tirar só essa resposta do limite, no servidor, como root:

```bash
echo 'net.ipv4.icmp_ratemask = 4120' > /etc/sysctl.d/99-mtr-route.conf && sysctl -p /etc/sysctl.d/99-mtr-route.conf
```

O valor 4120 é o padrão do kernel (6168) sem o "tempo excedido". Para desfazer, apague o arquivo e rode `sysctl -w net.ipv4.icmp_ratemask=6168`.
