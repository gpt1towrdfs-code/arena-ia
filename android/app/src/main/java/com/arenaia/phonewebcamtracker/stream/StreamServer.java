package com.arenaia.phonewebcamtracker.stream;

import android.util.Log;

import com.arenaia.phonewebcamtracker.config.ConfigStore;

import org.json.JSONObject;

import java.io.IOException;
import java.io.OutputStream;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.Enumeration;

/**
 * TCP server that streams MJPEG frames and JSON control messages to the
 * Windows app. Framing protocol (see docs/PROTOCOL.md):
 *   4-byte big-endian length + payload bytes.
 * Payloads starting with '{' are UTF-8 JSON messages; anything else is a JPEG.
 *
 * MODO SOMENTE USB: the server binds exclusively to the USB-tethering
 * interface (cabo USB + compartilhamento USB). Wi-Fi and Bluetooth are never
 * listened on, so every byte of image and data travels through the cable
 * with minimum latency.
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
    private volatile InetAddress boundAddress;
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

    /**
     * Returns the IPv4 address of the USB-tethering interface (rede do cabo USB),
     * or null when the cable / USB tethering is not active.
     * Android names USB-tethering interfaces rndis, usb or ncm; the well-known
     * subnet 192.168.42.0/24 is used as fallback heuristic. Wi-Fi (wlan, ap),
     * Bluetooth (bt) and cellular (rmnet) interfaces are ignored - they are
     * forbidden transport paths in USB-only mode.
     */
    public static String findUsbTetherAddress() {
        try {
            String fallback = null;
            Enumeration<NetworkInterface> interfaces = NetworkInterface.getNetworkInterfaces();
            while (interfaces != null && interfaces.hasMoreElements()) {
                NetworkInterface nif = interfaces.nextElement();
                if (nif == null || !nif.isUp() || nif.isLoopback()) {
                    continue;
                }
                String name = nif.getName() == null ? "" : nif.getName().toLowerCase();
                if (name.startsWith("wlan") || name.startsWith("ap") || name.startsWith("swlan")
                        || name.startsWith("bt") || name.startsWith("rmnet")
                        || name.startsWith("tun") || name.startsWith("dummy")
                        || name.startsWith("lo")) {
                    continue; // Wi-Fi / Bluetooth / celular / loopback: proibidos
                }
                boolean nameSaysUsb = name.startsWith("rndis") || name.startsWith("usb")
                        || name.startsWith("ncm");
                Enumeration<InetAddress> addresses = nif.getInetAddresses();
                while (addresses != null && addresses.hasMoreElements()) {
                    InetAddress addr = addresses.nextElement();
                    if (!(addr instanceof Inet4Address) || addr.isLoopbackAddress()) {
                        continue;
                    }
                    if (nameSaysUsb) {
                        return addr.getHostAddress(); // interface USB (prioridade)
                    }
                    if (fallback == null && isUsbTetherSubnet(addr)) {
                        fallback = addr.getHostAddress();
                    }
                }
            }
            return fallback;
        } catch (Exception e) {
            Log.w(TAG, "USB tether detection failed: " + e.getMessage());
            return null;
        }
    }

    /** True when the address belongs to the Android USB-tethering subnet 192.168.42.0/24. */
    private static boolean isUsbTetherSubnet(InetAddress addr) {
        byte[] b = addr.getAddress();
        return b.length == 4
                && (b[0] & 0xFF) == 192 && (b[1] & 0xFF) == 168 && (b[2] & 0xFF) == 42;
    }

    /** True when the remote address is on the same /24 as the bound USB address. */
    private boolean isOnUsbLink(InetAddress remote) {
        InetAddress bound = boundAddress;
        if (bound == null || remote == null) {
            return false;
        }
        byte[] r = remote.getAddress();
        byte[] b = bound.getAddress();
        if (r.length != 4 || b.length != 4) {
            return false;
        }
        return r[0] == b[0] && r[1] == b[1] && r[2] == b[2];
    }

    public void start(int port) throws IOException {
        stop();
        String usbIp = findUsbTetherAddress();
        if (usbIp == null) {
            throw new IOException("Conecte o cabo USB e ative o Compartilhamento USB "
                    + "(tethering) — o modo é somente USB");
        }
        InetAddress bindAddress = InetAddress.getByName(usbIp);
        // Bind APENAS à interface USB: Wi-Fi e Bluetooth não recebem conexões.
        serverSocket = new ServerSocket(port, 50, bindAddress);
        boundAddress = bindAddress;
        running = true;
        acceptThread = new Thread(this::acceptLoop, "StreamServer-Accept");
        acceptThread.setDaemon(true);
        acceptThread.start();
        Log.i(TAG, "USB-only stream server listening on " + usbIp + ":" + port);
    }

    private void acceptLoop() {
        while (running) {
            try {
                Socket socket = serverSocket.accept();
                // Defesa em profundidade: só aceita clientes da rede USB do cabo.
                if (!isOnUsbLink(socket.getInetAddress())) {
                    Log.w(TAG, "Conexão rejeitada (não-USB): " + socket.getInetAddress());
                    try {
                        socket.close();
                    } catch (IOException ignored) {
                    }
                    continue;
                }
                client = socket;
                out = socket.getOutputStream();
                Log.i(TAG, "Client connected (USB): " + socket.getInetAddress());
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
        boundAddress = null;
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
