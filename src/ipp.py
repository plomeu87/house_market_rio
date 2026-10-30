"""Download das camadas oficiais do IPP/Prefeitura (ArcGIS REST) com cache local.

Três caches em data/aux/, todos já em WGS84 (outSR=4326):

- cadlog_portas.parquet  : números de porta do CadLog (cl, numero, lon, lat);
- cadlog_trechos.parquet : trechos de logradouro (cl, nome, faixas de numeração
                           par/ímpar e ponto médio do trecho);
- bairros.geojson        : 165 bairros (Censo 2022) com RA e AP, sem simplificação.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from src import config

PAGINA = 2000  # maxRecordCount dos serviços


def get_json(url: str, params: dict, tentativas: int = 4) -> dict:
    """GET com novas tentativas e espera crescente; erro legível se a fonte falhar."""
    consulta = f"{url}?{urllib.parse.urlencode(params)}"
    for tentativa in range(1, tentativas + 1):
        try:
            pedido = urllib.request.Request(consulta, headers={"User-Agent": "house_market_rio-etl"})
            with urllib.request.urlopen(pedido, timeout=120) as resposta:
                dados = json.loads(resposta.read().decode("utf-8"))
            if "error" in dados:
                raise OSError(dados["error"])
            return dados
        except (OSError, json.JSONDecodeError) as erro:
            if tentativa == tentativas:
                raise OSError(f"Falha ao consultar {url}: {erro}") from erro
            time.sleep(3 * tentativa)


def consulta_tudo(url: str, campos: str, geometria: bool, **extra) -> list[dict]:
    """Todas as feições da camada, paginadas por objectid (4 requisições em paralelo)."""
    base = {"where": "1=1", "outFields": campos, "f": "json", "outSR": 4326,
            "returnGeometry": str(geometria).lower(), "geometryPrecision": 6, **extra}
    total = get_json(url, {**base, "returnCountOnly": "true"})["count"]
    offsets = range(0, total, PAGINA)

    def pagina(offset: int) -> list[dict]:
        params = {**base, "orderByFields": "objectid", "resultOffset": offset,
                  "resultRecordCount": PAGINA}
        return get_json(url, params).get("features", [])

    with ThreadPoolExecutor(max_workers=4) as pool:
        paginas = list(pool.map(pagina, offsets))
    feicoes = [f for p in paginas for f in p]
    print(f"  {url.split('/services/')[1].split('/MapServer')[0]}: "
          f"{len(feicoes):,} de {total:,} feições")
    return feicoes


def numero_inteiro(texto: object) -> int | None:
    """Parte numérica inicial do número de porta ('140A' -> 140)."""
    achado = re.match(r"\s*(\d+)", str(texto or ""))
    return int(achado.group(1)) if achado else None


def baixa_portas(destino: Path = config.PORTAS) -> pd.DataFrame:
    feicoes = consulta_tudo(config.URL_PORTAS, "objectid,cl,np", geometria=True)
    portas = pd.DataFrame({
        "cl": [f["attributes"]["cl"] for f in feicoes],
        "numero": [numero_inteiro(f["attributes"]["np"]) for f in feicoes],
        "lon": [(f.get("geometry") or {}).get("x") for f in feicoes],
        "lat": [(f.get("geometry") or {}).get("y") for f in feicoes],
    }).dropna().astype({"cl": "string", "numero": "int64"})
    portas.to_parquet(destino, index=False)
    return portas


def baixa_trechos(destino: Path = config.TRECHOS) -> pd.DataFrame:
    campos = "objectid,cl,completo,bairro,np_ini_par,np_fin_par,np_ini_imp,np_fin_imp"
    linhas = []
    for f in consulta_tudo(config.URL_TRECHOS, campos, geometria=True):
        caminhos = (f.get("geometry") or {}).get("paths") or [[[None, None]]]
        inicio, fim = caminhos[0][0], caminhos[-1][-1]
        meio = {"lon": None, "lat": None} if inicio[0] is None else {
            "lon": (inicio[0] + fim[0]) / 2, "lat": (inicio[1] + fim[1]) / 2}
        linhas.append({**f["attributes"], **meio})
    trechos = pd.DataFrame(linhas).drop(columns="objectid").rename(columns={"completo": "nome"})
    faixas = [c for c in trechos if c.startswith("np_")]
    trechos[faixas] = trechos[faixas].astype("Int64")
    trechos.to_parquet(destino, index=False)
    return trechos


def baixa_bairros(destino: Path = config.BAIRROS) -> dict:
    """Polígonos completos em GeoJSON: nome, código, RA e AP.

    Sem simplificação: as divisas costumam seguir o eixo das ruas, e uma
    tolerância de ~5 m já troca o bairro de portas dos dois lados.
    """
    geojson = get_json(config.URL_BAIRROS, {
        "where": "1=1", "outFields": "nome,codbairro,regiao_adm,codra,area_plane",
        "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 6, "f": "geojson",
    })
    print(f"  bairros: {len(geojson['features'])} polígonos")
    destino.write_text(json.dumps(geojson, ensure_ascii=False), encoding="utf-8")
    return geojson


def garante_caches(rebaixar: bool = False) -> None:
    """Baixa só os caches ausentes (ou todos, com rebaixar=True)."""
    config.AUX.mkdir(parents=True, exist_ok=True)
    for caminho, baixa in ((config.BAIRROS, baixa_bairros), (config.TRECHOS, baixa_trechos),
                           (config.PORTAS, baixa_portas)):
        if rebaixar or not caminho.exists():
            print(f"Baixando {caminho.name} do IPP…")
            baixa(caminho)


if __name__ == "__main__":
    garante_caches(rebaixar=True)
