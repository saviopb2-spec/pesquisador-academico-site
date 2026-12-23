# -*- coding: utf-8 -*-
"""
Instala o APK num Android virtual e usa o app como uma pessoa usaria.
Roda sozinho no GitHub depois de cada build. Não usa chave da IA e não gasta nada.
"""
import base64, glob, io, json, os, re, subprocess, sys, time, urllib.error, urllib.request
import xml.etree.ElementTree as ET

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
PACOTE = "com.saviopb2.pesquisadoracademico"
TELA = PACOTE + "/org.kivy.android.PythonActivity"
VERSAO = re.search(r'^VERSAO = "(.+?)"', open(os.path.join(AQUI, "..", "pesquisador.py"), encoding="utf-8").read(), re.M).group(1)
falhas = []


def adb(*partes, t=90):
    try:
        r = subprocess.run(["adb", *partes], capture_output=True, text=True, timeout=t, errors="replace")
    except subprocess.TimeoutExpired:
        return f"sem resposta do Android em {t}s"
    return (r.stdout + r.stderr).strip()


def sh(comando, t=90):
    return adb("shell", comando, t=t)


def ok(nome, valor, detalhe=""):
    if not valor:
        falhas.append(nome)
    print(f"{'OK   ' if valor else 'FALHA'} | {nome}" + (f"  [{str(detalhe)[:300]}]" if detalhe != "" else ""), flush=True)
    return bool(valor)


def foto(nome):
    """Guarda a foto da tela e escreve uma cópia pequena no registro."""
    bruto = subprocess.run(["adb", "exec-out", "screencap", "-p"], capture_output=True, timeout=60).stdout
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(bruto)).convert("RGB")
        im.thumbnail((420, 940))
        b = io.BytesIO(); im.save(b, "JPEG", quality=55)
        texto = base64.b64encode(b.getvalue()).decode()
        print(f"##FOTO {nome}##")
        for i in range(0, len(texto), 3000):
            print("##" + texto[i:i + 3000])
        print("##FIM##", flush=True)
    except Exception as erro:
        print("sem foto:", erro)


def nos():
    for _ in range(4):
        sh("uiautomator dump /sdcard/tela.xml")
        try:
            raiz = ET.fromstring(adb("exec-out", "cat", "/sdcard/tela.xml"))
        except ET.ParseError:
            time.sleep(1)
            continue
        achados = []
        for n in raiz.iter("node"):
            nome = " ".join(((n.get("text") or "") + " " + (n.get("content-desc") or "")).split())
            lados = [int(v) for v in re.findall(r"-?\d+", n.get("bounds") or "")]
            classe = (n.get("class") or "").rsplit(".", 1)[-1]
            if (nome or classe == "EditText") and len(lados) == 4:
                achados.append((nome, classe, lados))
        # O Android virtual às vezes trava um programa dele mesmo (a tela inicial, por exemplo) e põe um aviso por cima
        # de tudo. Se o aviso não é do nosso app, fecha e olha de novo.
        if any(re.search(r"isn.t responding|keeps stopping|has stopped", n) and "Pesquisador" not in n for n, _, _ in achados):
            botao = next((l for n, _, l in achados if n in ("Wait", "Close app", "Close")), None)
            if botao:
                print("   (fechando um aviso do Android virtual:", achados[0][0] + ")", flush=True)
                sh(f"input tap {(botao[0] + botao[2]) // 2} {(botao[1] + botao[3]) // 2}")
                time.sleep(2)
                continue
        return achados
    return []


def achar(texto, exato=False, campo=False):
    """Onde está, na tela, o botão ou texto (ou, com campo=True, a primeira caixa de digitar)."""
    for nome, classe, (x1, y1, x2, y2) in nos():
        if (classe == "EditText") == campo and (nome == texto if exato else texto in nome) and x2 > x1 and y2 > y1:
            return (x1 + x2) // 2, (y1 + y2) // 2
    return None


def rolar_ate(texto, vezes=20):
    for _ in range(vezes):
        ponto = achar(texto)
        if ponto and 250 < ponto[1] < 2150:
            return ponto
        sh("input swipe 540 1800 540 500 120")
        time.sleep(1.2)
    return None


def esperar(texto, t=60, exato=False):
    fim = time.time() + t
    while time.time() < fim:
        ponto = achar(texto, exato)
        if ponto:
            return ponto
        time.sleep(1)
    return None


def tocar(texto, exato=False, t=20):
    ponto = esperar(texto, t, exato)
    if ponto:
        sh(f"input tap {ponto[0]} {ponto[1]}")
        time.sleep(1.2)
    return bool(ponto)


def na_frente():
    achado = re.search(r"(?:topResumedActivity|mResumedActivity)[^\n]*?\s([\w.]+/[\w.$]+)", sh("dumpsys activity activities"))
    return achado.group(1) if achado else ""


def aviso_do_android():
    janelas = sh("dumpsys window windows")
    return " / ".join(sorted(set(re.findall(r"Application (?:Error|Not Responding): " + re.escape(PACOTE), janelas))))


def pid():
    """Processo da janela do app."""
    return sh(f"pidof {PACOTE}")


def pid_programa():
    """Processo do serviço, onde o programa roda."""
    return sh(f"pidof {PACOTE}:service_pesquisa")


def em_primeiro_plano():
    return "isForeground=true" in sh(f"dumpsys activity services {PACOTE}")


def aviso_na_barra():
    """O que o app está mostrando na barra de notificações: {título, texto, porcentagem...} ou {}."""
    for bloco in re.split(r"NotificationRecord\(", sh("dumpsys notification --noredact"))[1:]:
        if f"pkg={PACOTE} " in bloco[:200]:
            achado = {n: re.search(r"android\." + c + r"=[^(\n]*\((.*?)\)\s*\n", bloco) for n, c in
                      (("titulo", "title"), ("texto", "text"), ("inteiro", "bigText"), ("porcento", "progress"))}
            achado = {n: v.group(1) if v else "" for n, v in achado.items()}
            achado["canal"] = (re.search(r"channel=(\w+)", bloco) or [0, ""])[1]
            return achado
    return {}


def fechar_nos_recentes():
    """Como arrastar o app para fora da lista de aplicativos recentes."""
    achado = re.search(r"taskId=(\d+): " + re.escape(PACOTE), sh("am stack list"))
    return achado and sh(f"am stack remove {achado.group(1)}")


def tudo_fechado(t=20):
    """Espera a janela e o programa terminarem. Devolve quantos segundos levou, ou None se algum continuou."""
    comeco = time.time()
    while time.time() - comeco < t:
        if not pid() and not pid_programa():
            return round(time.time() - comeco, 1)
        time.sleep(0.5)
    return None


def segurando_processador():
    return bool(re.search(r"PARTIAL_WAKE_LOCK\s+'pesquisador:pesquisa'", sh("dumpsys power")))


def movimento():
    """Quantos pedidos o app já fez à internet de mentira."""
    return len(internet_falsa.REGISTRO) + internet_falsa.CONTAGEM.get("ia", 0)


def pedir(caminho, dados=None, token="", t=60):
    pedido = urllib.request.Request("http://127.0.0.1:18765" + caminho, data=None if dados is None else json.dumps(dados).encode(),
                                    headers={"Host": "127.0.0.1:8765", "X-Pesquisador": token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=t) as r:
            corpo = r.read().decode()
    except urllib.error.HTTPError as erro:
        corpo = erro.read().decode()
    return json.loads(corpo) if corpo.startswith("{") else corpo


def abrir(t=120):
    comeco = time.time()
    sh(f"am start -W -n {TELA}")
    fim = time.time() + t
    while time.time() < fim:
        try:
            quem = pedir("/api/ola", t=5)
            if isinstance(quem, dict):
                return quem, time.time() - comeco
        except Exception:
            pass
        time.sleep(0.5)
    print("   o programa não ligou. Na frente:", na_frente(), "|", sh("dumpsys power | grep mWakefulness="), flush=True)
    explicar(40)
    return {}, time.time() - comeco


def pegar_token():
    return re.search(r'PESQUISADOR_TOKEN = "([^"]+)"', pedir("/")).group(1)


def tela_do_programa(t=60):
    return esperar("Encerrar programa", t)


# ---------------------------------------------------------------------------
apk = glob.glob(os.path.join(sys.argv[1], "novo", "*.apk"))[0]
anterior = (glob.glob(os.path.join(sys.argv[1], "anterior", "*.apk")) or [""])[0]  # o que as pessoas já têm no celular
print("APK:", os.path.basename(apk), os.path.getsize(apk), "| esperado: versão", VERSAO, "| anterior:", anterior or "nenhum")
print("Android", sh("getprop ro.build.version.release"), "|", sh("getprop ro.product.cpu.abilist"))
adb("forward", "tcp:18765", "tcp:8765")
sh("svc power stayon true; settings put system screen_off_timeout 1800000")  # a tela só apaga quando o teste manda
time.sleep(150)  # recém-ligado, o Android virtual passa uns 2 minutos matando programas (até os do Google)
adb("logcat", "-G", "16M"); adb("logcat", "-c")
subprocess.Popen("adb logcat -v time > /tmp/registro.txt 2>/dev/null", shell=True)


def como_o_app(comando, t=90):
    """Roda um comando com o acesso do próprio app (só ele enxerga a própria pasta)."""
    return sh(f"run-as {PACOTE} sh -c '{comando}'", t=t)


def guardados():
    return pedir("/api/estado", token=pegar_token()).get("anteriores") or []


def explicar(linhas=90):
    """Quando o app não abre: mostra o que o Android registrou sobre ele."""
    time.sleep(1)
    todas = open("/tmp/registro.txt", errors="replace").read().splitlines()
    dele = [l for l in todas if re.search(r"saviopb2|isadoracademico|python|/pesquisa|PythonActivity|PythonUtil|ActivityManager|AndroidRuntime|DEBUG  |libc  |WebViewLoader|jnius|lowmemory|ndk_translation", l)
            and "Could not ping" not in l]
    print("\n".join(["   . " + l[:230] for l in dele[-linhas:]]), flush=True)


print("\n== 0. Instalar do zero e abrir pela primeira vez, 4 vezes")
for vez in range(1, 5):
    adb("uninstall", PACOTE)
    ok(f"instalação {vez}", "Success" in adb("install", "-g", apk, t=240))
    quem, demora = abrir(100)
    if not ok(f"primeira abertura {vez}", quem.get("programa") and tela_do_programa(30), f"{demora:.0f}s"):
        print("   na frente:", na_frente(), "| processo:", pid() or "nenhum")
        explicar()
sh(f"am force-stop {PACOTE}")

print("\n== 1. Abrir")
quem, demora = abrir()
ok("o programa liga dentro do app", quem.get("programa"), f"{demora:.0f}s")
ok(f"é a versão {VERSAO}", quem.get("versao") == VERSAO, quem.get("versao"))
ok("a tela do programa aparece", tela_do_programa(90))
ok("tem o botão 'Como usar'", achar("Como usar"))
foto("abriu")

print("\n== 2. Falar com a IA de verdade (com uma chave falsa, só para ver a recusa)")
if quem:
    r = pedir("/api/chave", {"chave": "sk-ant-api03-chave-falsa-do-teste", "lembrar": False}, pegar_token(), t=90)
    ok("a IA responde e recusa a chave falsa", "inválida" in str(r.get("erro")), r.get("erro"))

print("\n== 3. Encerrar programa")
ok("toca em 'Encerrar programa'", tocar("Encerrar programa"))
ok("aparece a pergunta", esperar("Encerrar o Pesquisador?", 8))
foto("pergunta")
tocar("Não", exato=True, t=5)
ok("'Não' fecha a pergunta e o app continua", not achar("Encerrar o Pesquisador?") and pid())
desde = os.path.getsize("/tmp/registro.txt"); tocar("Encerrar programa"); tocar("Sim", exato=True, t=5); levou = tudo_fechado()
ok("'Sim' fecha o app e o programa", levou is not None and PACOTE not in na_frente(), (f"{levou}s", na_frente(), pid(), pid_programa()))
print("\n".join("   . " + l[6:190] for l in open("/tmp/registro.txt", "rb").read()[desde:].decode(errors="replace").splitlines()
                if PACOTE in l and re.search(r"Start proc|Scheduling restart|has died|Killing", l)))
ok("sem aviso de erro do Android", not aviso_do_android(), aviso_do_android())
quem, demora = abrir(60)
ok("reabre logo em seguida", quem and tela_do_programa(60), f"{demora:.0f}s")
sh("input keyevent 4; sleep 0.5; input keyevent 4"); time.sleep(3)
quem, demora = abrir(60)
ok("fecha com o botão voltar e reabre", quem and tela_do_programa(60), f"{demora:.0f}s")

print("\n== 4. Pesquisa completa (internet de mentira, com quedas de conexão)")
import internet_falsa  # noqa: E402
porta = internet_falsa.ligar()
open("/tmp/internet_falsa.txt", "w").write(f"http://10.0.2.2:{porta}")


def usar_internet_falsa(inatividade=""):
    """Põe o arranjo de teste dentro do app instalado, no lugar do servico.py."""
    sh(f"am force-stop {PACOTE}")
    open("/tmp/inatividade.txt", "w").write(inatividade)
    for origem in (os.path.join(AQUI, "app_com_internet_falsa.py"), "/tmp/internet_falsa.txt", "/tmp/inatividade.txt"):
        adb("push", origem, "/data/local/tmp/")
    sh("chmod 644 /data/local/tmp/*.py /data/local/tmp/*.txt")
    como_o_app("cd files/app && (test -f servico_original.pyc || mv servico.pyc servico_original.pyc); "
               "cp /data/local/tmp/app_com_internet_falsa.py servico.py; cp /data/local/tmp/internet_falsa.txt /data/local/tmp/inatividade.txt .")


def comecar_pesquisa(token):
    pedir("/api/chave", {"chave": "sk-ant-teste-valida"}, token)
    return pedir("/api/iniciar", {"perfil": "grupo", "descricao": "Serpentes nas cidades durante a estação chuvosa.", "assuntos": "serpentes em áreas urbanas",
                                  "exclusoes": "", "ano": "2010", "sem_limite": False, "prioridade_brasil": False, "apenas_portugues": False,
                                  "fontes_extras": False, "leitura": True}, token)


def ver_trabalho(token):
    try:
        return pedir("/api/andamento", token=token, t=6).get("trabalho") or {}
    except Exception as erro:
        return {"sem_resposta": type(erro).__name__}


usar_internet_falsa()
print(como_o_app("ls files/app | grep -v lib"))
quem, _ = abrir()
trabalho = {}
if ok("liga com a internet de mentira", quem):
    token = pegar_token()
    ok("aceita a chave do teste", pedir("/api/chave", {"chave": "sk-ant-teste-valida"}, token).get("ok"))
    r = pedir("/api/iniciar", {"perfil": "grupo", "descricao": "Quero entender por que aparecem tantas serpentes nas cidades durante a estação chuvosa.",
                               "assuntos": "acidentes com serpentes em áreas urbanas\nmanejo e resgate de serpentes", "exclusoes": "toxinas", "ano": "2010",
                               "sem_limite": False, "prioridade_brasil": False, "apenas_portugues": False, "fontes_extras": True, "leitura": True}, token)
    ok("a pesquisa começa", r.get("ok"), "" if r.get("ok") else r)
    tocar("Allow", exato=True, t=12)  # na primeira pesquisa o app pede para rodar em segundo plano
    comeco = time.time()
    while time.time() - comeco < 600:
        time.sleep(3)
        andamento = pedir("/api/andamento", token=token)
        trabalho = andamento.get("trabalho") or {}
        if not trabalho.get("rodando"):
            break
    resultado = andamento.get("resultado") or {}
    ok("a pesquisa termina", trabalho.get("mensagem") == "Pronto!" and not trabalho.get("erro"), trabalho.get("erro") or f"{time.time() - comeco:.0f}s")
    print("resultado:", json.dumps({k: v for k, v in resultado.items() if isinstance(v, (int, str, bool))}, ensure_ascii=False)[:900])
    ok("seguiu link de PDF com acento e espaço", any("educação ambiental" in c for c in internet_falsa.REGISTRO))
    ok("seguiu redirecionamento de site moderno", "/pdf/destino.pdf" in internet_falsa.REGISTRO)

    print("\n== 5. Relatório e links")
    url = str(resultado.get("relatorio_url") or "")
    pagina = pedir(url) if url.startswith("/relatorio/") else ""
    ok("o relatório abre", len(pagina) > 20000, f"{len(pagina)} letras")
    lidos = len(re.findall(r"Lido por completo|lido por completo", pagina))
    ok("leu PDFs e páginas no celular", lidos > 0, f"{lidos} marcas de leitura completa")
    sh(f"am force-stop {PACOTE}"); abrir(); tela_do_programa()
    campo = achar("", campo=True)
    if ok("tem onde colar a chave", campo):
        sh(f"input tap {campo[0]} {campo[1]}"); time.sleep(1); sh("input text sk-ant-teste-valida"); sh("input keyevent 111"); time.sleep(1)
        tocar("Conferir chave"); ok("a chave digitada na tela abre o formulário", esperar("Chave da IA conferida", 30))
        foto("formulario")
    tema = (pedir("/api/estado", token=pegar_token()).get("anteriores") or [{}])[0].get("tema", "")
    ponto = rolar_ate(tema[:30]) if tema else None
    if ok("a pesquisa aparece na lista", ponto, tema[:60]):
        sh(f"input tap {ponto[0]} {ponto[1]}"); time.sleep(4)
        ok("o relatório abre dentro do app", PACOTE in na_frente() and not achar("Conferir chave"))
        foto("relatorio")
        ponto = rolar_ate("Abrir o trabalho")
        if ok("acha um link de artigo", ponto):
            sh(f"input tap {ponto[0]} {ponto[1]}"); time.sleep(5)
            ok("o artigo abre no navegador do celular", na_frente() and PACOTE not in na_frente(), na_frente())
            foto("link_externo")
            sh(f"am start -n {TELA}"); time.sleep(2)
            ok("o relatório continua aberto ao voltar", achar("Abrir o trabalho"))

print("\n== 6. Trabalhar em segundo plano")


def dormir():
    """Tela apagada, fora da tomada e em sono profundo, como um celular esquecido na mesa."""
    sh("input keyevent 223; sleep 1; dumpsys battery unplug; dumpsys deviceidle enable; dumpsys deviceidle force-idle")
    return sh("dumpsys deviceidle get deep")


def acordar():
    sh("dumpsys deviceidle unforce; dumpsys battery reset; input keyevent 224; wm dismiss-keyguard; sleep 1")


def ver_avisos(nome):
    sh("cmd statusbar expand-notifications"); time.sleep(2.5); foto(nome)


if quem:
    # Instalação sem nenhuma permissão dada: os pedidos aparecem na primeira pesquisa, um de cada vez.
    adb("uninstall", PACOTE); adb("install", apk, t=240); abrir(); usar_internet_falsa(); abrir(); tela_do_programa(); token = pegar_token()
    internet_falsa.LENTIDAO_IA["s"] = 15.0
    r = comecar_pesquisa(token); ok("começa a pesquisa", r.get("ok"), "" if r.get("ok") else r)
    ok("pede para mostrar avisos", esperar("send you notifications", 20)); foto("pedido_avisos"); tocar("Allow", exato=True, t=5)
    ok("depois pede para rodar em segundo plano", esperar("run in background", 20) or achar("Let app always")); foto("pedido_segundo_plano"); tocar("Allow", exato=True, t=5); time.sleep(3)
    ok("o Android guardou as duas permissões", "POST_NOTIFICATIONS: granted=true" in sh(f"dumpsys package {PACOTE}") and PACOTE in sh("dumpsys deviceidle whitelist"))
    # O teste começou a pesquisa por fora da página: ao sair do app e voltar, ela percebe e mostra o andamento.
    sh("input keyevent 3"); time.sleep(3); sh(f"am start -n {TELA}")
    ok("ao voltar para o app, a tela mostra o andamento", esperar("Pesquisando...", 20)); foto("andamento")

    aviso = {}
    for _ in range(15):
        aviso = aviso_na_barra()
        if aviso:
            break
        time.sleep(1)
    ok("o andamento aparece na barra de notificações", aviso.get("canal") == "andamento" and re.match(r"Pesquisando: \d+%", aviso.get("titulo", "")), aviso)
    ok("o serviço está em primeiro plano, segurando o processador", em_primeiro_plano() and segurando_processador())
    ver_avisos("aviso_andamento"); sh("cmd statusbar collapse")

    def continua(nome, segundos=50):
        antes, aviso_antes = movimento(), aviso_na_barra()
        time.sleep(segundos)
        t = ver_trabalho(token)
        return ok(nome, movimento() > antes and (t.get("rodando") or t.get("mensagem") == "Pronto!"),
                  f"{movimento() - antes} pedidos à internet em {segundos}s; aviso: {aviso_antes.get('titulo')} -> {aviso_na_barra().get('titulo')}; {t.get('sem_resposta', '')}")

    print("   sono profundo:", dormir())
    continua("continua com a tela apagada e o celular em sono profundo", 60); acordar()
    ok("ao acender a tela, a página continua acompanhando", esperar("Pesquisando...", 20) and not achar("Não consegui falar")); foto("tela_acesa")
    fechar_nos_recentes(); time.sleep(3)
    ok("fechar o app nos recentes fecha só a janela", not pid() and pid_programa(), f"janela: {pid() or 'fechada'}, programa: {pid_programa() or 'morto'}")
    continua("continua com o app fechado", 40)
    abrir(); ok("ao abrir de novo, mostra a pesquisa em andamento", esperar("Pesquisando...", 30)); foto("voltou")
    sh("input keyevent 3"); sh("am start -a android.settings.SETTINGS"); time.sleep(12); print("   am kill:", sh(f"am kill {PACOTE}") or "feito"); time.sleep(3)
    ok("o celular limpando a memória não mata a pesquisa", pid_programa(), f"janela: {pid() or 'morta'}, programa: {pid_programa() or 'morto'}")
    internet_falsa.LENTIDAO_IA["s"] = 0.3
    fim = time.time() + 180
    while time.time() < fim and aviso_na_barra().get("canal") != "fim":
        time.sleep(1)
    aviso = aviso_na_barra(); ok("avisa quando termina, com o app fora da tela", aviso.get("titulo") == "Pesquisa concluída", aviso)
    ok("depois de terminar, solta o processador", not segurando_processador())
    ver_avisos("aviso_fim"); ok("tocar no aviso abre o resultado", tocar("Pesquisa concluída", t=10) and esperar("Pronto!", 40)); foto("resultado"); time.sleep(2)
    ok("com o resultado na tela, o aviso some", not aviso_na_barra() and not em_primeiro_plano(), aviso_na_barra())
    fechar_nos_recentes(); levou = tudo_fechado(); ok("sem pesquisa, fechar o app encerra tudo", levou is not None, (f"{levou}s", pid(), pid_programa()))
    time.sleep(5)  # o Android 14 ainda fecha o que abrir até 1 segundo depois de o app sair dos recentes

    print("   -- o celular mata o programa no meio da pesquisa")
    abrir(); tela_do_programa(); token = pegar_token(); internet_falsa.LENTIDAO_IA["s"] = 6.0; comecar_pesquisa(token); time.sleep(8)
    ok("não pede as permissões de novo", not achar("Allow", exato=True) and PACOTE in na_frente(), na_frente())
    como_o_app(f"kill -9 {pid_programa()}"); ok("com a janela aberta, o programa liga de novo sozinho", esperar("parou no meio", 40)); foto("parou_no_meio")
    print("   ", [n for n, _, _ in nos() if "parou no meio" in n][:1])
    ok("não sobra um aviso de pesquisa que já não existe", not aviso_na_barra() and not em_primeiro_plano(), aviso_na_barra())
    sh(f"dumpsys deviceidle whitelist -{PACOTE}"); comecar_pesquisa(pegar_token())  # como se a pessoa não tivesse permitido o segundo plano
    ok("depois de parar no meio, pede o segundo plano de novo", esperar("run in background", 20) or achar("Let app always")); tocar("Allow", exato=True, t=5); time.sleep(2)
    ok("e o Android guarda a permissão", PACOTE in sh("dumpsys deviceidle whitelist"))

    print("   -- muito tempo depois de terminar (o programa se desliga sozinho)")
    usar_internet_falsa("40"); abrir(); tela_do_programa(); token = pegar_token(); internet_falsa.LENTIDAO_IA["s"] = 0.3; comecar_pesquisa(token); time.sleep(1)
    fechar_nos_recentes(); fim = time.time() + 240
    while time.time() < fim and pid_programa():
        time.sleep(3)
    aviso = aviso_na_barra(); ok("o programa se desligou e o aviso continua na barra", not pid_programa() and aviso.get("titulo") == "Pesquisa concluída", (pid_programa(), aviso))
    sh("cmd statusbar expand-notifications"); time.sleep(2); ok("tocar no aviso oferece o relatório", tocar("Pesquisa concluída", t=10) and esperar("Ver o relatório", 60)); foto("ver_relatorio")
    ok("e o aviso sai da barra", not aviso_na_barra(), aviso_na_barra())
    ok("o relatório abre", tocar("Ver o relatório") and (time.sleep(4) or not achar("Conferir chave"))); foto("relatorio_pelo_aviso")
    internet_falsa.LENTIDAO_IA["s"] = 0.0

print("\n== 7. Atualizar por cima da versão anterior, sem desinstalar")
if anterior and quem:
    usar_internet_falsa(); abrir(); tela_do_programa(); token = pegar_token(); comecar_pesquisa(token); fim = time.time() + 180
    while time.time() < fim and ver_trabalho(token).get("rodando"):
        time.sleep(2)
    lista = guardados()
    ok("há relatórios guardados", lista, len(lista))
    ok("eles ficam fora da pasta do programa", como_o_app("ls files/dados/resultados") and "No such file" in como_o_app("ls files/app/resultados"))
    with open("/tmp/relatorios.tar", "wb") as copia:
        subprocess.run(["adb", "exec-out", f"run-as {PACOTE} tar -C files/dados -cf - resultados"], stdout=copia, timeout=60)
    adb("uninstall", PACOTE)
    ok("instala a versão anterior", "Success" in adb("install", "-g", anterior, t=240)); abrir(); tela_do_programa(); sh(f"am force-stop {PACOTE}")
    adb("push", "/tmp/relatorios.tar", "/data/local/tmp/relatorios.tar"); sh("chmod 644 /data/local/tmp/relatorios.tar")
    print(como_o_app("mkdir -p files/dados && tar -C files/dados -xf /data/local/tmp/relatorios.tar && touch files/app/marca && ls files files/dados"))
    antes = como_o_app("cat files/app/private.version")
    saida = adb("install", "-r", "-g", apk, t=240); ok("a versão nova instala por cima", "Success" in saida, saida[-200:])
    quem, demora = abrir(); ok("abre depois de atualizar", quem and tela_do_programa(60), f"{demora:.0f}s")
    if como_o_app("cat files/app/private.version") == antes:
        print("   os dois APKs vêm do mesmo build: aqui o teste finge que o anterior era outro")
        sh(f"am force-stop {PACOTE}"); como_o_app("echo outra > files/app/private.version"); quem, _ = abrir(); tela_do_programa()
    ok("o Android trocou a pasta do programa", "No such file" in como_o_app("ls files/app/marca"))
    ok(f"é a versão {VERSAO}", quem.get("versao") == VERSAO, quem.get("versao"))
    depois = guardados(); ok("os relatórios continuam na lista", depois == lista, f"antes {len(lista)}, depois {len(depois)}")
    ok("e abrem", depois and all(len(pedir(r["url"])) > 20000 for r in depois))
    foto("depois_de_atualizar")
elif not anterior:
    print("não há APK anterior para comparar")

print("\n== 8. Reinstalar num celular com o backup do Google ligado")
print(sh("bmgr enable true"), "|", sh("bmgr transport com.android.localtransport/.LocalTransport"))
sh("settings put secure backup_local_transport_parameters is_encrypted=true")
print(como_o_app("du -sk files files/app files/dados").replace("\n", " | "))
print("   ", sh(f"bmgr backupnow {PACOTE}", t=240).replace("\n", " | ")[-400:])
adb("uninstall", PACOTE); ok("reinstala", "Success" in adb("install", "-g", apk, t=240)); time.sleep(8)
print("    o que o Android devolveu do backup:", como_o_app("ls files").replace("\n", " ") or "nada")
quem, demora = abrir(); ok("o app abre normalmente", quem and tela_do_programa(60), f"{demora:.0f}s")
if quem:
    print("    relatórios que voltaram com o backup:", len(guardados()))

print("\n== 9. Erros registrados pelo Android")
registro = adb("logcat", "-d", t=60)
graves = [l for l in registro.splitlines() if re.search(r"FATAL EXCEPTION|Fatal signal|Traceback \(most recent|Error:", l) and re.search(r"python|Python|DEBUG|AndroidRuntime|libc", l)]
print("\n".join(graves[-25:]) or "nenhum")
print("\n".join([l for l in registro.splitlines() if re.search(r" (python|pesquisa) *:", l)][-30:]))
print(f"\nRESUMO: {len(falhas)} falha(s)", falhas)
sys.exit(1 if falhas else 0)
