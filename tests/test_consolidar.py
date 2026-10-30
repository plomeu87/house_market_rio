import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.consolidar import ESQUEMA, consolida

# Os dois cabeçalhos reais: 2011–2024 e 2025 em diante.
ANTIGO = {"nm_bairro_norm": "GUADALUPE", "DESCRICAO": "RESIDENCIAL", "valor_transacoes": 74000}
NOVO = {"bairro": "", "descricao": "RESIDENCIAL", "vl_declarado": 150337.5}
COMUM = {
    "ano_texto": "_x0032_011", "mes_texto": "_x0030_7", "regiao_fiscal": "A", "CD_BAIRRO": 106,
    "cl": 87049, "trecho": 76, "cod_tipologia": "_x0038_1", "id_utilizacao": 1,
    "numero": "_x0032_3406", "COMPLEMENTO": "ENT_x0020_67", "logradouro": "Avenida_x0020_Brasil",
    "ds_imovel_tipologia": "PROLETARIO_x0020_CASA_x002F_APTO", "area": 49, "valor_m2": 1510.2,
}


class ConsolidaTest(unittest.TestCase):
    def test_unifica_cabecalhos_decodifica_e_tipa(self):
        with tempfile.TemporaryDirectory() as pasta:
            raw = Path(pasta)
            pd.DataFrame([{"ano": 2011, "mes": 7, **COMUM, **ANTIGO, "parte_transferida": "_x0031_00"}]) \
                .to_excel(raw / "ITBI_TRANSACOES_PERIODO_2011_2018.xlsx", index=False)
            pd.DataFrame([{"ano": 2025, "mes": 1, **COMUM, **NOVO, "parte_transferida": "_x0031_00_x002C_00"}]) \
                .to_excel(raw / "ITBI_TRANSACOES_2025_diante.xlsx", index=False)
            itbi = consolida(raw, raw / "itbi.parquet")

        self.assertEqual(list(itbi.columns), ESQUEMA)
        self.assertEqual(itbi.ano.tolist(), [2011, 2025])  # ordenado por ano/mês
        antigo, novo = itbi.iloc[0], itbi.iloc[1]
        self.assertEqual(antigo.logradouro, "Avenida Brasil")
        self.assertEqual(antigo.tipologia, "PROLETARIO CASA/APTO")
        self.assertEqual(antigo.numero, 23406)
        self.assertEqual(antigo.cl, "087049")              # mesmo formato do CadLog
        self.assertEqual(antigo.cod_tipologia, "81")
        self.assertEqual(antigo.valor_declarado_brl, 74000)
        self.assertEqual(novo.valor_declarado_brl, 150337.5)
        self.assertEqual(novo.parte_transferida_pct, 100.0)  # vírgula decimal
        self.assertTrue(pd.isna(novo.bairro))                # vazio vira nulo


if __name__ == "__main__":
    unittest.main()
