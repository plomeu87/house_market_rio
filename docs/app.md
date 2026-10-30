# Atlas ITBI — conferência visual com kepler.gl

```bash
streamlit run app.py
```

Lê `data/processed/itbi.parquet` (gere com `python -m src.pipeline`) e a malha
`data/aux/bairros.geojson`. O cache do app é invalidado quando os arquivos mudam.

## Uso

**Filtros** (barra lateral, combinados):

- Zona → Bairro → Logradouro → Número, em cascata: cada escolha restringe as
  opções seguintes e limpa as posteriores. Bairro é o `bairro_novo` (atual,
  pela posição do imóvel) e zona é a dele.
- Período: dois meses extremos, inclusos.
- Utilização (residencial, comercial, territorial…).
- **Limpar filtros** restaura a base inteira.

**Colorir por**:

| Opção | Para que serve |
|---|---|
| Valor por m² / valor declarado | Preço relativo: a cor é a posição na distribuição do recorte (azul = menor, vermelho = maior), recalculada a cada filtro; a legenda mostra os quantis em R$ |
| Zona | Conferir a padronização por RA, inclusive a Grande Tijuca na Zona Norte; com os limites ligados, cada bairro é preenchido com a cor da sua zona a 15% de opacidade (`OPACIDADE_ZONA` em `src/kepler.py`) |
| Fonte da coordenada | Precisão do ponto, de `porta` (verde) a `centroide_bairro` (vermelho); centroides aparecem como pilhas no centro do bairro |
| Origem do bairro | Linhas cujo bairro declarado veio da coordenada ou ficou sem referência |
| Atualização do bairro | `atualizado` onde `bairro_novo` difere do declarado (ex.: Jacarepaguá → Barra Olímpica), `mantido` no restante |

**Limites dos bairros** sobrepõe a malha do Censo 2022 (passe o mouse para ver
bairro, RA e zona). Com a cor por zona, o preenchimento dos bairros e a cor
dos pontos usam a mesma paleta: um ponto de cor diferente do bairro onde está
salta à vista. O raio padrão dos pontos é 10 px (ajustável de 1 a 20).

Os indicadores (transações, medianas de valor e de valor/m²) usam o recorte
inteiro; a linha abaixo do mapa resume a precisão das coordenadas do recorte.
A tabela no fim mostra até 1.000 transações.

## Limites

- **Até 80.000 pontos** por vez, por amostra reproduzível (`random_state=42`).
  A escala de cores é calculada antes da amostragem.
- **WebGL 2 é obrigatório** (kepler.gl usa deck.gl/MapLibre). Sem ele o mapa
  mostra uma mensagem explicando.
- **Precisa de internet**: kepler.gl, React e Redux vêm do unpkg (versões
  fixas: kepler.gl 3.1.10, React 18.3.1, Redux 4.2.1, React Redux 8.1.2,
  styled-components 6.1.8, MapLibre CSS 3.6.2) e os mapas base do OpenFreeMap
  (Muted Light/Dark) e do OpenStreetMap. Os dados das transações não saem da
  máquina: vão embutidos no iframe local.
- Valores nominais, sem correção monetária. Cada ponto é uma transação;
  transações no mesmo endereço se sobrepõem.

## Como funciona

`app.py` filtra e agrega no Streamlit; `src/kepler.py` monta o payload
(datasets + config do kepler.gl) e o injeta em `src/kepler.html`, exibido com
`st.iframe`. A integração é unidirecional: mexer no mapa (zoom, mapa base) não
volta ao Python, e cada mudança de filtro recria o mapa.

Detalhes que já custaram depuração:

- O enquadramento é calculado **dentro do iframe** (que conhece a própria
  largura) a partir dos quantis 0,5%–99,5% dos pontos, e entra no estado
  inicial do reducer — o `mapState` do config é descartado quando o componente
  monta.
- O kepler.gl associa as cores categóricas ao domínio **em ordem alfabética**
  e ignora `colorMap`; por isso `kepler.py` envia as cores já ordenadas.
- Endereços entram no HTML só como JSON com `<` escapado, nunca como marcação.
