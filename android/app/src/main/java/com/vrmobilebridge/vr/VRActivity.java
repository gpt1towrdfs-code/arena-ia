package com.vrmobilebridge.vr;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.SurfaceTexture;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.MediaPlayer;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.opengl.GLSurfaceView;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.DisplayMetrics;
import android.view.MotionEvent;
import android.view.Surface;
import android.view.View;
import android.view.WindowManager;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.Toast;

import com.vrmobilebridge.apps.AppCatalog;
import com.vrmobilebridge.gl.GlUtil;
import com.vrmobilebridge.gl.TextFactory;
import com.vrmobilebridge.hands.HandTracker;
import com.vrmobilebridge.net.BridgeClient;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Tela principal do ambiente VR: grade de apps, janelas flutuantes, vídeo 180/360/estéreo,
 * espelhamento da tela do celular e modo receptor (PC).
 *
 * Interação: mão no ar (cursor + pinça) ou toque na tela como alternativa.
 */
public class VRActivity extends Activity implements SensorEventListener {

    public static final String EXTRA_START = "start";     // home | video | mirror | receiver
    public static final String EXTRA_HOST = "host";
    public static final String EXTRA_PIN = "pin";

    // ---- ids de painéis ------------------------------------------------
    private static final int ID_STATUS = 7;
    private static final int ID_HANDS = 1;
    private static final int ID_RECENTER = 2;
    private static final int ID_HOME = 3;
    private static final int ID_VIDEO = 4;
    private static final int ID_MIRROR = 5;
    private static final int ID_RECEIVER = 6;

    private static final int ID_WIN = 100;
    private static final int ID_WIN_TITLE = 101;
    private static final int ID_WIN_CLOSE = 102;
    private static final int ID_WIN_FULL = 103;
    private static final int ID_WIN_SHAPE = 104;
    private static final int ID_WIN_MIN = 105;
    private static final int ID_WIN_SBS_L = 106;
    private static final int ID_WIN_SBS_R = 107;

    private static final int ID_GRID_BASE = 1000;

    // ---- modos ---------------------------------------------------------
    private static final int MODE_HOME = 0;
    private static final int MODE_WINDOW = 1;

    private static final int WIN_NONE = 0;
    private static final int WIN_VIDEO = 1;
    private static final int WIN_MIRROR = 2;
    private static final int WIN_RECEIVER = 3;

    private static final int SHAPE_FLAT = 0;
    private static final int SHAPE_180 = 1;
    private static final int SHAPE_360 = 2;
    private static final int SHAPE_SBS = 3;

    private static final int REQ_CAMERA = 21;
    private static final int REQ_VIDEO = 22;
    private static final int REQ_MIRROR = 23;

    // ---- estado --------------------------------------------------------
    private GLSurfaceView gl;
    private SceneRenderer renderer;
    private final Handler ui = new Handler(Looper.getMainLooper());

    private SensorManager sm;
    private Sensor rotSensor;
    private final float[] rotMatrix = new float[16];
    private final float[] orientation = new float[3];
    private final float[] remapped = new float[16];
    private volatile float yawDeg, pitchDeg, rollDeg;

    private List<AppCatalog.AppEntry> apps = new ArrayList<>();
    private final Map<Integer, Panel> panelById = new HashMap<>();

    private int mode = MODE_HOME;
    private int winKind = WIN_NONE;
    private int shape = SHAPE_FLAT;
    private boolean windowMinimized;
    private boolean windowFullscreen;

    private HandTracker tracker;
    private boolean handsEnabled;
    private volatile boolean handPresent;
    private volatile float handX = 0.5f, handY = 0.5f;
    private volatile boolean handPinch;

    private float cursorNdcX, cursorNdcY;
    private boolean cursorVisible;
    private boolean pinchPrev;
    private Panel grabTarget;
    private boolean dragging;
    private float grabNdcX, grabNdcY, grabPanelX, grabPanelY;
    private boolean resizing;
    private float grabPanelW, grabPanelH;
    private Panel clickCandidate;
    private int clickCandidateId;
    private float downNdcX, downNdcY;

    private float gridScroll;
    private int gridColumns = 5;
    private float cellW = 0.30f, cellGap = 0.10f, cellH = 0.44f;

    private float halfW = 1.78f, halfH = 2.0f;
    private float lastTanX = -1f, lastTanY = -1f;

    // mídia
    private MediaPlayer player;
    private SurfaceTexture videoSt;
    private int videoTex;
    private int videoW = 16, videoH = 9;

    private MediaProjection projection;
    private VirtualDisplay virtualDisplay;
    private SurfaceTexture mirrorSt;
    private int mirrorTex;

    private BridgeClient client;
    private volatile Bitmap pendingFrame;
    private volatile String netStatus = "desconectado";
    private long lastPoseSent;

    // ------------------------------------------------------------------
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        renderer = new SceneRenderer();
        renderer.beforeFrame = this::onGlFrame;

        gl = new GLSurfaceView(this);
        gl.setEGLContextClientVersion(2);
        gl.setPreserveEGLContextOnPause(true);
        gl.setRenderer(renderer);
        gl.setRenderMode(GLSurfaceView.RENDERMODE_CONTINUOUSLY);
        setContentView(gl);
        gl.setOnTouchListener(this::onGlTouch);

        sm = (SensorManager) getSystemService(Context.SENSOR_SERVICE);
        if (sm != null) {
            rotSensor = sm.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR);
            if (rotSensor == null) {
                rotSensor = sm.getDefaultSensor(Sensor.TYPE_GAME_ROTATION_VECTOR);
            }
        }

        apps = AppCatalog.load(this);
        buildUi();
        ui.postDelayed(interactionLoop, 16);
        handleStartIntent(getIntent());
    }

    private void handleStartIntent(Intent it) {
        if (it == null) {
            return;
        }
        String start = it.getStringExtra(EXTRA_START);
        if (start == null) {
            return;
        }
        switch (start) {
            case "video":
                pickVideo();
                break;
            case "mirror":
                requestMirror();
                break;
            case "receiver":
                connectReceiver(it.getStringExtra(EXTRA_HOST), it.getStringExtra(EXTRA_PIN));
                break;
            default:
                break;
        }
    }

    // ---- ciclo de vida -------------------------------------------------
    @Override
    protected void onResume() {
        super.onResume();
        gl.onResume();
        if (sm != null && rotSensor != null) {
            sm.registerListener(this, rotSensor, SensorManager.SENSOR_DELAY_GAME);
        }
        if (handsEnabled) {
            startHandsIfPermitted();
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (sm != null) {
            sm.unregisterListener(this);
        }
        stopHands();
        gl.onPause();
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        stopHands();
        releaseVideo();
        releaseMirror();
        if (client != null) {
            client.disconnect();
        }
        ui.removeCallbacksAndMessages(null);
    }

    @Override
    public void onBackPressed() {
        if (mode == MODE_WINDOW) {
            closeWindow();
        } else {
            super.onBackPressed();
        }
    }

    // ---- sensores ------------------------------------------------------
    @Override
    public void onSensorChanged(SensorEvent e) {
        SensorManager.getRotationMatrixFromVector(rotMatrix, e.values);

        // O sensor entrega a orientação no referencial NATIVO do aparelho
        // (retrato). O ambiente VR roda em paisagem, então é preciso girar esse
        // referencial para o da tela — sem isso o mundo aparece deitado/torto.
        int ax = SensorManager.AXIS_X, ay = SensorManager.AXIS_Y;
        int rotation = getWindowManager().getDefaultDisplay().getRotation();
        switch (rotation) {
            case Surface.ROTATION_90:
                ax = SensorManager.AXIS_Y;
                ay = SensorManager.AXIS_MINUS_X;
                break;
            case Surface.ROTATION_180:
                ax = SensorManager.AXIS_MINUS_X;
                ay = SensorManager.AXIS_MINUS_Y;
                break;
            case Surface.ROTATION_270:
                ax = SensorManager.AXIS_MINUS_Y;
                ay = SensorManager.AXIS_X;
                break;
            default:
                break;
        }
        SensorManager.remapCoordinateSystem(rotMatrix, ax, ay, remapped);

        renderer.setHeadRotation(remapped);
        SensorManager.getOrientation(remapped, orientation);
        yawDeg = (float) Math.toDegrees(orientation[0]);
        pitchDeg = (float) Math.toDegrees(orientation[1]);
        rollDeg = (float) Math.toDegrees(orientation[2]);
    }

    @Override
    public void onAccuracyChanged(Sensor sensor, int accuracy) {
    }

    // ---- loop de interação --------------------------------------------
    private final Runnable interactionLoop = new Runnable() {
        @Override
        public void run() {
            updateCursor();
            handlePinchEdges();
            updateDrag();
            sendPoseIfNeeded();
            ui.postDelayed(this, 16);
        }
    };

    private void updateCursor() {
        float nx = cursorNdcX, ny = cursorNdcY;
        boolean vis = false;

        if (handsEnabled && handPresent) {
            nx = (handX * 2f - 1f);
            ny = (1f - handY) * 2f - 1f;
            vis = true;
        } else if (touchActive) {
            nx = touchNdcX;
            ny = touchNdcY;
            vis = true;
        }
        // suavização leve para o cursor não tremer
        cursorNdcX = cursorNdcX * 0.55f + nx * 0.45f;
        cursorNdcY = cursorNdcY * 0.55f + ny * 0.45f;
        cursorVisible = vis;
        renderer.cursorNdcX = cursorNdcX;
        renderer.cursorNdcY = cursorNdcY;
        renderer.cursorVisible = vis;
        renderer.cursorPinch = pinchPrev ? 1f : 0f;
    }

    private void handlePinchEdges() {
        boolean pinch = (handsEnabled && handPresent && handPinch) || touchPinch;
        if (pinch && !pinchPrev) {
            onCursorDown();
        } else if (!pinch && pinchPrev) {
            onCursorUp();
        }
        pinchPrev = pinch;
    }

    // ---- toque na tela (alternativa às mãos) ---------------------------
    private boolean touchActive, touchPinch;
    private float touchNdcX, touchNdcY;

    private boolean onGlTouch(View v, MotionEvent ev) {
        switch (ev.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
            case MotionEvent.ACTION_MOVE:
                touchActive = true;
                touchNdcX = (ev.getX() / Math.max(1f, v.getWidth())) * 2f - 1f;
                touchNdcY = 1f - (ev.getY() / Math.max(1f, v.getHeight())) * 2f;
                touchPinch = true;
                return true;
            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_CANCEL:
                touchPinch = false;
                touchActive = false;
                return true;
            default:
                return false;
        }
    }

    // ---- cursor down/up ------------------------------------------------
    private void onCursorDown() {
        downNdcX = cursorNdcX;
        downNdcY = cursorNdcY;
        dragging = false;
        resizing = false;
        clickCandidate = null;

        Panel p = hitTest(cursorNdcX, cursorNdcY);
        if (p == null) {
            return;
        }
        clickCandidate = p;
        clickCandidateId = p.id;

        if (p.id == ID_WIN) {
            grabTarget = p;
            grabNdcX = cursorNdcX;
            grabNdcY = cursorNdcY;
            grabPanelX = p.x;
            grabPanelY = p.y;
            grabPanelW = p.w;
            grabPanelH = p.h;
            if (cursorNdcX > ndcOfX(p, p.x + p.w * 0.42f) && cursorNdcY < ndcOfY(p, p.y - p.h * 0.40f)) {
                resizing = true;
            }
        } else if (p.type == Panel.TYPE_GRID_ITEM) {
            grabTarget = p;
            grabNdcX = cursorNdcX;
            grabNdcY = cursorNdcY;
            grabPanelX = p.x;
            grabPanelY = p.y;
        }
    }

    private void onCursorUp() {
        float movedX = Math.abs(cursorNdcX - downNdcX);
        float movedY = Math.abs(cursorNdcY - downNdcY);
        boolean moved = movedX > 0.03f || movedY > 0.03f;

        if (clickCandidate != null && !moved) {
            performClick(clickCandidateId);
        }
        grabTarget = null;
        dragging = false;
        resizing = false;
        clickCandidate = null;
    }

    private void updateDrag() {
        if (grabTarget == null || !pinchPrev) {
            return;
        }
        float dxN = cursorNdcX - grabNdcX;
        float dyN = cursorNdcY - grabNdcY;
        if (Math.abs(dxN) > 0.01f || Math.abs(dyN) > 0.01f) {
            dragging = true;
        }
        if (!dragging) {
            return;
        }

        if (grabTarget.id == ID_WIN) {
            Panel p = grabTarget;
            float kx = renderer.tanHalfX() * p.z;
            float ky = renderer.tanHalfY() * p.z;
            if (resizing) {
                p.w = Math.max(0.4f, grabPanelW + dxN * kx);
                p.h = Math.max(0.3f, grabPanelH - dyN * ky);
                refreshWindows();
            } else {
                p.x = grabPanelX + dxN * kx;
                p.y = grabPanelY + dyN * ky;
                refreshWindows();
            }
        } else if (grabTarget.type == Panel.TYPE_GRID_ITEM) {
            gridScroll = Math.max(0f, gridScroll - dyN * 6f);
            layoutGrid();
        }
    }

    // ---- hit test ------------------------------------------------------
    private Panel hitTest(float ndcX, float ndcY) {
        float tx = renderer.tanHalfX();
        float ty = renderer.tanHalfY();
        Panel best = null;
        for (Panel p : renderer.panels()) {
            if (!p.containsNdc(ndcX, ndcY, tx, ty)) {
                continue;
            }
            if (best == null || p.z < best.z) {
                best = p;
            }
        }
        return best;
    }

    private float ndcOfX(Panel p, float worldX) {
        return worldX / (renderer.tanHalfX() * p.z);
    }

    private float ndcOfY(Panel p, float worldY) {
        return worldY / (renderer.tanHalfY() * p.z);
    }

    // ---- ações ---------------------------------------------------------
    private void performClick(int id) {
        if (id == ID_HANDS) {
            toggleHands();
        } else if (id == ID_RECENTER) {
            recenter();
        } else if (id == ID_HOME) {
            closeWindow();
        } else if (id == ID_VIDEO) {
            pickVideo();
        } else if (id == ID_MIRROR) {
            requestMirror();
        } else if (id == ID_RECEIVER) {
            askReceiver();
        } else if (id == ID_WIN_CLOSE) {
            closeWindow();
        } else if (id == ID_WIN_FULL) {
            windowFullscreen = !windowFullscreen;
            refreshWindows();
            buildUi();
        } else if (id == ID_WIN_SHAPE) {
            shape = (shape + 1) % 4;
            refreshWindows();
            buildUi();
        } else if (id == ID_WIN_MIN) {
            windowMinimized = !windowMinimized;
            buildUi();
        } else if (id >= ID_GRID_BASE) {
            int idx = id - ID_GRID_BASE;
            if (idx < apps.size()) {
                openApp(apps.get(idx));
            }
        }
    }

    private void toggleHands() {
        handsEnabled = !handsEnabled;
        if (handsEnabled) {
            startHandsIfPermitted();
        } else {
            stopHands();
            toast("Mãos desligadas — use o toque na tela");
        }
        buildUi();
    }

    private void startHandsIfPermitted() {
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.CAMERA}, REQ_CAMERA);
            return;
        }
        if (tracker == null) {
            tracker = new HandTracker(this, st -> {
                handPresent = st.present;
                handX = st.x;
                handY = st.y;
                handPinch = st.pinched;
            });
            tracker.setMirrored(true);
            tracker.start();
            toast("Mãos ligadas — aponte a mão para a câmera");
        }
    }

    private void stopHands() {
        if (tracker != null) {
            tracker.stop();
            tracker = null;
        }
        handPresent = false;
        handPinch = false;
    }

    @Override
    public void onRequestPermissionsResult(int req, String[] perms, int[] res) {
        super.onRequestPermissionsResult(req, perms, res);
        if (req == REQ_CAMERA) {
            if (res.length > 0 && res[0] == PackageManager.PERMISSION_GRANTED) {
                startHandsIfPermitted();
            } else {
                handsEnabled = false;
                toast("Sem permissão de câmera — mãos desativadas");
                buildUi();
            }
        }
    }

    private void recenter() {
        // A calibração é feita no renderer: a UI usa fração da rotação da cabeça.
        renderer.uiRotationFactor = 1f; // rastreamento 1:1 (sem amortecer, para o mundo não inclinar)
        toast("Visão recentralizada");
    }

    private void openApp(AppCatalog.AppEntry app) {
        try {
            startActivity(app.launch);
            toast("Abrindo " + app.label);
            if (projection == null) {
                ui.postDelayed(this::requestMirror, 900);
            } else {
                setWindow(WIN_MIRROR);
            }
        } catch (Exception e) {
            toast("Não foi possível abrir " + app.label);
        }
    }

    // ---- vídeo ---------------------------------------------------------
    private void pickVideo() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("video/*");
        try {
            startActivityForResult(i, REQ_VIDEO);
        } catch (Exception e) {
            toast("Nenhum seletor de arquivos disponível");
        }
    }

    private void setupVideo(final android.net.Uri uri) {
        releaseVideo();
        gl.queueEvent(() -> {
            videoTex = GlUtil.externalTexture();
            videoSt = new SurfaceTexture(videoTex);
            try {
                player = new MediaPlayer();
                player.setSurface(new Surface(videoSt));
                player.setDataSource(VRActivity.this, uri);
                player.setOnPreparedListener(mp -> {
                    videoW = mp.getVideoWidth() > 0 ? mp.getVideoWidth() : 16;
                    videoH = mp.getVideoHeight() > 0 ? mp.getVideoHeight() : 9;
                    mp.setLooping(true);
                    mp.start();
                    ui.post(() -> {
                        setWindow(WIN_VIDEO);
                        refreshWindows();
                    });
                });
                player.setOnErrorListener((mp, what, extra) -> {
                    ui.post(() -> toast("Erro ao reproduzir o vídeo"));
                    return true;
                });
                player.prepareAsync();
            } catch (Exception e) {
                ui.post(() -> toast("Falha ao abrir o vídeo: " + e.getMessage()));
            }
        });
    }

    private void releaseVideo() {
        if (player != null) {
            try {
                player.stop();
            } catch (Exception ignored) {
            }
            player.release();
            player = null;
        }
        if (videoSt != null) {
            videoSt.release();
            videoSt = null;
        }
        final int tex = videoTex;
        videoTex = 0;
        if (tex != 0) {
            gl.queueEvent(() -> GlUtil.deleteTexture(tex));
        }
    }

    // ---- espelhamento (MediaProjection) --------------------------------
    private void requestMirror() {
        MediaProjectionManager mpm =
                (MediaProjectionManager) getSystemService(Context.MEDIA_PROJECTION_SERVICE);
        if (mpm == null) {
            toast("Espelhamento indisponível neste aparelho");
            return;
        }
        startActivityForResult(mpm.createScreenCaptureIntent(), REQ_MIRROR);
    }

    private void startMirror(int resultCode, Intent data) {
        MediaProjectionManager mpm =
                (MediaProjectionManager) getSystemService(Context.MEDIA_PROJECTION_SERVICE);
        releaseMirror();
        projection = mpm.getMediaProjection(resultCode, data);
        if (projection == null) {
            toast("Permissão de captura negada");
            return;
        }
        DisplayMetrics dm = getResources().getDisplayMetrics();
        final int w = Math.min(1280, dm.widthPixels);
        final int h = (int) ((float) dm.heightPixels / dm.widthPixels * w);

        gl.queueEvent(() -> {
            mirrorTex = GlUtil.externalTexture();
            mirrorSt = new SurfaceTexture(mirrorTex);
            Surface s = new Surface(mirrorSt);
            virtualDisplay = projection.createVirtualDisplay(
                    "VRMobileBridge", w, h, dm.densityDpi,
                    DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, s, null, null);
            ui.post(() -> setWindow(WIN_MIRROR));
        });
    }

    private void releaseMirror() {
        if (virtualDisplay != null) {
            virtualDisplay.release();
            virtualDisplay = null;
        }
        if (projection != null) {
            projection.stop();
            projection = null;
        }
        if (mirrorSt != null) {
            mirrorSt.release();
            mirrorSt = null;
        }
        final int tex = mirrorTex;
        mirrorTex = 0;
        if (tex != 0 && gl != null) {
            gl.queueEvent(() -> GlUtil.deleteTexture(tex));
        }
    }

    // ---- receptor (PC) -------------------------------------------------
    private void askReceiver() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        int pad = (int) (16 * getResources().getDisplayMetrics().density);
        box.setPadding(pad, pad, pad, pad);

        final EditText host = new EditText(this);
        host.setHint("IP do PC (ex: 192.168.0.10)");
        final EditText pin = new EditText(this);
        pin.setHint("PIN (4 dígitos)");
        pin.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
        box.addView(host);
        box.addView(pin);

        new AlertDialog.Builder(this)
                .setTitle("Conectar ao PC")
                .setMessage("Abra o VR Mobile Bridge no Windows e use o IP e o PIN mostrados no painel.")
                .setView(box)
                .setPositiveButton("Conectar", (d, w) ->
                        connectReceiver(host.getText().toString().trim(), pin.getText().toString().trim()))
                .setNegativeButton("Cancelar", null)
                .show();
    }

    private void connectReceiver(String host, String pin) {
        if (host == null || host.isEmpty()) {
            toast("Informe o IP do PC");
            return;
        }
        if (pin == null || pin.isEmpty()) {
            pin = "0000";
        }
        if (client != null) {
            client.disconnect();
        }
        client = new BridgeClient(new BridgeClient.Listener() {
            @Override
            public void onFrame(Bitmap frame) {
                pendingFrame = frame;
            }

            @Override
            public void onStatus(String status, boolean connected) {
                netStatus = status;
                ui.post(VRActivity.this::buildUi);
            }

            @Override
            public void onError(String message) {
                netStatus = message;
                ui.post(() -> {
                    toast(message);
                    buildUi();
                });
            }
        });
        client.connect(host, 8765, pin);
        netStatus = "conectando…";
        setWindow(WIN_RECEIVER);
    }

    private void sendPoseIfNeeded() {
        if (client == null || !client.isConnected()) {
            return;
        }
        long now = System.currentTimeMillis();
        if (now - lastPoseSent < 33) {
            return;
        }
        lastPoseSent = now;
        client.send(BridgeClient.poseJson(yawDeg, pitchDeg, rollDeg, pinchPrev));
        if (pinchPrev && !pinchSent) {
            client.send(BridgeClient.cmdJson("down", 0));
            pinchSent = true;
        } else if (!pinchPrev && pinchSent) {
            client.send(BridgeClient.cmdJson("up", 0));
            pinchSent = false;
        }
    }

    private boolean pinchSent;

    // ---- janelas -------------------------------------------------------
    private void setWindow(int kind) {
        winKind = kind;
        mode = kind == WIN_NONE ? MODE_HOME : MODE_WINDOW;
        windowMinimized = false;
        windowFullscreen = false;
        if (kind == WIN_VIDEO) {
            shape = SHAPE_FLAT;
        }
        buildUi();
    }

    private void closeWindow() {
        if (winKind == WIN_VIDEO) {
            releaseVideo();
        }
        if (winKind == WIN_MIRROR) {
            releaseMirror();
        }
        if (winKind == WIN_RECEIVER && client != null) {
            client.disconnect();
            client = null;
        }
        winKind = WIN_NONE;
        mode = MODE_HOME;
        buildUi();
    }

    // ---- UI ------------------------------------------------------------
    private Panel panel(int id, int type) {
        Panel p = panelById.get(id);
        if (p == null) {
            p = new Panel(id, type);
            panelById.put(id, p);
            renderer.panels().add(p);
        }
        p.type = type;
        p.visible = true;
        return p;
    }

    private void hideAll() {
        for (Panel p : renderer.panels()) {
            p.visible = false;
        }
    }

    private void setBitmap(Panel p, Bitmap bmp) {
        p.bitmap = bmp;
        p.bitmapDirty = true;
    }

    private void buildUi() {
        if (renderer == null) {
            return;
        }
        refreshScale();
        hideAll();

        float zHeader = 2.0f;
        // barra superior
        Panel status = panel(ID_STATUS, Panel.TYPE_LABEL);
        status.z = zHeader;
        status.w = halfW * 0.62f;
        status.h = 0.20f;
        status.x = 0f;
        status.y = halfH * 0.80f;
        setBitmap(status, TextFactory.label(statusText(), 640, 96, 44f, 0xFFE8EEF7));

        float by = halfH * 0.62f;
        float bw = halfW * 0.235f;
        float bh = 0.20f;
        String[] names = {
                handsEnabled ? "MÃOS: ON" : "MÃOS: OFF",
                "RECENTRAR", "INÍCIO", "VÍDEO VR", "ESPELHAR", "RECEPTOR"
        };
        int[] ids = {ID_HANDS, ID_RECENTER, ID_HOME, ID_VIDEO, ID_MIRROR, ID_RECEIVER};
        for (int i = 0; i < ids.length; i++) {
            Panel p = panel(ids[i], Panel.TYPE_BUTTON);
            p.z = zHeader;
            p.w = bw;
            p.h = bh;
            p.x = (i - 2.5f) * (bw + 0.05f);
            p.y = by - ((i / 3) * (bh + 0.06f));
            int bg = (ids[i] == ID_HANDS && handsEnabled) ? 0xFF1F7A4D
                    : (ids[i] == ID_HOME && mode == MODE_HOME ? 0xFF3D8BFF : 0xFF1B2531);
            setBitmap(p, TextFactory.button(names[i], 320, 96, 40f, bg, 0xFFE8EEF7, false));
        }

        if (mode == MODE_HOME) {
            layoutGrid();
        } else {
            refreshWindows();
        }
    }

    private String statusText() {
        String base = handsEnabled
                ? (handPresent ? "MÃO DETECTADA" : "mãos ligadas — mostre a mão")
                : "mãos desligadas";
        if (winKind == WIN_RECEIVER) {
            return "RECEPTOR · " + netStatus;
        }
        if (winKind == WIN_VIDEO) {
            return "VÍDEO VR · " + shapeName(shape);
        }
        if (winKind == WIN_MIRROR) {
            return "ESPELHAMENTO · tela do celular";
        }
        return "VR MOBILE BRIDGE · " + base;
    }

    private String shapeName(int s) {
        switch (s) {
            case SHAPE_180:
                return "180°";
            case SHAPE_360:
                return "360°";
            case SHAPE_SBS:
                return "ESTÉREO (lado a lado)";
            default:
                return "TELA PLANA";
        }
    }

    private void layoutGrid() {
        if (mode != MODE_HOME) {
            return;
        }
        float startY = halfH * 0.34f;
        float total = apps.size();
        int rows = (int) Math.ceil(total / gridColumns);
        float maxScroll = Math.max(0f, rows * cellH - (halfH * 1.1f));
        gridScroll = Math.min(gridScroll, maxScroll);

        for (int i = 0; i < apps.size(); i++) {
            Panel p = panel(ID_GRID_BASE + i, Panel.TYPE_GRID_ITEM);
            int col = i % gridColumns;
            int row = i / gridColumns;
            p.z = 2.0f;
            p.w = cellW;
            p.h = cellW;
            p.x = (col - (gridColumns - 1) / 2f) * (cellW + cellGap);
            p.y = startY - row * cellH + gridScroll;
            boolean inView = p.y < halfH * 0.46f && p.y > -halfH * 0.95f;
            p.visible = inView;
            AppCatalog.AppEntry app = apps.get(i);
            setBitmap(p, TextFactory.appTile(app.icon, app.label, 128));
            p.tag = app;
        }

        // rótulo inferior
        Panel foot = panel(ID_GRID_BASE - 1, Panel.TYPE_LABEL);
        foot.z = 2.0f;
        foot.w = halfW * 0.75f;
        foot.h = 0.16f;
        foot.x = 0f;
        foot.y = -halfH * 0.92f;
        foot.visible = true;
        setBitmap(foot, TextFactory.label("pinça para abrir · arraste para rolar · " + apps.size() + " apps",
                760, 80, 34f, 0xFF8FA3BA));
    }

    private void refreshWindows() {
        if (mode != MODE_WINDOW) {
            return;
        }
        float wz = 1.55f;
        float aspect = (float) Math.max(1, videoW) / Math.max(1, videoH);
        if (winKind == WIN_MIRROR) {
            DisplayMetrics dm = getResources().getDisplayMetrics();
            aspect = (float) dm.heightPixels / dm.widthPixels;
        }
        if (winKind == WIN_RECEIVER) {
            aspect = 16f / 9f;
        }
        float baseW = renderer.tanHalfX() * wz * 1.55f;
        float baseH = baseW / Math.max(0.2f, aspect);

        Panel win = panel(ID_WIN, Panel.TYPE_WINDOW);
        win.z = wz;
        win.w = windowFullscreen ? renderer.tanHalfX() * wz * 2.05f : baseW;
        win.h = windowFullscreen ? renderer.tanHalfY() * wz * 2.05f : baseH;
        win.x = 0f;
        win.y = windowMinimized ? -renderer.tanHalfY() * wz * 0.80f : -0.06f;
        win.h = windowMinimized ? 0.035f : win.h;
        win.visible = true;
        win.sphere = (shape == SHAPE_360 || shape == SHAPE_180) && !windowMinimized;
        setBitmap(win, TextFactory.roundedPanel(64, 64, 0xFF101823, 0xFF060A10, 0f));

        // textura de conteúdo
        if (winKind == WIN_VIDEO) {
            win.texture = videoTex;
            win.oes = true;
            win.bitmap = null;
            win.bitmapDirty = false;
            if (shape == SHAPE_SBS) {
                win.visible = false;
                Panel l = panel(ID_WIN_SBS_L, Panel.TYPE_WINDOW);
                l.z = wz;
                l.w = baseW;
                l.h = baseH;
                l.x = -baseW * 0.55f;
                l.y = -0.06f;
                l.texture = videoTex;
                l.oes = true;
                l.onlyEye = 0;
                l.uScale = 0.5f;
                l.uOffset = 0f;
                l.visible = true;
                Panel r = panel(ID_WIN_SBS_R, Panel.TYPE_WINDOW);
                r.z = wz;
                r.w = baseW;
                r.h = baseH;
                r.x = -baseW * 0.55f;
                r.y = -0.06f;
                r.texture = videoTex;
                r.oes = true;
                r.onlyEye = 1;
                r.uScale = 0.5f;
                r.uOffset = 0.5f;
                r.visible = true;
            } else {
                win.onlyEye = -1;
                win.uScale = (shape == SHAPE_180) ? 0.5f : 1f;
                win.uOffset = (shape == SHAPE_180) ? 0.25f : 0f;
            }
        } else if (winKind == WIN_MIRROR) {
            win.texture = mirrorTex;
            win.oes = true;
            win.bitmap = null;
            win.bitmapDirty = false;
        } else if (winKind == WIN_RECEIVER) {
            win.oes = false;
            if (pendingFrame != null) {
                win.bitmap = pendingFrame;
                win.bitmapDirty = true;
                pendingFrame = null;
            }
        } else {
            win.oes = false;
        }

        // barra de título / botões
        float top = win.y + win.h * 0.5f;
        Panel title = panel(ID_WIN_TITLE, Panel.TYPE_LABEL);
        title.z = wz - 0.02f;
        title.w = win.w * 0.45f;
        title.h = 0.14f;
        title.x = win.x - win.w * 0.20f;
        title.y = top + 0.09f;
        title.visible = !windowMinimized;
        setBitmap(title, TextFactory.label(
                winKind == WIN_VIDEO ? "VÍDEO · " + shapeName(shape)
                        : winKind == WIN_MIRROR ? "ESPELHO DO CELULAR" : "PC · RECEPTOR",
                520, 72, 32f, 0xFFE8EEF7));

        float bx = win.x + win.w * 0.5f;
        String[] labels = {"X", "⤢", "◐", "—"};
        int[] bids = {ID_WIN_CLOSE, ID_WIN_FULL, ID_WIN_SHAPE, ID_WIN_MIN};
        for (int i = 0; i < bids.length; i++) {
            Panel p = panel(bids[i], Panel.TYPE_BUTTON);
            p.z = wz - 0.03f;
            p.w = 0.17f;
            p.h = 0.13f;
            p.x = bx - 0.10f - i * 0.20f;
            p.y = top + 0.09f;
            p.visible = !windowMinimized;
            int bg = bids[i] == ID_WIN_CLOSE ? 0xFF7A1F2B : 0xFF1B2531;
            setBitmap(p, TextFactory.button(labels[i], 120, 96, 40f, bg, 0xFFE8EEF7, false));
        }
    }

    private void refreshScale() {
        float tx = renderer.tanHalfX();
        float ty = renderer.tanHalfY();
        if (tx > 0 && (tx != lastTanX || ty != lastTanY)) {
            lastTanX = tx;
            lastTanY = ty;
            halfW = tx * 2.0f;
            halfH = ty * 2.0f;
        }
    }

    /** Chamado na thread do GL antes de cada frame. */
    private void onGlFrame() {
        if (videoSt != null) {
            try {
                videoSt.updateTexImage();
            } catch (Exception ignored) {
            }
        }
        float tx = renderer.tanHalfX(), ty = renderer.tanHalfY();
        if (tx != lastTanX || ty != lastTanY) {
            ui.post(this::buildUi);
        } else if (winKind == WIN_RECEIVER && pendingFrame != null) {
            ui.post(this::refreshWindows);
        }
    }

    // ---- resultados ----------------------------------------------------
    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req == REQ_VIDEO && res == RESULT_OK && data != null && data.getData() != null) {
            setupVideo(data.getData());
        } else if (req == REQ_MIRROR) {
            if (res == RESULT_OK && data != null) {
                startMirror(res, data);
            } else {
                toast("Captura de tela não autorizada");
            }
        }
    }

    private void toast(String msg) {
        ui.post(() -> Toast.makeText(this, msg, Toast.LENGTH_SHORT).show());
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) {
            getWindow().getDecorView().setSystemUiVisibility(
                    View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                            | View.SYSTEM_UI_FLAG_FULLSCREEN
                            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                            | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
        }
    }

    private String fmt(float v) {
        return String.format(Locale.US, "%.1f", v);
    }
}
