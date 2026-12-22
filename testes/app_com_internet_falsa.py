# -*- coding: utf-8 -*-
"""Liga o app de verdade, só que apontando para a internet de mentira do teste (nunca vai dentro do APK)."""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.getcwd())
try:
    import main_original as principal  # no Android: o main.py do app, guardado com outro nome
except ImportError:
    import main as principal
import anthropic
import pesquisador as p

if len(sys.argv) > 1:
    base = sys.argv[1]
else:
    with open(os.path.join(AQUI, "internet_falsa.txt")) as arquivo:
        base = arquivo.read().strip()
assert "pesquisador" in p.requests.__version__, "o teste precisa usar o requests do Android"
p.OPENALEX_URL, p.BDTD_API_URL, p.OASISBR_API_URL = base + "/works", base + "/bdtd", base + "/oasisbr"
p.EUROPEPMC_API_URL, p.DOAJ_API_URL, p.ZENODO_API_URL = base + "/europepmc", base + "/doaj/", base + "/zenodo"
anthropic.API_BASE = base
p.host_publico = lambda host: True
p.LEITURA_PAUSA_ENTRE_PEDIDOS = 0.05
principal.preparar_para_o_celular()
p.main(argv=[])
os._exit(0)
