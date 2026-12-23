# -*- coding: utf-8 -*-
"""
A janela do app Android do Pesquisador Acadêmico.
=================================================

O programa em si (pesquisador.py) roda em servico.py, num serviço separado, que continua trabalhando quando esta
janela some: tela apagada, outro aplicativo na frente ou app fechado na lista de recentes. Este arquivo só cuida da
janela: liga o serviço, liga de novo se ele cair, faz os pedidos de permissão e fecha tudo quando a pessoa encerra.
"""

import os
import socket
import sys
import time

_AQUI = os.path.dirname(os.path.abspath(__file__))
if _AQUI not in sys.path:
    sys.path.insert(0, _AQUI)

import recados  # noqa: E402

PACOTE = "com.saviopb2.pesquisadoracademico"
SERVICO = PACOTE + ".ServicePesquisa"
PORTA = 8765


def programa_ligado():
    try:
        socket.create_connection(("127.0.0.1", PORTA), 1).close()
        return True
    except OSError:
        return False


class JanelaDoApp:
    def __init__(self):
        from jnius import autoclass

        self.atividade = autoclass("org.kivy.android.PythonActivity")
        self.tela = self.atividade.mActivity
        self.servico = autoclass(SERVICO)
        self.android = autoclass(PACOTE + ".Janela")
        # Artigos e PDFs abrem no navegador do celular, como no computador: a WebView não mostra PDF, e abrir um
        # site por cima da página do programa faria perder o que estava nela.
        self.atividade.mOpenExternalLinksInBrowser = True
        self.pedidos = os.path.join(self.tela.getNoBackupFilesDir().getAbsolutePath(), "ja_pedi_")

    def ligar_programa(self):
        """Pode ser chamado à vontade: se o programa já está ligado (ou ligando), o Android não faz nada."""
        try:
            self.servico.start(self.tela, "")
            self.android.prender(self.tela, SERVICO)
        except Exception as erro:  # o app saiu da tela neste instante: tenta de novo quando ele voltar
            print("O serviço não ligou agora:", erro)

    def na_frente(self):
        return bool(self.tela.hasWindowFocus())

    def primeira_vez(self, pedido):
        if os.path.exists(self.pedidos + pedido):
            return False
        open(self.pedidos + pedido, "w").close()
        return True

    def pedir_permissoes(self):
        """Na primeira pesquisa: mostrar avisos (Android 13 ou mais novo) e trabalhar em segundo plano sem restrição."""
        if not self.na_frente():
            return
        if not self.android.avisosPermitidos(self.tela) and self.primeira_vez("avisos"):
            self.android.pedirAvisos(self.tela)
        elif not self.android.semRestricao(self.tela) and self.primeira_vez("segundo_plano"):
            self.android.pedirSemRestricao(self.tela)
        else:
            return
        # Uma pergunta por vez: espera esta aparecer (a janela perde a frente) e a pessoa responder.
        for frente, prazo in ((False, 5), (True, 600)):
            fim = time.monotonic() + prazo
            while self.na_frente() != frente and time.monotonic() < fim:
                time.sleep(0.3)

    def cuidar(self):
        recados.apagar("encerrar")
        self.ligar_programa()
        tentativa = time.monotonic()
        ligado = caiu = False
        while True:
            time.sleep(1 if self.na_frente() else 3)
            if programa_ligado():
                if caiu:  # é outro programa agora: a página antiga não fala com ele
                    self.atividade.loadUrl(f"http://127.0.0.1:{PORTA}/")
                ligado, caiu = True, False
                if recados.ler("pesquisando") is not None:
                    self.pedir_permissoes()
                continue
            if recados.ler("encerrar") is not None:
                recados.apagar("encerrar")
                self.android.fechar(self.tela)
                time.sleep(0.5)
                os._exit(0)
            caiu = ligado
            # Religar só com a janela na frente: fora dela o Android não deixa, e não haveria para quem mostrar.
            if self.na_frente() and time.monotonic() - tentativa > 2:
                tentativa = time.monotonic()
                self.ligar_programa()


if __name__ == "__main__":
    try:
        janela = JanelaDoApp()
    except Exception as erro:  # no computador (testes) não há Android: o programa roda aqui mesmo
        print("Sem o serviço do Android:", type(erro).__name__, erro)
        import servico

        servico.principal()
    janela.cuidar()
