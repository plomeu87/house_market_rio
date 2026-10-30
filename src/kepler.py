"""kepler.gl incorporado no Streamlit (iframe + UMD via CDN), sem pacote Python extra.

O payload leva só os pontos já filtrados/amostrados e, opcionalmente, a malha
de bairros; filtros e indicadores ficam no Streamlit (app.py).
"""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from src import config
from src.texto import normaliza

TEMPLATE = config.ROOT / "src" / "kepler.html"
# Rampa red_blue do SHAP (azul = menor, vermelho = maior), amostrada em 21 cores.
# Fonte: https://github.com/shap/shap/blob/master/shap/plots/colors/_colors.py
RAMPA = ("#008bfb", "#0084f9", "#007cf5", "#0074f0", "#236cea", "#4b63e3", "#6359da",
         "#754fd1", "#8443c6", "#9135ba", "#9b23ad", "#ab15a7", "#bb00a0", "#c80098",
         "#d5008f", "#e00086", "#e9007c", "#f20072", "#f90067", "#fe005c", "#ff0051")
# Cores fixas por categoria; fonte_coord vai de verde (porta) a vermelho (centroide).
CATEGORIAS = {
    "zona": {"Zona Central": "#e69f00", "Zona Norte": "#009e73", "Zona Oeste": "#d55e00",
             "Zona Sudoeste": "#cc79a7", "Zona Sul": "#56b4e9"},
    "fonte_coord": {"porta": "#1a9850", "porta_proxima": "#91cf60", "trecho": "#d9ef8b",
                    "logradouro": "#fc8d59", "centroide_bairro": "#d73027"},
    "origem_bairro": {"nome": "#4575b4", "coordenada": "#fdae61", "sem_referencia": "#d73027"},
    "atualizacao_bairro": {"atualizado": "#d95f02", "mantido": "#a6bddb"},
}
OPACIDADE_ZONA = 0.15  # preenchimento dos bairros com a cor da zona
TOOLTIP = ["logradouro", "numero", "complemento", "bairro_novo", "bairro", "zona", "valor",
           "valor_m2", "periodo", "fonte_coord"]


def moeda(valor: float) -> str:
    if pd.isna(valor):
        return "Sem valor"
    return "R$ " + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def posicao(valores: pd.Series) -> pd.Series:
    """Posição de 0 a 1 na distribuição (postos médios): extremos não achatam a escala."""
    postos = valores.rank(method="average")
    amplitude = postos.max() - postos.min()
    return (postos - postos.min()) / amplitude if amplitude > 0 else postos.where(postos.isna(), 0.5)


def _campos(df: pd.DataFrame) -> list[dict]:
    tipo = {"f": "real", "i": "integer"}
    return [{"name": c, "type": tipo.get(df[c].dtype.kind, "string"), "format": ""} for c in df]


def _faixa_categorica(nome: str, categorias: dict) -> dict:
    # O kepler associa as cores ao domínio ordinal em ordem alfabética.
    return {"name": nome, "type": "qualitative", "category": "Custom",
            "colors": [categorias[k] for k in sorted(categorias)]}


def _camada_pontos(cor: str, alpha: float, raio: int, categorias: dict | None) -> dict:
    if categorias:
        faixa = _faixa_categorica(cor, categorias)
        canal = {"colorField": {"name": "cor", "type": "string"}, "colorScale": "ordinal"}
    else:
        faixa = {"name": "SHAP red_blue", "type": "sequential", "category": "Custom", "colors": list(RAMPA)}
        canal = {"colorField": {"name": "cor", "type": "real"}, "colorScale": "quantize"}
    return {
        "id": "transacoes", "type": "point",
        "config": {"dataId": "itbi", "label": "Transações ITBI", "color": [148, 163, 184],
                   "isVisible": True, "columns": {"lat": "lat", "lng": "lon", "altitude": None},
                   "visConfig": {"radius": raio, "fixedRadius": False, "opacity": alpha,
                                 "outline": False, "filled": True, "colorRange": faixa}},
        "visualChannels": {**canal, "sizeField": None, "sizeScale": "linear"},
    }


def _camada_bairros(preenche_zona: bool) -> dict:
    """Contorno dos bairros; com a cor por zona, também o preenchimento translúcido."""
    visual = {"opacity": OPACIDADE_ZONA, "strokeOpacity": 0.6, "thickness": 0.6,
              "strokeColor": [60, 60, 60], "filled": preenche_zona, "stroked": True}
    canais = {}
    if preenche_zona:
        visual["colorRange"] = _faixa_categorica("zona", CATEGORIAS["zona"])
        canais = {"colorField": {"name": "zona", "type": "string"}, "colorScale": "ordinal"}
    return {
        "id": "bairros", "type": "geojson",
        "config": {"dataId": "bairros", "label": "Bairros (Censo 2022)", "color": [60, 60, 60],
                   "isVisible": True, "columns": {"geojson": "_geojson"}, "visConfig": visual},
        "visualChannels": canais,
    }


def _dataset_bairros(malha: dict, referencia: pd.DataFrame) -> dict:
    linhas = []
    for feicao in malha["features"]:
        chave = normaliza(feicao["properties"]["nome"])
        linhas.append([feicao, chave, referencia.regiao_administrativa.get(chave, ""),
                       referencia.zona.get(chave, "")])
    campos = [{"name": n, "type": t, "format": ""} for n, t in
              (("_geojson", "geojson"), ("bairro", "string"), ("regiao_administrativa", "string"),
               ("zona", "string"))]
    return {"info": {"id": "bairros", "label": "Bairros"}, "data": {"fields": campos, "rows": linhas}}


def payload(pontos: pd.DataFrame, cor: str, alpha: float, raio: int,
            malha: dict | None = None, referencia: pd.DataFrame | None = None) -> dict:
    """Datasets e config kepler.gl; `pontos` precisa de lat, lon, cor e TOOLTIP."""
    tabela = pontos[["lat", "lon", "cor", *TOOLTIP]]
    # to_json converte ausentes e não finitos em null, válido em JSON.
    linhas = json.loads(tabela.to_json(orient="values", force_ascii=False))
    datasets = [{"info": {"id": "itbi", "label": "Transações ITBI"},
                 "data": {"fields": _campos(tabela), "rows": linhas}}]
    categorias = CATEGORIAS.get(cor)
    if categorias:
        categorias = {k: v for k, v in categorias.items() if k in set(pontos.cor)}
    camadas = [_camada_pontos(cor, alpha, raio, categorias)]
    if malha is not None:
        datasets.append(_dataset_bairros(malha, referencia))
        camadas.append(_camada_bairros(cor == "zona"))
    # Enquadra 99% dos pontos; o zoom é ajustado no iframe, que conhece a própria largura.
    faixa = pontos[["lon", "lat"]].quantile([0.005, 0.995])
    estado = {"latitude": float(faixa.lat.mean()), "longitude": float(faixa.lon.mean()),
              "zoom": 10, "pitch": 0, "bearing": 0, "isSplit": False}
    tooltip = {"itbi": [{"name": c, "format": None} for c in TOOLTIP],
               "bairros": [{"name": c, "format": None} for c in ("bairro", "regiao_administrativa", "zona")]}
    config_ = {"version": "v1", "config": {
        "visState": {"filters": [], "layers": camadas, "interactionConfig": {
            "tooltip": {"enabled": True, "fieldsToShow": tooltip},
            "brush": {"enabled": False, "size": 0.5}, "coordinate": {"enabled": False}}},
        "mapState": estado,
        "mapStyle": {"styleType": "muted_light", "topLayerGroups": {}, "visibleLayerGroups": {}},
    }}
    return {"datasets": datasets, "config": config_, "limites": faixa.to_numpy().ravel().tolist()}


def desenha(pontos: pd.DataFrame, cor: str, alpha: float, raio: int,
            malha: dict | None = None, referencia: pd.DataFrame | None = None) -> None:
    dados = json.dumps(payload(pontos, cor, alpha, raio, malha, referencia),
                       ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    # O payload é JSON com '<' escapado: endereços entram como dados, nunca como HTML.
    st.iframe(TEMPLATE.read_text(encoding="utf-8").replace("__PAYLOAD__", dados), height=650,
              alt="Mapa kepler.gl das transações ITBI do recorte")


def legenda(cor: str, valores: pd.Series) -> None:
    """Legenda no Streamlit com as mesmas cores da camada."""
    if cor in CATEGORIAS:
        presentes = valores.value_counts()
        itens = [f'<span style="display:inline-block;width:12px;height:12px;border-radius:6px;'
                 f'background:{c};margin:0 6px 0 14px"></span>{k} ({presentes.get(k, 0):,})'
                 for k, c in CATEGORIAS[cor].items() if k in presentes]
        st.markdown("".join(itens).replace(",", "."), unsafe_allow_html=True)
        return
    valores = valores.dropna()
    if valores.empty:
        st.caption("Sem valores válidos: pontos em cinza.")
        return
    st.markdown(f'<div style="height:14px;border-radius:7px;background:linear-gradient'
                f'(to right,{",".join(RAMPA)})"></div>', unsafe_allow_html=True)
    for coluna, q in zip(st.columns(5), (0, .25, .5, .75, 1)):
        coluna.caption(f"{q:.0%} · {moeda(valores.quantile(q))}")
    st.caption("Azul = menores, vermelho = maiores. A cor é a posição do valor na distribuição "
               "do recorte (não linear em reais) e é recalculada a cada filtro.")
