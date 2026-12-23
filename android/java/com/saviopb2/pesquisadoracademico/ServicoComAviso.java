package com.saviopb2.pesquisadoracademico;

import android.app.ActivityManager;
import android.app.ApplicationExitInfo;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.PowerManager;
import android.util.Log;
import java.util.List;
import org.kivy.android.PythonActivity;
import org.kivy.android.PythonService;

/**
 * O programa (servico.py) roda aqui, num processo separado da janela do app. Durante uma pesquisa o serviço fica "em
 * primeiro plano": o Android mostra o aviso de andamento e não pausa nem fecha o programa, mesmo com a tela apagada ou
 * com o app fechado na lista de recentes. Quem chama estes métodos é o servico.py.
 */
public class ServicoComAviso extends PythonService {
    private static final String ETIQUETA = "pesquisa";
    private static final String CANAL_ANDAMENTO = "andamento";
    private static final String CANAL_FIM = "fim";
    private static final long LIMITE_ACORDADO = 60 * 60 * 1000L; // renovado a cada mudança no aviso
    private static final int AVISO = 1;

    private volatile boolean emPrimeiroPlano = false;
    private PowerManager.WakeLock processador;
    private WifiManager.WifiLock wifi;

    /**
     * Mostra ou atualiza o aviso de andamento. Devolve false se o Android não deixou (isso só acontece quando o app já
     * saiu da tela antes de o aviso aparecer pela primeira vez).
     */
    public synchronized boolean andamento(String titulo, String texto, String detalhe, int porcento, boolean pausada, long inicio) {
        Notification.Builder b = montar(CANAL_ANDAMENTO, titulo, texto, detalhe);
        b.setProgress(100, Math.max(0, Math.min(100, porcento)), false);
        b.setOngoing(true).setOnlyAlertOnce(true).setCategory(Notification.CATEGORY_PROGRESS);
        b.setShowWhen(!pausada).setUsesChronometer(!pausada).setWhen(inicio);
        if (Build.VERSION.SDK_INT >= 31) {
            b.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
        }
        if (pausada) {
            soltarCelular();
        } else {
            segurarCelular();
        }
        if (emPrimeiroPlano) {
            avisos().notify(AVISO, b.build());
            return true;
        }
        try {
            if (Build.VERSION.SDK_INT >= 29) {
                startForeground(AVISO, b.build(), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
            } else {
                startForeground(AVISO, b.build());
            }
            emPrimeiroPlano = true;
        } catch (RuntimeException erro) {
            Log.w(ETIQUETA, "O Android não deixou ligar o aviso agora: " + erro);
        }
        return emPrimeiroPlano;
    }

    /** A pesquisa acabou e a pessoa não está olhando: troca o andamento por um aviso com som. */
    public synchronized void fim(String titulo, String texto) {
        soltarCelular();
        Notification.Builder b = montar(CANAL_FIM, titulo, texto, "");
        b.setAutoCancel(true).setShowWhen(true).setWhen(System.currentTimeMillis());
        avisos().notify(AVISO, b.build());
    }

    /** Nada para mostrar: tira o aviso, até o que tenha sobrado de quando o celular fechou o programa. */
    public synchronized void semAviso() {
        soltarCelular();
        stopForeground(STOP_FOREGROUND_REMOVE);
        emPrimeiroPlano = false;
        avisos().cancel(AVISO);
    }

    /** O programa vai desligar, mas a pessoa ainda não viu o resultado: o aviso continua na barra. */
    public synchronized void deixarAviso() {
        soltarCelular();
        if (emPrimeiroPlano) {
            stopForeground(STOP_FOREGROUND_DETACH);
            emPrimeiroPlano = false;
        }
    }

    /** A janela do app está na frente, com a tela acesa? */
    public boolean telaAberta() {
        List<ActivityManager.RunningAppProcessInfo> processos =
                ((ActivityManager) getSystemService(Context.ACTIVITY_SERVICE)).getRunningAppProcesses();
        if (processos != null) {
            for (ActivityManager.RunningAppProcessInfo p : processos) {
                if (getPackageName().equals(p.processName)) {
                    return p.importance <= ActivityManager.RunningAppProcessInfo.IMPORTANCE_FOREGROUND;
                }
            }
        }
        return false;
    }

    /** Por que o Android encerrou este serviço da última vez, se foi depois do momento dado: "código|descrição". */
    public String motivoDoFim(long depoisDe) {
        if (Build.VERSION.SDK_INT >= 30) {
            List<ApplicationExitInfo> fins =
                    ((ActivityManager) getSystemService(Context.ACTIVITY_SERVICE)).getHistoricalProcessExitReasons(null, 0, 12);
            for (ApplicationExitInfo f : fins) {
                if (f.getProcessName() != null && f.getProcessName().contains(":service_") && f.getTimestamp() >= depoisDe) {
                    return f.getReason() + "|" + f.getDescription();
                }
            }
        }
        return "";
    }

    /** Fechar o app na lista de recentes só encerra o programa se não houver pesquisa nem resultado por ver. */
    @Override
    public void onTaskRemoved(Intent raiz) {
        if (!emPrimeiroPlano) {
            stopSelf();
        }
    }

    private NotificationManager avisos() {
        return (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
    }

    private Notification.Builder montar(String canal, String titulo, String texto, String detalhe) {
        Notification.Builder b = simples(canal, titulo).setContentText(texto);
        String inteiro = detalhe == null || detalhe.isEmpty() ? texto : texto + "\n" + detalhe;
        b.setStyle(new Notification.BigTextStyle().bigText(inteiro));
        // Na tela bloqueada, quem escolheu esconder o conteúdo vê só o título, sem o tema da pesquisa.
        b.setVisibility(Notification.VISIBILITY_PRIVATE).setPublicVersion(simples(canal, titulo).build());
        Intent abrir = new Intent(this, PythonActivity.class);
        abrir.setAction(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        b.setContentIntent(PendingIntent.getActivity(
                this, 0, abrir, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        return b;
    }

    private Notification.Builder simples(String canal, String titulo) {
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            avisos().createNotificationChannel(new NotificationChannel(
                    CANAL_ANDAMENTO, "Andamento da pesquisa", NotificationManager.IMPORTANCE_LOW));
            avisos().createNotificationChannel(new NotificationChannel(
                    CANAL_FIM, "Pesquisa terminou", NotificationManager.IMPORTANCE_DEFAULT));
            b = new Notification.Builder(this, canal);
        } else {
            boolean comSom = CANAL_FIM.equals(canal);
            b = new Notification.Builder(this);
            b.setPriority(comSom ? Notification.PRIORITY_DEFAULT : Notification.PRIORITY_LOW);
            b.setDefaults(comSom ? Notification.DEFAULT_SOUND : 0);
        }
        int icone = getResources().getIdentifier("ic_aviso", "drawable", getPackageName());
        return b.setSmallIcon(icone != 0 ? icone : getApplicationInfo().icon).setColor(0xFF1F5FBF).setContentTitle(titulo);
    }

    /** Com a tela apagada, o processador e o Wi-Fi continuam ligados só enquanto houver pesquisa. */
    private void segurarCelular() {
        if (processador == null) {
            processador = ((PowerManager) getSystemService(Context.POWER_SERVICE))
                    .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "pesquisador:pesquisa");
            processador.setReferenceCounted(false);
            WifiManager w = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            if (w != null) {
                wifi = w.createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "pesquisador:pesquisa");
                wifi.setReferenceCounted(false);
            }
        }
        processador.acquire(LIMITE_ACORDADO);
        if (wifi != null && !wifi.isHeld()) {
            wifi.acquire();
        }
    }

    private void soltarCelular() {
        if (processador != null && processador.isHeld()) {
            processador.release();
        }
        if (wifi != null && wifi.isHeld()) {
            wifi.release();
        }
    }
}
