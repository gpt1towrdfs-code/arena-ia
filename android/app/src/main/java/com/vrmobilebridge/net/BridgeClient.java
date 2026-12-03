package com.vrmobilebridge.net;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;

import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;

/**
 * Cliente do app de PC.
 *
 * Protocolo (mesmo do Windows):
 *   envia  : "VRMB1 <PIN>\n"
 *   recebe : "OK\n"
 *   recebe : [uint32 BE tamanho][JPEG...]
 *   envia  : linhas JSON (pose da cabeça, gestos, comandos)
 */
public class BridgeClient {

    public interface Listener {
        void onFrame(Bitmap frame);

        void onStatus(String status, boolean connected);

        void onError(String message);
    }

    private final Listener listener;
    private Socket socket;
    private DataInputStream in;
    private OutputStream out;
    private Thread reader;
    private volatile boolean connected;

    public BridgeClient(Listener listener) {
        this.listener = listener;
    }

    public boolean isConnected() {
        return connected;
    }

    public void connect(final String host, final int port, final String pin) {
        disconnect();
        connected = false;
        listener.onStatus("conectando a " + host + ":" + port + "…", false);

        reader = new Thread(() -> {
            try {
                Socket s = new Socket();
                s.setTcpNoDelay(true);
                s.setReceiveBufferSize(1 << 20);
                s.connect(new InetSocketAddress(host, port), 5000);
                socket = s;
                in = new DataInputStream(new BufferedInputStream(s.getInputStream(), 1 << 20));
                out = s.getOutputStream();

                out.write(("VRMB1 " + pin + "\n").getBytes(StandardCharsets.UTF_8));
                out.flush();

                String reply = readLine(in);
                if (!"OK".equals(reply)) {
                    listener.onError("PIN recusado pelo PC (" + reply + ")");
                    disconnect();
                    return;
                }
                connected = true;
                listener.onStatus("conectado — recebendo imagem", true);

                ByteBuffer lenBuf = ByteBuffer.allocate(4);
                while (connected && !Thread.currentThread().isInterrupted()) {
                    readFully(in, lenBuf.array(), 4);
                    lenBuf.clear();
                    int len = lenBuf.getInt();
                    if (len <= 0 || len > 32 * 1024 * 1024) {
                        throw new IOException("quadro inválido: " + len);
                    }
                    byte[] jpeg = new byte[len];
                    readFully(in, jpeg, len);
                    Bitmap bmp = BitmapFactory.decodeByteArray(jpeg, 0, len);
                    if (bmp != null) {
                        listener.onFrame(bmp);
                    }
                }
            } catch (Exception e) {
                if (connected) {
                    listener.onError("conexão caiu: " + e.getMessage());
                } else {
                    listener.onError("não foi possível conectar: " + e.getMessage());
                }
            } finally {
                connected = false;
                listener.onStatus("desconectado", false);
            }
        }, "bridge-client");
        reader.setDaemon(true);
        reader.start();
    }

    /** Envia uma linha JSON. Ignora silenciosamente se não estiver conectado. */
    public void send(String jsonLine) {
        OutputStream o = out;
        if (o == null || !connected) {
            return;
        }
        try {
            synchronized (this) {
                o.write((jsonLine + "\n").getBytes(StandardCharsets.UTF_8));
                o.flush();
            }
        } catch (IOException ignored) {
        }
    }

    public void disconnect() {
        connected = false;
        try {
            if (reader != null) {
                reader.interrupt();
            }
            if (socket != null) {
                socket.close();
            }
        } catch (IOException ignored) {
        }
        socket = null;
        in = null;
        out = null;
    }

    private static void readFully(DataInputStream in, byte[] buf, int len) throws IOException {
        int off = 0;
        while (off < len) {
            int r = in.read(buf, off, len - off);
            if (r < 0) {
                throw new IOException("conexão encerrada");
            }
            off += r;
        }
    }

    private static String readLine(DataInputStream in) throws IOException {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < 64; i++) {
            int c = in.read();
            if (c < 0) {
                return sb.toString();
            }
            if (c == '\n') {
                break;
            }
            if (c != '\r') {
                sb.append((char) c);
            }
        }
        return sb.toString().trim();
    }

    public static String poseJson(float yaw, float pitch, float roll, boolean pinch) {
        return String.format(java.util.Locale.US,
                "{\"type\":\"pose\",\"pose\":{\"yaw\":%.3f,\"pitch\":%.3f,\"roll\":%.3f,\"pinch\":%b}}",
                yaw, pitch, roll, pinch);
    }

    public static String cmdJson(String action, float value) {
        return String.format(java.util.Locale.US,
                "{\"type\":\"cmd\",\"action\":\"%s\",\"value\":%.2f}", action, value);
    }
}
