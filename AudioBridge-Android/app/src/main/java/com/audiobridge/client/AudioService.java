package com.audiobridge.client;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;

/** Serviço em primeiro plano que mantém a recepção e a reprodução ativas. */
public class AudioService extends Service {

    static final String ACTION_START = "com.audiobridge.client.START";
    static final String ACTION_STOP = "com.audiobridge.client.STOP";
    private static final int NOTIF_ID = 1;
    private static final int FLAG_IMMUTABLE_COMPAT = 67108864; // PendingIntent.FLAG_IMMUTABLE (API 23+)
    private static final String CHANNEL_ID = "audiobridge";

    interface UiCallback {
        void onServiceState(int state, String message);
    }

    private static volatile UiCallback sCallback;
    private static volatile AudioReceiver sReceiver;
    private static volatile int sState = AudioReceiver.STATE_STOPPED;
    private static volatile String sMessage = "Desconectado";

    private AudioReceiver receiver;
    private PowerManager.WakeLock wakeLock;
    private String lastError;

    static void setUiCallback(UiCallback cb) {
        sCallback = cb;
    }

    static boolean isActive() {
        return sReceiver != null;
    }

    static int getState() {
        return sState;
    }

    static String getMessage() {
        return sMessage;
    }

    static long getBytesReceived() {
        AudioReceiver r = sReceiver;
        return r == null ? 0 : r.getBytesReceived();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent == null ? null : intent.getAction();
        if (ACTION_STOP.equals(action)) {
            stopReceiver();
        } else if (ACTION_START.equals(action) && receiver == null) {
            startForeground(NOTIF_ID, buildNotification(AudioReceiver.STATE_WAITING, "Aguardando o computador..."));
            acquireWakeLock();
            lastError = null;
            receiver = new AudioReceiver(this, this::onReceiverState);
            sReceiver = receiver;
            setState(AudioReceiver.STATE_WAITING, "Aguardando o computador...");
            receiver.start();
        }
        return START_NOT_STICKY;
    }

    @Override
    public void onDestroy() {
        stopReceiver();
        releaseWakeLock();
        super.onDestroy();
    }

    private void onReceiverState(AudioReceiver r, int state, String message) {
        if (r != receiver) return;
        if (state == AudioReceiver.STATE_STOPPED) {
            // Fim da thread: se houve erro, mantém a mensagem de erro na tela
            if (lastError != null) {
                finishService(AudioReceiver.STATE_ERROR, lastError);
            } else {
                finishService(AudioReceiver.STATE_STOPPED, "Desconectado");
            }
            return;
        }
        if (state == AudioReceiver.STATE_ERROR) {
            lastError = message;
        } else {
            lastError = null;
        }
        setState(state, message);
    }

    private void stopReceiver() {
        AudioReceiver r = receiver;
        if (r == null) {
            finishService(AudioReceiver.STATE_STOPPED, "Desconectado");
        } else {
            r.shutdown();
        }
    }

    private void finishService(int finalState, String message) {
        receiver = null;
        sReceiver = null;
        sState = finalState;
        sMessage = message;
        releaseWakeLock();
        stopForeground(true);
        UiCallback cb = sCallback;
        if (cb != null) cb.onServiceState(finalState, message);
        stopSelf();
    }

    private void setState(int state, String message) {
        sState = state;
        sMessage = message;
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm != null && receiver != null) {
            nm.notify(NOTIF_ID, buildNotification(state, message));
        }
        UiCallback cb = sCallback;
        if (cb != null) cb.onServiceState(state, message);
    }

    private Notification buildNotification(int state, String text) {
        Intent open = new Intent(this, MainActivity.class);
        open.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent contentIntent = PendingIntent.getActivity(this, 0, open, FLAG_IMMUTABLE_COMPAT);

        Intent stop = new Intent(this, AudioService.class).setAction(ACTION_STOP);
        PendingIntent stopIntent = PendingIntent.getService(this, 1, stop, FLAG_IMMUTABLE_COMPAT);

        String title = state == AudioReceiver.STATE_PLAYING
                ? "AudioBridge: tocando áudio do PC" : "AudioBridge";

        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
            NotificationChannel ch = new NotificationChannel(CHANNEL_ID, "AudioBridge",
                    NotificationManager.IMPORTANCE_LOW);
            nm.createNotificationChannel(ch);
            b = new Notification.Builder(this, CHANNEL_ID);
        } else {
            b = new Notification.Builder(this);
        }
        return b.setSmallIcon(android.R.drawable.ic_lock_silent_mode_off)
                .setContentTitle(title)
                .setContentText(text)
                .setContentIntent(contentIntent)
                .setOngoing(true)
                .addAction(android.R.drawable.ic_media_pause, "Desconectar", stopIntent)
                .build();
    }

    private void acquireWakeLock() {
        PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
        if (pm != null && wakeLock == null) {
            wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "AudioBridge:stream");
            wakeLock.setReferenceCounted(false);
            wakeLock.acquire();
        }
    }

    private void releaseWakeLock() {
        if (wakeLock != null) {
            if (wakeLock.isHeld()) wakeLock.release();
            wakeLock = null;
        }
    }
}
