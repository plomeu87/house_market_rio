"""Atlas ITBI · conferência visual da base processada com kepler.gl.

    streamlit run app.py
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import streamlit as st

from src import bairros, config, kepler

FILTROS = {"zona": "Zona", "bairro_novo": "Bairro", "logradouro": "Logradouro", "numero": "Número"}
CORES = {
    "Valor por m² (posição no recorte)": "valor_m2_brl",
    "Valor declarado (posição no recorte)": "valor_declarado_brl",
    "Zona": "zona",
    "Fonte da coordenada": "fonte_coord",
    "Origem do bairro": "origem_bairro",
    "Atualização do bairro": "atualizacao_bairro",
}
LIMITE_MAPA = 80_000


@st.cache_data(max_entries=1, show_spinner="Carregando a base processada…")
def carrega(caminho: str, modificado: int) -> pd.DataFrame:
    """Cópia de leitura para o app; o cache invalida quando o parquet muda."""
    df = pd.read_parquet(caminho)
    for coluna in FILTROS:
        df[coluna] = df[coluna].astype("string").fillna("")
    df["data"] = pd.to_datetime({"year": df.ano, "month": df.mes, "day": 1}, errors="coerce")
    df["atualizacao_bairro"] = np.where(df.bairro_novo.ne(df.bairro.fillna("")), "atualizado", "mantido")
    return df


@st.cache_data(max_entries=1)
def carrega_malha(modificado: int) -> tuple[dict, pd.DataFrame]:
    malha = json.loads(config.BAIRROS.read_text(encoding="utf-8"))
    return malha, bairros.tabela(malha)


def limpa_filtros() -> None:
    st.session_state.pop("periodo", None)
    for coluna in FILTROS:
        st.session_state[f"filtro_{coluna}"] = None


def limpa_seguintes(posicao: int) -> None:
    for coluna in list(FILTROS)[posicao + 1:]:
        st.session_state[f"filtro_{coluna}"] = None


def filtros_endereco(base: pd.DataFrame) -> pd.DataFrame:
    """Selects em cascata: cada escolha restringe as opções seguintes."""
    recorte = base
    for i, (coluna, rotulo) in enumerate(FILTROS.items()):
        opcoes = sorted(v for v in recorte[coluna].unique() if v)
        if coluna == "numero":
            opcoes.sort(key=lambda v: (0, int(v)) if v.isdigit() else (1, v))
        chave = f"filtro_{coluna}"
        if st.session_state.get(chave) not in opcoes:
            st.session_state[chave] = None
        escolha = st.selectbox(rotulo, opcoes, index=None, key=chave, on_change=limpa_seguintes,
                               args=(i,), placeholder="Todos · digite para buscar")
        if escolha is not None:
            recorte = recorte[recorte[coluna].eq(escolha)]
    return recorte


def filtro_periodo(base: pd.DataFrame, recorte: pd.DataFrame) -> pd.DataFrame:
    datas = base.data.dropna()
    meses = [m.strftime("%m/%Y") for m in pd.period_range(datas.min(), datas.max(), freq="M")]
    if any(m not in meses for m in st.session_state.get("periodo", ())):
        st.session_state.pop("periodo")
    inicio, fim = st.select_slider("Período (meses inclusos)", options=meses,
                                   value=(meses[0], meses[-1]), key="periodo")
    return recorte[recorte.data.between(pd.to_datetime(inicio, format="%m/%Y"),
                                        pd.to_datetime(fim, format="%m/%Y"))]


def pontos_do_mapa(recorte: pd.DataFrame, cor: str) -> pd.DataFrame:
    pontos = recorte.dropna(subset=["lat", "lon"]).copy()
    # Posição calculada antes da amostragem: a escala reflete todo o recorte.
    pontos["cor"] = pontos[cor] if cor in kepler.CATEGORIAS else kepler.posicao(pontos[cor])
    if len(pontos) > LIMITE_MAPA:
        pontos = pontos.sample(LIMITE_MAPA, random_state=42)
    return pontos.assign(
        valor=pontos.valor_declarado_brl.map(kepler.moeda),
        valor_m2=pontos.valor_m2_brl.map(kepler.moeda),
        periodo=pontos.data.dt.strftime("%m/%Y"),
    )


def main() -> None:
    st.set_page_config(page_title="Atlas ITBI · Rio", page_icon="🏙️", layout="wide")
    st.title("Atlas ITBI · Rio de Janeiro")
    st.caption("Conferência visual da base processada (data/processed/itbi.parquet) com kepler.gl. "
               "Requer WebGL 2 e acesso aos CDNs; filtros e indicadores ficam no Streamlit.")
    try:
        base = carrega(str(config.ITBI_PROCESSED), config.ITBI_PROCESSED.stat().st_mtime_ns)
        malha, referencia = carrega_malha(config.BAIRROS.stat().st_mtime_ns)
    except (OSError, ValueError) as erro:
        st.error(f"Base indisponível ({erro}). Rode `python -m src.pipeline` primeiro.")
        st.stop()

    with st.sidebar:
        st.header("Filtros")
        st.button("Limpar filtros", on_click=limpa_filtros, width="stretch")
        recorte = filtros_endereco(base)
        recorte = filtro_periodo(base, recorte)
        utilizacoes = sorted(base.utilizacao.dropna().unique())
        escolhidas = st.multiselect("Utilização", utilizacoes, placeholder="Todas")
        if escolhidas:
            recorte = recorte[recorte.utilizacao.isin(escolhidas)]
        st.header("Visualização")
        cor = CORES[st.selectbox("Colorir por", list(CORES))]
        alpha = st.slider("Opacidade dos pontos", 0.0, 1.0, 0.65, 0.05)
        raio = st.slider("Raio dos pontos (pixels)", 1, 20, 10)
        com_bairros = st.toggle("Limites dos bairros", value=True)

    metricas = st.columns(4)
    metricas[0].metric("Transações no recorte", f"{len(recorte):,}".replace(",", "."))
    metricas[1].metric("Mediana do valor declarado", kepler.moeda(recorte.valor_declarado_brl.median()))
    metricas[2].metric("Mediana do valor por m²", kepler.moeda(recorte.valor_m2_brl.median()))
    metricas[3].metric("Total na base", f"{len(base):,}".replace(",", "."))
    if recorte.empty:
        st.info("Nenhuma transação corresponde aos filtros.")
        return

    pontos = pontos_do_mapa(recorte, cor)
    localizadas = int(recorte.lat.notna().sum())
    if localizadas > LIMITE_MAPA:
        st.info(f"Mapa com amostra reproduzível de {LIMITE_MAPA:,} das {localizadas:,} transações "
                "localizadas; indicadores e escala usam o recorte inteiro.".replace(",", "."))
    if pontos.empty:
        st.warning("O recorte não tem coordenadas para exibir.")
    else:
        kepler.desenha(pontos, cor, alpha, raio, malha if com_bairros else None, referencia)
        kepler.legenda(cor, recorte[cor] if cor in kepler.CATEGORIAS
                       else recorte.loc[recorte.lat.notna(), cor])
        if cor == "zona" and com_bairros:
            st.caption(f"Bairros preenchidos com a cor da sua zona, a "
                       f"{kepler.OPACIDADE_ZONA:.0%} de opacidade.")

    fontes = (100 * recorte.fonte_coord.fillna("sem coordenada").value_counts(normalize=True)).round(1)
    st.caption("Precisão das coordenadas no recorte: "
               + " · ".join(f"{k} {v}%" for k, v in fontes.items()).replace(".", ","))
    with st.expander("Transações do recorte (até 1.000 linhas)"):
        st.dataframe(recorte.drop(columns="data").head(1000), hide_index=True)


if __name__ == "__main__":
    main()
