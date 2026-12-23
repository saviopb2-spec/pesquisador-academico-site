# -*- coding: utf-8 -*-
"""
Recados entre a janela do app (main.py) e o programa (servico.py), que rodam em processos separados.

pesquisando  há uma pesquisa rodando (guarda o formulário, para o caso de o celular fechar o programa no meio)
por_ver      a pesquisa terminou e a pessoa ainda não voltou ao app (guarda o endereço do relatório)
encerrar     a pessoa tocou em "Encerrar programa"
ja_pedi_...  a janela já fez este pedido de permissão (para não repetir a cada pesquisa)

Ficam na pasta que o backup do Google não copia: num celular novo, eles não fariam sentido.
"""

import os


def _caminho(nome):
    arquivos = os.environ.get("ANDROID_PRIVATE")  # /data/user/0/<app>/files
    return os.path.join(os.path.dirname(arquivos.rstrip("/")), "no_backup", nome) if arquivos else None


def escrever(nome, texto=""):
    caminho = _caminho(nome)
    if caminho:
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho + ".novo", "w", encoding="utf-8") as arquivo:
            arquivo.write(texto)
        os.replace(caminho + ".novo", caminho)


def ler(nome):
    """O texto do recado, ou None se ele não existe."""
    try:
        with open(_caminho(nome), encoding="utf-8") as arquivo:
            return arquivo.read()
    except (OSError, TypeError, ValueError):
        return None


def apagar(nome):
    try:
        os.remove(_caminho(nome))
    except (OSError, TypeError):
        pass
