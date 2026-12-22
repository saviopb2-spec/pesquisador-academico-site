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
    return sh(f"pidof {PACOTE}")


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
    dele = [l for l in todas if re.search(r"saviopb2|isadoracademico|python|PythonActivity|PythonUtil|AndroidRuntime|DEBUG  |libc  |WebViewLoader|jnius|lowmemory|ndk_translation", l)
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
tocar("Encerrar programa"); tocar("Sim", exato=True, t=5); time.sleep(4)
ok("'Sim' fecha o app", not pid() and PACOTE not in na_frente(), na_frente())
ok("sem aviso de erro do Android", not aviso_do_android(), aviso_do_android())
quem, demora = abrir(60)
ok("reabre logo em seguida", quem and tela_do_programa(60), f"{demora:.0f}s")
sh("input keyevent 4; sleep 0.5; input keyevent 4"); time.sleep(3)
quem, demora = abrir(60)
ok("fecha com o botão voltar e reabre", quem and tela_do_programa(60), f"{demora:.0f}s")

print("\n== 4. Pesquisa completa (internet de mentira, com quedas de conexão)")
import internet_falsa  # noqa: E402
porta = internet_falsa.ligar()
sh(f"am force-stop {PACOTE}")
open("/tmp/internet_falsa.txt", "w").write(f"http://10.0.2.2:{porta}")
adb("push", os.path.join(AQUI, "app_com_internet_falsa.py"), "/data/local/tmp/main.py"); adb("push", "/tmp/internet_falsa.txt", "/data/local/tmp/internet_falsa.txt")
print(sh("chmod 644 /data/local/tmp/main.py /data/local/tmp/internet_falsa.txt; "
         f"run-as {PACOTE} sh -c 'cd files/app && (test -f main_original.pyc || mv main.pyc main_original.pyc); "
         "cp /data/local/tmp/main.py /data/local/tmp/internet_falsa.txt . && ls main* internet*'"))
quem, _ = abrir()
trabalho = {}
if ok("liga com a internet de mentira", quem):
    token = pegar_token()
    ok("aceita a chave do teste", pedir("/api/chave", {"chave": "sk-ant-teste-valida"}, token).get("ok"))
    r = pedir("/api/iniciar", {"perfil": "grupo", "descricao": "Quero entender por que aparecem tantas serpentes nas cidades durante a estação chuvosa.",
                               "assuntos": "acidentes com serpentes em áreas urbanas\nmanejo e resgate de serpentes", "exclusoes": "toxinas", "ano": "2010",
                               "sem_limite": False, "prioridade_brasil": False, "apenas_portugues": False, "fontes_extras": True, "leitura": True}, token)
    ok("a pesquisa começa", r.get("ok"), "" if r.get("ok") else r)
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

print("\n== 6. Sair do app no meio da pesquisa")
if quem:
    sh(f"am force-stop {PACOTE}"); abrir(); tela_do_programa(); token = pegar_token()
    pedir("/api/chave", {"chave": "sk-ant-teste-valida"}, token)
    internet_falsa.LENTIDAO_IA["s"] = 6.0
    r = pedir("/api/iniciar", {"perfil": "grupo", "descricao": "Serpentes nas cidades durante a estação chuvosa.", "assuntos": "serpentes em áreas urbanas", "exclusoes": "",
                               "ano": "2010", "sem_limite": False, "prioridade_brasil": False, "apenas_portugues": False, "fontes_extras": False, "leitura": True}, token)
    ok("começa outra pesquisa", r.get("ok"), "" if r.get("ok") else r)
    time.sleep(5); sh("input keyevent 3"); sh("am start -a android.settings.SETTINGS"); comeco = time.time(); parou = None; fim_no_fundo = False
    while time.time() - comeco < 150:
        antes = len(internet_falsa.REGISTRO) + internet_falsa.CONTAGEM.get("ia", 0)
        time.sleep(10)
        andou = len(internet_falsa.REGISTRO) + internet_falsa.CONTAGEM.get("ia", 0) - antes
        try:
            trabalho = pedir("/api/andamento", token=token, t=6).get("trabalho") or {}
            estado = "terminou" if not trabalho.get("rodando") else "rodando"
        except Exception as erro:
            estado = "sem resposta (" + type(erro).__name__ + ")"
            parou = parou or int(time.time() - comeco)
        print(f"   {int(time.time() - comeco):3d}s fora do app: {estado}, pedidos à internet nos últimos 10s: {andou}, processo: {pid() or 'nenhum'}", flush=True)
        if estado == "terminou":
            fim_no_fundo = True
            break
    ok("a pesquisa continua com o app em segundo plano", fim_no_fundo or not parou, "" if fim_no_fundo or not parou else f"parou de responder aos {parou}s")
    internet_falsa.LENTIDAO_IA["s"] = 0.0
    sh(f"am start -n {TELA}"); comeco = time.time(); trabalho = {}
    while time.time() - comeco < 240:
        try:
            trabalho = pedir("/api/andamento", token=token, t=6).get("trabalho") or {}
            if not trabalho.get("rodando"):
                break
        except Exception:
            pass
        time.sleep(3)
    ok("ao voltar, a pesquisa termina", trabalho.get("mensagem") == "Pronto!" and not trabalho.get("erro"), trabalho.get("erro") or f"{time.time() - comeco:.0f}s depois de voltar")

print("\n== 7. Atualizar por cima da versão anterior, sem desinstalar")
if anterior and quem:
    sh(f"am force-stop {PACOTE}"); abrir(); tela_do_programa(); lista = guardados()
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
print("\n".join([l for l in registro.splitlines() if " python " in l or "python  :" in l][-25:]))
print(f"\nRESUMO: {len(falhas)} falha(s)", falhas)
sys.exit(1 if falhas else 0)
