# -*- coding: utf-8 -*-
"""
Substituto mínimo e 100% puro-Python do pacote "requests", usando só a
biblioteca padrão do Python (urllib, json, ssl).

Por que isso existe: no Android, o pacote "requests" de verdade arrasta
pacotes auxiliares (charset_normalizer, chardet, idna, urllib3, certifi)
que não conseguem ser instalados pela ferramenta de build do Android
(python-for-android) nesta versão - ela insiste em baixar uma versão do
"charset_normalizer" sem build pronto pra Android, não importa qual
versão do "requests" ou desses pacotes a gente peça.

Este arquivo substitui o "requests" de verdade só com o que o
Pesquisador Acadêmico realmente usa:
    requests.get(url, params=..., headers=..., timeout=...)
    requests.request(metodo, url, headers=..., json=..., timeout=...)
    requests.get(url, ..., stream=True, allow_redirects=False)   (leitura de PDFs)
    resposta.status_code / resposta.text / resposta.json() / resposta.iter_content(...)
    requests.exceptions.RequestException / .Timeout / .ConnectionError

NÃO é modificação do pesquisador.py - é só um "substituto" que fica no
lugar do pacote de verdade, do mesmo jeito que já fizemos com o pacote
"anthropic".
"""

from __future__ import annotations

import json as _json
import os as _os
import socket as _socket
import ssl as _ssl
import urllib.error
import urllib.parse
import urllib.request

__version__ = "0.0-pesquisador-android"


# =============================================================================
# Certificado (CA bundle) para validar HTTPS
# =============================================================================
# O Android não tem um local padrão de certificados como o Linux normal, então
# levamos nosso próprio pacote de certificados confiáveis (o mesmo que o
# pacote "certifi" usa) junto do programa.

_AQUI = _os.path.dirname(_os.path.abspath(__file__))
_CA_BUNDLE = _os.path.join(_AQUI, "cacert.pem")


def _contexto_ssl():
    try:
        if _os.path.isfile(_CA_BUNDLE):
            return _ssl.create_default_context(cafile=_CA_BUNDLE)
    except Exception:
        pass
    try:
        return _ssl.create_default_context()
    except Exception:
        return None


_CONTEXTO_SSL = _contexto_ssl()


# =============================================================================
# Exceções (mesmos nomes que o pacote "requests" de verdade usa)
# =============================================================================


class RequestException(Exception):
    """Classe-base de erro, igual ao requests.exceptions.RequestException."""


class ConnectionError(RequestException):  # noqa: A001 (nome igual ao do requests de propósito)
    pass


class Timeout(RequestException):
    pass


class HTTPError(RequestException):
    pass


class _ModuloExcecoes:
    RequestException = RequestException
    ConnectionError = ConnectionError
    Timeout = Timeout
    HTTPError = HTTPError


exceptions = _ModuloExcecoes()


# =============================================================================
# Abridor que NÃO segue redirecionamentos sozinho
# =============================================================================
# O pesquisador.py confere, a cada redirecionamento, se o novo endereço ainda é
# um site público seguro (função endereco_permitido), então ele mesmo precisa
# ver cada "pulo" de redirecionamento (301/302/...) em vez de o
# urllib resolver tudo escondido.


class _SemRedirecionamento(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # None = "não siga o redirecionamento sozinho"


def _abrir(pedido, timeout, seguir_redirecionamentos):
    if seguir_redirecionamentos:
        return urllib.request.urlopen(pedido, timeout=timeout, context=_CONTEXTO_SSL)
    opener = urllib.request.build_opener(_SemRedirecionamento(), urllib.request.HTTPSHandler(context=_CONTEXTO_SSL))
    return opener.open(pedido, timeout=timeout)


def _erro_de_rede(erro):
    """Transforma um erro de baixo nível (socket/urllib) num erro nosso, do jeito que o
    pesquisador.py espera (requests.exceptions.Timeout / .ConnectionError)."""
    if isinstance(erro, (_socket.timeout, TimeoutError)):
        return Timeout(str(erro) or "tempo esgotado")
    if isinstance(erro, urllib.error.URLError):
        motivo = getattr(erro, "reason", None)
        if isinstance(motivo, (_socket.timeout, TimeoutError)):
            return Timeout(str(erro))
        return ConnectionError(str(erro))
    if isinstance(erro, OSError):
        return ConnectionError(str(erro))
    return RequestException(str(erro))


# =============================================================================
# Resposta
# =============================================================================


class Response:
    """Parecido o bastante com requests.Response para o que o programa usa.

    Quando "bruta" é passado (modo stream=True), o conteúdo NÃO é lido de uma vez:
    fica guardado o objeto aberto da conexão, e os bytes só são lidos aos poucos,
    conforme .iter_content()/.content forem usados - do jeito que o programa espera
    pra poder cancelar downloads grandes demais ou lentos demais no meio do caminho.
    """

    def __init__(self, status_code, content=None, headers=None, url=None, bruta=None):
        self.status_code = status_code
        self._content = content
        self._bruta = bruta
        self.headers = headers or {}
        self.url = url
        self.ok = status_code < 400

    @property
    def content(self):
        if self._content is None:
            self._content = self._ler_tudo()
        return self._content or b""

    def _ler_tudo(self):
        if self._bruta is None:
            return b""
        try:
            return self._bruta.read()
        except (_socket.timeout, TimeoutError, OSError, urllib.error.URLError) as erro:
            raise _erro_de_rede(erro) from erro

    def iter_content(self, chunk_size=1):
        """Devolve os bytes aos poucos (nunca devolve um pedaço vazio - só para quando acabar),
        igual ao requests.Response.iter_content de verdade."""
        if self._bruta is not None:
            try:
                while True:
                    pedaco = self._bruta.read(chunk_size or 65536)
                    if not pedaco:
                        break
                    yield pedaco
            except (_socket.timeout, TimeoutError, OSError, urllib.error.URLError) as erro:
                raise _erro_de_rede(erro) from erro
            return
        conteudo = self.content
        for inicio in range(0, len(conteudo), chunk_size or 65536):
            yield conteudo[inicio: inicio + (chunk_size or 65536)]

    def close(self):
        if self._bruta is not None:
            try:
                self._bruta.close()
            except Exception:
                pass

    @property
    def text(self):
        codificacao = "utf-8"
        try:
            tipo = ""
            if self.headers:
                tipo = self.headers.get("Content-Type", "") or self.headers.get("content-type", "")
            if "charset=" in tipo:
                codificacao = tipo.split("charset=", 1)[1].split(";")[0].strip() or "utf-8"
        except Exception:
            pass
        try:
            return self.content.decode(codificacao)
        except (LookupError, UnicodeDecodeError):
            return self.content.decode("utf-8", errors="replace")

    def json(self, **kwargs):
        # Igual ao requests: dá erro (ValueError) se o corpo não for JSON válido.
        return _json.loads(self.text, **kwargs)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise HTTPError(f"Erro HTTP {self.status_code} em {self.url}")


# =============================================================================
# Montagem e envio do pedido
# =============================================================================


def _montar_url_com_parametros(url, params):
    if not params:
        return url
    # "params" pode vir como dicionário ({"chave": "valor"}) OU como lista/tupla
    # de pares (("chave", "valor"), ...) - a biblioteca "requests" de verdade
    # aceita os dois jeitos (o segundo é usado quando é preciso repetir a
    # mesma chave várias vezes, tipo "filter[0]=a&filter[1]=b").
    if isinstance(params, dict):
        pares = params.items()
    else:
        pares = params
    partes = []
    for chave, valor in pares:
        if valor is None:
            continue
        if isinstance(valor, (list, tuple, set)):
            for item in valor:
                partes.append((chave, item))
        else:
            partes.append((chave, valor))
    if not partes:
        return url
    consulta = urllib.parse.urlencode(partes, doseq=False)
    separador = "&" if "?" in url else "?"
    return url + separador + consulta


def request(method, url, params=None, headers=None, json=None, data=None, timeout=None,
            stream=False, allow_redirects=True, **_ignorados):
    """Equivalente simplificado de requests.request(...)."""
    url_completa = _montar_url_com_parametros(url, params)

    corpo = None
    cabecalhos = dict(headers or {})
    if json is not None:
        corpo = _json.dumps(json).encode("utf-8")
        cabecalhos.setdefault("Content-Type", "application/json")
    elif data is not None:
        if isinstance(data, dict):
            corpo = urllib.parse.urlencode(data).encode("utf-8")
        elif isinstance(data, str):
            corpo = data.encode("utf-8")
        elif isinstance(data, (bytes, bytearray)):
            corpo = bytes(data)

    pedido = urllib.request.Request(url_completa, data=corpo, headers=cabecalhos, method=method.upper())

    try:
        bruta = _abrir(pedido, timeout, allow_redirects)
        status = getattr(bruta, "status", None) or bruta.getcode()
        cabecalhos_resp = dict(bruta.headers)
        if stream:
            # Não lê o corpo agora - quem pediu stream=True vai ler aos poucos
            # (ou fechar sem ler, se só queria conferir o cabeçalho/redirecionamento).
            return Response(status, content=None, headers=cabecalhos_resp, url=url_completa, bruta=bruta)
        try:
            conteudo = bruta.read()
        finally:
            bruta.close()
        return Response(status, conteudo, cabecalhos_resp, url_completa)
    except urllib.error.HTTPError as erro:
        if stream:
            # Devolve a resposta de erro também em modo "stream" (o chamador pode
            # ler aos poucos ou simplesmente olhar o status_code e fechar).
            return Response(erro.code, content=None, headers=dict(erro.headers or {}), url=url_completa, bruta=erro)
        try:
            conteudo = erro.read()
        finally:
            try:
                erro.close()
            except Exception:
                pass
        cabecalhos_resp = {}
        try:
            cabecalhos_resp = dict(erro.headers or {})
        except Exception:
            pass
        return Response(erro.code, conteudo, cabecalhos_resp, url_completa)
    except (_socket.timeout, TimeoutError, urllib.error.URLError, OSError) as erro:
        raise _erro_de_rede(erro) from erro


def get(url, **kwargs):
    return request("GET", url, **kwargs)


def post(url, **kwargs):
    return request("POST", url, **kwargs)


def put(url, **kwargs):
    return request("PUT", url, **kwargs)


def delete(url, **kwargs):
    return request("DELETE", url, **kwargs)


def head(url, **kwargs):
    return request("HEAD", url, **kwargs)


def patch(url, **kwargs):
    return request("PATCH", url, **kwargs)
