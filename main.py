# -*- coding: utf-8 -*-
"""
Ponto de entrada da versão Android (app) do Pesquisador Acadêmico.
====================================================================

Este arquivo liga o mesmo programa de sempre (pesquisador.py, sem nenhuma
alteração) e resolve só o que é diferente no celular. A tela do app é uma
"WebView": um navegador simples, embutido, que abre http://127.0.0.1:8765/.
"""

import os
import sys

_AQUI = os.path.dirname(os.path.abspath(__file__))
if _AQUI not in sys.path:
    sys.path.insert(0, _AQUI)

import pesquisador  # noqa: E402  (usa os substitutos de "anthropic" e "requests" desta mesma pasta)

# A WebView ignora window.confirm(): sem isto, "Encerrar programa", "Voltar ao início", "Ver exemplo" e
# "Limpar" não respondem. Aqui a pergunta aparece dentro da própria página. O "Sim" clica de novo no mesmo
# botão, já com a resposta dada (no programa, a pergunta é sempre a primeira coisa que o clique faz).
JANELA_DE_CONFIRMAR = """
<style>
.janela-confirmar{position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,.55);z-index:1000;display:flex;align-items:center;justify-content:center;padding:20px}
.janela-confirmar>div{background:var(--cartao);color:var(--texto);border:1px solid var(--borda);border-radius:14px;padding:20px 22px;max-width:420px;width:100%}
.janela-confirmar p{margin:0 0 18px}
.janela-confirmar .respostas{display:flex;gap:10px;justify-content:flex-end}
.janela-confirmar button{padding:10px 24px}
</style>
<script>
(function(){
  'use strict';
  var clicado = null, respondida = null;
  document.addEventListener('click', function(ev){
    var b = ev.target.closest ? ev.target.closest('button,a,input,summary') : null;
    if (b && !b.closest('.janela-confirmar')) { clicado = b; }
  }, true);
  function criar(tipo, classe, texto){
    var e = document.createElement(tipo); e.className = classe || ''; e.textContent = texto || ''; return e;
  }
  function perguntar(texto, botao){
    var aberta = document.querySelector('.janela-confirmar');
    if (aberta) { aberta.remove(); }
    var fundo = criar('div', 'janela-confirmar'), caixa = criar('div'), respostas = criar('div', 'respostas'),
        nao = criar('button', '', 'Não'), sim = criar('button', 'principal', 'Sim');
    nao.type = sim.type = 'button';
    caixa.setAttribute('role', 'alertdialog'); caixa.setAttribute('aria-modal', 'true'); caixa.setAttribute('aria-label', texto);
    nao.addEventListener('click', function(){ fundo.remove(); });
    sim.addEventListener('click', function(){
      fundo.remove();
      respondida = texto;
      try { botao.click(); } finally { respondida = null; }
    });
    respostas.appendChild(nao); respostas.appendChild(sim);
    caixa.appendChild(criar('p', '', texto)); caixa.appendChild(respostas);
    fundo.appendChild(caixa); document.body.appendChild(fundo);
    nao.focus();
  }
  window.confirm = function(texto){
    texto = String(texto);
    if (respondida === texto) { return true; }
    if (clicado) { perguntar(texto, clicado); }
    return false;
  };
})();
</script>
"""


def preparar_para_o_celular():
    pagina_original = pesquisador.pagina_app
    pesquisador.pagina_app = lambda token: pagina_original(token).replace("</head>", JANELA_DE_CONFIRMAR + "</head>", 1)

    # A tela do app só procura o programa na porta 8765. Sem isto, fechar e abrir o app em menos de um minuto
    # fazia o programa ir para outra porta, e a tela ficava presa em "Loading...".
    pesquisador.ServidorLocal.allow_reuse_address = True

    # Artigos e PDFs abrem no navegador do celular, como no computador: a WebView não mostra PDF, e abrir um
    # site por cima da página do programa faria perder o que estava nela.
    try:
        from jnius import autoclass

        autoclass("org.kivy.android.PythonActivity").mOpenExternalLinksInBrowser = True
    except Exception as erro:
        print("Os links vão abrir dentro do app:", erro)


if __name__ == "__main__":
    preparar_para_o_celular()
    try:
        pesquisador.main(argv=[])
    finally:
        os._exit(0)  # "Encerrar programa" fecha o app na hora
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
