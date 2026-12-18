package com.audiobridge.client;

import android.media.AudioDeviceCallback;
import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.os.Handler;

/**
 * Observa mudanças de saída de áudio (fone plugado/desplugado, Bluetooth).
 * Só é usada em Android 6.0+ (API 23), onde existe AudioDeviceCallback.
 */
class RouteWatcher {
    private final AudioManager audioManager;
    private volatile boolean changed = false;

    private final AudioDeviceCallback callback = new AudioDeviceCallback() {
        @Override
        public void onAudioDevicesAdded(AudioDeviceInfo[] addedDevices) {
            changed = true;
        }

        @Override
        public void onAudioDevicesRemoved(AudioDeviceInfo[] removedDevices) {
            changed = true;
        }
    };

    RouteWatcher(AudioManager audioManager, Handler handler) {
        this.audioManager = audioManager;
        audioManager.registerAudioDeviceCallback(callback, handler);
    }

    /** Retorna true uma vez por mudança de rota. */
    boolean consumeChange() {
        if (changed) {
            changed = false;
            return true;
        }
        return false;
    }

    void unregister() {
        audioManager.unregisterAudioDeviceCallback(callback);
    }
}
