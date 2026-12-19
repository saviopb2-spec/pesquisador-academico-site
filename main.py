# -*- coding: utf-8 -*-
"""
Ponto de entrada da versão Android (app) do Pesquisador Acadêmico.
====================================================================

Este arquivo NÃO faz o trabalho do programa: ele só liga o mesmo programa
de sempre (pesquisador.py, sem nenhuma alteração) no modo "navegador", do
jeito que ele já funciona no Windows e no site. A diferença é que, no
celular, quem mostra a tela não é um navegador separado: é a tela "WebView"
do próprio app Android, que já vem pronta para abrir sozinha o endereço
http://127.0.0.1:8765/ assim que o programa estiver rodando.
"""

import os
import sys

_AQUI = os.path.dirname(os.path.abspath(__file__))
if _AQUI not in sys.path:
    sys.path.insert(0, _AQUI)

import pesquisador  # noqa: E402  (usa o substituto local de "anthropic" desta mesma pasta)

if __name__ == "__main__":
    pesquisador.main(argv=[])
