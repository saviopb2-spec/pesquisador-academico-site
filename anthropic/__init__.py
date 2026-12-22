# -*- coding: utf-8 -*-
"""
Substituto leve da biblioteca oficial "anthropic", só para a versão Android.
=============================================================================

A biblioteca oficial da Anthropic usa outras bibliotecas (pydantic, httpx)
que têm partes escritas em outra linguagem (não só Python) e não podem ser
compiladas para celular pelas ferramentas de empacotamento do Android.

Este arquivo substitui a biblioteca oficial por uma versão bem mais simples,
escrita 100% em Python puro, que fala direto com o site da Anthropic usando
a biblioteca "requests" (a mesma que o pesquisador.py já usa para a OpenAlex
e a BDTD). Ele imita só a pequena parte da biblioteca oficial que o
pesquisador.py usa: criar um "cliente", mandar uma mensagem para a IA, ver o
nome de um modelo, e os mesmos tipos de erro. O arquivo pesquisador.py
continua exatamente igual ao das outras versões (Windows e site); só esta
pasta (anthropic/) é diferente, e só existe na versão Android.
"""

import time

import requests

API_BASE = "https://api.anthropic.com"
API_VERSION = "2023-06-01"


# =============================================================================
# Erros (os mesmos nomes e o mesmo uso da biblioteca oficial)
# =============================================================================


class APIError(Exception):
    """Erro genérico ao falar com a IA da Anthropic (classe base de todos)."""

    def __init__(self, message, status_code=None, response=None):
        super().__init__(message)
        self.status_code = status_code
        self.response = response


class APIConnectionError(APIError):
    """Não foi possível alcançar o servidor (sem internet, tempo esgotado etc.)."""


class APIStatusError(APIError):
    """O servidor respondeu, mas com um código de erro."""


class AuthenticationError(APIStatusError):
    pass


class PermissionDeniedError(APIStatusError):
    pass


class NotFoundError(APIStatusError):
    pass


class RateLimitError(APIStatusError):
    pass


class BadRequestError(APIStatusError):
    pass


class InternalServerError(APIStatusError):
    pass


_ERRO_POR_STATUS = {
    400: BadRequestError,
    401: AuthenticationError,
    403: PermissionDeniedError,
    404: NotFoundError,
    429: RateLimitError,
}


def _erro_para_status(status_code, texto):
    classe = _ERRO_POR_STATUS.get(status_code)
    if classe is None:
        classe = InternalServerError if status_code >= 500 else APIStatusError
    return classe(texto, status_code=status_code)


# =============================================================================
# Objeto que imita a resposta da biblioteca oficial (permite resposta.content,
# bloco.type, bloco.text, resposta.usage.input_tokens etc.)
# =============================================================================


class _Objeto:
    def __init__(self, dados):
        self._dados = dados if isinstance(dados, dict) else {}
        for chave, valor in self._dados.items():
            setattr(self, chave, _converter(valor))

    def get(self, chave, padrao=None):
        return self._dados.get(chave, padrao)


def _converter(valor):
    if isinstance(valor, dict):
        return _Objeto(valor)
    if isinstance(valor, list):
        return [_converter(item) for item in valor]
    return valor


# =============================================================================
# "Recursos" (mensagens e modelos), como na biblioteca oficial
# =============================================================================


class _RecursoMensagens:
    def __init__(self, cliente):
        self._cliente = cliente

    def create(self, model, max_tokens, messages, system=None, **extra):
        corpo = {"model": model, "max_tokens": max_tokens, "messages": messages}
        if system is not None:
            corpo["system"] = system
        corpo.update(extra)
        dados = self._cliente._chamar("POST", "/v1/messages", corpo_json=corpo)
        return _Objeto(dados)


class _RecursoModelos:
    def __init__(self, cliente):
        self._cliente = cliente

    def retrieve(self, model_id):
        dados = self._cliente._chamar("GET", f"/v1/models/{model_id}")
        return _Objeto(dados)


# =============================================================================
# Cliente principal
# =============================================================================


class Anthropic:
    """Substituto de anthropic.Anthropic: fala direto com a API por HTTP."""

    def __init__(self, api_key, max_retries=2, timeout=600.0, base_url=None):
        self.api_key = api_key
        self.max_retries = max_retries
        self.timeout = timeout
        self.base_url = (base_url or API_BASE).rstrip("/")
        self.messages = _RecursoMensagens(self)
        self.models = _RecursoModelos(self)

    def _cabecalhos(self):
        return {
            "x-api-key": self.api_key or "",
            "anthropic-version": API_VERSION,
            "content-type": "application/json",
        }

    def _chamar(self, metodo, caminho, corpo_json=None):
        url = self.base_url + caminho
        tentativas = max(1, int(self.max_retries) + 1)
        for tentativa in range(tentativas):
            pode_repetir = tentativa < tentativas - 1
            try:
                resposta = requests.request(
                    metodo, url, headers=self._cabecalhos(), json=corpo_json, timeout=self.timeout
                )
            except requests.exceptions.RequestException as erro:  # inclui tempo esgotado
                if not pode_repetir:
                    raise APIConnectionError(f"Não foi possível falar com a IA: {erro}") from erro
                time.sleep(min(2 ** tentativa, 8))
                continue

            if resposta.status_code < 400:
                try:
                    return resposta.json()
                except ValueError:
                    return {}

            texto = resposta.text or ""
            try:
                texto = resposta.json()["error"]["message"] or texto
            except (ValueError, KeyError, TypeError):
                pass  # erro sem o formato de sempre: usa o texto como veio
            erro_http = _erro_para_status(resposta.status_code, texto)
            erro_http.response = resposta
            if pode_repetir and (resposta.status_code in (408, 409, 429) or resposta.status_code >= 500):
                time.sleep(_espera_pedida(resposta) or min(2 ** tentativa, 8))
                continue
            raise erro_http


def _espera_pedida(resposta):
    """Quando a IA está cheia, ela diz quantos segundos esperar. Como a biblioteca oficial, obedece até 1 minuto."""
    try:
        segundos = float(resposta.headers.get("retry-after") or 0)
    except ValueError:
        return 0
    return segundos if 0 < segundos <= 60 else 0
# -*- coding: utf-8 -*-
"""
Substituto leve da biblioteca oficial "anthropic", só para a versão Android.
=============================================================================

A biblioteca oficial da Anthropic usa outras bibliotecas (pydantic, httpx)
que têm partes escritas em outra linguagem (não só Python) e não podem ser
compiladas para celular pelas ferramentas de empacotamento do Android.

Este arquivo substitui a biblioteca oficial por uma versão bem mais simples,
escrita 100% em Python puro, que fala direto com o site da Anthropic usando
a biblioteca "requests" (a mesma que o pesquisador.py já usa para a OpenAlex
e a BDTD). Ele imita só a pequena parte da biblioteca oficial que o
pesquisador.py usa: criar um "cliente", mandar uma mensagem para a IA, ver o
nome de um modelo, e os mesmos tipos de erro. O arquivo pesquisador.py
continua exatamente igual ao das outras versões (Windows e site); só esta
pasta (anthropic/) é diferente, e só existe na versão Android.
"""

import time

import requests

API_BASE = "https://api.anthropic.com"
API_VERSION = "2023-06-01"


# =============================================================================
# Erros (os mesmos nomes e o mesmo uso da biblioteca oficial)
# =============================================================================


class APIError(Exception):
    """Erro genérico ao falar com a IA da Anthropic (classe base de todos)."""

    def __init__(self, message, status_code=None, response=None):
        super().__init__(message)
        self.status_code = status_code
        self.response = response


class APIConnectionError(APIError):
    """Não foi possível alcançar o servidor (sem internet, tempo esgotado etc.)."""


class APIStatusError(APIError):
    """O servidor respondeu, mas com um código de erro."""


class AuthenticationError(APIStatusError):
    pass


class PermissionDeniedError(APIStatusError):
    pass


class NotFoundError(APIStatusError):
    pass


class RateLimitError(APIStatusError):
    pass


class BadRequestError(APIStatusError):
    pass


class InternalServerError(APIStatusError):
    pass


_ERRO_POR_STATUS = {
    400: BadRequestError,
    401: AuthenticationError,
    403: PermissionDeniedError,
    404: NotFoundError,
    429: RateLimitError,
}


def _erro_para_status(status_code, texto):
    classe = _ERRO_POR_STATUS.get(status_code)
    if classe is None:
        classe = InternalServerError if status_code >= 500 else APIStatusError
    return classe(texto, status_code=status_code)


# =============================================================================
# Objeto que imita a resposta da biblioteca oficial (permite resposta.content,
# bloco.type, bloco.text, resposta.usage.input_tokens etc.)
# =============================================================================


class _Objeto:
    def __init__(self, dados):
        self._dados = dados if isinstance(dados, dict) else {}
        for chave, valor in self._dados.items():
            setattr(self, chave, _converter(valor))

    def get(self, chave, padrao=None):
        return self._dados.get(chave, padrao)


def _converter(valor):
    if isinstance(valor, dict):
        return _Objeto(valor)
    if isinstance(valor, list):
        return [_converter(item) for item in valor]
    return valor


# =============================================================================
# "Recursos" (mensagens e modelos), como na biblioteca oficial
# =============================================================================


class _RecursoMensagens:
    def __init__(self, cliente):
        self._cliente = cliente

    def create(self, model, max_tokens, messages, system=None, **extra):
        corpo = {"model": model, "max_tokens": max_tokens, "messages": messages}
        if system is not None:
            corpo["system"] = system
        corpo.update(extra)
        dados = self._cliente._chamar("POST", "/v1/messages", corpo_json=corpo)
        return _Objeto(dados)


class _RecursoModelos:
    def __init__(self, cliente):
        self._cliente = cliente

    def retrieve(self, model_id):
        dados = self._cliente._chamar("GET", f"/v1/models/{model_id}")
        return _Objeto(dados)


# =============================================================================
# Cliente principal
# =============================================================================


class Anthropic:
    """Substituto de anthropic.Anthropic: fala direto com a API por HTTP."""

    def __init__(self, api_key, max_retries=2, timeout=600.0, base_url=None):
        self.api_key = api_key
        self.max_retries = max_retries
        self.timeout = timeout
        self.base_url = (base_url or API_BASE).rstrip("/")
        self.messages = _RecursoMensagens(self)
        self.models = _RecursoModelos(self)

    def _cabecalhos(self):
        return {
            "x-api-key": self.api_key or "",
            "anthropic-version": API_VERSION,
            "content-type": "application/json",
        }

    def _chamar(self, metodo, caminho, corpo_json=None):
        url = self.base_url + caminho
        tentativas = max(1, int(self.max_retries) + 1)
        ultimo_erro = None
        for tentativa in range(tentativas):
            pode_repetir = tentativa < tentativas - 1
            try:
                resposta = requests.request(
                    metodo, url, headers=self._cabecalhos(), json=corpo_json, timeout=self.timeout
                )
            except requests.exceptions.Timeout as erro:
                ultimo_erro = APIConnectionError(f"Tempo esgotado ao falar com a IA: {erro}")
                if not pode_repetir:
                    raise ultimo_erro
                time.sleep(min(2 ** tentativa, 8))
                continue
            except requests.exceptions.RequestException as erro:
                ultimo_erro = APIConnectionError(f"Não foi possível falar com a IA: {erro}")
                if not pode_repetir:
                    raise ultimo_erro
                time.sleep(min(2 ** tentativa, 8))
                continue

            if resposta.status_code < 400:
                try:
                    return resposta.json()
                except ValueError:
                    return {}

            texto = resposta.text or ""
            try:
                corpo_erro = resposta.json()
                texto = (corpo_erro.get("error") or {}).get("message", texto) or texto
            except ValueError:
                pass
            erro_http = _erro_para_status(resposta.status_code, texto)
            erro_http.response = resposta
            if resposta.status_code in (429, 500, 502, 503, 529) and pode_repetir:
                ultimo_erro = erro_http
                time.sleep(min(2 ** tentativa, 8))
                continue
            raise erro_http
        raise ultimo_erro
