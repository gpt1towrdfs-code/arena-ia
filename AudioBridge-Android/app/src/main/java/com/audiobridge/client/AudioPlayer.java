package com.audiobridge.client;

import android.content.Context;
import android.media.AudioAttributes;
import android.media.AudioDeviceCallback;
import android.media.AudioDeviceInfo;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioTrack;
import android.os.Handler;
import android.os.Looper;

/**
 * Reprodução PCM 16 bits estéreo com buffer curto.
 * Quando a saída de áudio muda (fone plugado/desplugado, Bluetooth), o AudioTrack
 * é recriado automaticamente, para o som ir para o novo destino sem precisar reconectar.
 */
class AudioPlayer {
    private final AudioManager audioManager;
    private final int sampleRate;
    private final int bufferBytes;
    private final Object lock = new Object();
    private volatile boolean routeChanged = false;
    private AudioTrack track;
    private boolean started = false;

    private final AudioDeviceCallback deviceCallback = new AudioDeviceCallback() {
        @Override
        public void onAudioDevicesAdded(AudioDeviceInfo[] addedDevices) {
            routeChanged = true;
        }

        @Override
        public void onAudioDevicesRemoved(AudioDeviceInfo[] removedDevices) {
            routeChanged = true;
        }
    };

    AudioPlayer(Context context, int sampleRate) {
        this.sampleRate = sampleRate;
        this.audioManager = (AudioManager) context.getSystemService(Context.AUDIO_SERVICE);
        int min = AudioTrack.getMinBufferSize(sampleRate,
                AudioFormat.CHANNEL_OUT_STEREO, AudioFormat.ENCODING_PCM_16BIT);
        if (min <= 0) {
            throw new IllegalStateException("Taxa não suportada pelo aparelho");
        }
        // ~120 ms de buffer (o APK 1.0 usava ~400 ms)
        this.bufferBytes = Math.max(min, sampleRate * 4 / 8);
    }

    void start() {
        synchronized (lock) {
            track = createTrack();
            track.play();
            started = true;
        }
        audioManager.registerAudioDeviceCallback(deviceCallback, new Handler(Looper.getMainLooper()));
    }

    /** Escreve bloco PCM. Bloqueia o necessário para acompanhar o tempo real. */
    void write(byte[] data, int length) {
        synchronized (lock) {
            if (!started) return;
            if (routeChanged) {
                routeChanged = false;
                restartTrack();
            }
            int written = track.write(data, 0, length, AudioTrack.WRITE_BLOCKING);
            if (written < 0) {
                // Ex.: AudioTrack morto após troca de saída: recria e reenvia este bloco
                restartTrack();
                track.write(data, 0, length, AudioTrack.WRITE_BLOCKING);
            }
        }
    }

    void stop() {
        try {
            audioManager.unregisterAudioDeviceCallback(deviceCallback);
        } catch (RuntimeException ignored) {
        }
        synchronized (lock) {
            started = false;
            releaseTrack();
        }
    }

    private void restartTrack() {
        releaseTrack();
        track = createTrack();
        track.play();
    }

    private void releaseTrack() {
        if (track != null) {
            try {
                track.stop();
            } catch (IllegalStateException ignored) {
            }
            track.release();
            track = null;
        }
    }

    private AudioTrack createTrack() {
        return new AudioTrack.Builder()
                .setAudioAttributes(new AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_MEDIA)
                        .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                        .build())
                .setAudioFormat(new AudioFormat.Builder()
                        .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                        .setSampleRate(sampleRate)
                        .setChannelMask(AudioFormat.CHANNEL_OUT_STEREO)
                        .build())
                .setBufferSizeInBytes(bufferBytes)
                .setTransferMode(AudioTrack.MODE_STREAM)
                .build();
    }
}
