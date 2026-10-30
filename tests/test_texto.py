import unittest

import pandas as pd

from src.texto import desescapa_excel, normaliza, normaliza_logradouro


class TextoTest(unittest.TestCase):
    def test_desescapa_excel(self):
        serie = pd.Series(["Rua_x0020_Leocádio", "PROLETARIO_x0020_CASA_x002F_APTO", None], dtype="string")
        self.assertEqual(desescapa_excel(serie).tolist()[:2], ["Rua Leocádio", "PROLETARIO CASA/APTO"])

    def test_normaliza(self):
        self.assertEqual(normaliza("  Praça  São Salvador, 12 "), "PRACA SAO SALVADOR 12")
        self.assertEqual(normaliza(None), "")

    def test_logradouro_expande_abreviacoes(self):
        casos = {
            "RUA ALM ARY RONGEL": "RUA ALMIRANTE ARY RONGEL",
            "Rua Almirante Ary Rongel": "RUA ALMIRANTE ARY RONGEL",
            "AVN GAL SAN MARTIN": "AVENIDA GENERAL SAN MARTIN",
            "ETR DOS BANDEIRANTES": "ESTRADA DOS BANDEIRANTES",
            "Rua Dr. Satamini": "RUA DOUTOR SATAMINI",
            "AVN TTECEL MUNIZ DE ARAGAO": "AVENIDA TENENTE CORONEL MUNIZ DE ARAGAO",
        }
        for entrada, esperado in casos.items():
            self.assertEqual(normaliza_logradouro(entrada), esperado, entrada)

    def test_logradouro_desfaz_inversao_de_2025(self):
        self.assertEqual(normaliza_logradouro("AVN DE N S COPACABANA"), "AVENIDA NOSSA SENHORA DE COPACABANA")
        self.assertEqual(normaliza_logradouro("RUA DA BARAO TORRE"), "RUA BARAO DA TORRE")
        # Já na ordem certa: não mexe.
        self.assertEqual(normaliza_logradouro("PRACA DO BARAO DE DRUMMOND"), "PRACA DO BARAO DE DRUMMOND")

    def test_logradouro_remove_parenteses_truncados(self):
        self.assertEqual(normaliza_logradouro("RUA NAUM ALVES DE SOUZA(DRAMATUR"), "RUA NAUM ALVES DE SOUZA")
        self.assertEqual(normaliza_logradouro(None), "")


if __name__ == "__main__":
    unittest.main()
