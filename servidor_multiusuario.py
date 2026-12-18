"""
Pesquisador Academico - modo "site compartilhado"
===================================================

Este arquivo NAO modifica o pesquisador.py. Ele importa tudo de la (a logica
de pesquisa, o HTML da tela, a geracao de relatorio, etc.) e acrescenta só o
que falta para varias pessoas usarem o MESMO site publicado, ao mesmo tempo,
sem uma atrapalhar a outra:

  - cada visitante ganha sua propria "sessao" (um cookie no navegador dele);
  - cada sessao tem sua propria chave de API (nunca compartilhada);
  - cada sessao tem sua propria pasta de relatorios (ninguem ve pesquisa de
    outra pessoa);
  - uma pessoa pesquisando nao trava a pesquisa de outra.

Como usar depois de publicado num servico de hospedagem:
    python servidor_multiusuario.py

O servico de hospedagem informa a porta pela variavel de ambiente PORT
(todos os servicos comuns fazem isso automaticamente).
"""

import contextvars
import http.cookies
import http.server
import os
import re
import secrets
import threading
from urllib.parse import unquote, urlparse

import pesquisador as pa


# =============================================================================
# 1) Isolamento da pasta de relatorios: cada sessao tem a sua.
#    (Todas as funcoes dentro de pesquisador.py chamam "pasta_resultados()"
#    pelo nome; trocando essa funcao no modulo, todas elas passam a usar a
#    versao de baixo automaticamente, sem precisar editar pesquisador.py.)
# =============================================================================

_sessao_atual = contextvars.ContextVar("sessao_atual", default=None)
PASTA_SESSOES = pa.PASTA_DO_PROGRAMA / "resultados_sessoes"


def _pasta_resultados_da_sessao():
    sid = _sessao_atual.get()
    if not sid:
        # Nao deveria acontecer durante um pedido normal; e so uma rede de seguranca.
        sid = "_sem_sessao"
    return PASTA_SESSOES / sid


pa.pasta_resultados = _pasta_resultados_da_sessao


# =============================================================================
# 2) Gerenciador de sessoes: uma "AplicativoWeb" (a classe que ja existe no
#    pesquisador.py) por amigo, guardada num dicionario em memoria.
# =============================================================================

MAXIMO_SESSOES = int(os.environ.get("PESQUISADOR_MAX_SESSOES", "80"))
COOKIE_NOME = "pa_sessao"


class GerenciadorSessoes:
    def __init__(self):
        self._trava = threading.Lock()
        self._sessoes = {}  # id da sessao (string) -> pa.AplicativoWeb

    def obter_ou_criar(self, sid_pedido):
        """Devolve (app, sid). Se sid_pedido já tiver uma sessão, reaproveita.
        Senão, cria uma sessão nova (reaproveitando o id do cookie se ele veio
        vazio só porque a sessão tinha sido esquecida por inatividade)."""
        with self._trava:
            if sid_pedido:
                app = self._sessoes.get(sid_pedido)
                if app is not None:
                    return app, sid_pedido
            if len(self._sessoes) >= MAXIMO_SESSOES:
                self._descartar_mais_antiga_sem_trava()
            sid = sid_pedido or secrets.token_urlsafe(24)
            app = pa.AplicativoWeb(chave=None, origem_chave=None, aviso_chave="")
            self._sessoes[sid] = app
            return app, sid

    def _descartar_mais_antiga_sem_trava(self):
        if not self._sessoes:
            return
        sid_antigo = min(self._sessoes, key=lambda k: self._sessoes[k].ultimo_sinal)
        del self._sessoes[sid_antigo]

    def limpar_inativas(self):
        """Chamado periodicamente (mesmo ritmo do vigia original). Libera memória
        das sessões que ninguém usa mais, exatamente com a mesma regra de
        inatividade que o programa já usa no computador do dono."""
        with self._trava:
            inativas = [sid for sid, app in self._sessoes.items()
                        if app.deve_encerrar_por_inatividade()]
            for sid in inativas:
                del self._sessoes[sid]
            total = len(self._sessoes)
        return len(inativas), total


GERENCIADOR = GerenciadorSessoes()


# =============================================================================
# 2.5) Botão "Baixar relatório": o original só tem "Abrir o relatório completo"
#      (abre numa aba, pra ver na tela). No site, cada amigo também precisa
#      conseguir salvar o relatório no celular/computador dele, já que os
#      arquivos no servidor podem ser apagados quando o site hiberna (plano
#      gratuito). Aqui a gente pega o HTML que o pesquisador.py já gera e só
#      acrescenta um botão e uns links a mais — sem editar pesquisador.py.
# =============================================================================

_BOTAO_ABRIR = ('<a id="link-relatorio" class="botao principal grande" href="#" target="_blank" '
                'rel="noopener">Abrir o relatório completo</a>')
_BOTAO_ABRIR_E_BAIXAR = (_BOTAO_ABRIR +
    '<a id="link-relatorio-baixar" class="botao grande" href="#" download>Baixar relatório</a>')

_JS_RESULTADO_ORIGINAL = ("if (String(res.relatorio_url).indexOf('/relatorio/') === 0) "
                          "{ $('link-relatorio').href = res.relatorio_url; }")
_JS_RESULTADO_NOVO = (_JS_RESULTADO_ORIGINAL +
    " if (String(res.relatorio_url).indexOf('/relatorio/') === 0) "
    "{ $('link-relatorio-baixar').href = res.relatorio_url.replace('/relatorio/', '/baixar/'); }")

_JS_ANTERIORES_ORIGINAL = "if (String(a.url).indexOf('/relatorio/') === 0) { link.href = a.url; }"
_JS_ANTERIORES_NOVO = (_JS_ANTERIORES_ORIGINAL +
    " if (String(a.url).indexOf('/relatorio/') === 0) { "
    "var baixar = criar('a', 'dica-inline', 'baixar'); baixar.href = a.url.replace('/relatorio/', '/baixar/'); "
    "baixar.setAttribute('download', ''); li.appendChild(document.createTextNode(' \\u00b7 ')); "
    "li.appendChild(baixar); }")


def _pagina_app_com_download(token):
    """O mesmo pagina_app(token) do pesquisador.py, com um botão/link de
    download a mais colado por cima (substituição de texto simples). Se o
    HTML original mudar numa versão futura e esses trechos não baterem mais,
    o site continua funcionando normalmente — só sem o botão extra."""
    html = pa.pagina_app(token)
    html = html.replace(_BOTAO_ABRIR, _BOTAO_ABRIR_E_BAIXAR, 1)
    html = html.replace(_JS_RESULTADO_ORIGINAL, _JS_RESULTADO_NOVO, 1)
    html = html.replace(_JS_ANTERIORES_ORIGINAL, _JS_ANTERIORES_NOVO, 1)
    return html


_NOME_INVALIDO = re.compile(r"[^A-Za-z0-9_-]+")


def _nome_amigavel_do_download(pasta, arquivo):
    """Nome de arquivo mais legível pro download (em vez de 'relatorio.html')."""
    m = pa.NOME_PASTA.match(pasta)
    base = _NOME_INVALIDO.sub("-", m.group(7)).strip("-") if m else "relatorio"
    base = base or "relatorio"
    sufixo = ""
    m2 = pa.ARQUIVO_RELATORIO.match(arquivo)
    if m2 and m2.group(1):
        sufixo = f"-mais-buscas-{m2.group(1)}"
    return f"relatorio-{base}{sufixo}.html"


# =============================================================================
# 3) O manipulador HTTP: igual ao original, só trocando "qual é a sessão de
#    quem está pedindo" e liberando o acesso vindo de fora do computador
#    (o original só aceitava 127.0.0.1/localhost de propósito).
# =============================================================================

HOSPEDAGEM_HTTPS = os.environ.get("PESQUISADOR_HTTPS", "1") != "0"


class ManipuladorWebCompartilhado(pa.ManipuladorWeb):
    _sessao_id_desta_pagina = None
    _definir_cookie = False

    def do_GET(self):
        self._sessao_id_desta_pagina = None
        self._definir_cookie = False
        caminho = urlparse(self.path).path
        if caminho in ("/", "/index.html"):
            self.app.registrar_sinal()
            pagina = _pagina_app_com_download(self.app.token)
            return self._responder(200, pagina.encode("utf-8"), "text/html; charset=utf-8", pa.CSP_APP)
        if caminho.startswith("/baixar/"):
            self.app.registrar_sinal()
            partes = caminho.split("/")
            if len(partes) == 4:
                pasta, arquivo_pedido = unquote(partes[2]), unquote(partes[3])
                arquivo = self.app.arquivo_relatorio(pasta, arquivo_pedido)
                if arquivo is not None:
                    nome = _nome_amigavel_do_download(pasta, arquivo_pedido)
                    extras = {"Content-Disposition": f'attachment; filename="{nome}"'}
                    return self._responder(200, arquivo.read_bytes(), "text/html; charset=utf-8",
                                           pa.CSP_RELATORIO, extra_headers=extras)
            return self._texto(404, "Relatório não encontrado.")
        return super().do_GET()

    def do_POST(self):
        self._sessao_id_desta_pagina = None
        self._definir_cookie = False
        return super().do_POST()

    def _host_valido(self):
        # O original só deixa 127.0.0.1/localhost passarem (program local).
        # Aqui é de propósito um site público, então qualquer endereço serve.
        return True

    def _id_sessao_do_pedido(self):
        bruto = self.headers.get("Cookie")
        if not bruto:
            return None
        bolo = http.cookies.SimpleCookie()
        try:
            bolo.load(bruto)
        except Exception:
            return None
        item = bolo.get(COOKIE_NOME)
        if item is None:
            return None
        valor = item.value or ""
        if not valor or len(valor) > 64 or not all(c.isalnum() or c in "-_" for c in valor):
            return None
        return valor

    @property
    def app(self):
        if self._sessao_id_desta_pagina is None:
            pedido = self._id_sessao_do_pedido()
            app_sessao, sid = GERENCIADOR.obter_ou_criar(pedido)
            self._sessao_id_desta_pagina = sid
            self._definir_cookie = (pedido != sid)
        _sessao_atual.set(self._sessao_id_desta_pagina)
        return GERENCIADOR._sessoes[self._sessao_id_desta_pagina]

    def _executar(self, nome, dados):
        # Igual ao original, só que "Encerrar programa" aqui nunca derruba o
        # servidor inteiro (isso afetaria todo mundo que estiver usando o
        # site ao mesmo tempo). Só esquece a sessão de quem clicou.
        self.app.registrar_sinal()
        metodo = getattr(self.app, nome)
        status = 200
        try:
            resposta = metodo() if dados is None else metodo(dados)
        except pa.ErroAmigavel as erro:
            resposta = {"ok": False, "erro": str(erro), "precisa_chave": isinstance(erro, pa.ErroChaveInvalida)}
        except Exception as erro:
            status = 500
            resposta = {"ok": False, "erro": f"Erro inesperado no programa: {type(erro).__name__}: {str(erro)[:300]}"}
        self._json(status, resposta)
        if nome == "api_encerrar":
            with GERENCIADOR._trava:
                GERENCIADOR._sessoes.pop(self._sessao_id_desta_pagina, None)

    def _responder(self, status, corpo, tipo, csp=None, extra_headers=None):
        self.send_response(status)
        if self._definir_cookie:
            bolo = http.cookies.SimpleCookie()
            bolo[COOKIE_NOME] = self._sessao_id_desta_pagina
            bolo[COOKIE_NOME]["path"] = "/"
            bolo[COOKIE_NOME]["httponly"] = True
            bolo[COOKIE_NOME]["samesite"] = "Lax"
            if HOSPEDAGEM_HTTPS:
                bolo[COOKIE_NOME]["secure"] = True
            self.send_header("Set-Cookie", bolo[COOKIE_NOME].OutputString())
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if csp:
            self.send_header("Content-Security-Policy", csp)
        if extra_headers:
            for chave, valor in extra_headers.items():
                self.send_header(chave, valor)
        self.end_headers()
        self.wfile.write(corpo)


class ServidorCompartilhado(http.server.ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


# =============================================================================
# 4) Ponto de entrada para hospedagem.
# =============================================================================

def _vigia_sessoes(parar):
    while not parar.wait(pa.VIGIA_INTERVALO):
        GERENCIADOR.limpar_inativas()


def rodar_hospedado():
    porta = int(os.environ.get("PORT", "8765"))
    PASTA_SESSOES.mkdir(parents=True, exist_ok=True)
    servidor = ServidorCompartilhado(("0.0.0.0", porta), ManipuladorWebCompartilhado)
    print(f"Pesquisador Academico (site compartilhado) ouvindo na porta {porta}...")
    parar = threading.Event()
    fio_vigia = threading.Thread(target=_vigia_sessoes, args=(parar,), daemon=True)
    fio_vigia.start()
    try:
        servidor.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        parar.set()
        servidor.server_close()


if __name__ == "__main__":
    rodar_hospedado()
