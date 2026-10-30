"""Normalização de texto: escapes do Excel, caixa alta, acentos e abreviações.

As abreviações foram levantadas comparando o arquivo ITBI de 2025 (que abrevia
tipos e títulos) com o nome oficial do mesmo código de logradouro no CadLog
(ver docs/etl.md).
"""
from __future__ import annotations

import re
import unicodedata

import pandas as pd

_ESCAPE_EXCEL = re.compile(r"_x([0-9A-Fa-f]{4})_")

# Tipo de logradouro abreviado (só no primeiro token).
TIPOS = {
    "AV": "AVENIDA", "AVN": "AVENIDA", "ALAM": "ALAMEDA", "BEC": "BECO",
    "BLV": "BOULEVARD", "CAM": "CAMINHO", "CMP": "CAMPO", "EST": "ESTRADA",
    "ETR": "ESTRADA", "LAD": "LADEIRA", "LGO": "LARGO", "LRG": "LARGO",
    "PCA": "PRACA", "PRC": "PRACA", "PRA": "PRAIA", "R": "RUA", "ROD": "RODOVIA",
    "RPA": "RAMPA", "SRV": "SERVIDAO", "TRV": "TRAVESSA", "TV": "TRAVESSA",
    "VIL": "VILA",
}
# Títulos e patentes abreviados (em qualquer posição).
TITULOS = {
    "ADV": "ADVOGADO", "ALM": "ALMIRANTE", "ALMTE": "ALMIRANTE",
    "ARQUIT": "ARQUITETO", "BRIG": "BRIGADEIRO", "CAP": "CAPITAO",
    "CARD": "CARDEAL", "CEL": "CORONEL", "CMTE": "COMANDANTE",
    "COMEND": "COMENDADOR", "COMPOS": "COMPOSITOR", "COMTE": "COMANDANTE",
    "CONDSA": "CONDESSA", "CONSEL": "CONSELHEIRO", "DEPUT": "DEPUTADO",
    "DES": "DESEMBARGADOR", "DR": "DOUTOR", "DRA": "DOUTORA", "DUQSA": "DUQUESA",
    "EMBAIX": "EMBAIXADOR", "ENG": "ENGENHEIRO", "ENGEN": "ENGENHEIRO",
    "GAL": "GENERAL", "GEN": "GENERAL", "GOVERN": "GOVERNADOR",
    "IMPZ": "IMPERATRIZ", "INTEND": "INTENDENTE", "JORN": "JORNALISTA",
    "MAL": "MARECHAL", "MARQ": "MARQUES", "MARQSA": "MARQUESA",
    "MINIST": "MINISTRO", "MONS": "MONSENHOR", "MONSEN": "MONSENHOR",
    "MTO": "MAESTRO", "PE": "PADRE", "PREF": "PREFEITO", "PRES": "PRESIDENTE",
    "PRCA": "PRINCESA", "PROCUR": "PROCURADOR", "PROF": "PROFESSOR",
    "PROFA": "PROFESSORA", "SARG": "SARGENTO", "SEN": "SENADOR",
    "SENAD": "SENADOR", "SGT": "SARGENTO", "SOLD": "SOLDADO", "STA": "SANTA",
    "STO": "SANTO", "TEN": "TENENTE", "TTE": "TENENTE",
    "TTECEL": "TENENTE CORONEL", "VCGOVE": "VICE GOVERNADOR",
    "VEREAD": "VEREADOR", "VISC": "VISCONDE",
}
# 2025 grava 'RUA DE BARAO MESQUITA' para 'RUA BARAO DE MESQUITA'.
_NOBREZA_INVERTIDA = re.compile(
    r"^(\w+) (DE|DA|DO|DAS|DOS) (NOSSA SENHORA|BARAO|BARONESA|CONDE|CONDESSA|DUQUE"
    r"|DUQUESA|MARQUES|MARQUESA|VISCONDE|VISCONDESSA) (?!(DE|DA|DO|DAS|DOS) )"
)


def desescapa_excel(serie: pd.Series) -> pd.Series:
    """'Rua_x0020_Nova' -> 'Rua Nova' (escapes XML que o Excel grava no texto)."""
    return serie.str.replace(_ESCAPE_EXCEL, lambda m: chr(int(m.group(1), 16)), regex=True)


def normaliza(texto: object) -> str:
    """Caixa alta, sem acentos, só letras e dígitos separados por um espaço."""
    if pd.isna(texto):
        return ""
    ascii_ = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^A-Za-z0-9]+", " ", ascii_).upper().split())


def normaliza_logradouro(texto: object) -> str:
    """'AVN DE N S COPACABANA(ANTIGA' -> 'AVENIDA NOSSA SENHORA DE COPACABANA'.

    Remove apêndices entre parênteses (às vezes truncados), expande tipo e
    títulos abreviados e desfaz a inversão preposição/título de 2025.
    """
    tokens = normaliza(re.sub(r"\(.*", "", str(texto)) if pd.notna(texto) else "").split()
    if not tokens:
        return ""
    tokens = [TIPOS.get(tokens[0], tokens[0])] + [TITULOS.get(t, t) for t in tokens[1:]]
    nome = re.sub(r"\bN S\b", "NOSSA SENHORA", " ".join(tokens))
    return _NOBREZA_INVERTIDA.sub(r"\1 \3 \2 ", nome)
