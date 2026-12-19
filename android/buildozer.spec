[app]

# (str) Title of your application
title = Pesquisador Acadêmico

# (str) Package name
package.name = pesquisadoracademico

# (str) Package domain (needed for android/ios packaging)
package.domain = com.saviopb2

# (str) Source code where the main.py live
# ".." porque o main.py e o pesquisador.py ficam na raiz do repositório,
# e este buildozer.spec fica dentro da pasta android/.
source.dir = ..

# (list) Source files to include (let empty to include all the files)
source.include_exts = py

# (list) Pastas da raiz do repositório que NÃO fazem parte do app Android
# (o site compartilhado e a pasta deste próprio buildozer.spec)
source.exclude_dirs = android,.git,.github,resultados,resultados_sessoes

# (str) Application versions
version = 5.2

# (list) Application requirements
# python3 + só as 2 bibliotecas puras em Python que o programa precisa
# (a biblioteca "anthropic" oficial NÃO entra aqui: foi substituída pela
# pasta anthropic/ deste mesmo projeto, que fala com a API usando requests)
requirements = python3,requests,pypdf,certifi,charset-normalizer,idna,urllib3

# (str) Presentation bootstrap: mostra o programa numa tela WebView, exibindo
# a página que o próprio pesquisador.py serve em 127.0.0.1 (igual ao
# navegador no Windows, só que dentro do próprio app)
p4a.bootstrap = webview

# (int) Porta onde o pesquisador.py abre o servidor local (PORTA_PREFERIDA
# no topo do pesquisador.py). A tela do app carrega esse endereço sozinha.
p4a.port = 8765

# (str) Supported orientation (one of landscape, sensorLandscape, portrait or all)
orientation = portrait

# (bool) Indicate if the application should be fullscreen or not
fullscreen = 0

# (list) Permissions
# INTERNET: para falar com a IA da Anthropic, a OpenAlex e a BDTD.
android.permissions = INTERNET

# (int) Target Android API, minimum API, ABIs
android.api = 34
android.minapi = 24
# só arm64-v8a por enquanto (celulares modernos); dá pra acrescentar
# armeabi-v7a depois, mas isso quase dobra o tempo de build
android.archs = arm64-v8a

# (bool) Copy library instead of symlink (needed for some platforms)
android.copy_libs = 1

# (bool) backup user's data (padrão do buildozer)
android.allow_backup = True

# (bool) Aceita sozinho a licença do Android SDK (senão o build trava esperando
# uma resposta que nunca chega, porque ninguém está olhando o terminal)
android.accept_sdk_license = True

[buildozer]

# (int) Log level (2 = debug, útil para entender um build que falhar)
log_level = 2

# (int) Display warning if buildozer is run as root
warn_on_root = 1
