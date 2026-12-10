# Guia da Base Local de Endereços do CNEFE (SIG-Bus)

Este guia orienta o usuário final sobre como preparar e utilizar a **base local de endereços do CNEFE** na geocodificação de paradas do assistente **Construir GTFS** (ver [GUIA_CONSTRUIR_GTFS.md](GUIA_CONSTRUIR_GTFS.md)). A base é opcional, gerada por município em um único arquivo `.sqlite` e consultada direto do disco, sem depender da internet durante o cadastro das linhas.

---

## O que é o CNEFE e por que ele supera o Nominatim no Brasil

O **CNEFE** (*Cadastro Nacional de Endereços para Fins Estatísticos*) é o cadastro oficial de endereços do **IBGE**, levantado em campo no Censo e publicado como dado aberto. O projeto `geocodebr` (Ipea/ITpS) disponibiliza essa base padronizada e pronta para geocodificação.

Para endereços brasileiros, a base local do CNEFE supera o Nominatim (OpenStreetMap) em quatro pontos práticos:

* **0,1 ms contra 1 s por consulta:** cada busca na base local é uma consulta indexada em SQLite no disco, que leva cerca de **0,1 ms** por endereço. Já o Nominatim público (e o Photon) impõe um limite mínimo de **1 s por requisição por host** — e uma única parada que precise percorrer vários degraus da cascata pode gastar até **7 s**. Na prática, uma linha inteira com dezenas de paradas passa de minutos para frações de segundo.
* **Desvio declarado em metros:** o CNEFE informa, junto a cada ponto, o desvio estimado em metros (`± N m`), calculado sobre os endereços reais cadastrados pelo IBGE. O Nominatim devolve uma coordenada sem indicar se o erro provável é de poucos metros ou de centenas de metros.
* **Sem rede e sem chave:** depois de gerada uma vez, a base funciona totalmente **offline** para geocodificar e não exige chave de API nem conta paga (como a da Google Geocoding API).
* **Numeração real de endereços brasileiros:** o CNEFE concentra a numeração de porta levantada no país inteiro, enquanto em muitos municípios brasileiros o OpenStreetMap traz apenas o nome da via, sem os números.

---

## Como gerar a base do município

Você pode gerar a base de duas formas: **direto pelo diálogo do plugin no QGIS** ou **pela linha de comando** com `scripts/preparar_base_cnefe.py`.

A preparação da base usa o pacote **DuckDB** (`pip install duckdb`) para ler, via rede, apenas os blocos de dados do município pedido. **O DuckDB é necessário somente para gerar a base** — consultar uma base `.sqlite` já pronta dentro do QGIS usa apenas o `sqlite3` nativo do Python, sem nenhuma dependência extra.

Em ambos os caminhos, o arquivo de destino **nunca é sobrescrito**: se já existir um `.sqlite` no caminho escolhido, o gerador recusa rodar para não apagar dados por engano. Para regerar uma base, apague o arquivo antigo antes ou escolha outro nome.

### 1. Pelo diálogo "Configurar geocodificação…" no QGIS

1. Na etapa **Paradas** do assistente **Construir GTFS**, clique no botão **Configurar geocodificação…** (ao lado de *Geocodificar*).
2. Na janela **Configuração de Geocodificação**, localize a seção **Base de endereços do Brasil (CNEFE/IPEA)**.
3. Clique em **Gerar base do município…**.
4. Informe o **Município** e o **Estado (UF)** (o plugin pré-preenche com os dados da página da agência, quando já estiverem cadastrados; a UF aceita sigla ou nome por extenso, como `MG` ou `Minas Gerais`).
5. Escolha onde salvar o arquivo `.sqlite`. O QGIS sugere a pasta `<perfil do QGIS>/sig_bus/cnefe` e um nome no formato `cnefe_<municipio>.sqlite`.
6. A geração roda em segundo plano (tarefa *Gerando base do CNEFE*, sem travar o QGIS). Quando terminar, o campo do arquivo é preenchido automaticamente com o resumo da base.
7. Deixe marcada a opção **Usar a base local quando o endereço for brasileiro** e clique em **OK**.

Se o Python embutido do QGIS não tiver o DuckDB instalado, o botão exibe um aviso orientando a instalar com `pip install duckdb` no Python do QGIS ou a gerar o `.sqlite` fora do QGIS pelo script abaixo.

### 2. Pela linha de comando (`scripts/preparar_base_cnefe.py`)

O script `scripts/preparar_base_cnefe.py` roda **fora do QGIS**, em qualquer Python 3.9+ — uma saída prática quando o Python do QGIS é restrito ou quando você quer gerar a base uma vez e distribuir o arquivo `.sqlite` para a equipe.

Instale o DuckDB no ambiente Python escolhido e execute o script informando `--estado`, `--municipio` e `--saida`:

```bash
pip install duckdb

python3 scripts/preparar_base_cnefe.py \
    --estado MG \
    --municipio "Belo Horizonte" \
    --saida ~/cnefe_bh.sqlite
```

Argumentos aceitos por `scripts/preparar_base_cnefe.py`:

* `--estado` *(obrigatório)*: UF do município, em sigla ou por extenso (ex.: `MG`, `Minas Gerais`).
* `--municipio` *(obrigatório)*: nome do município (ex.: `"Belo Horizonte"`).
* `--saida` *(obrigatório)*: caminho do arquivo `.sqlite` a criar (não pode existir).
* `--quiet` *(opcional)*: suprime as mensagens de progresso e o resumo final.

Depois de gerar o arquivo, abra **Configurar geocodificação…** no QGIS, clique em **Procurar…** na seção **Base de endereços do Brasil (CNEFE/IPEA)**, selecione o `.sqlite` gerado, verifique se **Usar a base local quando o endereço for brasileiro** está marcado e confirme com **OK**.

Assim como a chave do Google, o caminho da base fica salvo nas configurações locais do seu perfil no QGIS (`QSettings`), e **nunca** é gravado no `.gpkg` nem exportado no feed GTFS.

---

## Quanto ocupa e quanto demora para gerar

O conjunto completo do CNEFE padronizado para o Brasil inteiro pesa cerca de **1,9 GB** em arquivos Parquet — grande demais para embutir no plugin. Como no SIG-Bus cada feed GTFS normalmente corresponde a um município, a base local recorta **apenas o município desejado** em duas tabelas (`enderecos` e `logradouros`, já que endereços de paradas de ônibus quase nunca trazem CEP). Os arquivos remotos são ordenados por estado e município, então o DuckDB baixa apenas os trechos (*row groups*) daquele município.

Referência medida na release **`v0.5.0`** para **Belo Horizonte (MG)** — uma capital de grande porte:

| Métrica (Belo Horizonte / MG — `v0.5.0`) | Valor medido |
|---|---|
| Endereços na base | 463.439 |
| Logradouros (vias) na base | 17.430 |
| Tempo de geração | 4,0 s *(contra 8,2 s na `v0.4.1`; varia com a conexão)* |
| Tamanho em disco (com índices SQLite) | cerca de 93 MB |
| Tempo de consulta por endereço | ~0,1 ms |
| Desvio declarado (`desvio_metros`) | mediana (`p50`) 6,0 m · `p90` 7,7 m · `p99` 20,4 m |

O tempo de geração depende da conexão e do tamanho do município: o DuckDB baixa só o recorte pedido, e municípios menores que Belo Horizonte geram bases menores.

---

## Endereços fora do Brasil e cascata sem base

A base do CNEFE é **um acréscimo opcional** — ela nunca impede o uso dos demais provedores e não muda nada para quem não configura uma base.

O plugin só consulta a base local quando **todas** estas condições se cumprem:

1. Há um arquivo `.sqlite` válido configurado e a caixa **Usar a base local quando o endereço for brasileiro** está marcada.
2. O país da agência é o **Brasil** (`Brasil`, `Brazil`, `BR` ou campo vazio, que é o padrão do assistente).
3. O **município e a UF** gravados na base coincidem com o município e a UF da página **Configuração Inicial** da agência. Uma base de outro município nunca é consultada, para evitar acertos silenciosos na cidade errada.

Fora desses casos — incluindo qualquer **endereço fora do Brasil** —, o CNEFE é ignorado automaticamente e a geocodificação segue direto pela cascata online de sempre:

1. **Google Geocoding API** *(apenas se o modo estiver em "Automático" e houver chave configurada)*;
2. **Nominatim** (OpenStreetMap);
3. **Photon** (Komoot);
4. **Corretor de grafia de vias via Overpass** (OpenStreetMap).

Mesmo quando a base local está ativa para o município da agência, a cascata continua protegendo a qualidade do ponto:

* Se o CNEFE encontrar um **acerto com número** (degraus 1 a 4 da tabela abaixo), ele devolve o ponto imediatamente, sem gastar nenhuma requisição de rede.
* Se o CNEFE encontrar apenas o **centroide da via** (sem número — degrau 5), esse resultado fica guardado como reserva enquanto o plugin tenta Google/Nominatim/Photon, já que um acerto com número na rede costuma ser melhor do que o ponto médio de uma avenida longa. O centroide da via só é usado se os provedores online não encontrarem nada.
* Se o endereço não existir na base local — ou se o arquivo `.sqlite` estiver indisponível —, a busca segue para Google/OSM sem interromper o lote.

---

## Como ler o "± N m" e o tipo de acerto

Na etapa de paradas, quando o ponto vem da base local, o rótulo de status indica a procedência:

* **`✓ localizado (base CNEFE)`**: o logradouro digitado bateu diretamente com o nome da via no CNEFE (abreviações comuns como `Av.`, `R.`, `Dr.`, `Prof.`, `Pç.` e `N. Sra.`, bem como acentos e maiúsculas, são expandidos automaticamente para o padrão por extenso do IBGE antes da busca).
* **`✓ localizado (via: <nome real> — base CNEFE)`**: o nome digitado não existia com aquela grafia na base e o plugin encontrou uma via parecida por similaridade. A troca nunca é silenciosa e também fica registrada no painel **Log Messages** do QGIS (aba `SIG-Bus`).

No resumo exibido na barra de mensagens ao fim de uma geocodificação em lote, o plugin também informa quantas paradas vieram do arquivo local (por exemplo: `12 parada(s) localizada(s) (10 da base local)`).

### O que significa `± N m`

Quando há múltiplos candidatos na janela **Selecionar Endereço**, cada candidato do CNEFE aparece no formato:

`<endereço completo> — ± N m (base CNEFE)`

O valor **`± N m`** é o `desvio_metros` calculado pelo CNEFE para aquele registro (arredondado para metros inteiros). Ele mede a dispersão espacial dos pontos cadastrados pelo IBGE que originaram aquela coordenada:

* **Poucos metros** (ex.: `± 5 m` a `± 20 m`): típico de endereços urbanos com número bem definido — em Belo Horizonte (`v0.5.0`), metade dos endereços tem desvio de até **6 m** e 90% ficam abaixo de **8 m**.
* **Dezenas ou centenas de metros** (ex.: `± 120 m`, `± 300 m`): comum em vias extensas sem número ou em trechos rurais/rodoviários. Nesse caso, confira a posição da parada no mapa antes de confirmar.

### Degraus e tipos de acerto

O geocodificador local percorre cinco degraus em ordem, adotando a nomenclatura de tipos de acerto do `geocodebr`. O prefixo **`d`** indica acerto **direto** no nome da via; o prefixo **`p`** indica **palpite** após correção de grafia por similaridade (corte mínimo de 80%):

| Degrau | Como o endereço foi casado | Tipo de acerto | Preciso? |
|---|---|---|---|
| 1 | Logradouro + número + bairro exatos | `dn03` | Sim |
| 2 | Logradouro + número (sem bairro ou bairro diferente; em caso de empate entre bairros, usa a média ponderada pela quantidade de ocorrências no CNEFE) | `dn04` | Sim |
| 3 | Número **mais próximo** existente na mesma via | `da04` | Sim |
| 4 | Logradouro corrigido por similaridade (≥ 80%), reaplicando os degraus 1 a 3 | `pn03`, `pn04`, `pa04` | Sim *(com aviso de via corrigida)* |
| 5 | Centroide da via (com bairro ou sem bairro; também após correção de grafia) | `dl03`, `dl04` *(ou `pl03`, `pl04`)* | Não *(só entra se Google/OSM não acharem)* |

O centroide do município (`dm01` no `geocodebr`) fica de fora de propósito: ele colocaria a parada no centro da cidade com desvios de vários quilômetros (em Belo Horizonte, 13,4 km) sem que o usuário percebesse.

!!! warning "Quando não confiar cegamente no resultado (`dl0*` e `p*`)"
    Confira sempre no mapa — e ajuste com a ferramenta de vértices ou **Marcar no mapa** — nos dois casos abaixo:

    * **Acerto só pela via (`dl03`, `dl04`, ou `pl03`, `pl04`):** sem número resolvido, a coordenada cai no centroide do logradouro inteiro. Em uma avenida longa, o ponto pode ficar a centenas de metros ou quilômetros do local real da parada, o que também aparece refletido em um valor alto de `± N m`.
    * **Nome corrigido por similaridade (`p*` — `pn03`, `pn04`, `pa04`, `pl03`, `pl04`):** aparece na interface como **`✓ localizado (via: <nome real> — base CNEFE)`**. Como um mesmo município pode ter ruas diferentes com nomes quase iguais, confira se a via entre parênteses é mesmo a rua desejada. Se não for, corrija a grafia no campo do endereço e clique em **Geocodificar** de novo, ou marque o ponto no mapa.

---

## Versão dos dados e aviso de base desatualizada

Cada arquivo `.sqlite` guarda, na tabela interna `metadata`, a procedência da base: município, estado, data de geração, versão do esquema e a **release dos dados do CNEFE** usada na criação — atualmente **`v0.5.0`**.

Ao abrir **Configurar geocodificação…** (ou ao selecionar um arquivo com **Procurar…**), o diálogo mostra esse resumo logo abaixo do caminho do arquivo:

> *BELO HORIZONTE/MG — 463439 endereços e 17430 vias. Dados v0.5.0, gerada em 2026-12-08T08:02:55 (92.9 MB).*

Quando você atualiza o SIG-Bus para uma versão que adota uma release mais recente dos dados do IBGE/Ipea do que a gravada no seu arquivo local (por exemplo, uma base gerada na `v0.4.1` quando o plugin já usa `v0.5.0`), o diálogo exibe o aviso logo abaixo do resumo:

> *Há dados mais novos do IBGE/Ipea (v0.5.0): gere a base de novo para usá-los.*

**A base antiga continua funcionando normalmente.** O aviso é informativo: o plugin nunca bloqueia nem recusa uma base gerada com uma release anterior dos dados. Você pode continuar geocodificando com ela sem interrupção e gerar uma nova base quando quiser aproveitar as correções e melhorias da release mais recente (apagando o arquivo antigo ou salvando com outro nome, já que a base existente nunca é sobrescrita).

---

## Créditos e licenças

* **`geocodebr` e `padronizacao_cnefe` (Ipea / ITpS):** os arquivos Parquet padronizados do CNEFE e a nomenclatura dos tipos de acerto (`dn03`, `dn04`, `da04`, `dl03`, `dl04` e `p*`) são provenientes do projeto [geocodebr](https://github.com/ipeaGIT/geocodebr) e do repositório [padronizacao_cnefe](https://github.com/ipeaGIT/padronizacao_cnefe), desenvolvidos pelo **Ipea** (Instituto de Pesquisa Econômica Aplicada) em parceria com o **ITpS** (Instituto Todos pela Saúde), sob **licença MIT**.
* **CNEFE / IBGE:** os dados originais de endereços e coordenadas pertencem ao **Cadastro Nacional de Endereços para Fins Estatísticos (CNEFE)**, produzido pelo **IBGE** (Instituto Brasileiro de Geografia e Estatística) e disponibilizado como **dado aberto** em [ibge.gov.br](https://www.ibge.gov.br/).
