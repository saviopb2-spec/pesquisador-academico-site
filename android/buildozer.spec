[app]
title = Pesquisador Acadêmico
package.name = pesquisadoracademico
package.domain = com.saviopb2
source.dir = ..
source.include_exts = py,pem
source.exclude_dirs = android,testes,.git,.github,resultados,resultados_sessoes
version = 5.7
requirements = python3,pypdf
p4a.bootstrap = webview
p4a.port = 8765
# Sempre a mesma versão do motor do app: o código em android/java depende dela.
p4a.commit = bb42398b3eb7cf4d8c156b0612d98dd46e76e43b
orientation = portrait
fullscreen = 0
# O programa roda num serviço separado da janela (servico.py), que não para com a tela apagada.
services = pesquisa:servico.py:foregroundServiceType=dataSync
android.service_class_name = com.saviopb2.pesquisadoracademico.ServicoComAviso
android.add_src = java
android.add_resources = recursos
android.permissions = INTERNET,WAKE_LOCK,FOREGROUND_SERVICE,FOREGROUND_SERVICE_DATA_SYNC,POST_NOTIFICATIONS,REQUEST_IGNORE_BATTERY_OPTIMIZATIONS
android.api = 34
android.minapi = 24
android.archs = arm64-v8a
android.copy_libs = 1
android.allow_backup = True
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
