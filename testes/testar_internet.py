# -*- coding: utf-8 -*-
"""Consulta as bases DE VERDADE com as peças do Android (mesma versão do Python do app). Só leitura, sem IA."""
import os, ssl, socket, sys, time, traceback
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import requests, pesquisador as p
assert "pesquisador" in requests.__version__
print("Python", sys.version.split()[0], "| leitor de PDF", getattr(p.pypdf, "__version__", None))
pesquisa = {"perfil": "grupo", "descricao": "serpentes em cidades", "assuntos": ["serpentes em áreas urbanas"], "exclusoes": [], "ano_minimo": 2010, "fontes_extras": True, "leitura": True}

def tentar(nome, f):
    t = time.time()
    try: print(f"OK    | {nome}: {f()}  ({time.time() - t:.1f}s)", flush=True)
    except Exception as e: print(f"FALHA | {nome}: {type(e).__name__}: {str(e)[:200]}  ({time.time() - t:.1f}s)", flush=True)

achados = []
def openalex():
    d = p.openalex_get({"search": "serpentes áreas urbanas", "per_page": 100, "select": p.CAMPOS_OPENALEX, "filter": "open_access.is_oa:true"}, espera_inicial=1.0)
    achados.extend(p.converter_trabalho(x) for x in d["results"]); return f"{len(d['results'])} trabalhos"
tentar("OpenAlex", openalex)
r = requests.get(p.OPENALEX_URL, params={"search": "educação ambiental", "per_page": 100, "select": p.CAMPOS_OPENALEX}, headers=p._cabecalhos(), timeout=40, stream=True)
bruto = sum(len(x) for x in r._ler_da_rede(65536)); r.close(); inteiro = len(requests.get(p.OPENALEX_URL, params={"search": "educação ambiental", "per_page": 100, "select": p.CAMPOS_OPENALEX}, headers=p._cabecalhos(), timeout=40).content)
print(f"      dados de uma busca: {inteiro // 1024} KB sem compactar, {bruto // 1024} KB compactado ({r.headers.get('Content-Encoding')})")
tentar("BDTD", lambda: f"{len(p.bdtd_buscar('serpentes urbanas', 5, pesquisa))} trabalhos")
for nome in ("oasisbr_buscar", "europepmc_buscar", "doaj_buscar", "zenodo_buscar"):
    f = getattr(p, nome, None)
    if f: tentar(nome, lambda f=f: f"{len(f('serpentes urbanas', pesquisa, requests, {}))} trabalhos")
b = p.Baixador(); lidos = 0
for a in [x for x in achados if x["pdf_url"]][:14]:
    def ler(a=a):
        global lidos
        tipo, dados, final, _ = b.baixar(a["pdf_url"])
        if tipo == "pdf":
            pags, total = p.extrair_paginas_pdf(dados); letras = sum(len(t) for _, t in pags)
        else: total, letras = "-", len(p.decodificar_html(dados))
        lidos += 1; return f"{tipo}, {len(dados) // 1024} KB, páginas {total}, {letras} letras"
    tentar(a["pdf_url"][:90], ler)
print("textos lidos:", lidos)
print("\n== Certificados: sites brasileiros que só passam sem o modo 'estrito' do Python novo")
frouxo = requests._contexto_ssl(); frouxo.verify_flags &= ~ssl.VERIFY_X509_STRICT
def aperto(host, ctx):
    try:
        with socket.create_connection((host, 443), 12) as s, ctx.wrap_socket(s, server_hostname=host): return "ok"
    except ssl.SSLError as e: return "certificado: " + str(getattr(e, "verify_message", e))[:80]
    except OSError as e: return "sem conexão"
for h in """www.scielo.br bdtd.ibict.br oasisbr.ibict.br teses.usp.br www.teses.usp.br repositorio.unesp.br repositorio.ufmg.br lume.ufrgs.br repositorio.ufsc.br periodicos.ufsc.br repositorio.unb.br repositorio.ufpe.br repositorio.ufba.br repositorio.ufc.br repositorio.ufrn.br tede.ufam.edu.br repositorio.ufam.edu.br repositorio.ufpa.br repositorio.inpa.gov.br www.arca.fiocruz.br www.alice.cnptia.embrapa.br www.infoteca.cnptia.embrapa.br repositorio.unir.br ri.unir.br periodicos.ifro.edu.br repositorio.ifro.edu.br seer.ufrgs.br revistas.usp.br periodicos.ufmg.br repositorio.ufu.br repositorio.ufla.br www.locus.ufv.br repositorio.unicamp.br ojs.unir.br periodicos.unir.br""".split():
    a, c = aperto(h, requests._CONTEXTO_SSL), aperto(h, frouxo)
    print(f"{'DIFERE' if a != c else 'igual '} | {h}: {a}" + (f"  ->  sem estrito: {c}" if a != c else ""), flush=True)
