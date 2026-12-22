# -*- coding: utf-8 -*-
"""Uma "internet" de mentira para o teste: bases de artigos, sites com PDF e a IA, inclusive com falhas de conexão."""
import gzip, http.server, io, json, re, socket, threading, time, urllib.parse
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
FALHAR = {"ligado": True}; CONTAGEM = {}; LENTIDAO_IA = {"s": 0.0}; REGISTRO = []; trava = threading.Lock()

def pdf(titulo, paginas=4):
    b = io.BytesIO(); c = canvas.Canvas(b, pagesize=A4)
    for p in range(paginas):
        t = c.beginText(50, 800); t.setFont("Helvetica", 11); t.textLine(f"{titulo} - parte {p+1}")
        for i in range(45): t.textLine(f"A maioria das serpentes aparece em áreas urbanas durante a estação chuvosa, linha {p*45+i}.")
        c.drawText(t); c.showPage()
    c.save(); return b.getvalue()
PDF = pdf("Serpentes em áreas urbanas")

def indice(t):
    d = {}
    for i, p in enumerate(t.split()): d.setdefault(p, []).append(i)
    return d
def obra(n, consulta, base):
    links = {0: f"{base}/pdf/educação ambiental/serpentes na cidade.pdf", 1: f"{base}/vai-minusculo/{n}", 2: f"{base}/pagina/{n}", 3: f"{base}/pdf-cai/{n}.pdf", 4: f"{base}/pdf/normal-{n}.pdf", 5: f"{base}/bloqueado/{n}"}
    return {"id": f"https://openalex.org/W{n}", "doi": f"https://doi.org/10.9999/teste.{n}", "title": f"Serpentes em cidades: estudo {n} ({consulta})", "publication_year": 2012 + n % 14, "language": "pt" if n % 2 else "en", "type": "article",
      "cited_by_count": n % 90, "is_retracted": n % 37 == 0, "authorships": [{"author": {"display_name": f"Ana Souza {n}"}, "countries": ["BR"] if n % 3 else ["US"]}],
      "primary_location": {"landing_page_url": f"{base}/pagina/{n}", "source": {"display_name": "Revista de Herpetologia"}}, "open_access": {"is_oa": True, "oa_url": links[n % 6]},
      "best_oa_location": {"pdf_url": links[n % 6], "landing_page_url": None}, "abstract_inverted_index": indice(f"Este estudo {n} analisa acidentes com serpentes em áreas urbanas do Brasil e o manejo feito pela população. " * 4)}

class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def corta(self, b=b""):
        self.wfile.write(b); self.wfile.flush(); self.close_connection = True
        try: self.connection.shutdown(socket.SHUT_RDWR)
        except OSError: pass
    def manda(self, corpo, tipo="application/json; charset=utf-8", st=200, extra=()):
        if not isinstance(corpo, bytes): corpo = json.dumps(corpo, ensure_ascii=False).encode()
        self.send_response(st); self.send_header("content-type", tipo)
        if "gzip" in (self.headers.get("Accept-Encoding") or "") and len(corpo) > 500 and "pdf" not in tipo:
            corpo = gzip.compress(corpo); self.send_header("content-encoding", "gzip")
        for k, v in extra: self.send_header(k, v)
        self.send_header("content-length", str(len(corpo))); self.send_header("Connection", "close"); self.end_headers(); self.wfile.write(corpo); self.close_connection = True
    def vez(self, nome):
        with trava: CONTAGEM[nome] = CONTAGEM.get(nome, 0) + 1; return CONTAGEM[nome]
    def do_GET(self):
        u = urllib.parse.urlsplit(self.path); q = urllib.parse.parse_qs(u.query); c = urllib.parse.unquote(u.path); base = f"http://{self.headers['Host']}"; REGISTRO.append(c)
        if c == "/works":
            v = self.vez("openalex")
            if "openalex:" in (q.get("filter") or [""])[0]: return self.manda({"results": []})
            if FALHAR["ligado"] and v == 2: return self.corta(b"HTTP/1.1 200 OK\r\nContent-Length: 90000\r\n\r\n{\"results\": [")   # caiu no meio
            if FALHAR["ligado"] and v == 4: return self.corta()                                                                   # caiu antes de responder
            busca = (q.get("search") or q.get("filter") or ["x"])[0][:40]; ini = v * 40
            return self.manda({"meta": {"count": 40}, "results": [obra(ini + i, busca, base) for i in range(25)]})
        if c == "/bdtd":
            v = self.vez("bdtd"); return self.manda({"status": "OK", "resultCount": 3, "records": [{"id": f"UFAM_{v}{i}", "title": f"Dissertação sobre serpentes urbanas {v}{i}", "primaryAuthors": ["Lima, João [UFAM]"], "publicationDates": ["2019"], "summary": ["Serpentes em Manaus e a convivência com pessoas. " * 5], "urls": [{"url": f"{base}/pagina/{v}{i}"}], "formats": ["masterThesis"], "languages": ["por"], "institutions": ["UFAM"]} for i in range(3)]})
        if c == "/oasisbr": return self.manda({"status": "OK", "records": [{"id": f"o{self.vez('o')}", "title": "Ofidismo no Amazonas", "summary": ["Resumo sobre serpentes. " * 5], "languages": ["por"], "publicationDates": ["2020"], "urls": [{"url": f"{base}/pagina/77"}]}]})
        if c == "/europepmc": return self.manda({"hitCount": 0})
        if c.startswith("/doaj/"): return self.manda({"results": []})
        if c == "/zenodo": return self.manda({"hits": {"hits": []}})
        if c.startswith("/pdf/"): return self.manda(PDF, "application/pdf")
        if c.startswith("/pdf-cai/"): return self.corta(b"HTTP/1.1 200 OK\r\nContent-Type: application/pdf\r\nContent-Length: 999999\r\n\r\n" + PDF[:3000])
        if c.startswith("/vai-minusculo/"): return self.corta(b"HTTP/1.1 302 Found\r\nlocation: /pdf/destino.pdf\r\ncontent-length: 0\r\n\r\n")
        if c.startswith("/pagina/"): return self.manda(("<html><head><title>Artigo</title></head><body><article>" + "<p>As serpentes urbanas aparecem mais na estação chuvosa, segundo os moradores entrevistados neste estudo.</p>" * 120 + "</article></body></html>").encode(), "text/html; charset=utf-8")
        if c.startswith("/bloqueado/"): return self.manda(b"nao", "text/html", 403)
        if c.startswith("/v1/models/"): return self.manda({"id": c.rsplit("/", 1)[1]}) if self.headers.get("x-api-key") == "sk-ant-teste-valida" else self.manda({"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}}, st=401)
        return self.manda({"erro": c}, st=404)
    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); v = self.vez("ia"); m = d["messages"][0]["content"]
        if LENTIDAO_IA["s"]: time.sleep(LENTIDAO_IA["s"])
        if FALHAR["ligado"] and v in (1, 6): return self.corta()                                       # internet caiu
        if FALHAR["ligado"] and v == 3: return self.manda({"type": "error", "error": {"message": "Overloaded"}}, st=529, extra=[("retry-after", "1")])
        if '"consultas"' in m: r = {"consultas": [{"texto": f"serpentes área urbana {p}", "idioma": "pt", "assunto": 1 + i % 2} for i, p in enumerate("cidade manejo resgate chuva acidente educação fauna saúde jardim terreno mata rio casa rua".split())]}
        elif '"avaliacoes"' in m:
            ids = re.findall(r'"id": "([^"]+)"', m.split("Trabalhos a avaliar:")[1].split("Responda SOMENTE")[0])
            r = {"avaliacoes": [{"id": i, "notas_assuntos": {"A1": 5 + int(re.sub(r"\D", "", i) or 0) % 6, "A2": 3}, "aviso_nao_interessa": "", "motivo": "Trata de serpentes em áreas urbanas.", "titulo_pt": "", "resumo_pt": "Estudo sobre serpentes na cidade."} for i in ids]}
        elif '"trechos"' in m: r = {"notas_assuntos": {"A1": 9, "A2": 4}, "aviso_nao_interessa": "", "motivo": "Lido.", "objetivo": "Entender as serpentes na cidade.", "metodo": "Entrevistas.", "resultados": "Mais na chuva.", "limitacoes": "Não consta no texto lido.", "trechos": [{"original": "durante a estação chuvosa", "traducao": ""}]}
        elif '"termos"' in m: r = {"termos": [{"pt": f"serpentes {x}", "outros_pt": [], "en": [f"snakes {x}"]} for x in "urbanas manejo resgate acidente fauna chuva".split()], "combinacoes": [{"texto": '"serpentes" AND cidade', "idioma": "pt"}]}
        else: r = {"perguntas": []}
        self.manda({"content": [{"type": "text", "text": json.dumps(r, ensure_ascii=False)}], "usage": {"input_tokens": 100, "output_tokens": 50}, "stop_reason": "end_turn"})
class S(http.server.ThreadingHTTPServer):
    def handle_error(self, *a): pass
def ligar(): s = S(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start(); return s.server_address[1]
