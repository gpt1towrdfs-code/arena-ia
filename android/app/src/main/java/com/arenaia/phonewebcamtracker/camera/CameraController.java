package com.arenaia.phonewebcamtracker.camera;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.ImageFormat;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraDevice;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CameraMetadata;
import android.hardware.camera2.CaptureRequest;
import android.hardware.camera2.TotalCaptureResult;
import android.media.Image;
import android.media.ImageReader;
import android.os.Handler;
import android.os.HandlerThread;
import android.util.Log;
import android.view.Display;
import android.view.WindowManager;

import java.util.Arrays;
import java.util.List;

/**
 * Camera2 capture controller. Opens a camera, streams YUV frames to an
 * {@link ImageReader} and converts each frame to an oriented Bitmap that is
 * handed to the {@link FrameCallback}.
 */
public class CameraController {

    public interface FrameCallback {
        void onFrame(Bitmap frame, long timestampMs);
    }

    private static final int IMAGE_READER_MAX_IMAGES = 2;

    private final Context context;
    private final HandlerThread thread;
    private final Handler handler;

    private CameraManager cameraManager;
    private CameraDevice cameraDevice;
    private ImageReader imageReader;
    private volatile FrameCallback callback;
    private volatile boolean open;
    private String cameraId;

    private int sensorOrientation = 0;
    private boolean frontFacing = false;

    public CameraController(Context context) {
        this.context = context.getApplicationContext();
        this.thread = new HandlerThread("CameraController");
        this.thread.start();
        this.handler = new Handler(thread.getLooper());
    }

    public void setCallback(FrameCallback cb) {
        this.callback = cb;
    }

    public boolean isOpen() {
        return open;
    }

    public String[] getCameraIds() {
        try {
            return cameraManager.getCameraIdList();
        } catch (Exception e) {
            return new String[0];
        }
    }

    public boolean isFrontFacing(String id) {
        try {
            CameraCharacteristics ch = cameraManager.getCameraCharacteristics(id);
            Integer facing = ch.get(CameraCharacteristics.LENS_FACING);
            return facing != null && facing == CameraCharacteristics.LENS_FACING_FRONT;
        } catch (Exception e) {
            return false;
        }
    }

    /** Best-effort pick: front camera if present, otherwise the first camera. */
    public String pickDefaultCamera() {
        String[] ids = getCameraIds();
        for (String id : ids) {
            if (isFrontFacing(id)) {
                return id;
            }
        }
        return ids.length == 0 ? null : ids[0];
    }

    public void openCamera(String cameraId, int width, int height) {
        this.cameraId = cameraId;
        this.cameraManager = (CameraManager) context.getSystemService(Context.CAMERA_SERVICE);
        this.frontFacing = isFrontFacing(cameraId);
        this.sensorOrientation = getSensorOrientation(cameraId);
        this.imageReader = ImageReader.newInstance(width, height, ImageFormat.YUV_420_888, IMAGE_READER_MAX_IMAGES);
        this.imageReader.setOnImageAvailableListener(reader -> {
            Image image = reader.acquireLatestImage();
            if (image == null) {
                return;
            }
            try {
                int displayRotation = getDisplayRotation();
                int rotation = computeRotation(sensorOrientation, displayRotation, frontFacing);
                Bitmap frame = ImageConverter.yuvToBitmap(image, rotation, frontFacing);
                FrameCallback cb = callback;
                if (cb != null) {
                    cb.onFrame(frame, image.getTimestamp() / 1000L);
                }
            } finally {
                image.close();
            }
        }, handler);

        try {
            cameraManager.openCamera(cameraId, new CameraDevice.StateCallback() {
                @Override
                public void onOpened(CameraDevice device) {
                    cameraDevice = device;
                    createSession(device, width, height);
                }

                @Override
                public void onDisconnected(CameraDevice device) {
                    close();
                }

                @Override
                public void onError(CameraDevice device, int error) {
                    close();
                }
            }, handler);
            open = true;
        } catch (Exception e) {
            open = false;
        }
    }

    private int getSensorOrientation(String id) {
        try {
            CameraCharacteristics ch = cameraManager.getCameraCharacteristics(id);
            Integer orientation = ch.get(CameraCharacteristics.SENSOR_ORIENTATION);
            return orientation == null ? 0 : orientation;
        } catch (Exception e) {
            return 0;
        }
    }

    private int getDisplayRotation() {
        Display display = ((WindowManager) context.getSystemService(Context.WINDOW_SERVICE))
                .getDefaultDisplay();
        return display.getRotation(); // 0, 1, 2, 3 -> 0°, 90°, 180°, 270°
    }

    private int computeRotation(int sensorOrientation, int displayRotation, boolean front) {
        if (front) {
            return (sensorOrientation + displayRotation * 90) % 360;
        }
        return (sensorOrientation - displayRotation * 90 + 360) % 360;
    }

    private void createSession(CameraDevice device, int width, int height) {
        try {
            // createCaptureSession is available since API 21 (Android 5.0),
            // which is our minSdkVersion — SessionConfiguration (API 26+) is
            // intentionally NOT used so the app runs on the Galaxy M2.
            device.createCaptureSession(Arrays.asList(imageReader.getSurface()),
                    new android.hardware.camera2.CameraCaptureSession.StateCallback() {
                        @Override
                        public void onConfigured(android.hardware.camera2.CameraCaptureSession session) {
                            startRepeating(session);
                        }

                        @Override
                        public void onConfigureFailed(android.hardware.camera2.CameraCaptureSession session) {
                            Log.w("CameraController", "Capture session configuration failed");
                        }
                    }, handler);
        } catch (Exception e) {
            close();
        }
    }

    private void startRepeating(android.hardware.camera2.CameraCaptureSession session) {
        try {
            CaptureRequest.Builder builder = session.getDevice().createCaptureRequest(
                    CameraDevice.TEMPLATE_PREVIEW);
            builder.addTarget(imageReader.getSurface());
            builder.set(CaptureRequest.CONTROL_AF_MODE,
                    CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_VIDEO);
            builder.set(CaptureRequest.CONTROL_AE_MODE,
                    CaptureRequest.CONTROL_AE_MODE_ON);
            builder.set(CaptureRequest.CONTROL_MODE, CaptureRequest.CONTROL_MODE_AUTO);
            session.setRepeatingRequest(builder.build(),
                    new android.hardware.camera2.CameraCaptureSession.CaptureCallback() {
                        @Override
                        public void onCaptureCompleted(
                                android.hardware.camera2.CameraCaptureSession session,
                                CaptureRequest request,
                                TotalCaptureResult result) {
                        }
                    }, handler);
        } catch (Exception ignored) {
        }
    }

    public void close() {
        open = false;
        if (cameraDevice != null) {
            try {
                cameraDevice.close();
            } catch (Exception ignored) {
            }
            cameraDevice = null;
        }
        if (imageReader != null) {
            imageReader.close();
            imageReader = null;
        }
    }

    public void release() {
        close();
        thread.quitSafely();
    }
}
