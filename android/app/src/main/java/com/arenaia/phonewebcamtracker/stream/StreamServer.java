package com.arenaia.phonewebcamtracker.stream;

import android.util.Log;

import com.arenaia.phonewebcamtracker.config.ConfigStore;

import org.json.JSONObject;

import java.io.IOException;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;

/**
 * TCP server that streams MJPEG frames and JSON control messages to the
 * Windows app. Framing protocol (see docs/PROTOCOL.md):
 *   4-byte big-endian length + payload bytes.
 * Payloads starting with '{' are UTF-8 JSON messages; anything else is a JPEG.
 *
 * MODO SOMENTE USB (ADB): the server binds exclusively to loopback
 * (127.0.0.1). The only way to reach it is the adb reverse tunnel created by
 * the Windows app through the USB cable - Wi-Fi and Bluetooth clients cannot
 * even address a loopback socket, so all image and data traffic travels
 * through the cable with minimum latency.
 */
public class StreamServer {

    public interface Listener {
        void onClientConnected();
        void onClientDisconnected();
    }

    private static final String TAG = "StreamServer";

    private ServerSocket serverSocket;
    private Thread acceptThread;
    private volatile Socket client;
    private volatile OutputStream out;
    private volatile boolean running;
    private Listener listener;
    private final ConfigStore config;

    public StreamServer(ConfigStore config) {
        this.config = config;
    }

    public void setListener(Listener listener) {
        this.listener = listener;
    }

    public boolean isClientConnected() {
        return client != null && client.isConnected();
    }

    public void start(int port) throws IOException {
        stop();
        // SOMENTE USB/ADB: escuta apenas em loopback. O túnel adb reverse
        // (criado no PC) é o único caminho; Wi-Fi/Bluetooth não alcançam.
        InetAddress loopback = InetAddress.getByName("127.0.0.1");
        serverSocket = new ServerSocket(port, 50, loopback);
        running = true;
        acceptThread = new Thread(this::acceptLoop, "StreamServer-Accept");
        acceptThread.setDaemon(true);
        acceptThread.start();
        Log.i(TAG, "USB-only (ADB tunnel) stream server on 127.0.0.1:" + port);
    }

    private void acceptLoop() {
        while (running) {
            try {
                Socket socket = serverSocket.accept();
                // Defesa em profundidade: só aceita o túnel de loopback (adb).
                if (!socket.getInetAddress().isLoopbackAddress()) {
                    Log.w(TAG, "Conexão rejeitada (não-loopback/ADB): " + socket.getInetAddress());
                    try {
                        socket.close();
                    } catch (IOException ignored) {
                    }
                    continue;
                }
                client = socket;
                out = socket.getOutputStream();
                Log.i(TAG, "Client connected (ADB/USB): " + socket.getInetAddress());
                notifyConnected();
                // Send the hello message with the full configuration.
                try {
                    JSONObject hello = new JSONObject();
                    hello.put("type", "hello");
                    hello.put("app", "PhoneWebcamTracker");
                    hello.put("config", config.toJson());
                    sendJson(hello.toString());
                } catch (Exception e) {
                    Log.w(TAG, "Failed to send hello: " + e.getMessage());
                }
            } catch (IOException e) {
                if (running) {
                    Log.w(TAG, "Accept failed: " + e.getMessage());
                }
            }
        }
    }

    public synchronized void sendFrame(byte[] jpeg) throws IOException {
        OutputStream o = out;
        if (o == null) {
            return;
        }
        writeLengthPrefixed(o, jpeg);
    }

    public synchronized void sendJson(String json) throws IOException {
        OutputStream o = out;
        if (o == null) {
            return;
        }
        writeLengthPrefixed(o, json.getBytes(StandardCharsets.UTF_8));
    }

    private void writeLengthPrefixed(OutputStream o, byte[] payload) throws IOException {
        byte[] header = new byte[4];
        int len = payload.length;
        header[0] = (byte) ((len >>> 24) & 0xFF);
        header[1] = (byte) ((len >>> 16) & 0xFF);
        header[2] = (byte) ((len >>> 8) & 0xFF);
        header[3] = (byte) (len & 0xFF);
        o.write(header);
        o.write(payload);
        o.flush();
    }

    private void notifyConnected() {
        Listener l = listener;
        if (l != null) {
            l.onClientConnected();
        }
    }

    public void stop() {
        running = false;
        try {
            if (client != null) {
                client.close();
            }
        } catch (IOException ignored) {
        }
        client = null;
        out = null;
        try {
            if (serverSocket != null) {
                serverSocket.close();
            }
        } catch (IOException ignored) {
        }
        serverSocket = null;
        Listener l = listener;
        if (l != null) {
            l.onClientDisconnected();
        }
    }
}
