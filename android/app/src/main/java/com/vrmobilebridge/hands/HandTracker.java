package com.vrmobilebridge.hands;

import android.annotation.SuppressLint;
import android.content.Context;
import android.hardware.camera2.CameraAccessException;
import android.hardware.camera2.CameraCaptureSession;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraDevice;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CaptureRequest;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.media.Image;
import android.media.ImageReader;
import android.os.Handler;
import android.os.HandlerThread;
import android.util.Size;
import android.view.Surface;

import java.util.Arrays;
import java.util.List;

/**
 * Rastreamento de mãos por câmera, SEM modelos pesados e SEM bibliotecas externas:
 * segmentação de pele no plano de croma (Cb/Cr do YUV_420_888) + acompanhamento do
 * maior aglomerado.
 *
 * O que sai daqui:
 *   - posição normalizada da mão (x, y) para mover o cursor;
 *   - "pinch" (gesto de pinça/fechar a mão) detectado pela queda de área do blob,
 *     com histerese para não piscar.
 *
 * Limitações honestas: não devolve 21 articulações; funciona melhor com fundo que
 * não seja da cor da pele e com iluminação razoável. Se a câmera não cooperar, o
 * app tem toque na tela como caminho alternativo.
 */
public class HandTracker {

    public interface Listener {
        void onHandState(HandState state);
    }

    public static class HandState {
        public boolean present;
        public float x = 0.5f;       // 0..1 (já espelhado: direita da tela = direita da mão)
        public float y = 0.5f;       // 0..1
        public boolean pinched;
        public float area;           // fração da imagem ocupada pela mão
    }

    private static final int W = 320;
    private static final int H = 240;

    private final Context ctx;
    private final Listener listener;
    private HandlerThread thread;
    private Handler handler;
    private CameraDevice camera;
    private CameraCaptureSession session;
    private ImageReader reader;

    private volatile boolean running;
    private boolean mirrored = true;

    // estado do filtro
    private float smoothedArea;
    private boolean pinchLatched;
    private HandState last = new HandState();

    public HandTracker(Context ctx, Listener listener) {
        this.ctx = ctx.getApplicationContext();
        this.listener = listener;
    }

    public void setMirrored(boolean m) {
        this.mirrored = m;
    }

    @SuppressLint("MissingPermission")
    public void start() {
        if (running) {
            return;
        }
        running = true;
        thread = new HandlerThread("hand-tracker");
        thread.start();
        handler = new Handler(thread.getLooper());

        CameraManager cm = (CameraManager) ctx.getSystemService(Context.CAMERA_SERVICE);
        if (cm == null) {
            return;
        }
        try {
            String camId = chooseCamera(cm);
            if (camId == null) {
                return;
            }
            reader = ImageReader.newInstance(W, H, android.graphics.ImageFormat.YUV_420_888, 2);
            reader.setOnImageAvailableListener(this::onImage, handler);
            cm.openCamera(camId, deviceCallback, handler);
        } catch (CameraAccessException | SecurityException e) {
            running = false;
        }
    }

    private String chooseCamera(CameraManager cm) throws CameraAccessException {
        String fallback = null;
        for (String id : cm.getCameraIdList()) {
            CameraCharacteristics ch = cm.getCameraCharacteristics(id);
            Integer facing = ch.get(CameraCharacteristics.LENS_FACING);
            StreamConfigurationMap map = ch.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
            if (map == null) {
                continue;
            }
            boolean supports = false;
            for (Size s : map.getOutputSizes(android.graphics.ImageFormat.YUV_420_888)) {
                if (s.getWidth() >= W && s.getHeight() >= H) {
                    supports = true;
                    break;
                }
            }
            if (!supports) {
                continue;
            }
            // prefere a câmera frontal: com o celular na mão ela vê as suas mãos
            if (facing != null && facing == CameraCharacteristics.LENS_FACING_FRONT) {
                return id;
            }
            if (fallback == null) {
                fallback = id;
            }
        }
        return fallback;
    }

    private final CameraDevice.StateCallback deviceCallback = new CameraDevice.StateCallback() {
        @Override
        public void onOpened(CameraDevice cam) {
            camera = cam;
            try {
                Surface surface = reader.getSurface();
                CaptureRequest.Builder req = cam.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
                req.addTarget(surface);
                req.set(CaptureRequest.CONTROL_AF_MODE,
                        CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_VIDEO);
                List<Surface> targets = Arrays.asList(surface);
                cam.createCaptureSession(targets, new CameraCaptureSession.StateCallback() {
                    @Override
                    public void onConfigured(CameraCaptureSession s) {
                        session = s;
                        try {
                            s.setRepeatingRequest(req.build(), null, handler);
                        } catch (CameraAccessException ignored) {
                        }
                    }

                    @Override
                    public void onConfigureFailed(CameraCaptureSession s) {
                    }
                }, handler);
            } catch (CameraAccessException ignored) {
            }
        }

        @Override
        public void onDisconnected(CameraDevice cam) {
            cam.close();
            camera = null;
        }

        @Override
        public void onError(CameraDevice cam, int error) {
            cam.close();
            camera = null;
        }
    };

    private void onImage(ImageReader r) {
        Image img = null;
        try {
            img = r.acquireLatestImage();
            if (img == null) {
                return;
            }
            HandState st = process(img);
            last = st;
            if (listener != null) {
                listener.onHandState(st);
            }
        } catch (Exception ignored) {
        } finally {
            if (img != null) {
                img.close();
            }
        }
    }

    /** Segmentação de pele + maior aglomerado + detecção de pinça. */
    private HandState process(Image img) {
        Image.Plane[] planes = img.getPlanes();
        java.nio.ByteBuffer yBuf = planes[0].getBuffer();
        java.nio.ByteBuffer uBuf = planes[1].getBuffer();
        java.nio.ByteBuffer vBuf = planes[2].getBuffer();
        int yRow = planes[0].getRowStride();
        int uRow = planes[1].getRowStride();
        int vRow = planes[2].getRowStride();
        int uPix = planes[1].getPixelStride();
        int vPix = planes[2].getPixelStride();

        int w = img.getWidth();
        int h = img.getHeight();
        int step = 2;

        long sumX = 0, sumY = 0, count = 0;
        int minX = w, maxX = 0, minY = h, maxY = 0;

        for (int y = 0; y < h; y += step) {
            int yOff = y * yRow;
            int cbOff = (y / 2) * uRow;
            int crOff = (y / 2) * vRow;
            for (int x = 0; x < w; x += step) {
                int yy = yBuf.get(yOff + x) & 0xFF;
                if (yy < 45) {
                    continue; // muito escuro: ruído
                }
                int cb = (uBuf.get(cbOff + (x / 2) * uPix) & 0xFF) - 128;
                int cr = (vBuf.get(crOff + (x / 2) * vPix) & 0xFF) - 128;
                // regra clássica de pele em YCbCr
                if (cb >= -27 && cb <= 10 && cr >= 10 && cr <= 45) {
                    sumX += x;
                    sumY += y;
                    count++;
                    if (x < minX) minX = x;
                    if (x > maxX) maxX = x;
                    if (y < minY) minY = y;
                    if (y > maxY) maxY = y;
                }
            }
        }

        HandState st = new HandState();
        int sampled = (w / step) * (h / step);
        float areaFrac = count / (float) Math.max(1, sampled);

        if (count < 40 || areaFrac < 0.004f) {
            st.present = false;
            st.pinched = false;
            pinchLatched = false;
            smoothedArea = smoothedArea * 0.85f;
            return st;
        }

        float cx = (sumX / (float) count) / w;
        float cy = (sumY / (float) count) / h;
        // a câmera frontal entrega a imagem espelhada em relação ao usuário
        if (mirrored) {
            cx = 1f - cx;
        }

        st.present = true;
        st.x = clamp01(cx);
        st.y = clamp01(cy);
        st.area = areaFrac;

        // pinça: a mão "fecha" e a área de pele cai de forma consistente
        smoothedArea = smoothedArea <= 0 ? areaFrac : smoothedArea * 0.9f + areaFrac * 0.1f;
        float ratio = areaFrac / Math.max(0.0001f, smoothedArea);
        if (!pinchLatched && ratio < 0.62f) {
            pinchLatched = true;
        } else if (pinchLatched && ratio > 0.85f) {
            pinchLatched = false;
        }
        st.pinched = pinchLatched;

        // descarta gestos esquisitos (mão cobrindo a imagem inteira)
        if (areaFrac > 0.55f) {
            st.present = false;
        }
        return st;
    }

    private static float clamp01(float v) {
        return v < 0f ? 0f : (v > 1f ? 1f : v);
    }

    public HandState lastState() {
        return last;
    }

    public void stop() {
        running = false;
        try {
            if (session != null) {
                session.close();
                session = null;
            }
            if (camera != null) {
                camera.close();
                camera = null;
            }
            if (reader != null) {
                reader.close();
                reader = null;
            }
            if (thread != null) {
                thread.quitSafely();
                thread = null;
            }
        } catch (Exception ignored) {
        }
    }
}
