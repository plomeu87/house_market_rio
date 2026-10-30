"""Pipeline ITBI: raw -> interim (consolidação) -> processed (endereço, coordenada, bairro).

    python -m src.pipeline                      # todas as etapas
    python -m src.pipeline --etapa enriquecer   # reaproveita data/interim/itbi.parquet
    python -m src.pipeline --rebaixar           # renova os caches do IPP em data/aux

Detalhes de cada etapa em docs/etl.md.
"""
from __future__ import annotations

import argparse
import json
from typing import Callable

import numpy as np
import pandas as pd

from src import bairros, config, coordenadas, ipp
from src.consolidar import consolida
from src.texto import normaliza, normaliza_logradouro

AREA_MINIMA_M2 = 1  # área ausente ou <= 1 m² é erro de cadastro (basic_etl.ipynb)
COLUNAS = [
    "ano", "mes", "cl", "logradouro", "numero", "complemento",
    "bairro", "bairro_novo", "cod_bairro", "regiao_administrativa", "area_planejamento", "zona",
    "lat", "lon", "fonte_coord", "origem_bairro", "bairro_declarado",
    "cod_bairro_itbi", "regiao_fiscal", "trecho", "cod_tipologia", "tipologia",
    "cod_utilizacao", "utilizacao", "parte_transferida_pct", "valor_declarado_brl",
    "area_m2", "valor_m2_brl", "arquivo_origem",
]


def por_valor(serie: pd.Series, funcao: Callable[[object], str]) -> pd.Series:
    """Aplica a função uma vez por valor distinto (centenas de milhares de linhas)."""
    return serie.map({v: funcao(v) for v in serie.dropna().unique()}).replace("", pd.NA)


def limpa(itbi: pd.DataFrame) -> pd.DataFrame:
    valida = itbi.area_m2 > AREA_MINIMA_M2
    print(f"limpeza: {int((~valida).sum())} linhas com área ausente ou <= {AREA_MINIMA_M2} m² descartadas")
    return itbi[valida].reset_index(drop=True)


def enriquece(itbi: pd.DataFrame, rebaixar: bool = False) -> pd.DataFrame:
    ipp.garante_caches(rebaixar)
    portas, trechos = pd.read_parquet(config.PORTAS), pd.read_parquet(config.TRECHOS)
    malha = json.loads(config.BAIRROS.read_text(encoding="utf-8"))
    referencia = bairros.tabela(malha)
    df = limpa(itbi)

    # Endereço: nome oficial do CadLog pelo cl; sem cl conhecido, o nome do ITBI expandido.
    oficial = trechos.drop_duplicates("cl").set_index("cl").nome
    df["logradouro"] = (por_valor(df.cl, lambda cl: normaliza_logradouro(oficial.get(cl)))
                        .fillna(por_valor(df.logradouro, normaliza_logradouro)))
    df["complemento"] = por_valor(df.complemento, normaliza)
    df["bairro_declarado"] = por_valor(df.bairro, normaliza)

    df = df.merge(coordenadas.por_endereco(df, portas, trechos), on=["cl", "numero"], how="left")

    # Bairro declarado, na grafia oficial: de-para pelo nome; sem de-para, a posição.
    pontos = df[["lon", "lat"]].dropna().drop_duplicates()
    pontos["bairro_ponto"] = bairros.por_coordenada(pontos.lon, pontos.lat, malha)
    df = df.merge(pontos, on=["lon", "lat"], how="left")
    pelo_nome = bairros.por_nome(df.bairro_declarado.fillna(""), referencia)
    pela_coord = df.bairro_ponto.fillna("")
    df["bairro"] = pelo_nome.where(pelo_nome.ne(""), pela_coord).replace("", pd.NA)
    df["origem_bairro"] = np.select([pelo_nome.ne(""), pela_coord.ne("")],
                                    ["nome", "coordenada"], "sem_referencia")

    # Último degrau da coordenada: centro do bairro declarado.
    df = df.join(referencia[["lat_centro", "lon_centro"]], on="bairro")
    falta = df.lat.isna() & df.lat_centro.notna()
    df.loc[falta, ["lat", "lon"]] = df.loc[falta, ["lat_centro", "lon_centro"]].to_numpy()
    df.loc[falta, "fonte_coord"] = "centroide_bairro"

    # Bairro atual: a posição do endereço prevalece sobre o declarado, que pode ser
    # anterior à criação ou ao redesenho do bairro (Jacarepaguá -> Barra Olímpica).
    # Sem posição (coordenada ausente ou centroide), fica o declarado.
    df["bairro_novo"] = pela_coord.where(pela_coord.ne(""), df.bairro)
    df = df.join(referencia.drop(columns=["lat_centro", "lon_centro"]), on="bairro_novo")

    resumo(df, referencia)
    df = df[COLUNAS]
    return df.astype({c: "string" for c in df.select_dtypes("object")})


def resumo(df: pd.DataFrame, referencia: pd.DataFrame) -> None:
    def tabela(coluna: str) -> str:
        contagem = df[coluna].fillna("(sem)").value_counts()
        return (contagem.to_frame("linhas").assign(pct=(100 * contagem / len(df)).round(2))
                .to_string())

    print(f"\nlinhas: {len(df):,}")
    print(f"\nfonte da coordenada:\n{tabela('fonte_coord')}")
    print(f"\norigem do bairro:\n{tabela('origem_bairro')}")
    print(f"\nzona (pelo bairro_novo):\n{tabela('zona')}")
    mudou = df.bairro.notna() & df.bairro_novo.fillna("").ne(df.bairro.fillna(""))
    zona_mudou = mudou & df.zona.ne(df.bairro.map(referencia.zona))
    print(f"\nbairro_novo difere do declarado em {int(mudou.sum()):,} linhas "
          f"({100 * mudou.mean():.1f}%); a zona muda em {int(zona_mudou.sum()):,} "
          f"({100 * zona_mudou.mean():.1f}%). Mudanças mais frequentes:")
    print(df[mudou].value_counts(["bairro", "bairro_novo"]).head(8).to_string())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--etapa", choices=["tudo", "consolidar", "enriquecer"], default="tudo")
    parser.add_argument("--rebaixar", action="store_true", help="renova os caches do IPP")
    args = parser.parse_args()

    if args.etapa in ("tudo", "consolidar"):
        itbi = consolida()
        if args.etapa == "consolidar":
            return 0
    else:
        itbi = pd.read_parquet(config.ITBI_INTERIM)
    processado = enriquece(itbi, args.rebaixar)
    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    processado.to_parquet(config.ITBI_PROCESSED, index=False)
    print(f"\nsalvo em {config.ITBI_PROCESSED.relative_to(config.ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
