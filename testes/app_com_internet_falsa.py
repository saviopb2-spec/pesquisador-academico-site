# -*- coding: utf-8 -*-
"""Liga o app de verdade, só que apontando para a internet de mentira do teste (nunca vai dentro do APK)."""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.getcwd())
try:
    import servico_original as servico  # no Android: o servico.py do app, guardado com outro nome
except ImportError:
    try:
        import servico
    except ImportError:
        servico = None  # APK antigo, em que o programa rodava junto com a janela
import anthropic
import pesquisador as p


def ajuste(nome):
    try:
        with open(os.path.join(AQUI, nome)) as arquivo:
            return arquivo.read().strip()
    except OSError:
        return ""


base = sys.argv[1] if len(sys.argv) > 1 else ajuste("internet_falsa.txt")
assert base and "pesquisador" in p.requests.__version__, "o teste precisa usar o requests do Android"
p.OPENALEX_URL, p.BDTD_API_URL, p.OASISBR_API_URL = base + "/works", base + "/bdtd", base + "/oasisbr"
p.EUROPEPMC_API_URL, p.DOAJ_API_URL, p.ZENODO_API_URL = base + "/europepmc", base + "/doaj/", base + "/zenodo"
anthropic.API_BASE = base
p.host_publico = lambda host: True
p.LEITURA_PAUSA_ENTRE_PEDIDOS = 0.05
if ajuste("inatividade.txt"):  # segundos sem uso até o programa se desligar (de verdade são 20 minutos)
    p.INATIVIDADE_LIMITE, p.VIGIA_INTERVALO = float(ajuste("inatividade.txt")), 5
if servico:
    servico.principal()
import main_original
main_original.preparar_para_o_celular()
p.main(argv=[])
os._exit(0)
