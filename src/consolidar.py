"""Etapa 1 — unifica os arquivos ITBI de data/raw em data/interim/itbi.parquet.

Cada planilha da Prefeitura tem cabeçalho ligeiramente diferente e grava texto
com escapes do Excel (`Rua_x0020_Nova` = `Rua Nova`). Aqui os nomes são
padronizados (minúsculas, `_`, unidade no fim), o texto é decodificado e os
tipos são forçados. Nenhuma linha é descartada: a limpeza fica na etapa 2.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from src import config
from src.texto import desescapa_excel

# Cabeçalho de origem -> nome padronizado. ano_texto/mes_texto repetem ano/mes.
COLUNAS = {
    "ano": "ano",
    "mes": "mes",
    "regiao_fiscal": "regiao_fiscal",
    "CD_BAIRRO": "cod_bairro_itbi",
    "cl": "cl",                                  # código de logradouro (CadLog)
    "trecho": "trecho",
    "cod_tipologia": "cod_tipologia",
    "id_utilizacao": "cod_utilizacao",
    "numero": "numero",
    "COMPLEMENTO": "complemento",
    "nm_bairro_norm": "bairro",                  # 2011–2024
    "bairro": "bairro",                          # 2025 em diante
    "logradouro": "logradouro",
    "ds_imovel_tipologia": "tipologia",
    "DESCRICAO": "utilizacao",                   # 2011–2024
    "descricao": "utilizacao",                   # 2025 em diante
    "parte_transferida": "parte_transferida_pct",
    "valor_transacoes": "valor_declarado_brl",   # 2011–2024
    "vl_declarado": "valor_declarado_brl",       # 2025 em diante
    "area": "area_m2",
    "valor_m2": "valor_m2_brl",
}
TIPOS = {
    "ano": "Int16", "mes": "Int8", "trecho": "Int16", "numero": "Int64",
    "parte_transferida_pct": "float64", "valor_declarado_brl": "float64",
    "area_m2": "float64", "valor_m2_brl": "float64",
}  # demais colunas: string
ESQUEMA = list(dict.fromkeys(COLUNAS.values())) + ["arquivo_origem"]


def le_planilha(arquivo: Path) -> pd.DataFrame:
    """Lê tudo como texto, decodifica, renomeia e valida o cabeçalho."""
    df = pd.read_excel(arquivo, dtype=str, engine="openpyxl")
    df.columns = df.columns.str.strip()
    df = df.rename(columns=COLUNAS).assign(arquivo_origem=arquivo.name)
    faltantes = set(ESQUEMA) - set(df.columns)
    if faltantes:
        raise ValueError(f"{arquivo.name}: colunas ausentes {sorted(faltantes)}")
    return df[ESQUEMA]


def tipa(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Força os tipos do esquema; devolve também quantos valores não converteram."""
    texto = df.apply(lambda s: desescapa_excel(s.astype("string")).str.strip().replace("", pd.NA))
    perdas = {}
    for coluna, tipo in TIPOS.items():
        # 2025 grava parte_transferida com vírgula decimal ('100,00').
        numerico = pd.to_numeric(texto[coluna].str.replace(",", "."), errors="coerce")
        perdas[coluna] = int((texto[coluna].notna() & numerico.isna()).sum())
        texto[coluna] = numerico.round() if tipo.startswith("Int") else numerico
        texto[coluna] = texto[coluna].astype(tipo)
    # '87049' -> '087049', mesmo formato do CadLog.
    texto["cl"] = texto["cl"].str.split(".").str[0].str.zfill(6).astype("string")
    return texto, {c: n for c, n in perdas.items() if n}


def relatorio(df: pd.DataFrame, perdas: dict[str, int]) -> None:
    """Checagens do antigo basic_etl.ipynb (TC01–TC06), em forma de resumo."""
    print(f"linhas: {len(df):,} | colunas: {df.shape[1]} | "
          f"linhas totalmente nulas: {int(df.isna().all(axis=1).sum())}")
    print(f"valores que não converteram para número: {perdas or 'nenhum'}")
    for coluna in ("ano", "mes", "valor_declarado_brl", "area_m2"):
        nulos, zeros = int(df[coluna].isna().sum()), int(df[coluna].eq(0).sum())
        if nulos or zeros:
            print(f"  {coluna}: {nulos} nulos, {zeros} zeros")
    print(df.groupby("arquivo_origem", observed=True)["ano"].agg(["min", "max", "size"]).to_string())


def consolida(origem: Path = config.RAW, destino: Path = config.ITBI_INTERIM) -> pd.DataFrame:
    arquivos = sorted(origem.glob(config.ITBI_GLOB))
    if not arquivos:
        raise FileNotFoundError(f"Nenhum {config.ITBI_GLOB} em {origem}")
    brutos = []
    for arquivo in arquivos:
        print(f"lendo {arquivo.name}…")
        brutos.append(le_planilha(arquivo))
    itbi, perdas = tipa(pd.concat(brutos, ignore_index=True))
    if len(itbi) != sum(map(len, brutos)):
        raise RuntimeError("a consolidação alterou o número de linhas")
    itbi = itbi.sort_values(["ano", "mes"], kind="stable").reset_index(drop=True)
    relatorio(itbi, perdas)
    destino.parent.mkdir(parents=True, exist_ok=True)
    itbi.to_parquet(destino, index=False)
    print(f"salvo em {destino}")
    return itbi


if __name__ == "__main__":
    consolida()
