"""Bairro oficial, Região Administrativa (RA) e zona de cada transação.

Referência: os 165 bairros da malha do Censo 2022 (IPP), cada um com sua RA e
Área de Planejamento (AP). O bairro declarado no ITBI é casado pelo nome
normalizado (mais ALIASES); quando não há de-para (nome vazio ou
desconhecido), o bairro sai da coordenada, por ponto-em-polígono. O bairro
atual (bairro_novo, em src/pipeline.py) usa a posição sempre que ela existe.

A zona é atribuída por RA: segue a AP, exceto as RAs Tijuca (VIII) e
Vila Isabel (IX), oficialmente AP2 mas situadas atrás do maciço da Tijuca,
contíguas à Zona Norte.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.texto import normaliza

# Grafia do ITBI -> grafia oficial (já normalizadas).
ALIASES = {
    "BRAZ DE PINA": "BRAS DE PINA",
    "IMPERIAL DE SAO CRISTOVAO": "SAO CRISTOVAO",
    "OSWALDO CRUZ": "OSVALDO CRUZ",
}
ZONA_POR_AP = {"1": "Zona Central", "2": "Zona Sul", "3": "Zona Norte",
               "4": "Zona Sudoeste", "5": "Zona Oeste"}
ZONA_POR_RA = {"TIJUCA": "Zona Norte", "VILA ISABEL": "Zona Norte"}  # exceções à AP
BLOCO = 4096  # pontos por bloco no ponto-em-polígono (limita a memória)


def _aneis(geometria: dict) -> list[np.ndarray]:
    poligonos = geometria["coordinates"]
    if geometria["type"] == "Polygon":
        poligonos = [poligonos]
    return [np.asarray(anel) for poligono in poligonos for anel in poligono]


def _area_centroide(anel: np.ndarray) -> tuple[float, float, float]:
    """Área com sinal e centroide (lon, lat) de um anel; graus bastam nesta escala."""
    x, y = anel[:, 0], anel[:, 1]
    cruz = x[:-1] * y[1:] - x[1:] * y[:-1]
    area = cruz.sum() / 2
    return area, ((x[:-1] + x[1:]) * cruz).sum() / (6 * area), ((y[:-1] + y[1:]) * cruz).sum() / (6 * area)


def tabela(geojson: dict) -> pd.DataFrame:
    """Uma linha por bairro oficial, indexada pelo nome normalizado."""
    linhas = []
    for feicao in geojson["features"]:
        p = feicao["properties"]
        ra = normaliza(p["regiao_adm"])
        # Centro do maior anel: ilhas e enclaves não deslocam o ponto para a água.
        _, lon, lat = max(map(_area_centroide, _aneis(feicao["geometry"])), key=lambda c: abs(c[0]))
        linhas.append({
            "chave": normaliza(p["nome"]), "cod_bairro": p["codbairro"],
            "regiao_administrativa": ra, "area_planejamento": f"AP{p['area_plane']}",
            "zona": ZONA_POR_RA.get(ra, ZONA_POR_AP[p["area_plane"]]),
            "lat_centro": lat, "lon_centro": lon,
        })
    return pd.DataFrame(linhas).set_index("chave")


def por_nome(declarado: pd.Series, bairros: pd.DataFrame) -> pd.Series:
    """Nome declarado -> chave oficial; vazio quando não há de-para."""
    chave = declarado.map(normaliza).replace(ALIASES)
    return chave.where(chave.isin(bairros.index), "")


def _dentro(x: np.ndarray, y: np.ndarray, aneis: list[np.ndarray]) -> np.ndarray:
    """Regra par-ímpar somando todos os anéis (buracos e multipolígonos inclusos)."""
    x, y = x[:, None], y[:, None]
    dentro = np.zeros(len(x), dtype=bool)
    for anel in aneis:
        x1, y1, x2, y2 = anel[:-1, 0], anel[:-1, 1], anel[1:, 0], anel[1:, 1]
        with np.errstate(divide="ignore", invalid="ignore"):
            corte = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
        dentro ^= (((y1 > y) != (y2 > y)) & (x < corte)).sum(axis=1) % 2 == 1
    return dentro


def por_coordenada(lon: np.ndarray, lat: np.ndarray, geojson: dict) -> np.ndarray:
    """Chave do bairro que contém cada ponto; '' fora da malha."""
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    resultado = np.full(len(lon), "", dtype=object)
    for feicao in geojson["features"]:
        aneis = _aneis(feicao["geometry"])
        (xmin, ymin), (xmax, ymax) = np.vstack(aneis).min(axis=0), np.vstack(aneis).max(axis=0)
        candidatos = np.flatnonzero((resultado == "") & (lon >= xmin) & (lon <= xmax)
                                    & (lat >= ymin) & (lat <= ymax))
        for inicio in range(0, candidatos.size, BLOCO):
            bloco = candidatos[inicio:inicio + BLOCO]
            resultado[bloco[_dentro(lon[bloco], lat[bloco], aneis)]] = normaliza(feicao["properties"]["nome"])
    return resultado
