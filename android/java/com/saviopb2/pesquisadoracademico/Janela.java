package com.saviopb2.pesquisadoracademico;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;
import android.provider.Settings;
import android.util.Log;

/** O que a janela do app (main.py) precisa pedir ao Android. */
public final class Janela {
    private static ServiceConnection ligacao;

    private Janela() {}

    /** Prende o serviço à janela: sem pesquisa rodando, o programa vive enquanto a janela viver, sem aviso na barra. */
    public static synchronized void prender(Context tela, String servico) throws ClassNotFoundException {
        if (ligacao != null) {
            return;
        }
        ServiceConnection nova = new ServiceConnection() {
            @Override
            public void onServiceConnected(ComponentName nome, IBinder ponte) {}

            @Override
            public void onServiceDisconnected(ComponentName nome) {}
        };
        if (tela.bindService(new Intent(tela, Class.forName(servico)), nova, Context.BIND_AUTO_CREATE)) {
            ligacao = nova;
        }
    }

    public static boolean avisosPermitidos(Context tela) {
        return Build.VERSION.SDK_INT < 33
                || tela.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED;
    }

    public static void pedirAvisos(final Activity tela) {
        tela.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                tela.requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, 1);
            }
        });
    }

    /** Alguns celulares param até serviços em primeiro plano, a não ser que o app esteja fora da economia de bateria. */
    public static boolean semRestricao(Context tela) {
        return ((PowerManager) tela.getSystemService(Context.POWER_SERVICE)).isIgnoringBatteryOptimizations(tela.getPackageName());
    }

    public static void pedirSemRestricao(final Activity tela) {
        tela.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                try {
                    tela.startActivity(new Intent(
                            Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:" + tela.getPackageName())));
                } catch (ActivityNotFoundException erro) {
                    Log.w("pesquisa", "Este celular não tem o pedido de segundo plano: " + erro);
                }
            }
        });
    }

    /** Solta o serviço (senão o Android o liga de novo para a janela que está saindo), fecha e tira o app dos recentes. */
    public static synchronized void fechar(final Activity tela) {
        if (ligacao != null) {
            try {
                tela.unbindService(ligacao);
            } catch (IllegalArgumentException erro) {
                Log.w("pesquisa", "O serviço já estava solto: " + erro);
            }
            ligacao = null;
        }
        tela.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                tela.finishAndRemoveTask();
            }
        });
    }
}
