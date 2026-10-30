"""Coordenadas (lat, lon) por endereço a partir do CadLog do IPP.

O ITBI informa o código de logradouro `cl`, o mesmo do CadLog, então a junção é
exata por (cl, número) — sem casamento aproximado por nome. Cascata, na ordem:

  porta          número de porta registrado no CadLog
  porta_proxima  porta registrada mais próxima no mesmo lado da rua (paridade),
                 até max(8, 2% do número) de distância
  trecho         ponto médio do trecho cuja faixa de numeração contém o número
  logradouro     centro do logradouro, só se ele couber num raio de ~1 km
                 (usado também quando numero = 0, sem número)

O último degrau (centroide do bairro) depende do bairro padronizado e fica
em src/pipeline.py.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

KM_POR_GRAU = 111.0
EXTENSAO_MAX_KM = 2.0  # diagonal máxima do logradouro para usar seu centro


def _portas(pares: pd.DataFrame, portas: pd.DataFrame) -> pd.DataFrame:
    """Porta exata ou a mais próxima do mesmo lado da rua."""
    portas = portas.groupby(["cl", "numero"], as_index=False)[["lat", "lon"]].mean()
    esquerda = pares[pares.numero > 0].astype({"numero": "int64"})
    achado = pd.merge_asof(
        esquerda.assign(lado=esquerda.numero % 2).sort_values("numero"),
        portas.assign(lado=portas.numero % 2).rename(columns={"numero": "np"}).sort_values("np"),
        left_on="numero", right_on="np", by=["cl", "lado"], direction="nearest",
    )
    distancia = (achado.np - achado.numero).abs()
    achado = achado[distancia <= np.maximum(8, 0.02 * achado.numero)]
    fonte = np.where(distancia[achado.index].eq(0), "porta", "porta_proxima")
    return achado.assign(fonte_coord=fonte)[["cl", "numero", "lat", "lon", "fonte_coord"]]


def _trechos(pares: pd.DataFrame, trechos: pd.DataFrame) -> pd.DataFrame:
    """Ponto médio do trecho cuja faixa (do lado do número) contém o número."""
    cruz = pares[pares.numero > 0].merge(trechos, on="cl")
    par = cruz.numero % 2 == 0
    ini = cruz.np_ini_par.where(par, cruz.np_ini_imp)
    fim = cruz.np_fin_par.where(par, cruz.np_fin_imp)
    dentro = cruz[(np.minimum(ini, fim) <= cruz.numero) & (cruz.numero <= np.maximum(ini, fim))]
    return (dentro.groupby(["cl", "numero"], as_index=False)[["lat", "lon"]].mean()
            .assign(fonte_coord="trecho"))


def _logradouros(pares: pd.DataFrame, trechos: pd.DataFrame) -> pd.DataFrame:
    """Centro dos trechos do logradouro, descartando ruas longas demais."""
    por_cl = trechos.groupby("cl")[["lat", "lon"]]
    centro, extensao = por_cl.mean(), por_cl.max() - por_cl.min()
    diagonal = KM_POR_GRAU * np.hypot(extensao.lat, extensao.lon * np.cos(np.radians(23)))
    return (pares.merge(centro[diagonal <= EXTENSAO_MAX_KM].reset_index(), on="cl")
            .assign(fonte_coord="logradouro"))


def por_endereco(enderecos: pd.DataFrame, portas: pd.DataFrame,
                 trechos: pd.DataFrame) -> pd.DataFrame:
    """(cl, numero) únicos -> lat, lon, fonte_coord pela cascata do módulo."""
    pares = enderecos[["cl", "numero"]].dropna().drop_duplicates()
    resolvidos = []
    for etapa, fonte in ((_portas, portas), (_trechos, trechos), (_logradouros, trechos)):
        resultado = etapa(pares, fonte)
        resolvidos.append(resultado)
        pares = (pares.merge(resultado[["cl", "numero"]], how="left", indicator=True)
                 .query("_merge == 'left_only'").drop(columns="_merge"))
    return pd.concat(resolvidos, ignore_index=True).astype({"numero": "Int64"})
