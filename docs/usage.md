# **Uso**

Exemplos de instalação e de uso desta biblioteca.

> **Veja também:** [Referência da API](api/index.md)

---

## Instalação

```bash
pip install <package-name>
```

Ou com Poetry:

```bash
poetry add <package-name>
```

Com um extra opcional, mantenha os extras idênticos nos dois lados:

```bash
pip install "<package-name>[<extra>]"
poetry add "<package-name>[<extra>]"
```

Toda linha de `pip install` tem um equivalente em Poetry.

---

## Uso básico

```python
from opendata_debenturescombr import read_characteristics

df_characteristics = read_characteristics()
```

---

## Executando os testes

```bash
poe unit_tests         # somente testes unitários
poe integration_tests  # somente testes de integração
poe test_cov           # testes unitários + relatório de cobertura + badge
```

---

## Lint e formatação

```bash
poe lint          # ruff check + ruff format + codespell + pydocstyle
```

---

## Publicação no PyPI

Dois workflows do GitHub Actions cuidam dos lançamentos (presentes quando o repositório tem um remoto no GitHub):

- **`release-test-pypi.yaml`** — publica primeiro no [Test PyPI](https://test.pypi.org).
- **`release-pypi.yaml`** — publica no [PyPI](https://pypi.org) e cria uma release no GitHub.

Dispare qualquer um pela aba **Actions** (`workflow_dispatch`) informando a versão a lançar.
Ambos exigem que a nova versão seja maior que a última já publicada, constroem o pacote com
Poetry e publicam por OIDC (trusted publishing), então nenhum segredo de token é necessário.

Configure uma única vez, em cada índice (pypi.org e test.pypi.org), um pending publisher:

- PyPI: workflow `release-pypi.yaml`, environment `release-pypi`.
- Test PyPI: workflow `release-test-pypi.yaml`, environment `release-test-pypi`.

Depois que a primeira execução de `release-pypi.yaml` criar a branch `gh-pages`, rode
`poe enable_pages` uma vez para publicar a documentação.

## Registros de participantes do SND

`read_agentes_fiduciarios`, `read_bancos_mandatarios`, `read_coordenadores` e
`read_instituicoes_depositarias` leem os quatro registros de participantes
(`consultaadados/participantes/*_e.asp`). Cada arquivo é uma sequência de blocos (nome do
participante, linha `Contato:… Telefone:…`, ativos atendidos), não uma tabela; o leitor devolve
uma linha por par participante-ativo, com cache diário e proveniência.

```python
from opendata_debenturescombr import read_agentes_fiduciarios

df_agentes = read_agentes_fiduciarios()
```

Colunas: `CONTATO` e `TELEFONE` (rótulos da linha de contato), `EMISSORES`, `ATIVOS` e `SITUACAO`
(rótulos do cabeçalho dos ativos) e `INFERIDO_PARTICIPANTE`, a linha de nome que o arquivo não
rotula (ela precede a linha de contato de todos os blocos). Os valores seguem a fonte (`N/D`, `-`
e `.` incluídos). O arquivo de instituições depositárias abre com ativos anteriores a qualquer
bloco: esses ficam com `INFERIDO_PARTICIPANTE` vazio. Em coordenadores, o `;` que envolve cada
célula é removido.
