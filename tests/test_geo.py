import json
import unittest

import pandas as pd

from src import bairros, coordenadas, kepler


def quadrado(x0, y0, lado, nome, ra="BOTAFOGO", ap="2", buraco=None):
    aneis = [[[x0, y0], [x0 + lado, y0], [x0 + lado, y0 + lado], [x0, y0 + lado], [x0, y0]]]
    if buraco:
        bx, by, bl = buraco
        aneis.append([[bx, by], [bx, by + bl], [bx + bl, by + bl], [bx + bl, by], [bx, by]])
    return {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": aneis},
            "properties": {"nome": nome, "codbairro": "001", "regiao_adm": ra, "codra": 1, "area_plane": ap}}


MALHA = {"type": "FeatureCollection", "features": [
    quadrado(0, 0, 1, "Botafogo", buraco=(0.4, 0.4, 0.2)),
    quadrado(1, 0, 1, "Tijuca", ra="TIJUCA"),
    quadrado(0, 1, 1, "Brás de Pina", ra="PENHA", ap="3"),
]}

PORTAS = pd.DataFrame({"cl": ["000001"] * 3, "numero": [10, 20, 31],
                       "lon": [0.10, 0.20, 0.31], "lat": [0.5, 0.5, 0.5]})
TRECHOS = pd.DataFrame({
    "cl": ["000001", "000002", "000003", "000003"],
    "np_ini_par": [2, 100, 2, 1000], "np_fin_par": [40, 200, 10, 2000],
    "np_ini_imp": [1, 101, 1, 1001], "np_fin_imp": [39, 199, 9, 1999],
    "lon": [0.2, 0.7, 0.0, 0.5], "lat": [0.5, 0.7, 0.0, 0.5],  # cl 3: trechos a ~78 km
}).astype({c: "Int64" for c in ["np_ini_par", "np_fin_par", "np_ini_imp", "np_fin_imp"]})


class CoordenadasTest(unittest.TestCase):
    def resolve(self, cl, numero):
        enderecos = pd.DataFrame({"cl": [cl], "numero": pd.array([numero], dtype="Int64")})
        achado = coordenadas.por_endereco(enderecos, PORTAS, TRECHOS)
        return None if achado.empty else achado.iloc[0]

    def test_cascata(self):
        self.assertEqual(self.resolve("000001", 20).fonte_coord, "porta")
        proxima = self.resolve("000001", 24)  # par: vai para 20, não para 31
        self.assertEqual((proxima.fonte_coord, proxima.lon), ("porta_proxima", 0.20))
        self.assertEqual(self.resolve("000001", 37).fonte_coord, "porta_proxima")  # 31, a 6 números
        self.assertEqual(self.resolve("000001", 13).fonte_coord, "trecho")  # 18 números da 31
        self.assertEqual(self.resolve("000002", 150).fonte_coord, "trecho")
        self.assertEqual(self.resolve("000002", 0).fonte_coord, "logradouro")  # sem número
        self.assertIsNone(self.resolve("000003", 0))  # rua extensa demais para usar o centro
        self.assertIsNone(self.resolve("999999", 10))  # cl desconhecido


class BairrosTest(unittest.TestCase):
    def test_tabela_zona_por_ra(self):
        tabela = bairros.tabela(MALHA)
        self.assertEqual(tabela.loc["BOTAFOGO", "zona"], "Zona Sul")
        self.assertEqual(tabela.loc["TIJUCA", "zona"], "Zona Norte")  # exceção da RA
        self.assertEqual(tabela.loc["BRAS DE PINA", "area_planejamento"], "AP3")
        self.assertAlmostEqual(tabela.loc["TIJUCA", "lon_centro"], 1.5)

    def test_de_para_pelo_nome(self):
        tabela = bairros.tabela(MALHA)
        declarado = pd.Series(["Botafogo", "BRAZ DE PINA", "INEXISTENTE", ""])
        self.assertEqual(bairros.por_nome(declarado, tabela).tolist(), ["BOTAFOGO", "BRAS DE PINA", "", ""])

    def test_ponto_em_poligono(self):
        lon = [0.2, 0.5, 1.5, 0.5, 5.0]
        lat = [0.2, 0.5, 0.5, 1.5, 5.0]
        esperado = ["BOTAFOGO", "", "TIJUCA", "BRAS DE PINA", ""]  # (0.5, 0.5) cai no buraco
        self.assertEqual(bairros.por_coordenada(lon, lat, MALHA).tolist(), esperado)


class KeplerTest(unittest.TestCase):
    def test_payload_categorias_em_ordem_alfabetica(self):
        pontos = pd.DataFrame({"lat": [0.1, 0.2], "lon": [0.1, 0.2], "cor": ["trecho", "porta"],
                               **{c: ["x", "y"] for c in kepler.TOOLTIP}})
        payload = kepler.payload(pontos, "fonte_coord", 0.5, 3, MALHA, bairros.tabela(MALHA))
        json.dumps(payload, allow_nan=False)
        faixa = payload["config"]["config"]["visState"]["layers"][0]["config"]["visConfig"]["colorRange"]
        cores = kepler.CATEGORIAS["fonte_coord"]
        self.assertEqual(faixa["colors"], [cores["porta"], cores["trecho"]])
        self.assertEqual([d["info"]["id"] for d in payload["datasets"]], ["itbi", "bairros"])
        self.assertFalse(payload["config"]["config"]["visState"]["layers"][1]["config"]["visConfig"]["filled"])

    def test_bairros_preenchidos_pela_zona(self):
        pontos = pd.DataFrame({"lat": [0.1], "lon": [0.1], "cor": ["Zona Sul"],
                               **{c: ["x"] for c in kepler.TOOLTIP}})
        payload = kepler.payload(pontos, "zona", 0.5, 10, MALHA, bairros.tabela(MALHA))
        camada = payload["config"]["config"]["visState"]["layers"][1]
        visual, zonas = camada["config"]["visConfig"], kepler.CATEGORIAS["zona"]
        self.assertTrue(visual["filled"])
        self.assertEqual(visual["opacity"], kepler.OPACIDADE_ZONA)
        self.assertEqual(camada["visualChannels"]["colorField"]["name"], "zona")
        # Mesma cor da zona nos pontos e nos polígonos, em ordem alfabética.
        self.assertEqual(visual["colorRange"]["colors"], [zonas[z] for z in sorted(zonas)])

    def test_posicao(self):
        self.assertEqual(kepler.posicao(pd.Series([10, 1000, 20])).tolist(), [0, 1, 0.5])


if __name__ == "__main__":
    unittest.main()
