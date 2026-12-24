# **Referência da API**

Interface pública desta biblioteca.

> **Veja também:** [Uso](../usage.md)

---

## Módulo: `characteristics`

Lê o cadastro de debêntures do SND (exportação "Características" de
<https://www.debentures.com.br>).

### `read_characteristics(*, dt_reference=None, path_cache_dir=None, bool_use_cache=True, bool_private=False, fn_download=download_file) -> pd.DataFrame`

Baixa a exportação do dia (com cache diário em `$XDG_CACHE_HOME/opendata-debenturescombr`),
descarta o preâmbulo de texto livre, valida as 85 colunas da fonte e devolve uma linha por
debênture. As colunas seguem os rótulos da fonte em UPPER_SNAKE (`CODIGO_DO_ATIVO`, `EMPRESA`,
`ISIN`, `DATA_DE_VENCIMENTO`, ...): datas como `date`, contagens como `Int64`, taxas e valores
nominais como `Decimal`, seguidas das colunas de proveniência `url`, `updated_at`,
`source_key`, `package_version`, `ingestion_run_id` e `content_hash`. O separador decimal
segue a fonte em cada coluna: vírgula na maioria, ponto em
`PERCENTUAL_MULTIPLICADOR_RENTABILIDADE` e `AMORTIZACAO_TAXA`; outro formato gera erro.

O argumento `bool_private` escolhe a população, e as duas têm o mesmo cabeçalho e o mesmo
contrato:

| Chamada | População | URL gravada em `url` |
|---------|-----------|----------------------|
| `read_characteristics()` | debêntures públicas | `URL_CHARACTERISTICS` |
| `read_characteristics(bool_private=True)` | debêntures privadas | `URL_CHARACTERISTICS_PRIVATE` |

Uma debênture é pública ou privada, nunca as duas: para ter todos os códigos, concatene as duas
leituras. O cache diário tem uma chave por população, então uma leitura nunca serve a outra.

```python
import pandas as pd

from opendata_debenturescombr import read_characteristics

df_publicas = read_characteristics()
df_privadas = read_characteristics(bool_private=True)
df_todas = pd.concat([df_publicas, df_privadas], ignore_index=True)
```

A fonte não marca a população no arquivo: as duas exportações têm o mesmo preâmbulo e as
mesmas colunas. Se o SND deixar de respeitar `tip_deb=privadas` e devolver as públicas, o
leitor não tem como perceber. Ao juntar as duas leituras, confira que nenhum código se repete:

```python
set_repetidos = set(df_publicas["CODIGO_DO_ATIVO"]) & set(df_privadas["CODIGO_DO_ATIVO"])
if set_repetidos:
    raise ValueError(f"as duas populações compartilham códigos: {sorted(set_repetidos)[:5]}")
```

**Aviso da fonte.** A própria exportação abre com a linha "PARA CONSULTAR CARACTERISTICAS E
DOCUMENTOS DE DEBENTURES, ACESSE DATA.ANBIMA.COM.BR. EM CASO DE DUVIDAS, ENTRE EM CONTATO VIA
FALE CONOSCO.". Mesmo assim, o cadastro do SND ainda é servido por essa exportação: em
21/12/2026 ela devolveu as duas populações. Está previsto que, se a fonte for
descontinuada, o leitor continue no pacote, com um aviso na documentação e um alerta em tempo de
execução; hoje nada disso é emitido.

### `URL_CHARACTERISTICS`

A URL da exportação das debêntures públicas lida por `read_characteristics`, gravada na coluna
`url` de cada linha.

### `URL_CHARACTERISTICS_PRIVATE`

A URL da exportação das debêntures privadas (`tip_deb=privadas`), lida por
`read_characteristics(bool_private=True)` e gravada na coluna `url` de cada linha.

---

## Módulo: `secondary_market`

Lê os preços de negociação do mercado secundário do SND (exportação "Preços de Negociação" de
<https://www.debentures.com.br>).

### `read_secondary_market(*, dt_start, dt_end, path_cache_dir=None, bool_use_cache=True, fn_download=download_file) -> pd.DataFrame`

Baixa a exportação do intervalo (com cache diário em `$XDG_CACHE_HOME/opendata-debenturescombr`),
descarta o preâmbulo de texto livre, valida as 10 colunas da fonte e devolve uma linha por
debênture negociada e dia. As colunas seguem os rótulos da fonte em UPPER_SNAKE (`DATA`,
`EMISSOR`, `CODIGO_DO_ATIVO`, `ISIN`, `QUANTIDADE`, `NUMERO_DE_NEGOCIOS`, `PU_MINIMO`,
`PU_MEDIO`, `PU_MAXIMO`, `PU_DA_CURVA`): datas como `date`, contagens como `Int64`, preços e
percentual da curva como `Decimal` (`ND` e `-` viram ausentes), seguidas das colunas de
proveniência `url`, `updated_at`, `source_key`, `package_version`, `ingestion_run_id` e `content_hash`.

```python
from datetime import date

from opendata_debenturescombr import read_secondary_market

df_precos = read_secondary_market(dt_start=date(2026, 12, 15), dt_end=date(2026, 12, 18))
```

### `URL_SECONDARY_MARKET`

O modelo de URL da exportação lida por `read_secondary_market` (datas `yyyymmdd`), gravada
já preenchida na coluna `url` de cada linha.

---

## Download compartilhado: `download_file`

Todo leitor baixa pela mesma função. Quando a resposta traz `Content-Length` e o corpo lido tem
outro tamanho, o download é recusado com `OSError` ("Download cut short"), tentado de novo até
três vezes, e nenhum arquivo parcial é gravado em `path_dest`. Um corte detectado pelo próprio
`http.client` (`IncompleteRead`, inclusive em transferência em blocos, como no PU histórico)
também vira `OSError`, assim como `BadStatusLine` e `LineTooLong` (respostas transitórias
que uma nova tentativa pode corrigir; erros de uso como `ImproperConnectionState` não são
tentados de novo). Sem o cabeçalho, ou com um valor de mais de 18 dígitos, a comparação de
tamanho não é feita. As exportações de ofertas primárias e de
características declaram o tamanho.

---

## Módulo: `primary_offers`

Lê o volume de ofertas primárias do SND (exportação "Volumes Registrados e Emitidos" de
<https://www.debentures.com.br>).

### `read_primary_offers(*, dt_start, dt_end, dt_reference=None, path_cache_dir=None, bool_use_cache=True, fn_download=download_file) -> pd.DataFrame`

Baixa a exportação das debêntures emitidas entre `dt_start` e `dt_end` (com cache diário por
intervalo em `$XDG_CACHE_HOME/opendata-debenturescombr`), descarta o título e a linha
`Volume Total:` e devolve uma linha por debênture. As colunas seguem os rótulos da fonte em
UPPER_SNAKE (`CODIGO_DO_ATIVO`, `EMISSOR`, `SITUACAO`, `VOLUME_EM_MOEDA_DA_EPOCA`, ...): datas
como `date`, o volume como `Decimal`, seguidas das colunas de proveniência `url`, `updated_at`, `source_key`, `package_version`, `ingestion_run_id` e `content_hash`.
Levanta `ValueError` quando `dt_start` é posterior a `dt_end` ou quando a exportação não traz a
linha `Volume Total:` (download truncado). Um período sem ofertas devolve um quadro sem linhas,
com as colunas já tipadas (datas como `date`, volume como `Decimal`).

```python
from datetime import date

from opendata_debenturescombr import read_primary_offers

df_offers = read_primary_offers(dt_start=date(2026, 12, 1), dt_end=date(2026, 12, 31))
```

### `URL_PRIMARY_OFFERS`

O modelo da URL da exportação lida por `read_primary_offers`, com os marcadores `{dt_start}` e
`{dt_end}`; a URL efetiva fica na coluna `url` de cada linha.

## Módulo: `historical_prices`

Lê o PU histórico do SND (exportação "PU Histórico" de <https://www.debentures.com.br>).

### `read_historical_prices`

Baixa a exportação de preços unitários (PU) das debêntures entre `dt_start` e `dt_end` (ambos
obrigatórios, inclusivos) e devolve uma linha por ativo e data, com as colunas de proveniência
`url`, `updated_at`, `source_key`, `package_version`, `ingestion_run_id` e `content_hash`. Um período sem preços (fim de semana, feriado, data futura) devolve um
quadro vazio com as colunas tipadas; um download cortado levanta `ValueError`.

```python
from datetime import date

from opendata_debenturescombr import read_historical_prices

df_prices = read_historical_prices(dt_start=date(2025, 12, 15), dt_end=date(2025, 12, 19))
```

### `URL_HISTORICAL_PRICES`

O modelo da URL da exportação lida por `read_historical_prices`, com os marcadores `{dt_start}` e
`{dt_end}`; a URL efetiva fica na coluna `url` de cada linha.

---

## Módulo: `event_unit_prices`

Lê os preços unitários (PU) dos eventos financeiros do SND (exportação "PU de Eventos" de
<https://www.debentures.com.br>).

### `read_event_unit_prices(*, dt_reference=None, path_cache_dir=None, bool_use_cache=True, fn_download=download_file) -> pd.DataFrame`

Baixa a exportação do dia (com cache diário em `$XDG_CACHE_HOME/opendata-debenturescombr`),
descarta o preâmbulo de texto livre, valida as 6 colunas da fonte e devolve uma linha por
evento e ativo. As colunas seguem os rótulos da fonte em UPPER_SNAKE (`DATA`, `ATIVO`,
`TIPO_DE_EVENTO`, `PU_DE_EVENTO`, `SITUACAO`, `LIQUIDACAO`): `DATA` como `date`, `PU_DE_EVENTO`
como `Decimal`, seguidas das colunas de proveniência `url`, `updated_at`, `source_key`, `package_version`, `ingestion_run_id` e `content_hash`.

A URL não aceita parâmetros e devolve o histórico inteiro (medido em 2026-12-22: cerca de
142 mil linhas desde 2001-02-01, eventos `Registrado` e `Excluído`), não um único dia;
`dt_reference` só define a chave do cache. A primeira resposta do dia é mantida: uma leitura de
manhã ainda traz `AGUARDANDO HORÁRIO LIMITE PARA LANCAMENTO DO PU` em `LIQUIDACAO` para
eventos liberados depois. Use `bool_use_cache=False` para atualizar. Uma exportação cortada no
meio de uma linha, ou fora do contrato, levanta erro e sai do cache; uma exportação só com
cabeçalho devolve um quadro vazio com os tipos.

```python
from opendata_debenturescombr import read_event_unit_prices

df_eventos = read_event_unit_prices()
```

### `URL_EVENT_UNIT_PRICES`

A URL da exportação lida por `read_event_unit_prices`, gravada na coluna `url` de cada linha.

---

## Módulo: `events_agenda`

Lê a agenda de eventos financeiros do SND (exportação "Agenda de Eventos Financeiros" de
<https://www.debentures.com.br>).

### `read_events_agenda(*, dt_reference=None, path_cache_dir=None, bool_use_cache=True, fn_download=download_file) -> pd.DataFrame`

Baixa a exportação do dia (com cache diário em `$XDG_CACHE_HOME/opendata-debenturescombr`),
descarta o preâmbulo de texto livre, valida as 8 colunas da fonte e devolve uma linha por
evento agendado (juros, amortização, prêmio, vencimento...). As colunas seguem os rótulos da
fonte em UPPER_SNAKE (`DATA_DO_EVENTO`, `DATA_DO_PAGAMENTO`, `EMISSOR`, `ATIVO`, `EVENTO`,
`TIPO`, `TAXA_PERCENTUAL`, `LIQUIDACAO`): datas como `date`, a taxa como `Decimal`, seguidas
das colunas de proveniência `url`, `updated_at`, `source_key`, `package_version`, `ingestion_run_id` e `content_hash`.

A URL não aceita parâmetros e responde sempre com todos os eventos agendados a partir do dia
seguinte à geração (medido em 2026-12-22: cerca de 94 500 linhas, de 2026-12-23 a 2099-12-31,
9,2 MB; `LIQUIDACAO` vem em branco). `dt_reference` só define a chave do cache: um dia passado
recebe a agenda atual, guardada sob a chave desse dia. `--` em `TIPO` (sem indexador) é mantido
como a fonte escreve. Uma exportação cortada na última linha, sem cabeçalho ou fora do contrato
levanta erro e é removida do cache; uma exportação só com cabeçalho devolve um quadro vazio e
tipado.

```python
from opendata_debenturescombr import read_events_agenda

df_agenda = read_events_agenda()
```

### `URL_EVENTS_AGENDA`

A URL da exportação lida por `read_events_agenda`, gravada na coluna `url` de cada linha.

## Módulo: `stock_to_mature`

Lê o estoque a vencer do SND (exportação "Estoque a Vencer" de
<https://www.debentures.com.br>).

### `read_stock_to_mature(*, dt_reference=None, path_cache_dir=None, bool_use_cache=True, fn_download=download_file) -> pd.DataFrame`

Baixa a exportação do dia (com cache diário em `$XDG_CACHE_HOME/opendata-debenturescombr`),
descarta o preâmbulo de texto livre, valida as colunas da fonte e devolve uma linha por ativo.
A exportação cobre todo o estoque em aberto (`Período: Todos`): em 2026-12-22 eram 3.617 ativos,
com próximo evento entre o dia seguinte e 2073 (mais uma data-padrão em 2099). A URL é
constante e sempre devolve o estoque atual: `dt_reference` só define a chave do cache, não
seleciona uma data passada. Os valores são os da fonte, sem conversão de unidade. Uma
exportação cortada (sem a linha final `Total`) é recusada com `ValueError` e removida do
cache; uma linha sem código de ativo, além do `Total`, também é recusada.
As colunas seguem os rótulos da fonte em UPPER_SNAKE (`DATA_DO_EVENTO`, `ATIVO`, `EMISSOR`,
`ESTOQUE_EM`, ...): datas como `date`, `VOLUME_EMITIDO` e `ESTOQUE_EM` como `Decimal`, seguidas
das colunas de proveniência `url`, `updated_at`, `source_key`, `package_version`, `ingestion_run_id` e `content_hash`. A data de geração do rótulo
`Estoque em dd/mm/aaaa` é removida e a linha final `Total` é descartada.

```python
from opendata_debenturescombr import read_stock_to_mature

df_estoque = read_stock_to_mature()
```

### `URL_STOCK_TO_MATURE`

A URL da exportação lida por `read_stock_to_mature`, gravada na coluna `url` de cada linha.

### `read_agentes_fiduciarios`, `read_bancos_mandatarios`, `read_coordenadores`, `read_instituicoes_depositarias`

Assinatura de cada um: `(*, dt_reference=None, path_cache_dir=None, bool_use_cache=True, fn_download=download_file) -> pd.DataFrame`.

Leem os registros de participantes do SND, que são blocos (nome, contato, ativos atendidos) e não
tabelas, e devolvem uma linha por par participante-ativo, com cache diário. Colunas: `CONTATO`,
`TELEFONE`, `EMISSORES`, `ATIVOS` e `SITUACAO` (rótulos do arquivo), `INFERIDO_PARTICIPANTE` (a linha
de nome, sem rótulo na fonte) e a proveniência `url`, `updated_at`, `source_key`, `package_version`, `ingestion_run_id` e `content_hash`.

O leitor recusa com `ValueError` (e apaga o arquivo do cache) uma exportação cuja primeira linha não
é o título esperado do relatório; cujas linhas de contato não trazem `Contato:` e `Telefone:` uma vez
cada, nessa ordem; com uma linha de cabeçalho `Emissores/Ativos/Situação` fora de um bloco recém-aberto;
com um bloco cortado ou seguido de um novo nome antes do seu cabeçalho; ou, em
`read_instituicoes_depositarias`, sem nenhum bloco de participante além das linhas de ativos iniciais.
O título só casa em fronteira de palavra (`Título` não aceita `TítuloExtra`).

Limites: um download cortado é recusado pela checagem de `Content-Length` do download compartilhado
(as quatro exportações declaram o tamanho, medido em 2026-12-23), mesmo quando o corte cai numa
quebra de linha. Um cabeçalho de ativos renomeado depois de um bloco perdido (sem nome e contato) é
uma linha de dois tabs como qualquer ativo e é lido como ativo do participante anterior; distingui-lo
exigiria adivinhar o que é rótulo e o que é emissor, então o leitor não tenta.

```python
from opendata_debenturescombr import read_agentes_fiduciarios

df_agentes = read_agentes_fiduciarios()
```

### `URL_AGENTES_FIDUCIARIOS`, `URL_BANCOS_MANDATARIOS`, `URL_COORDENADORES`, `URL_INSTITUICOES_DEPOSITARIAS`

As URLs das exportações lidas pelos leitores acima, gravadas na coluna `url` de cada linha.

---

## Módulo: `primary_placement`

Lê as três exportações do mercado primário do SND (<https://www.debentures.com.br>). Cada uma
usa o cache diário em `$XDG_CACHE_HOME/opendata-debenturescombr`, descarta o preâmbulo de texto
livre e devolve as colunas com os rótulos da fonte em UPPER_SNAKE, seguidas das colunas de
proveniência `url`, `updated_at`, `source_key`, `package_version`, `ingestion_run_id` e `content_hash`. Uma exportação cortada no meio de uma linha é recusada
(`ValueError`) e removida do cache, assim como qualquer exportação cujo conteúdo falhe a
leitura; uma exportação só com cabeçalho devolve um quadro vazio com os tipos das colunas e
registra um aviso (fica no cache como qualquer outra; use `bool_use_cache=False` para baixar de
novo). Linhas de preenchimento (só a primeira célula preenchida) são descartadas e a contagem vai
para o log (o aviso nomeia a exportação); uma coluna sem nome com dados, uma linha de dados mais
larga que o cabeçalho, ou uma quantidade que não seja dígitos com grupos de milhar de três
dígitos (`abc`, `-5`, `0.123`, `12.5`), é recusada (`ValueError`; o erro de quantidade nomeia a
coluna e o primeiro valor, o de coluna sem nome nomeia a coluna, a posição e a linha). Os avisos
vão para `cls_logger` (um `LogEmitter`; por padrão o logger da biblioteca). Nenhuma das três
escreve linha de fechamento.

### `read_placement_commission(*, dt_reference=None, path_cache_dir=None, bool_use_cache=True, cls_logger=None, fn_download=download_file) -> pd.DataFrame`

Acompanhamento por colocação/comissão: uma linha por ativo. `DATA_DE_REGISTRO_CVM` como `date`;
percentuais (`PERCENT_...`) e volumes como `Decimal`. Escopo medido em 2026-12-22: a base inteira
do SND, 9.594 ativos com registro de 1981-09-10 a 2028-08-26 (há registros com data futura);
não é um recorte recente. Os volumes estão na unidade que a fonte escreve (por exemplo
`399,98` na moeda da emissão), sem reescala.

### `read_placement_destination(*, dt_reference=None, path_cache_dir=None, bool_use_cache=True, cls_logger=None, fn_download=download_file) -> pd.DataFrame`

Destino de colocação por classe de investidor. O cabeçalho de duas linhas da fonte é unido: o
rótulo da classe e o rótulo da coluna dão o nome. Datas como `date`, valor nominal e preço de
subscrição como `Decimal`, quantidades como `Int64`. As colunas `TAXA_DE_AGIO`,
`TAXA_DE_DESAGIO` e `TAXA_DE_BOOKBUILDING` ficam como texto: a fonte escreve ali a descrição do
indexador (`DI + 0,75%`). Escopo medido em 2026-12-22: apenas 110 ativos, com início de
distribuição entre 2013-03-11 e 2015-12-23; a exportação não cobre emissões recentes.

### `read_distribution_programs(*, dt_reference=None, path_cache_dir=None, bool_use_cache=True, cls_logger=None, fn_download=download_file) -> pd.DataFrame`

Programas de distribuição: `PROGRAMA_DISTRIBUICAO`, `EMISSOR`, `COORDENADOR` e `VOLUME_TOTAL`
como `Decimal`, em valor inteiro (`1300000000`, sem separador de milhar). Escopo medido em
2026-12-22: 45 programas.

```python
from opendata_debenturescombr import read_placement_commission

df_colocacao = read_placement_commission()
```

### `URL_PLACEMENT_COMMISSION`, `URL_PLACEMENT_DESTINATION`, `URL_DISTRIBUTION_PROGRAMS`

As URLs das exportações lidas pelos três leitores, gravadas na coluna `url` de cada linha.

---

## Módulo: `average_term`

Lê o prazo médio das debêntures do SND (exportação "Prazo Médio" de
<https://www.debentures.com.br>).

### `read_average_term(*, bool_excluded=None, dt_issue_start=None, dt_issue_end=None, dt_reference=None, path_cache_dir=None, bool_use_cache=True, fn_download=download_file) -> pd.DataFrame`

Baixa a exportação do dia (com cache diário por conjunto de filtros), descarta o preâmbulo de
texto livre, valida as 15 colunas da fonte e devolve uma linha por ativo. `bool_excluded=True`
lê só os ativos excluídos, `False` só os registrados e `None` não filtra; as datas filtram a
**data de emissão** (a opção `r` da fonte, registro na CVM, não é exposta). Uma data sozinha
funciona: só `dt_issue_start` mantém as emissões a partir dela, só `dt_issue_end` as até ela
(medido ao vivo em 2026-12-23: 677 linhas desde 2026-01-01 e 1.086 até 1999-12-31, nenhuma fora
do limite). `dt_issue_start` depois de `dt_issue_end` levanta `ValueError` antes de qualquer
download. Sem filtro a exportação traz o cadastro inteiro (cerca de 10 mil ativos, registrados e
excluídos); zero linhas sem intervalo de datas (mesmo com `bool_excluded`: ~4,9 mil registrados
e ~5,1 mil excluídos em 2026-12-23) é fonte quebrada: levanta `ValueError` e a exportação é
removida do cache. Com intervalo de datas, zero linhas é legítimo (devolve um DataFrame vazio,
com os mesmos tipos), mas essa exportação vazia não fica no cache: a próxima leitura baixa de
novo. As colunas seguem os rótulos da fonte em UPPER_SNAKE (`EMISSOR`, `ATIVO`, `DATA_DE_VENCIMENTO`,
`PRAZO_EM_ANOS_DE_VENCIMENTO`, ...): datas como `date`, prazos em anos como `Decimal`; `-` e
`Indeterminada` (debênture perpétua, sem vencimento) viram nulo, e qualquer outro texto fora do
formato de data levanta `ValueError`; `Indeterminada` só é aceita em `DATA_DE_VENCIMENTO`, e em
qualquer outra coluna de data é erro. Vencimento perpétuo e vencimento desconhecido (`-` ou vazio)
viram o mesmo nulo, por desenho. Seguem as colunas de proveniência `url`, `updated_at`,
`source_key`, `package_version`, `ingestion_run_id` e `content_hash`. Uma exportação cortada ou rejeitada é removida do cache. As duas médias do preâmbulo não são
devolvidas: a média simples dos prazos das linhas (29,5 anos em 2026-12-22) não reproduz o 6,8 da
fonte.

```python
from opendata_debenturescombr import read_average_term

df_prazos = read_average_term(bool_excluded=False)
```

### `URL_AVERAGE_TERM`

A URL base da exportação lida por `read_average_term`; a coluna `url` de cada linha traz a URL
completa, com os filtros.

---

## Módulo: `stock_exports`

Lê as exportações de estoque do SND em <https://www.debentures.com.br>.

### `read_stock_by_period(*, dt_start, dt_end, dt_reference=None, path_cache_dir=None, bool_use_cache=True, fn_download=download_file) -> pd.DataFrame`

Estoque total de mercado por dia, na moeda da época. Uma linha por dia: `DATA` como `date`,
`MOEDA` como texto, `MERCADO`, `TESOURARIA` e `TOTAL` como `Decimal`, seguidas das colunas de
proveniência. Os volumes estão em R$ mil (o estoque total de 21/12/2026, 1.550.236.595,00,
equivale a cerca de R$ 1,55 trilhão). `dt_start` e `dt_end` filtram o dia do estoque; só há
linhas em dias úteis. Uma faixa sem dia de estoque (fim de semana, data futura) levanta
`RuntimeError`, porque a fonte redireciona para uma página de erro; `dt_end` anterior a
`dt_start` levanta `ValueError`. Uma exportação cortada no meio de uma linha, fora do contrato,
com célula malformada ou com dia fora da faixa levanta `ValueError` e sai do cache. Um corte
exatamente na fronteira de uma linha não é visível no conteúdo: quem o recusa é a checagem de
`Content-Length` do download (`OSError`, nada é gravado no cache; os dois endpoints enviam `Content-Length`, medido em 23/12/2026, e um `fn_download` injetado que não o confira fica sem essa garantia).

```python
from datetime import date

from opendata_debenturescombr import read_stock_by_period

df_estoque = read_stock_by_period(dt_start=date(2026, 12, 1), dt_end=date(2026, 12, 21))
```

### `read_stock_by_asset(str_asset, *, dt_start, dt_end, dt_reference=None, path_cache_dir=None, bool_use_cache=True, fn_download=download_file) -> pd.DataFrame`

Estoque diário de um ativo (a fonte serve um ativo por chamada; o código vem de
`CODIGO_DO_ATIVO` em `read_characteristics`). Colunas `ATIVO` e `SITUACAO` (do preâmbulo),
`DATA` e, para `MERCADO`, `TESOURARIA` e `TOTAL`, `QUANTIDADE` e `VOLUME_R_MIL` como `Decimal`
(`MERCADO_QUANTIDADE`, `MERCADO_VOLUME_R_MIL`, ...), seguidas das colunas de proveniência. Os
volumes estão em R$ mil. A fonte lê o código sem diferenciar maiúsculas e responde em
maiúsculas, então `eprr11` e `EPRR11` compartilham o mesmo cache. O código é uma ou mais
palavras alfanuméricas separadas por espaço único (o registro tem `SNB 11`; varredura de
23/12/2026 sobre os registros público e privado). Um preâmbulo que nomeie outro ativo levanta
`ValueError` e a exportação sai do cache, assim como uma exportação cortada no meio de uma
linha, fora do contrato, com célula malformada ou com dia fora da faixa; o corte exatamente em
fronteira de linha é recusado pela checagem de `Content-Length` (`OSError`). Para um ativo desconhecido, ou uma
faixa sem dia de estoque do ativo, a fonte responde com corpo vazio e a leitura levanta
`OSError`.

---

## Módulo: `register_exits`

Lê as duas exportações do SND sobre ativos que saíram do registro: vencimentos antecipados e
registros excluídos. Intervalo sem resultado devolve um quadro vazio (com as colunas), não erro.

### `read_early_maturities(*, dt_start, dt_end, bool_include_excluded=True, dt_reference=None, path_cache_dir=None, bool_use_cache=True, fn_download=None) -> pd.DataFrame`

Lê "Vencimentos Antecipados". A fonte só responde dentro de uma sessão preparada por um POST em
`vencimentosantecipados_r.asp` com as mesmas datas (`dd/mm/aaaa`); o leitor faz os dois passos com
o mesmo cookie e recusa qualquer redirecionamento (`OSError`; `download_file` levanta `RuntimeError` nesse caso). Colunas: `DATA_DA_DECLARACOES` e `DATA_EMISSAO` como `date`, `VOLUME_EMITIDO` e
`ESTOQUE_EM_R` como `Decimal`, `ATIVO`, `EMISSOR` e `UNIDADE_MONETARIA` como texto, seguidas das
colunas de proveniência. A linha final `Total` da fonte é descartada. O filtro `dt_start`/`dt_end`
incide sobre a data da declaração (não a de emissão); `dt_end` anterior a `dt_start` levanta
`ValueError` antes de qualquer download, assim como `datetime` misturado com `date`. Uma exportação
sem a linha final `Total` (download cortado numa fronteira de linha) ou com linha de largura diferente
do cabeçalho levanta `ValueError` e é removida do cache; as aspas não são interpretadas. Intervalo com datas futuras é rejeitado pela fonte (HTTP
500, `OSError`); intervalo passado sem resultado devolve o quadro vazio, com as colunas tipadas.

```python
from datetime import date

from opendata_debenturescombr import read_early_maturities

df_antecipados = read_early_maturities(dt_start=date(2000, 1, 1), dt_end=date(2026, 12, 21))
```

### `read_excluded_registrations(*, dt_start, dt_end, dt_reference=None, path_cache_dir=None, bool_use_cache=True, fn_download=download_file) -> pd.DataFrame`

Lê "Registros Excluídos". A fonte filtra por mês (`MM/AAAA`), então apenas mês e ano das datas
valem. Colunas: `DATA_DE_SAIDA` como `date`, `ATIVO`, `EMISSOR` e `MOTIVO` como texto (`MOTIVO` vem
em branco na maioria das linhas), seguidas das colunas de proveniência. O filtro incide sobre o mês
da data de saída; mês final anterior ao inicial, `datetime` misturado com `date` ou linha de
largura diferente do cabeçalho levantam `ValueError`, e a fonte rejeita meses futuros. Esta exportação não tem linha final, mas toda faixa medida ao vivo em 24/12/2026 (e o aviso de faixa vazia) termina em CRLF; um corpo sem esse CRLF final levanta `ValueError` e a exportação é removida do cache. Um corte exatamente após um CRLF só é detectado pelo
`Content-Length` (ou pelo `http.client`, em transferência em blocos), e não é se a fonte não enviar nenhum dos dois. Células com espaço não separável (`0xA0`) não ocorrem na fonte (0 em 4490 linhas) e não são tratadas. Linha só de tabulações levanta `ValueError`, e o erro de
largura informa a primeira linha divergente e a largura do cabeçalho. Falha de
transporte, status 5xx ou download menor que o `Content-Length` levantam `OSError`; status abaixo
de 500 (4xx) levanta `RuntimeError`.

### `URL_EARLY_MATURITIES` e `URL_EXCLUDED_REGISTRATIONS`

As URLs das exportações, gravadas na coluna `url` de cada linha.

---

## Módulo: `conversions_swaps`

Lê a exportação "Conversões / Permutas" do SND de <https://www.debentures.com.br>.

### `read_conversions_swaps(*, dt_reference=None, path_cache_dir=None, bool_use_cache=True, fn_download=download_file) -> pd.DataFrame`

Baixa a exportação do dia (com cache diário), descarta o preâmbulo e a legenda `NOTAS:`, valida
as 7 colunas da fonte e devolve uma linha por linha da fonte (a exportação lista só debêntures conversíveis ou permutáveis; a de 2026-12-21 trazia seis linhas, todas de um emissor): `CODIGO_DO_ATIVO`, `NOME_DA_EMPRESA`,
`INICIO` e `FIM` (`date`), `CLASSE`, `PARIDADE` e `SITUACAO`, seguidas das colunas de
proveniência `url`, `updated_at`, `source_key`, `package_version`, `ingestion_run_id` e `content_hash`. `FIM` fica vazio quando a fonte diz `Indeterminada` (ou
`Indeterminado`, em qualquer caixa), e qualquer célula com `-` fica vazia (na exportação real,
`CLASSE`). As células são separadas só por tabulação (aspas são texto literal). Cabeçalho com
coluna extra, linha de largura errada (inclusive mais larga que o cabeçalho), linha sem
`CODIGO_DO_ATIVO` ou data malformada levantam `ValueError`, e coluna obrigatória ausente levanta
`ContractError`; ambos removem o arquivo do cache. Espaços depois da última coluna são
preenchimento, não dado; uma linha só de espaços entre os dados e `NOTAS:` falha de propósito (a fonte
nunca emite essa linha), e um código com aspas também. A checagem de largura roda depois da leitura do pandas, para que coluna ausente continue
`ContractError`.

```python
from opendata_debenturescombr import read_conversions_swaps

df_conversoes = read_conversions_swaps()
```

### `URL_CONVERSIONS_SWAPS`

A URL da exportação lida por `read_conversions_swaps`, gravada na coluna `url` de cada linha.

---

## Módulo: `register_history`

Lê os recortes de histórico por ativo do SND: inadimplências, repactuações e o diário.
Inadimplências e repactuações existem só como tabelas HTML (a exportação `_e.asp` responde 404);
o diário é uma exportação de texto, um ativo por chamada. Uma resposta "Não existe resposta"
(ou um corpo vazio, o caso da maioria dos ativos no diário) vira um quadro vazio.

### `read_defaults(*, dt_start, dt_end, str_asset_code="", bool_include_excluded=True, dt_reference=None, path_cache_dir=None, bool_use_cache=True, fn_download=download_file) -> pd.DataFrame`

Lê o histórico de inadimplências (`Inadimplências`) de um intervalo. A página lista uma data e,
abaixo, cada ativo inadimplente nela; a data é repetida em cada linha. Colunas: `INFERIDO_DATA`
(`date`; a fonte não rotula a coluna), `ATIVO` (`EMISSOR - CÓDIGO`), `MOTIVO` e
`INFERIDO_CODIGO_DO_ATIVO`, seguidas de `url`, `updated_at`, `source_key`, `package_version`, `ingestion_run_id` e `content_hash`. A maior parte do histórico está em
ativos já excluídos, por isso `bool_include_excluded` vale `True` por padrão.
O filtro de data atua sobre a data da linha de inadimplência (medido ao vivo, 2026-12-23); o código do ativo é comparado sem distinguir maiúsculas, e `dt_end` anterior a `dt_start` levanta `ValueError` antes de qualquer download (a fonte o responderia como "sem resultado"). Uma data fora do intervalo pedido, uma célula `ATIVO` que não seja `EMISSOR - CÓDIGO`, uma linha aberta antes de a anterior fechar e uma página sem linhas e sem o aviso "Não existe resposta" no texto visível levantam `ValueError` e a página em cache é descartada; as páginas HTML são lidas como latin-1.

```python
from datetime import date

from opendata_debenturescombr import read_defaults

df_inadimplencias = read_defaults(dt_start=date(2000, 1, 1), dt_end=date(2026, 12, 21))
```

### `read_renegotiations(*, dt_start, dt_end, str_asset_code="", dt_reference=None, path_cache_dir=None, bool_use_cache=True, fn_download=download_file) -> pd.DataFrame`

Lê o histórico de repactuações (`Repactuações`) de um intervalo. Colunas: `DATA_DE_REPACTUACAO`
(`date`), `ATIVO`, `DELIBERACAO` (texto como `RCA - 13/01/2000`) e `INFERIDO_CODIGO_DO_ATIVO`,
seguidas de `url`, `updated_at`, `source_key`, `package_version`, `ingestion_run_id` e `content_hash`.

Limite conhecido: a página aceita um filtro `evento` (`AGD`/`AGE`/`RCA`), mas nenhuma combinação
que funcione foi encontrada (com ativo vazio não retorna linhas, e sem intervalo de datas a
página recusa a consulta). O filtro não é exposto; filtre `DELIBERACAO` no resultado.

Uma página HTML com o corpo em branco (`read_defaults` e `read_renegotiations`) levanta `ValueError` e não
fica no cache; ela não é a resposta "Não existe resposta", que é o único resultado vazio.

### `read_daily_journal(str_asset_code, *, fn_download=download_file) -> pd.DataFrame`

Lê o diário (`Diário`) de um ativo: uma linha por entrada `Data` / `Texto`, com `ATIVO`, `SERIE`,
`SITUACAO` e `CRITERIO_DE_CALCULO` repetidos, `DATA` (`date`) e `TEXTO` (texto livre), seguidos de
`url`, `updated_at`, `source_key`, `package_version`, `ingestion_run_id` e `content_hash`. Não usa o cache diário, que recusa arquivos vazios.

Limites conhecidos: uma exportação com um segundo bloco `Ativo` levanta `ValueError` (as entradas
seriam rotuladas com o primeiro ativo), e uma linha do texto livre que comece com `Data` ou
`Ativo` seguido de dois-pontos e tabulação é indistinguível de um cabeçalho, então a exportação pode levantar,
e um par `Data`/`Texto` completo dentro do texto livre divide a entrada em duas. Se a primeira metade começa com aspas
e tem um número ímpar delas, e a segunda termina com aspas e também tem um número ímpar, a leitura levanta `ValueError`
(um texto como `"AGD" realizada em 10/05` não dispara a checagem). Se o texto não tem aspas, se as metades têm um número
par de aspas, ou se ele é cortado por dois ou mais pares (as metades não ficam vizinhas), nada o denuncia e a linha a mais é devolvida sem nenhum erro. Nenhuma exportação real com
esse par foi encontrada (869 entradas de 116 ativos, lidas em 2026-12-24), então o comportamento está fixado só por
exportações sintéticas. Duas entradas independentes com aspas soltas que casem com o mesmo padrão também levantam o erro.
Um texto com aspas internas (`"A" e "B"`) mantém as aspas externas, pois não há como separá-las do
conteúdo.

### `URL_DEFAULTS`, `URL_RENEGOTIATIONS`, `URL_DAILY_JOURNAL`

As URLs base lidas por cada função; a coluna `url` traz a consulta completa.

---

## Módulo: `stock_by`

Lê os seis cortes "Estoque por" do SND (Classe, Forma, Garantia, Indexadores, Instrução
Normativa e Tipo) de <https://www.debentures.com.br>.

### `read_stock_by(str_kind, *, dt_start, dt_end, dt_reference=None, path_cache_dir=None, bool_use_cache=True, fn_download=download_file) -> pd.DataFrame`

Consulta `estoquepor_r.asp` sem seleção (`opcao=100`, em R$) para o intervalo e devolve uma linha
por dia de estoque e categoria. `str_kind` é o nome do corte na fonte: `Classe`, `Forma`,
`Garantia`, `Indexadores`, `InstrucaoNormativa` ou `Tipo`. As colunas seguem os rótulos da fonte em
UPPER_SNAKE: `DATA_DO_ESTOQUE` como `date`, `MOEDA`, a coluna do corte (`CLASSE`, `FORMA`,
`GARANTIA_ESPECIE`, `TIPO_DE_REMUNERACAO`, `INSTRUCAO_NORMATIVA` ou `TIPO_DE_CORRECAO`), `MERCADO`,
`TESOURARIA` e `TOTAL` como `Decimal`, seguidas das colunas de proveniência. As linhas
`Total do dia` não entram; dias sem estoque não aparecem e um intervalo sem resposta devolve um
quadro vazio. Os valores são em R$ (`moeda=1`; `moeda=2` daria US$) e cada coluna de valor vem em
reais inteiros com centavos, por exemplo `1.528.174.992.668,07` de mercado em 15/12/2026. Os
parâmetros `opcao` e `op_exc` filtram a **categoria** do corte (medido em 23/12/2026 no corte
`Forma`: `opcao=1` devolve só `Escritural`, `op_exc=True` com `opcao=100` não devolve nada); o
leitor fixa `opcao=100` e `op_exc=False`, isto é, todas as categorias. Um intervalo de um mês
responde; dois e três meses redirecionam (302) para `msgerro=Arithmetic overflow error` (medido em
23/12/2026), e `dt_fim` anterior a `dt_ini` é recusado antes do download. Cada dia deve fechar: ou
vem só com o cabeçalho (sem categoria nem total, como o corte `Tipo` em 15/12/2026) ou tem ao menos
uma categoria e exatamente um `Total do dia`, e as categorias somam esse total (o erro traz a data,
a coluna e as duas somas). Uma linha com número de células diferente de quatro, um bloco `Data do
Estoque` não lido, dias sem o rodapé `TabelaResultado.Rodapé` (página cortada), um
`DATA_DO_ESTOQUE` fora de `[dt_start, dt_end]` ou uma moeda diferente de R$ dão `ValueError` e a
página sai do cache. Uma resposta sem o dia `dt_end` não fica no cache enquanto `dt_end` alcança `dt_reference`,
pois o dia pode ainda não estar publicado. `datetime` e `pd.Timestamp` viram `date`. A exportação
`estoquepor_re.asp` existe (arquivo separado por tabulação), mas um intervalo vazio
responde 302, que o baixador recusa; por isso o leitor usa a tabela HTML.

```python
from datetime import date

from opendata_debenturescombr import read_stock_by

df_estoque = read_stock_by("Garantia", dt_start=date(2026, 12, 15), dt_end=date(2026, 12, 16))
```

### `URL_STOCK_BY`

A URL de `estoquepor_r.asp`; a coluna `url` de cada linha traz a consulta completa.

---

## Adicionando novos módulos

Coloque os novos módulos em `src/<package_name>/`. Exporte os símbolos públicos em `src/<package_name>/__init__.py` para que quem usa a biblioteca possa fazer:

```python
from <package_name> import my_function
```

Siga a convenção de uma classe por arquivo: funções utilitárias sem estado compartilhado ficam no nível do módulo, e não dentro de uma classe.

---

## Convenções

| Convenção | Regra |
|-----------|-------|
| Type hints | Obrigatórias em todas as funções públicas, inclusive o retorno `-> None` |
| Docstrings | Estilo NumPy; explique o *porquê*, não o *quê* |
| Nomes de variáveis | Com prefixo de tipo (`str_`, `list_`, `cls_`, `dict_`, …) |
| Testes | `unittest`; uma asserção por teste; nome no formato `test_<unit>_<scenario>_<expected>` |
