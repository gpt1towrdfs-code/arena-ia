package com.arenaia.phonewebcamtracker;

import android.Manifest;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.util.Log;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;
import androidx.fragment.app.Fragment;

import com.arenaia.phonewebcamtracker.camera.CameraController;
import com.arenaia.phonewebcamtracker.camera.PreviewView;
import com.arenaia.phonewebcamtracker.config.ConfigStore;
import com.arenaia.phonewebcamtracker.stream.StreamServer;
import com.arenaia.phonewebcamtracker.track.GestureClassifier;
import com.arenaia.phonewebcamtracker.track.TrackManager;
import com.google.mediapipe.formats.proto.LandmarkProto.NormalizedLandmark;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.util.List;
import java.util.Map;

/**
 * Camera tab: captures frames, runs optional hand/face tracking and streams
 * MJPEG + landmark/gesture messages to the Windows app over TCP.
 */
public class CameraFragment extends Fragment {

    private static final String TAG = "CameraFragment";
    private static final int GESTURE_COOLDOWN_MS = 400;

    private PreviewView preview;
    private TextView statusText;
    private TextView ipText;
    private Button btnFront;
    private Button btnBack;
    private Button btnStart;
    private Button btnStop;

    private ConfigStore config;
    private CameraController camera;
    private StreamServer server;
    private TrackManager tracker;
    private Thread engineThread;
    private volatile boolean engineRunning;

    private final Handler uiHandler = new Handler(Looper.getMainLooper());

    private volatile Bitmap latestFrame;
    private volatile String currentCameraId;

    @Nullable
    @Override
    public View onCreateView(@NonNull LayoutInflater inflater, @Nullable ViewGroup container,
                             @Nullable Bundle savedInstanceState) {
        return inflater.inflate(R.layout.fragment_camera, container, false);
    }

    @Override
    public void onViewCreated(@NonNull View view, @Nullable Bundle savedInstanceState) {
        super.onViewCreated(view, savedInstanceState);
        preview = view.findViewById(R.id.preview);
        statusText = view.findViewById(R.id.status);
        ipText = view.findViewById(R.id.ipText);
        btnFront = view.findViewById(R.id.btnFront);
        btnBack = view.findViewById(R.id.btnBack);
        btnStart = view.findViewById(R.id.btnStart);
        btnStop = view.findViewById(R.id.btnStop);

        config = new ConfigStore(requireContext());
        camera = new CameraController(requireContext());
        server = new StreamServer(config);
        server.setListener(new StreamServer.Listener() {
            @Override
            public void onClientConnected() {
                setStatus(getString(R.string.status_streaming));
            }

            @Override
            public void onClientDisconnected() {
                setStatus(getString(R.string.status_no_client));
            }
        });

        btnFront.setOnClickListener(v -> switchCamera(true));
        btnBack.setOnClickListener(v -> switchCamera(false));
        btnStart.setOnClickListener(v -> startStreaming());
        btnStop.setOnClickListener(v -> stopStreaming());

        refreshIp();
        uiHandler.postDelayed(this::refreshIp, 5000);
    }

    private void setStatus(String text) {
        uiHandler.post(() -> statusText.setText(text));
    }

    private void refreshIp() {
        // Modo SOMENTE USB (ADB): o stream só é alcançável pelo túnel adb
        // reverse (loopback). Avisa se a Depuração USB está desligada.
        if (isAdbEnabled()) {
            ipText.setText(getString(R.string.ip_label) + " 127.0.0.1 (túnel ADB)");
        } else {
            ipText.setText("USB: ative a Depuração USB");
        }
    }

    private boolean isAdbEnabled() {
        try {
            return Settings.Global.getInt(requireContext().getContentResolver(),
                    Settings.Global.ADB_ENABLED, 0) == 1;
        } catch (Exception e) {
            return false;
        }
    }

    private void switchCamera(boolean front) {
        if (camera.isOpen()) {
            stopStreaming();
        }
        String id = pickCamera(front);
        if (id != null) {
            currentCameraId = id;
        }
    }

    private String pickCamera(boolean front) {
        String[] ids = camera.getCameraIds();
        for (String id : ids) {
            if (camera.isFrontFacing(id) == front) {
                return id;
            }
        }
        return ids.length == 0 ? null : ids[0];
    }

    private boolean hasCameraPermission() {
        return ContextCompat.checkSelfPermission(requireContext(), Manifest.permission.CAMERA)
                == PackageManager.PERMISSION_GRANTED;
    }

    private void requestPermission() {
        if (getContext() != null) {
            ActivityCompat.requestPermissions(getActivity(),
                    new String[]{Manifest.permission.CAMERA}, 100);
        }
    }

    private void startStreaming() {
        if (camera.isOpen()) {
            stopStreaming();
        }
        if (!hasCameraPermission()) {
            requestPermission();
            return;
        }
        // Modo SOMENTE USB (ADB): exige a Depuração USB para o túnel do cabo.
        if (!isAdbEnabled()) {
            setStatus("Ative a Depuração USB (opções de desenvolvedor) e reconecte o cabo");
            return;
        }
        try {
            int[] res = config.getResolution();
            if (currentCameraId == null) {
                currentCameraId = camera.pickDefaultCamera();
            }
            if (currentCameraId == null) {
                setStatus("Nenhuma câmera encontrada");
                return;
            }
            tracker = new TrackManager();
            tracker.init(requireContext());
            tracker.handsEnabled = config.isHandsEnabled();
            tracker.faceEnabled = config.isFaceEnabled();

            camera.setCallback((frame, timestampMs) -> {
                // Keep only the newest frame for the engine.
                Bitmap old = latestFrame;
                latestFrame = frame;
                if (old != null && old != frame && !old.isRecycled()) {
                    old.recycle();
                }
                uiHandler.post(() -> preview.setFrame(frame));
            });
            camera.openCamera(currentCameraId, res[0], res[1]);
            server.start(config.getPort());

            engineRunning = true;
            engineThread = new Thread(this::engineLoop, "Engine");
            engineThread.setDaemon(true);
            engineThread.start();

            setStatus(getString(R.string.status_no_client));
        } catch (Exception e) {
            Log.e(TAG, "Failed to start streaming", e);
            setStatus("Falha ao iniciar: " + e.getMessage());
        }
    }

    private void stopStreaming() {
        engineRunning = false;
        if (engineThread != null) {
            engineThread.interrupt();
            engineThread = null;
        }
        if (server != null) {
            server.stop();
        }
        if (camera != null) {
            camera.close();
        }
        if (tracker != null) {
            tracker.close();
            tracker = null;
        }
        Bitmap old = latestFrame;
        latestFrame = null;
        if (old != null && !old.isRecycled()) {
            old.recycle();
        }
        setStatus(getString(R.string.status_idle));
    }

    private void engineLoop() {
        long frameIntervalMs = Math.max(1, 1000L / config.getFps());
        Map<String, String> gestureMap = config.getGestureMap();
        String[] lastGesture = new String[2];
        long[] lastGestureAt = new long[2];
        boolean lastMouthOpen = false;
        long lastMouthAt = 0;
        boolean lastFacePresent = false;
        long lastFaceAt = 0;

        while (engineRunning && !Thread.currentThread().isInterrupted()) {
            long start = System.currentTimeMillis();
            try {
                Bitmap frame = latestFrame;
                if (frame != null && !frame.isRecycled() && server.isClientConnected()) {
                    JSONObject landmarks = null;

                    boolean handsOn = config.isHandsEnabled();
                    boolean faceOn = config.isFaceEnabled();

                    if ((handsOn || faceOn) && tracker != null) {
                        TrackManager.TrackResult result = tracker.detect(frame);

                        // ---- Build landmarks message (StringBuilder for speed) ----
                        StringBuilder sb = new StringBuilder(256);
                        sb.append("{\"type\":\"landmarks\",\"hands\":[");
                        if (result.hands != null) {
                            for (int h = 0; h < result.hands.size(); h++) {
                                if (h > 0) {
                                    sb.append(',');
                                }
                                sb.append('[');
                                List<NormalizedLandmark> hand = result.hands.get(h);
                                for (int i = 0; i < hand.size(); i++) {
                                    if (i > 0) {
                                        sb.append(',');
                                    }
                                    NormalizedLandmark lm = hand.get(i);
                                    sb.append('[').append(lm.getX()).append(',')
                                          .append(lm.getY()).append(',').append(lm.getZ()).append(']');
                                }
                                sb.append(']');
                            }
                        }
                        sb.append("],\"face\":[");
                        if (result.faces != null) {
                            for (int f = 0; f < result.faces.size(); f++) {
                                if (f > 0) {
                                    sb.append(',');
                                }
                                sb.append('[');
                                List<NormalizedLandmark> face = result.faces.get(f);
                                for (int i = 0; i < face.size(); i++) {
                                    if (i > 0) {
                                        sb.append(',');
                                    }
                                    NormalizedLandmark lm = face.get(i);
                                    sb.append('[').append(lm.getX()).append(',')
                                          .append(lm.getY()).append(',').append(lm.getZ()).append(']');
                                }
                                sb.append(']');
                            }
                        }
                        sb.append("]}");
                        landmarks = new JSONObject(sb.toString());

                        // ---- Gesture events (edge triggered, with cooldown) ----
                        long now = System.currentTimeMillis();
                        if (handsOn && result.hands != null) {
                            for (int h = 0; h < result.hands.size() && h < 2; h++) {
                                String g = GestureClassifier.classifyHand(result.hands.get(h));
                                if (g == null) {
                                    continue;
                                }
                                boolean changed = !g.equals(lastGesture[h]);
                                boolean repeat = !changed && (now - lastGestureAt[h] > 1500);
                                if (!changed && !repeat) {
                                    continue;
                                }
                                lastGesture[h] = g;
                                lastGestureAt[h] = now;
                                    String action = gestureMap.get(g);
                                    if (action != null && !action.equals("none")) {
                                        NormalizedLandmark tip = result.hands.get(h).get(8);
                                        JSONObject ev = new JSONObject();
                                        ev.put("type", "gesture");
                                        ev.put("gesture", g);
                                        ev.put("hand", h);
                                        ev.put("x", tip.getX());
                                        ev.put("y", tip.getY());
                                        server.sendJson(ev.toString());
                                    }
                                }
                            }
                        if (faceOn && result.faces != null) {
                            boolean facePresent = !result.faces.isEmpty();
                            if (facePresent && !lastFacePresent) {
                                lastFacePresent = true;
                                long t = System.currentTimeMillis();
                                if (t - lastFaceAt > GESTURE_COOLDOWN_MS) {
                                    lastFaceAt = t;
                                    String action = gestureMap.get("FaceDetected");
                                    if (action != null && !action.equals("none")) {
                                        sendGesture("FaceDetected", -1, null, null);
                                    }
                                }
                            } else if (!facePresent) {
                                lastFacePresent = false;
                            }
                            if (facePresent && !result.faces.isEmpty()) {
                                boolean open = GestureClassifier.isMouthOpen(result.faces.get(0));
                                if (open != lastMouthOpen) {
                                    lastMouthOpen = open;
                                    long t = System.currentTimeMillis();
                                    if (t - lastMouthAt > GESTURE_COOLDOWN_MS) {
                                        lastMouthAt = t;
                                        String action = gestureMap.get("MouthOpen");
                                        if (action != null && !action.equals("none")) {
                                            sendGesture("MouthOpen", -1, null, null);
                                        }
                                    }
                                }
                            }
                        }
                        if (landmarks != null) {
                            server.sendJson(landmarks.toString());
                        }
                    }

                    // ---- Encode and send the JPEG frame ----
                    ByteArrayOutputStream baos = new ByteArrayOutputStream(128 * 1024);
                    frame.compress(Bitmap.CompressFormat.JPEG, config.getJpegQuality(), baos);
                    server.sendFrame(baos.toByteArray());
                }
            } catch (Exception e) {
                Log.w(TAG, "Engine loop error: " + e.getMessage());
            }
            long elapsed = System.currentTimeMillis() - start;
            try {
                Thread.sleep(Math.max(0, frameIntervalMs - elapsed));
            } catch (InterruptedException e) {
                break;
            }
        }
    }

    private void sendGesture(String gesture, int hand, Double x, Double y) {
        try {
            JSONObject ev = new JSONObject();
            ev.put("type", "gesture");
            ev.put("gesture", gesture);
            ev.put("hand", hand);
            if (x != null) {
                ev.put("x", x);
            }
            if (y != null) {
                ev.put("y", y);
            }
            server.sendJson(ev.toString());
        } catch (Exception ignored) {
        }
    }

    @Override
    public void onDestroy() {
        stopStreaming();
        if (camera != null) {
            camera.release();
        }
        super.onDestroy();
    }
}
