# ETL do ITBI

```
data/raw/ITBI_TRANSACOES*.xlsx
        │  etapa 1 · src/consolidar.py
        ▼
data/interim/itbi.parquet          todas as linhas, cabeçalho e tipos padronizados
        │  etapa 2 · src/pipeline.py (texto, coordenadas, bairros)
        ▼                          ◄── data/aux/ (caches do IPP, src/ipp.py)
data/processed/itbi.parquet        endereço normalizado + lat/lon + bairro/RA/zona
```

```bash
python -m src.pipeline                      # as duas etapas (~1 min)
python -m src.pipeline --etapa consolidar   # só a etapa 1
python -m src.pipeline --etapa enriquecer   # só a etapa 2 (~5 s)
python -m src.pipeline --rebaixar           # renova os caches do IPP (~3 min)
```

Cada etapa imprime um resumo de qualidade. Os números abaixo são da execução de
30/10/2026 (arquivos até 09/2026).

## Etapa 1 — consolidação (`src/consolidar.py`)

Lê todos os `data/raw/ITBI_TRANSACOES*.xlsx` como texto e:

1. **Padroniza o cabeçalho** (minúsculas, `_`, unidade no fim). Os arquivos
   divergem em quatro colunas:

   | Origem 2011–2024 | Origem 2025+ | Padronizado |
   |---|---|---|
   | `nm_bairro_norm` | `bairro` | `bairro` |
   | `DESCRICAO` | `descricao` | `utilizacao` |
   | `valor_transacoes` | `vl_declarado` | `valor_declarado_brl` |
   | `CD_BAIRRO`, `id_utilizacao`, `COMPLEMENTO`, `ds_imovel_tipologia` | idem | `cod_bairro_itbi`, `cod_utilizacao`, `complemento`, `tipologia` |
   | `parte_transferida`, `area`, `valor_m2` | idem | `parte_transferida_pct`, `area_m2`, `valor_m2_brl` |

   `ano_texto`/`mes_texto` repetem `ano`/`mes` e são descartadas. Um arquivo
   novo com cabeçalho diferente falha com a lista de colunas ausentes: basta
   acrescentar o nome em `COLUNAS`.
2. **Decodifica os escapes do Excel** (`Rua_x0020_Nova` → `Rua Nova`,
   `_x0033_32` → `332`).
3. **Força os tipos**: `ano` Int16, `mes` Int8, `numero` Int64, valores e
   áreas float64, demais colunas texto. Códigos ficam como texto para manter
   zeros à esquerda; `cl` recebe 6 dígitos (`87049` → `087049`), o formato do
   CadLog. O arquivo de 2025 grava `parte_transferida` com vírgula decimal
   (`100,00`), tratada aqui.
4. **Valida** (os casos TC01–TC06 do antigo `basic_etl.ipynb`): número de linhas
   preservado, colunas esperadas, linhas totalmente nulas, valores que não
   converteram para número e nulos/zeros em `ano`, `mes`, `valor_declarado_brl`
   e `area_m2`.

Resultado: **616.638 linhas, 19 colunas**, sem perda na conversão; 139 linhas
sem área. Nenhuma linha é descartada nesta etapa.

## Etapa 2 — enriquecimento (`src/pipeline.py`)

### Limpeza

Descarta área ausente ou ≤ 1 m² (regra do notebook): **189 linhas**. Restam
**616.449**. Não há deduplicação: cada linha é uma transação.

### Endereço (`src/texto.py`)

O ITBI traz `cl`, o **código de logradouro do CadLog** da Prefeitura. Ele casa
com o cadastro em 97,5% das linhas e cada `cl` tem um único nome oficial, então:

- `logradouro` = nome oficial do CadLog para o `cl`, normalizado;
- sem `cl` conhecido (2,5%), o próprio nome do ITBI, normalizado.

A normalização (`normaliza_logradouro`) deixa caixa alta e sem acentos, remove
apêndices entre parênteses (às vezes truncados: `(DRAMATUR`), expande o tipo
(`AVN`, `ETR`, `PRC`, `TRV`, `LRG`… em `TIPOS`) e os títulos (`ALM`/`ALMTE` →
`ALMIRANTE`, `GAL` → `GENERAL`, `DR` → `DOUTOR`… em `TITULOS`) e desfaz a
inversão do arquivo de 2025 (`RUA DE BARAO MESQUITA` → `RUA BARAO DE MESQUITA`;
`AVN DE N S COPACABANA` → `AVENIDA NOSSA SENHORA DE COPACABANA`).

Os dicionários foram levantados comparando, para o mesmo `cl`, o nome do ITBI
com o do CadLog. Os arquivos 2011–2024 já usam o nome oficial (100% iguais); o
de 2025 abrevia, e o dicionário eleva a igualdade de 53% para 92%. O resto são
grafias (`LUIZ/LUIS`, `SOUZA/SOUSA`), preposições omitidas e códigos de
loteamento, que o nome oficial via `cl` resolve. Para incluir uma abreviação,
acrescente-a em `TIPOS` (só o primeiro token) ou `TITULOS` (qualquer posição).

`complemento` e `bairro_declarado` recebem a normalização simples (caixa alta,
sem acentos e sem pontuação).

### Coordenadas (`src/coordenadas.py`)

Junção exata por `(cl, numero)` contra as tabelas do CadLog, em cascata:

| `fonte_coord` | Regra | Linhas |
|---|---|---:|
| `porta` | número de porta registrado | 68,8% |
| `porta_proxima` | porta mais próxima do mesmo lado da rua, até max(8, 2% do número) | 7,2% |
| `trecho` | ponto médio do trecho cuja faixa de numeração contém o número | 2,4% |
| `logradouro` | centro do logradouro se ele couber em ~2 km de diagonal (também para `numero = 0`) | 17,1% |
| `centroide_bairro` | centro do bairro padronizado | 4,6% |
| *(nulo)* | sem `cl` e sem bairro | 15 linhas |

Ruas longas (Avenida Brasil, Estrada dos Bandeirantes…) não usam o centro do
logradouro, que cairia longe do imóvel; vão para o centroide do bairro.

### Bairro, RA e zona (`src/bairros.py`)

Referência: os **165 bairros da malha do Censo 2022** (IPP), cada um com sua
Região Administrativa e Área de Planejamento. São duas colunas de bairro:

- `bairro`: o bairro **declarado** no ITBI, na grafia oficial (a
  classificação vigente na época da transação);
- `bairro_novo`: o bairro **atual** onde o imóvel está, que prevalece para
  RA, AP e zona.

1. **De-para pelo nome** (`bairro`): `bairro_declarado` normalizado contra o
   nome oficial normalizado. Só três grafias divergem, tratadas em `ALIASES`
   (`BRAZ DE PINA`, `OSWALDO CRUZ`, `IMPERIAL DE SAO CRISTOVAO`).
   `FREGUESIA (ILHA)` e `FREGUESIA (JACAREPAGUA)` casam pela normalização.
   → 99,97% das linhas (`origem_bairro = nome`). Sem de-para (bairro vazio ou
   desconhecido), vale o ponto-em-polígono da coordenada → 162 linhas
   (`coordenada`); 15 linhas ficam sem bairro (`sem_referencia`).
2. **Bairro atual** (`bairro_novo`): ponto-em-polígono da coordenada sempre que
   ela vem do endereço (`porta`, `porta_proxima`, `trecho` ou `logradouro`).
   Assim, uma transação declarada em Jacarepaguá cujo imóvel hoje fica em
   Barra Olímpica passa a Barra Olímpica. Sem posição própria (coordenada
   ausente ou `centroide_bairro`), `bairro_novo = bairro`.
3. **RA, AP e zona** saem do `bairro_novo`. A zona segue a AP, exceto as RAs
   Tijuca (VIII) e Vila Isabel (IX), oficialmente AP2 mas atrás do maciço da
   Tijuca, contíguas à Zona Norte (decisão herdada do `zona_geografica` do
   repositório anterior).

A malha é usada **sem simplificação**: as divisas de bairro costumam seguir o
eixo das ruas, e simplificá-la em ~5 m trocava o bairro de 0,22% das portas.

**Validação do `bairro_novo`.** Para as coordenadas de rua, o bairro pela
posição foi comparado ao bairro que o próprio CadLog atribui ao trecho casado
(atributo oficial, independente da malha): concordam em 99,4% no nível
`trecho` e em 99,3% no nível `logradouro` (ruas de um só bairro).

| Zona | AP | Regiões Administrativas | Bairros |
|---|---|---|---:|
| Zona Central | AP1 | Centro, Paquetá, Portuária, Rio Comprido, Santa Teresa, São Cristóvão | 16 |
| Zona Sul | AP2 | Botafogo, Copacabana, Lagoa, Rocinha | 18 |
| Zona Norte | AP2, AP3 | Tijuca, Vila Isabel, Anchieta, Complexo da Maré, Complexo do Alemão, Ilha do Governador, Inhaúma, Irajá, Jacarezinho, Madureira, Méier, Pavuna, Penha, Ramos, Vigário Geral | 87 |
| Zona Sudoeste | AP4 | Barra da Tijuca, Cidade de Deus, Jacarepaguá | 20 |
| Zona Oeste | AP5 | Bangu, Campo Grande, Guaratiba, Realengo, Santa Cruz | 24 |

AP4 = Zona Sudoeste segundo a Lei Complementar 286/2025. Para usar a zona
oficial pura, troque `zona` por `area_planejamento` (ou esvazie `ZONA_POR_RA`).
Distribuição das linhas pelo `bairro_novo`: Sudoeste 35,8%, Norte 30,0%,
Sul 17,6%, Oeste 9,4%, Central 7,2%.

**Atualização** (impressa no fim da etapa): `bairro_novo` difere do declarado
em **65.734 linhas (10,7%)**, mas a zona muda em só 1.385 (0,2%), porque quase
todas as mudanças ficam dentro da mesma zona:

| Declarado (`bairro`) | Atual (`bairro_novo`) | Linhas |
|---|---|---:|
| Jacarepaguá | Barra Olímpica | 21.676 |
| Camorim | Barra Olímpica | 4.334 |
| Barra da Tijuca | Barra Olímpica | 2.688 |
| Centro | Lapa | 2.287 |
| Recreio dos Bandeirantes | Vargem Grande | 1.941 |
| Pechincha | Freguesia (Jacarepaguá) | 1.314 |
| Barra da Tijuca | Recreio dos Bandeirantes | 1.243 |
| Irajá | Colégio | 1.093 |

São bairros criados depois da transação (Barra Olímpica, Lapa, Jabour,
Gardênia Azul) e redesenhos de divisa; parte pode ser porta na divisa. A cor
"Atualização do bairro" do app mostra onde estão.

### Esquema de `data/processed/itbi.parquet`

| Coluna | Descrição |
|---|---|
| `ano`, `mes` | mês de referência da transação |
| `cl`, `logradouro`, `numero`, `complemento` | endereço normalizado |
| `bairro` | bairro declarado, na grafia oficial (Censo 2022) |
| `bairro_novo`, `cod_bairro` | bairro atual pela posição do imóvel e seu código IPP |
| `regiao_administrativa`, `area_planejamento`, `zona` | RA, AP (`AP1`…`AP5`) e zona do `bairro_novo` |
| `lat`, `lon`, `fonte_coord` | WGS84 e nível de precisão (tabela acima) |
| `origem_bairro` | `nome`, `coordenada` ou `sem_referencia` |
| `bairro_declarado` | bairro informado no ITBI, normalizado |
| `cod_bairro_itbi`, `regiao_fiscal`, `trecho` | códigos fiscais originais |
| `cod_tipologia`, `tipologia`, `cod_utilizacao`, `utilizacao` | tipo de imóvel e uso |
| `parte_transferida_pct`, `valor_declarado_brl`, `area_m2`, `valor_m2_brl` | valores nominais, sem correção monetária |
| `arquivo_origem` | planilha de onde veio a linha |

O nome original do logradouro fica em `data/interim/itbi.parquet`.

## Caches do IPP (`src/ipp.py`, em `data/aux/`)

Baixados na primeira execução da etapa 2, já em WGS84 (`outSR=4326`), com
paginação ordenada por `objectid` (sem perder as últimas páginas):

| Arquivo | Fonte | Conteúdo |
|---|---|---|
| `cadlog_portas.parquet` | [CadLog/Numero_de_porta](https://pgeo3.rio.rj.gov.br/arcgis/rest/services/CadLog/Numero_de_porta/MapServer/0) | 785.838 portas: `cl`, `numero`, `lon`, `lat` |
| `cadlog_trechos.parquet` | [CadLog/Trechos_Logradouros](https://pgeo3.rio.rj.gov.br/arcgis/rest/services/CadLog/Trechos_Logradouros/MapServer/0) | 132.065 trechos: `cl`, `nome`, faixas par/ímpar, ponto médio |
| `bairros.geojson` | [Limites administrativos Censo 2022, camada 2](https://pgeo3.rio.rj.gov.br/arcgis/rest/services/Censo/Limites_administrativos_Censo_2022/MapServer/2) | 165 polígonos completos (99 mil vértices, 2,6 MB) com RA e AP |

## O que mudou em relação ao `house_mkt`

- A junção por `cl` substitui o casamento aproximado por nome de rua
  (`conversao_enderecos.py`) e a geocodificação externa por endereço
  (`geocode_bairros.py`, com limite de chamadas e cache JSONL).
- As camadas são pedidas em WGS84 ao servidor: sem conversão UTM → WGS84 local.
- Uma única malha GeoJSON substitui `bairros_oficiais.csv`, `bairros_regiao.csv`
  e os CSVs de centroides.
- Mesmo resultado de zonas (Sudoeste 35,8%, Norte 30,0%, Sul 17,6%) e mais
  coordenadas em porta exata (68,8% contra 63,8%), em ~600 linhas de código
  contra ~2.400.
- Ficaram no `house_mkt`, fora do escopo deste repositório: coletores de
  anúncios (`scraper*.py`), índices financeiros (`indices_financeiros.py`),
  o explorador PyDeck/Canvas (`app.py`, `app_mapa.py`) e os notebooks.
