# -*- coding: utf-8 -*-
"""Instala do zero e abre o app várias vezes, anotando o motivo quando ele fecha sozinho."""
import glob, re, subprocess, sys, time, urllib.request
PACOTE = "com.saviopb2.pesquisadoracademico"
def adb(*p, t=120):
    r = subprocess.run(["adb", *p], capture_output=True, text=True, timeout=t, errors="replace"); return (r.stdout + r.stderr).strip()
def sh(c, t=120): return adb("shell", c, t=t)
def no_ar():
    try:
        p = urllib.request.Request("http://127.0.0.1:18765/api/ola", headers={"Host": "127.0.0.1:8765"}); return b"versao" in urllib.request.urlopen(p, timeout=4).read()
    except Exception: return False
apk = glob.glob(sys.argv[1] + "/*.apk")[0]; vezes = int(sys.argv[2]); zero = sys.argv[3] == "zero"
adb("logcat", "-G", "16M"); adb("forward", "tcp:18765", "tcp:8765"); print("APK", apk, sh("cat /proc/meminfo | head -3").replace("\n", " "), flush=True)
time.sleep(20); bons = 0
if not zero: adb("install", "-g", apk, t=240)
for v in range(1, vezes + 1):
    if zero: adb("uninstall", PACOTE); print("  ", adb("install", "-g", apk, t=240)[-60:].replace("\n", " "))
    else: sh(f"am force-stop {PACOTE}")
    adb("logcat", "-c"); t = time.time(); sh(f"am start -W -n {PACOTE}/org.kivy.android.PythonActivity"); pid = sh(f"pidof {PACOTE}"); certo = False
    while time.time() - t < 80:
        if no_ar(): certo = True; break
        if not sh(f"pidof {PACOTE}") and time.time() - t > 3: break
        time.sleep(0.5)
    if certo:
        time.sleep(6); certo = bool(sh(f"pidof {PACOTE}"))
    bons += certo; print(f"{'ABRIU ' if certo else 'FECHOU'} {v}/{vezes}  {time.time() - t:.0f}s  pid {pid}", flush=True)
    if not certo:
        time.sleep(1.5); print("   motivo do Android:", re.sub(r"\s+", " ", sh(f"dumpsys activity exit-info {PACOTE}"))[:900])
        log = adb("logcat", "-d", "-v", "time").splitlines()
        i = next((k for k, l in enumerate(log) if "has died" in l and PACOTE in l), None)
        z = [l for l in log if re.search(r"Zygote.*(exited|" + (pid or "x") + r")|lowmemory|oom|Killing|am_kill|tombstone|crash_dump|Fatal|FORTIFY|Abort", l, re.I)]
        print("\n".join("   z " + l[:220] for l in z[-25:]))
        d = [l for l in log if re.search(r"\(\s*" + (pid or "x") + r"\)", l)]
        print("\n".join("   p " + l[:220] for l in d[-45:]))
        if i: print("\n".join("   m " + l[:200] for l in log[max(0, i - 30):i + 3]))
        print("   dmesg:", sh("dmesg 2>/dev/null | grep -iE 'oom|killed process|segfault|traps' | tail -5")[:600], flush=True)
print(f"RESULTADO {apk}: {bons} de {vezes} abriram ({'instalando do zero' if zero else 'já instalado'})")
