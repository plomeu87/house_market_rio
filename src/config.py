"""Caminhos e endereços usados por todas as etapas do ETL."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw"
INTERIM = DATA / "interim"
PROCESSED = DATA / "processed"
AUX = DATA / "aux"

ITBI_GLOB = "ITBI_TRANSACOES*.xlsx"
ITBI_INTERIM = INTERIM / "itbi.parquet"
ITBI_PROCESSED = PROCESSED / "itbi.parquet"

# Caches das camadas oficiais do IPP (baixados uma vez; --rebaixar renova).
PORTAS = AUX / "cadlog_portas.parquet"
TRECHOS = AUX / "cadlog_trechos.parquet"
BAIRROS = AUX / "bairros.geojson"

PGEO = "https://pgeo3.rio.rj.gov.br/arcgis/rest/services"
URL_PORTAS = f"{PGEO}/CadLog/Numero_de_porta/MapServer/0/query"
URL_TRECHOS = f"{PGEO}/CadLog/Trechos_Logradouros/MapServer/0/query"
URL_BAIRROS = f"{PGEO}/Censo/Limites_administrativos_Censo_2022/MapServer/2/query"
