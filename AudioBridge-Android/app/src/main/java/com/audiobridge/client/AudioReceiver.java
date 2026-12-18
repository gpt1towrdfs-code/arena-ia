package com.audiobridge.client;

import android.content.Context;

import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;

/**
 * Escuta em 127.0.0.1:47123 (o PC chega aqui pelo adb forward) e toca o áudio recebido.
 * Protocolo idêntico ao APK 1.0: cabeçalho de 12 bytes "ABRG" + 4 reservados + taxa (uint32 LE),
 * depois PCM s16le estéreo.
 */
class AudioReceiver extends Thread {

    static final int STATE_STOPPED = 0;
    static final int STATE_WAITING = 1;
    static final int STATE_PLAYING = 2;
    static final int STATE_ERROR = 3;

    interface Listener {
        void onState(AudioReceiver receiver, int state, String message);
    }

    private static final byte[] MAGIC = {'A', 'B', 'R', 'G'};
    private static final int PORT = 47123;
    private static final int HEADER_SIZE = 12;
    private static final int CHUNK = 4096;   // ~21 ms de áudio estéreo a 48 kHz

    private final Context context;
    private final Listener listener;
    private volatile boolean running = true;
    private volatile ServerSocket serverSocket;
    private volatile Socket clientSocket;
    private volatile long bytesReceived = 0;

    AudioReceiver(Context context, Listener listener) {
        super("AudioBridge-Receiver");
        this.context = context.getApplicationContext();
        this.listener = listener;
    }

    long getBytesReceived() {
        return bytesReceived;
    }

    void shutdown() {
        running = false;
        closeQuietly(clientSocket);
        closeQuietly(serverSocket);
    }

    @Override
    public void run() {
        ServerSocket ss = null;
        try {
            ss = new ServerSocket();
            ss.setReuseAddress(true);
            ss.bind(new InetSocketAddress(InetAddress.getByName("127.0.0.1"), PORT));
            serverSocket = ss;
            listener.onState(this, STATE_WAITING, "Aguardando o computador...");

            while (running) {
                Socket s = ss.accept();
                clientSocket = s;
                if (!running) {
                    closeQuietly(s);
                    break;
                }
                boolean errorReported = false;
                try {
                    errorReported = handleStream(s);
                } catch (IOException e) {
                    // conexão caiu: volta a aguardar
                }
                closeQuietly(s);
                clientSocket = null;
                // Se houve erro, mantém a mensagem de erro visível até a próxima conexão
                if (running && !errorReported) {
                    listener.onState(this, STATE_WAITING, "Aguardando o computador...");
                }
            }
        } catch (IOException e) {
            if (running) {
                listener.onState(this, STATE_ERROR, "Erro ao abrir a porta local: " + e.getMessage());
            }
        } finally {
            closeQuietly(ss);
            serverSocket = null;
            running = false;
            listener.onState(this, STATE_STOPPED, "Desconectado");
        }
    }

    /** Retorna true se houve erro (já reportado); IOException se a conexão caiu. */
    private boolean handleStream(Socket s) throws IOException {
        s.setTcpNoDelay(true);
        DataInputStream in = new DataInputStream(new BufferedInputStream(s.getInputStream(), CHUNK * 2));

        byte[] header = new byte[HEADER_SIZE];
        in.readFully(header);
        for (int i = 0; i < 4; i++) {
            if (header[i] != MAGIC[i]) {
                listener.onState(this, STATE_ERROR, "Dados inválidos recebidos do PC.");
                return true;
            }
        }
        int rate = (header[8] & 0xFF) | ((header[9] & 0xFF) << 8)
                | ((header[10] & 0xFF) << 16) | ((header[11] & 0xFF) << 24);
        if (rate < 8000 || rate > 192000) {
            listener.onState(this, STATE_ERROR, "Taxa de áudio não suportada: " + rate);
            return true;
        }

        AudioPlayer player;
        try {
            player = new AudioPlayer(context, rate);
            player.start();
        } catch (RuntimeException e) {
            listener.onState(this, STATE_ERROR, "Não foi possível iniciar o áudio neste aparelho.");
            return true;
        }

        listener.onState(this, STATE_PLAYING, "Recebendo e tocando áudio");
        try {
            byte[] buf = new byte[CHUNK];
            int pending = 0;   // bytes restantes de um quadro incompleto (4 bytes = 1 quadro estéreo)
            while (running) {
                int n = readSome(in, buf, pending, CHUNK - pending);
                if (n < 0) break;
                int total = pending + n;
                int aligned = total - (total % 4);
                if (aligned > 0) {
                    player.write(buf, aligned);
                    bytesReceived += aligned;
                }
                pending = total - aligned;
                if (pending > 0) {
                    System.arraycopy(buf, aligned, buf, 0, pending);
                }
            }
        } finally {
            player.stop();
        }
        return false;
    }

    private static int readSome(InputStream in, byte[] buf, int off, int len) throws IOException {
        return in.read(buf, off, len);
    }

    private static void closeQuietly(Socket s) {
        if (s != null) {
            try {
                s.close();
            } catch (IOException ignored) {
            }
        }
    }

    private static void closeQuietly(ServerSocket s) {
        if (s != null) {
            try {
                s.close();
            } catch (IOException ignored) {
            }
        }
    }
}
