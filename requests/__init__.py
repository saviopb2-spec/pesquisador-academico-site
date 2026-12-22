# -*- coding: utf-8 -*-
"""
Substituto do pacote "requests", só para a versão Android.
==========================================================

O "requests" de verdade depende de pacotes que a ferramenta que monta o app
(python-for-android) não consegue instalar no celular. Este arquivo faz o mesmo
papel usando apenas o que já vem com o Python, e só para o que o Pesquisador
Acadêmico usa:

    requests.get(url, params=..., headers=..., timeout=...)
    requests.get(url, ..., stream=True, allow_redirects=False)   (baixar PDFs)
    requests.request(metodo, url, headers=..., json=..., timeout=...)
    resposta.status_code / .headers / .content / .text / .json()
    resposta.iter_content(...) / .close()
    requests.exceptions.RequestException / Timeout / ConnectionError

Ele se comporta como o original nos pontos que já deram problema: links com
acento ou espaço, cabeçalhos em minúsculas, conteúdo compactado (gasta menos
internet) e conexão que cai no meio. O pesquisador.py não muda nada.
"""

from __future__ import annotations

import http.client as _http_client
import json as _json
import os as _os
import re as _re
import socket as _socket
import ssl as _ssl
import urllib.error
import urllib.parse
import urllib.request
import zlib as _zlib

__version__ = "0.1-pesquisador-android"

_TAMANHO_LEITURA = 65536


# =============================================================================
# Certificados para conferir os sites (HTTPS)
# =============================================================================
# O Android não tem a lista de certificados num lugar que o Python encontre,
# então a lista oficial (a mesma do pacote "certifi") vai junto com o app.

_CA_BUNDLE = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "cacert.pem")


def _contexto_ssl():
    if _os.path.isfile(_CA_BUNDLE):
        return _ssl.create_default_context(cafile=_CA_BUNDLE)
    return _ssl.create_default_context()


_CONTEXTO_SSL = _contexto_ssl()


# =============================================================================
# Erros (os mesmos nomes do original)
# =============================================================================


class RequestException(OSError):
    """Classe-base de todos os erros deste arquivo."""


class ConnectionError(RequestException):  # noqa: A001 (mesmo nome do original, de propósito)
    pass


class SSLError(ConnectionError):
    pass


class Timeout(RequestException):
    pass


class HTTPError(RequestException):
    pass


class TooManyRedirects(RequestException):
    pass


class InvalidURL(RequestException, ValueError):
    pass


class ContentDecodingError(RequestException):
    pass


class JSONDecodeError(RequestException, ValueError):
    pass


class _ModuloExcecoes:
    RequestException = RequestException
    ConnectionError = ConnectionError
    SSLError = SSLError
    Timeout = Timeout
    HTTPError = HTTPError
    TooManyRedirects = TooManyRedirects
    InvalidURL = InvalidURL
    ContentDecodingError = ContentDecodingError
    JSONDecodeError = JSONDecodeError


exceptions = _ModuloExcecoes()

# Tudo o que pode dar errado na conversa com um site (OSError inclui queda e tempo esgotado).
_ERROS_DE_REDE = (OSError, _http_client.HTTPException)


def _erro_ao_conectar(erro):
    motivo = getattr(erro, "reason", None)
    causa = motivo if isinstance(motivo, BaseException) else erro
    if isinstance(causa, (_socket.timeout, TimeoutError)):
        return Timeout(str(erro) or "tempo esgotado")
    if isinstance(causa, _ssl.SSLError):
        return SSLError(str(erro))
    return ConnectionError(f"{type(causa).__name__}: {erro}")


# =============================================================================
# Resposta
# =============================================================================


class _Cabecalhos(dict):
    """Cabeçalhos da resposta. "Location" e "location" são a mesma coisa, como no original."""

    def __init__(self, pares=()):
        super().__init__()
        for nome, valor in pares:
            nome = nome.lower()
            super().__setitem__(nome, f"{super().__getitem__(nome)}, {valor}" if nome in self else valor)

    def __getitem__(self, nome):
        return super().__getitem__(nome.lower())

    def __contains__(self, nome):
        return super().__contains__(nome.lower())

    def get(self, nome, padrao=None):
        return super().get(nome.lower(), padrao)


def _descompactar(pedacos, codificacao, tamanho):
    """Abre conteúdo gzip/deflate aos poucos, em pedaços de no máximo "tamanho" bytes."""
    gzip = codificacao in ("gzip", "x-gzip")
    formato = 16 + _zlib.MAX_WBITS if gzip else _zlib.MAX_WBITS
    z = _zlib.decompressobj(formato)
    comecou = terminou_uma_parte = False
    for pedaco in pedacos:
        while pedaco:
            try:
                aberto = z.decompress(pedaco, tamanho)
            except _zlib.error as erro:
                if terminou_uma_parte:
                    return  # sobra depois do fim do arquivo: ignora, como fazem os navegadores
                if not gzip and not comecou:
                    formato = -_zlib.MAX_WBITS  # alguns sites mandam "deflate" sem o cabeçalho padrão
                    z = _zlib.decompressobj(formato)
                    comecou = True
                    continue
                raise ContentDecodingError(f"conteúdo compactado com defeito: {erro}") from erro
            comecou = True
            if aberto:
                yield aberto
            if z.eof:
                pedaco = z.unused_data
                z = _zlib.decompressobj(formato)
                terminou_uma_parte = True
                if not gzip:
                    return
            else:
                pedaco = z.unconsumed_tail
                if not pedaco:
                    # o pedaço acabou, mas pode ter sobrado texto já aberto esperando para sair
                    while len(aberto) == tamanho:
                        aberto = z.decompress(b"", tamanho)
                        if aberto:
                            yield aberto


class Response:
    """Resposta de um site, com as partes do requests.Response que o programa usa."""

    def __init__(self, status_code, cabecalhos, url, bruta):
        self.status_code = status_code
        self.headers = _Cabecalhos(cabecalhos)
        self.url = url
        self.ok = status_code < 400
        self._bruta = bruta
        self._content = None

    def _ler_da_rede(self, tamanho):
        try:
            while True:
                pedaco = self._bruta.read(tamanho)
                if not pedaco:
                    break
                yield pedaco
        except _ERROS_DE_REDE as erro:
            raise ConnectionError(f"a conexão caiu no meio: {type(erro).__name__}: {erro}") from erro
        # O Python não reclama quando o site promete 900 KB e a conexão cai nos 300 KB. O original reclama.
        faltou = getattr(getattr(self._bruta, "fp", None) if isinstance(self._bruta, urllib.error.HTTPError)
                         else self._bruta, "length", None)
        if faltou:
            raise ConnectionError(f"a conexão caiu no meio: faltaram {faltou} bytes")

    def iter_content(self, chunk_size=1):
        tamanho = chunk_size or _TAMANHO_LEITURA
        if self._content is not None:
            for inicio in range(0, len(self._content), tamanho):
                yield self._content[inicio: inicio + tamanho]
            return
        pedacos = self._ler_da_rede(tamanho)
        codificacao = (self.headers.get("Content-Encoding") or "").strip().lower()
        if codificacao in ("gzip", "x-gzip", "deflate"):
            pedacos = _descompactar(pedacos, codificacao, tamanho)
        yield from pedacos

    @property
    def content(self):
        if self._content is None:
            self._content = b"".join(self.iter_content(_TAMANHO_LEITURA))
        return self._content

    @property
    def text(self):
        achado = _re.search(r"charset=[\"']?([\w\-]+)", self.headers.get("Content-Type") or "", _re.I)
        for nome in ([achado.group(1)] if achado else []) + ["utf-8"]:
            try:
                return self.content.decode(nome)
            except (LookupError, UnicodeDecodeError):
                continue
        return self.content.decode("latin-1")

    def json(self, **opcoes):
        try:
            return _json.loads(self.content, **opcoes)  # descobre sozinho se é UTF-8, UTF-16...
        except ValueError:
            pass
        try:
            return _json.loads(self.text, **opcoes)
        except ValueError as erro:
            raise JSONDecodeError(str(erro)) from erro

    def raise_for_status(self):
        if self.status_code >= 400:
            raise HTTPError(f"erro {self.status_code} em {self.url}")

    def close(self):
        try:
            self._bruta.close()
        except Exception:
            pass


# =============================================================================
# Endereço
# =============================================================================

_LIVRES_NO_CAMINHO = "!$&'()*+,;=:@/"


def _codificar(parte, livres):
    """Troca acentos, espaços etc. por %XX sem estragar o que já veio trocado."""
    trocas = len(_re.findall(r"%[0-9a-fA-F]{2}", parte))
    if trocas == parte.count("%"):
        livres += "%"
    return urllib.parse.quote(parte, safe=livres)


def _pares_dos_parametros(params):
    """Aceita dicionário ou lista de pares (a lista permite repetir a mesma chave)."""
    for chave, valor in (params.items() if isinstance(params, dict) else params):
        for item in (valor if isinstance(valor, (list, tuple, set)) else [valor]):
            if item is not None:
                yield chave, item


def _montar_url(url, params=None):
    try:
        partes = urllib.parse.urlsplit(str(url).strip())
        host = partes.hostname
        partes.port  # confere se a porta é um número válido
    except ValueError as erro:
        raise InvalidURL(f"endereço inválido: {url!r}") from erro
    if partes.scheme.lower() not in ("http", "https") or not host:
        raise InvalidURL(f"endereço inválido: {url!r}")
    site = partes.netloc
    try:
        site.encode("ascii")
        host.encode("idna")
    except UnicodeEncodeError:
        try:
            site = site.encode("idna").decode("ascii")
        except UnicodeError as erro:
            raise InvalidURL(f"endereço inválido: {url!r}") from erro
    except UnicodeError as erro:
        raise InvalidURL(f"endereço inválido: {url!r}") from erro
    consulta = _codificar(partes.query, _LIVRES_NO_CAMINHO + "?")
    extra = urllib.parse.urlencode(list(_pares_dos_parametros(params))) if params else ""
    if extra:
        consulta = f"{consulta}&{extra}" if consulta else extra
    caminho = _codificar(partes.path, _LIVRES_NO_CAMINHO) or "/"
    return urllib.parse.urlunsplit((partes.scheme, site, caminho, consulta, ""))


# =============================================================================
# Pedido
# =============================================================================


class _NaoSeguir(urllib.request.HTTPRedirectHandler):
    """O programa confere sozinho cada redirecionamento antes de baixar um PDF."""

    def redirect_request(self, *_):
        return None


_ABRIDOR = urllib.request.build_opener(urllib.request.HTTPSHandler(context=_CONTEXTO_SSL))
_ABRIDOR_SEM_SEGUIR = urllib.request.build_opener(_NaoSeguir(), urllib.request.HTTPSHandler(context=_CONTEXTO_SSL))


def request(method, url, params=None, headers=None, json=None, data=None, timeout=None,
            stream=False, allow_redirects=True, **_ignorados):
    endereco = _montar_url(url, params)
    cabecalhos = {"User-Agent": "PesquisadorAcademico-Android", "Accept": "*/*", "Accept-Encoding": "gzip, deflate"}
    for nome, valor in (headers or {}).items():
        for repetido in [c for c in cabecalhos if c.lower() == nome.lower()]:
            del cabecalhos[repetido]
        cabecalhos[nome] = valor
    corpo = None
    if json is not None:
        corpo = _json.dumps(json).encode("utf-8")
        if not any(nome.lower() == "content-type" for nome in cabecalhos):
            cabecalhos["Content-Type"] = "application/json"
    elif data is not None:
        corpo = urllib.parse.urlencode(data).encode("utf-8") if isinstance(data, dict) else data
        corpo = corpo.encode("utf-8") if isinstance(corpo, str) else bytes(corpo)

    pedido = urllib.request.Request(endereco, data=corpo, headers=cabecalhos, method=method.upper())
    abridor = _ABRIDOR if allow_redirects else _ABRIDOR_SEM_SEGUIR
    try:
        bruta = abridor.open(pedido, timeout=timeout)
        status = bruta.status
    except urllib.error.HTTPError as erro:  # 404, 429, 302 sem seguir...: também é uma resposta
        if allow_redirects and str(erro.msg).startswith(urllib.request.HTTPRedirectHandler.inf_msg):
            erro.close()
            raise TooManyRedirects("o site ficou redirecionando sem parar") from erro
        bruta, status = erro, erro.code
    except _ERROS_DE_REDE as erro:
        raise _erro_ao_conectar(erro) from erro

    resposta = Response(status, (bruta.headers.items() if bruta.headers else ()), endereco, bruta)
    if not stream:
        try:
            resposta.content  # lê tudo agora
        finally:
            resposta.close()
    return resposta


def get(url, **opcoes):
    return request("GET", url, **opcoes)


def post(url, **opcoes):
    return request("POST", url, **opcoes)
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
