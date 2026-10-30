# house_market_rio

Análise do mercado imobiliário do Rio de Janeiro a partir das transações de
ITBI publicadas pela Prefeitura (07/2011 em diante). O ETL unifica as planilhas
em uma base única, normaliza os endereços, obtém coordenadas e padroniza bairro,
Região Administrativa e zona; um app Streamlit com kepler.gl permite conferir o
resultado no mapa.

## Estrutura

```
data/
  raw/          planilhas ITBI_TRANSACOES*.xlsx da Prefeitura (entrada)
  interim/      itbi.parquet — transações unificadas, cabeçalho e tipos padronizados
  processed/    itbi.parquet — endereço normalizado, lat/lon, bairro/RA/zona
  aux/          caches das camadas oficiais do IPP (CadLog e bairros)
docs/
  etl.md        etapas, regras, cobertura e esquema de saída
  app.md        uso e limites do app kepler.gl
src/
  config.py     caminhos e URLs
  consolidar.py etapa 1: raw -> interim
  texto.py      decodificação e normalização de texto/abreviações
  ipp.py        download e cache das camadas do IPP
  coordenadas.py  (cl, número) -> lat/lon
  bairros.py    bairro oficial, RA e zona; ponto-em-polígono
  pipeline.py   orquestra as etapas (CLI)
  kepler.py, kepler.html  mapa kepler.gl do app
app.py          app Streamlit
tests/          testes offline (unittest)
*.ipynb         notebooks de exploração herdados do house_mkt
Makefile        atalhos: venv, test, pipeline, app
pyproject.toml  dependências (Poetry); poetry.lock trava as versões exatas
poetry.toml     ambiente virtual em .venv, dentro do projeto
```

## Dados

`data/` não é versionado no git. Num clone novo, coloque as planilhas
`ITBI_TRANSACOES*.xlsx` da Prefeitura em `data/raw/`; o restante (`interim/`,
`processed/` e os caches do IPP em `aux/`) é gerado pelo pipeline. O
versionamento das bases ficará a cargo do DVC, a ser configurado.

## Como executar

Pré-requisitos: Python 3.12 a 3.14 e [Poetry](https://python-poetry.org/) 2.x
(instale uma vez com `pipx install poetry` ou `uv tool install poetry`).

```bash
make venv
```

O `make venv` (ou `poetry sync`) cria `.venv/` e instala exatamente as versões
do `poetry.lock`, removendo pacotes que não estejam nele, então qualquer clone
tem o mesmo ambiente. Também instala:

- o grupo `dev` (exploração): `ipykernel` para os notebooks e `watchdog` para o
  Streamlit recarregar ao editar `src/`;
- o próprio projeto em modo editável, de modo que `from src import config`
  funciona em qualquer pasta e as mudanças em `src/` valem sem reinstalar.

| Comando | Faz |
|---|---|
| `make test` | testes offline (`python -m unittest discover -s tests -t .`) |
| `make pipeline` | ETL completo (`python -m src.pipeline`) |
| `make app` | app Streamlit + kepler.gl (`streamlit run app.py`) |

Qualquer outro comando roda no ambiente com `poetry run …` (por exemplo,
`poetry run python -m src.pipeline --etapa enriquecer`), ou ative-o com
`source .venv/bin/activate`. Nos notebooks, escolha o kernel do `.venv`: o
VS Code o encontra sozinho.

Para mudar dependências, use o Poetry e versione `pyproject.toml` e
`poetry.lock` juntos:

```bash
poetry add <pacote>              # pipeline/app
poetry add --group dev <pacote>  # só exploração
poetry update <pacote>           # atualiza dentro das faixas do pyproject.toml
```

A primeira execução do pipeline baixa os caches do IPP (~3 min, uma vez). As
seguintes rodam em ~1 min (leitura das planilhas) ou ~5 s com
`--etapa enriquecer`.

## Resultado em uma olhada

| | |
|---|---|
| Transações | 616.638 lidas, 616.449 após limpeza (área ausente ou ≤ 1 m²) |
| Logradouro | nome oficial do CadLog via código `cl` em 97,5% das linhas; abreviações expandidas no restante |
| Coordenadas | 99,99% das linhas; 68,8% na porta exata, 95,4% no nível da rua ou melhor |
| Bairro | declarado: 99,97% por de-para do nome; atual (`bairro_novo`): pela posição do imóvel, difere do declarado em 10,7% das linhas (ex.: Jacarepaguá → Barra Olímpica) |
| Zona | pela RA do bairro atual: Sudoeste 35,8%, Norte 30,0%, Sul 17,6%, Oeste 9,4%, Central 7,2% |

Detalhes, regras e decisões em [docs/etl.md](docs/etl.md); o app em
[docs/app.md](docs/app.md).

## Fontes

- Transações ITBI: Secretaria Municipal de Fazenda do Rio de Janeiro.
- Cadastro de Logradouros (CadLog), números de porta e malha de bairros do
  Censo 2022: servidor geográfico do IPP, <https://pgeo3.rio.rj.gov.br/arcgis/rest/services>.
- Zonas: Plano Diretor (LC 270/2024) e LC 286/2025, que cria a Zona Sudoeste (AP4).
