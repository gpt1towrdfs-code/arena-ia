package com.audiobridge.client;

import android.content.Context;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioTrack;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;

/**
 * Reprodução PCM 16 bits estéreo com buffer curto (~120 ms).
 * Compatível com Android 5.0+ (API 21). Em Android 6.0+ acompanha a troca de saída
 * (fone/Bluetooth) recriando o AudioTrack, para o som ir ao novo destino sem reconectar.
 */
class AudioPlayer {
    private final AudioManager audioManager;
    private final int sampleRate;
    private final int bufferBytes;
    private final Object lock = new Object();
    private AudioTrack track;
    private RouteWatcher routeWatcher;
    private boolean started = false;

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
            if (Build.VERSION.SDK_INT >= 23) {
                routeWatcher = new RouteWatcher(audioManager, new Handler(Looper.getMainLooper()));
            }
        }
    }

    /** Escreve um bloco PCM. Bloqueia para acompanhar o tempo real. */
    void write(byte[] data, int length) {
        synchronized (lock) {
            if (!started) return;
            if (routeWatcher != null && routeWatcher.consumeChange()) {
                restartTrack();
            }
            int written = writeTrack(data, length);
            if (written < 0) {
                // AudioTrack morto (ex.: troca de saída): recria e reenvia este bloco
                restartTrack();
                writeTrack(data, length);
            }
        }
    }

    void stop() {
        synchronized (lock) {
            started = false;
            if (routeWatcher != null) {
                try {
                    routeWatcher.unregister();
                } catch (RuntimeException ignored) {
                }
                routeWatcher = null;
            }
            releaseTrack();
        }
    }

    private int writeTrack(byte[] data, int length) {
        if (Build.VERSION.SDK_INT >= 23) {
            return track.write(data, 0, length, AudioTrack.WRITE_BLOCKING);
        }
        return track.write(data, 0, length);   // em API 21-22 a escrita já é bloqueante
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
        if (Build.VERSION.SDK_INT >= 26) {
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
        // Android 5.x - 7.x: construtor antigo
        return new AudioTrack(AudioManager.STREAM_MUSIC, sampleRate,
                AudioFormat.CHANNEL_OUT_STEREO, AudioFormat.ENCODING_PCM_16BIT,
                bufferBytes, AudioTrack.MODE_STREAM);
    }
}
