[app]
title = Pesquisador Acadêmico
package.name = pesquisadoracademico
package.domain = com.saviopb2
source.dir = ..
source.include_exts = py
source.exclude_dirs = android,.git,.github,resultados,resultados_sessoes
version = 5.2
requirements = python3,requests,pypdf,certifi,charset-normalizer==2.1.1,idna,urllib3
p4a.bootstrap = webview
p4a.port = 8765
orientation = portrait
fullscreen = 0
android.permissions = INTERNET
android.api = 34
android.minapi = 24
android.archs = arm64-v8a
android.copy_libs = 1
android.allow_backup = True
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
