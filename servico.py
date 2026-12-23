# -*- coding: utf-8 -*-
"""
O programa dentro do app Android do Pesquisador Acadêmico.
==========================================================

Liga o mesmo programa de sempre (pesquisador.py, sem nenhuma alteração) e resolve só o que é diferente no celular.
Roda num serviço do Android, separado da janela do app (main.py). Por isso a pesquisa continua com a tela apagada, com
outro aplicativo na frente ou com o app fechado na lista de recentes, e um aviso na barra de notificações mostra o
andamento. A tela é uma "WebView": um navegador simples, embutido, que abre http://127.0.0.1:8765/.
"""

import json
import os
import pathlib
import re
import sys
import threading
import time

_AQUI = os.path.dirname(os.path.abspath(__file__))
if _AQUI not in sys.path:
    sys.path.insert(0, _AQUI)

import pesquisador  # noqa: E402  (usa os substitutos de "anthropic" e "requests" desta mesma pasta)
import recados  # noqa: E402

PACOTE = "com.saviopb2.pesquisadoracademico"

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
@media (max-width:640px){.topo-botoes{flex:0 1 auto}.topo-botoes button{padding-left:10px;padding-right:10px}}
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

# Quando a pessoa volta ao app, a página pode ter perdido o contato com o programa enquanto o celular dormia. Se o que
# ela mostra não combina com o que está acontecendo, carrega de novo. O recado aparece no alto da página.
VOLTAR_AO_APP = """
<script>
(function(){
  'use strict';
  function aparece(id){ var e = document.getElementById(id); return !!e && !e.hidden; }
  function conferir(){
    if (document.hidden) { return; }
    fetch('/api/andamento', {headers: {'X-Pesquisador': window.PESQUISADOR_TOKEN}, cache: 'no-store'}).then(function(r){
      return r.status === 403 ? {outro: true} : r.json();
    }).then(function(r){
      var t = r.trabalho, acompanha = aparece('sec-andamento');
      if (r.outro || aparece('sec-fim') || (t && t.rodando && (!acompanha || aparece('faixa-erro'))) || (t && !t.rodando && acompanha)) {
        location.reload();
      }
    }, function(){});
  }
  document.addEventListener('visibilitychange', function(){ setTimeout(conferir, 1500); });
  document.addEventListener('DOMContentLoaded', function(){
    var recado = __RECADO__;
    if (!recado) { return; }
    var painel = document.createElement('section'), texto = document.createElement('p');
    painel.className = 'painel'; painel.id = 'recado-do-celular'; texto.textContent = recado.texto; painel.appendChild(texto);
    if (recado.link) {
      var caixa = document.createElement('div'), link = document.createElement('a');
      caixa.className = 'acoes'; link.className = 'botao principal'; link.href = recado.link; link.textContent = 'Ver o relatório'; caixa.appendChild(link); painel.appendChild(caixa);
    }
    var topo = document.querySelector('.topo');
    topo.parentNode.insertBefore(painel, topo.nextSibling);
  });
})();
</script>
"""

# O programa foi escrito para o navegador do computador: aqui estes textos falam do celular.
TEXTOS_DO_CELULAR = [
    (r'(<p class="dica" id="dica-andamento">).*?(</p>)',
     r"\1Pode usar outros aplicativos, apagar a tela ou fechar o app: a pesquisa continua, e o andamento aparece na barra "
     r"de notificações. Quando terminar, chega um aviso. Se o celular pedir permissão, toque em Permitir.\2"),
    (r"Deixe\s+esta\s+aba\s+aberta\s+durante\s+a\s+pausa\.", "Não deixe a pesquisa pausada por mais de 20 minutos com o app fechado."),
    (r"Pode\s+fechar\s+esta\s+aba\.\s+Para\s+usar\s+de\s+novo,\s+dê\s+dois\s+cliques\s+no\s+arquivo\s+<b>Abrir_Pesquisador</b>\.",
     "Para usar de novo, é só abrir o app."),
    (r"Abra de novo pelo arquivo Abrir_Pesquisador\.", "Espere alguns segundos: o app liga de novo sozinho."),
]

# Por que o Android fechou o programa no meio de uma pesquisa (códigos de android.app.ApplicationExitInfo)
MOTIVOS = {2: "o sistema encerrou o programa", 3: "faltou memória no celular", 4: "erro no app", 5: "erro no app",
           6: "o app travou", 9: "o celular achou que ele gastava demais", 10: "o app foi fechado à força",
           13: "economia de bateria ou limpeza do sistema", 16: "o app foi atualizado"}

NOMES = {"pesquisa": "Pesquisando", "mais": "Buscando mais trabalhos", "refino": "Reavaliando"}
RECADO = {}  # o que aparece no alto da página: {"texto": ..., "link": ...}


def preparar_para_o_celular():
    pagina_original = pesquisador.pagina_app

    def pagina_app(token):
        pagina = pagina_original(token)
        for antigo, novo in TEXTOS_DO_CELULAR:
            pagina = re.sub(antigo, novo, pagina, count=1, flags=re.S)
        volta = VOLTAR_AO_APP.replace("__RECADO__", json.dumps(RECADO or None, ensure_ascii=False).replace("<", "\\u003c"))
        return pagina.replace("</head>", JANELA_DE_CONFIRMAR + volta + "</head>", 1)

    pesquisador.pagina_app = pagina_app

    # Atualizar o app apaga a pasta do programa inteira, e os relatórios ficam dentro dela. No celular eles passam
    # para uma pasta ao lado, em que a atualização não mexe.
    pasta_do_app = os.environ.get("ANDROID_PRIVATE")
    if pasta_do_app:
        pesquisador.PASTA_DO_PROGRAMA = pathlib.Path(pasta_do_app, "dados")
        pesquisador.PASTA_DO_PROGRAMA.mkdir(parents=True, exist_ok=True)

    # A tela do app só procura o programa na porta 8765. Sem isto, fechar e abrir o app em menos de um minuto
    # fazia o programa ir para outra porta, e a tela ficava presa em "Loading...".
    pesquisador.ServidorLocal.allow_reuse_address = True

    encerrar = pesquisador.AplicativoWeb.api_encerrar

    def api_encerrar(self, dados=None):
        recados.escrever("encerrar")  # a janela fecha junto; se o programa só caiu, ela liga de novo
        return encerrar(self, dados)

    pesquisador.AplicativoWeb.api_encerrar = api_encerrar


class SemAviso:
    """Fora do Android (testes no computador) não há barra de notificações."""

    def andamento(self, *_partes):
        return True

    def telaAberta(self):
        return True

    def motivoDoFim(self, _depois_de):
        return ""

    def fim(self, _titulo, _texto):
        pass

    semAviso = deixarAviso = stopSelf = lambda self: None


def ligar_aviso():
    """A parte do serviço que fala com o Android (android/java/.../ServicoComAviso.java)."""
    try:
        from jnius import autoclass, cast

        servico = autoclass("org.kivy.android.PythonService").mService
        return cast(PACOTE + ".ServicoComAviso", servico) if servico else SemAviso()
    except ImportError:
        return SemAviso()


def pesos_da_barra():
    """Os mesmos pesos da barra de progresso da página, para a porcentagem ser igual nas duas."""
    achado = re.search(r"var PESOS = \{([^}]*)\}", pesquisador.JS_APP)
    return {nome: int(peso) for nome, peso in re.findall(r"(\w+):\s*(\d+)", achado.group(1))} if achado else {}


def textos_do_andamento(t, pesos):
    """(título, etapa, detalhe, porcentagem, pausada) do aviso, a partir do mesmo estado que a página mostra."""
    feito = total = 0
    etapa = ""
    for e in t["etapas"]:
        peso = pesos.get(e["codigo"], 10)
        total += peso
        if e["estado"] == "feito":
            feito += peso
        elif e["estado"] == "atual":
            etapa = e["titulo"]
            if e["total"]:
                feito += peso * min(1, e["feito"] / e["total"])
            if e["total"] > 1:
                etapa += f" ({min(e['feito'], e['total'])} de {e['total']})"
    porcento = round(100 * feito / max(1, total))
    mensagem = str(t.get("mensagem") or "")
    if t.get("pausado"):
        return f"Pesquisa pausada em {porcento}%", "Toque para retomar.", "", porcento, True
    return f"{NOMES.get(t.get('tipo'), 'Pesquisando')}: {porcento}%", etapa or mensagem, mensagem if etapa else "", porcento, False


def texto_do_fim(t):
    if t.get("interrompido"):
        return "Pesquisa encerrada", ("O que já tinha sido feito foi salvo em \"Pesquisas anteriores\"." if t.get("descartado")
                                      else "Ela parou antes de encontrar trabalhos.")
    if t.get("erro"):
        return "A pesquisa parou", str(t["erro"])
    r = t.get("resultado") or {}
    if r.get("total"):
        return "Pesquisa concluída", f"{r['bons']} de {r['total']} trabalhos tiveram nota {r['nota_minima']} ou mais. Toque para ver."
    return "Pesquisa concluída", "Toque para ver o resultado."


class Acompanhante(threading.Thread):
    """Olha a pesquisa uma vez por segundo e conta ao Android como ela vai."""

    def __init__(self, app, aviso):
        super().__init__(name="acompanhante", daemon=True)
        self.app, self.aviso = app, aviso
        self.pesos = pesos_da_barra()
        self.acordar = threading.Event()
        self.vez = threading.Lock()
        self.atual = None  # número da pesquisa que está no aviso
        self.inicio = 0
        self.mostrado = (None, 0.0)  # o que o aviso diz, e desde quando
        self.por_ver = False  # terminou, e a pessoa ainda não voltou ao app
        self.queixa = ""

    def run(self):
        while True:
            self.acordar.wait(1.0)
            self.acordar.clear()
            with self.vez:
                try:
                    self.olhar()
                except Exception as erro:  # o aviso nunca pode derrubar a pesquisa
                    queixa = f"{type(erro).__name__}: {erro}"
                    if queixa != self.queixa:
                        self.queixa = queixa
                        print("Aviso de andamento:", queixa)

    def olhar(self):
        with self.app.trava:
            t = self.app.trabalho
            if t is None:
                return
            t = dict(t, etapas=[dict(e) for e in t["etapas"]])
            pesquisa = self.app.ultima_pesquisa
        if t["rodando"]:
            if t["id"] != self.atual:
                self.atual, self.inicio, self.mostrado, self.por_ver = t["id"], int(time.time() * 1000), (None, 0.0), False
                RECADO.clear()
                recados.apagar("por_ver")
                recados.escrever("pesquisando", json.dumps({"inicio": self.inicio, "pesquisa": pesquisa}, ensure_ascii=False, default=str))
            novo = textos_do_andamento(t, self.pesos)
            # Repete de vez em quando mesmo sem novidade: se a pessoa acabou de permitir os avisos, ele aparece.
            if novo != self.mostrado[0] or time.monotonic() - self.mostrado[1] > 10:
                if self.aviso.andamento(*novo, self.inicio):
                    self.mostrado = (novo, time.monotonic())
        elif t["id"] == self.atual:
            self.atual = None
            recados.apagar("pesquisando")
            if self.aviso.telaAberta():
                self.aviso.semAviso()
            else:
                self.por_ver = True
                recados.escrever("por_ver", str((t.get("resultado") or {}).get("relatorio_url") or ""))
                self.aviso.fim(*texto_do_fim(t))
        elif self.por_ver and self.aviso.telaAberta():
            self.por_ver = False
            recados.apagar("por_ver")
            self.aviso.semAviso()


def lembrar_o_que_houve(app, aviso):
    """O programa ligou de novo: terminou uma pesquisa que a pessoa não viu? O celular fechou o programa no meio de uma?"""
    aviso.semAviso()  # a pessoa acabou de abrir o app: um aviso que sobrou da vez anterior já não vale
    relatorio = recados.ler("por_ver")
    recados.apagar("por_ver")
    if relatorio and relatorio.startswith("/relatorio/"):
        RECADO.update(texto="Sua última pesquisa terminou.", link=relatorio)
    try:
        parada = json.loads(recados.ler("pesquisando") or "null")
    except ValueError:
        parada = None
    recados.apagar("pesquisando")
    if not parada:
        return
    recados.apagar("ja_pedi_segundo_plano")  # se a pessoa não tinha permitido, a próxima pesquisa pergunta de novo
    app.ultima_pesquisa = parada.get("pesquisa")
    codigo, _, _descricao = aviso.motivoDoFim(int(parada.get("inicio") or 0)).partition("|")
    motivo = f" (motivo: {MOTIVOS.get(int(codigo), 'outro')}, código {codigo})" if codigo.isdigit() else ""
    RECADO.update(texto=f"A última pesquisa parou no meio porque o celular fechou o programa{motivo}. O formulário continua "
                        "preenchido: cole a chave e comece de novo.", link="")
    print(RECADO["texto"])


def ligar_acompanhante(aviso):
    """Assim que o programa abre o servidor dele, começa a acompanhar as pesquisas."""
    original = pesquisador.criar_servidor
    ligados = []

    def criar_servidor(app, portas=None):
        # A janela só procura o programa nesta porta. Se quem acabou de fechar ainda está saindo dela, espera um pouco.
        for vez in range(40):
            try:
                servidor = original(app, [pesquisador.PORTA_PREFERIDA])
                break
            except pesquisador.ErroAmigavel:
                if vez == 39:
                    raise
                time.sleep(0.25)
        acompanhante = Acompanhante(app, aviso)
        comecar = app._iniciar_trabalho

        def iniciar_trabalho(*partes, **opcoes):
            resposta = comecar(*partes, **opcoes)
            acompanhante.acordar.set()  # o aviso aparece antes de a pessoa ter tempo de sair do app
            return resposta

        app._iniciar_trabalho = iniciar_trabalho
        lembrar_o_que_houve(app, aviso)
        acompanhante.start()
        ligados.append(acompanhante)
        return servidor

    pesquisador.criar_servidor = criar_servidor
    return ligados


def principal():
    preparar_para_o_celular()
    aviso = ligar_aviso()
    ligados = ligar_acompanhante(aviso)
    try:
        pesquisador.main(argv=[])
    finally:
        for acompanhante in ligados:
            acompanhante.vez.acquire()  # daqui em diante ninguém mais mexe no aviso
        recados.apagar("pesquisando")  # desligou por conta própria, não foi o celular
        try:
            if recados.ler("por_ver") is None:
                aviso.semAviso()
            else:
                aviso.deixarAviso()
            aviso.stopSelf()
        except Exception as erro:
            print("Ao desligar:", erro)
        os._exit(0)


if __name__ == "__main__":
    principal()
