package com.arenaia.phonewebcamtracker.camera;

import android.graphics.Bitmap;
import android.media.Image;

/**
 * Converts a YUV_420_888 {@link Image} from the camera into an RGBA_8888
 * {@link Bitmap}, applying rotation and (for the front camera) horizontal
 * mirroring so that landmarks from MediaPipe map directly onto the bitmap.
 */
public final class ImageConverter {

    private ImageConverter() {
    }

    public static Bitmap yuvToBitmap(Image image, int rotationDeg, boolean mirror) {
        int w = image.getWidth();
        int h = image.getHeight();
        int rot = ((rotationDeg % 360) + 360) % 360;
        boolean swap = rot == 90 || rot == 270;
        int outW = swap ? h : w;
        int outH = swap ? w : h;

        Image.Plane yPlane = image.getPlanes()[0];
        Image.Plane uPlane = image.getPlanes()[1];
        Image.Plane vPlane = image.getPlanes()[2];

        int[] pixels = new int[outW * outH];

        int yRowStride = yPlane.getRowStride();
        int yPixelStride = yPlane.getPixelStride();
        int uvRowStride = uPlane.getRowStride();
        int uvPixelStride = uPlane.getPixelStride();

        java.nio.ByteBuffer yBuf = yPlane.getBuffer();
        java.nio.ByteBuffer uBuf = uPlane.getBuffer();
        java.nio.ByteBuffer vBuf = vPlane.getBuffer();

        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                int yIndex = y * yRowStride + x * yPixelStride;
                int uIndex = (y / 2) * uvRowStride + (x / 2) * uvPixelStride;
                int vIndex = uIndex;

                int yVal = yBuf.get(yIndex) & 0xFF;
                int uVal = uBuf.get(uIndex) & 0xFF;
                int vVal = vBuf.get(vIndex) & 0xFF;

                // BT.601 conversion
                float yy = ((float) yVal - 16.0f) / 219.0f;
                float uuu = ((float) uVal - 128.0f);
                float vvv = ((float) vVal - 128.0f);
                float r = yy + 1.402f * vvv;
                float g = yy - 0.344136f * uuu - 0.714136f * vvv;
                float b = yy + 1.772f * uuu;

                int rr = r < 0 ? 0 : (r > 1 ? 255 : (int) (r * 255 + 0.5f));
                int gg = g < 0 ? 0 : (g > 1 ? 255 : (int) (g * 255 + 0.5f));
                int bb = b < 0 ? 0 : (b > 1 ? 255 : (int) (b * 255 + 0.5f));
                int argb = 0xFF000000 | (rr << 16) | (gg << 8) | bb;

                int outX;
                int outY;
                switch (rot) {
                    case 90:
                        outX = h - 1 - y;
                        outY = x;
                        break;
                    case 180:
                        outX = w - 1 - x;
                        outY = h - 1 - y;
                        break;
                    case 270:
                        outX = y;
                        outY = w - 1 - x;
                        break;
                    default:
                        outX = x;
                        outY = y;
                        break;
                }
                if (mirror) {
                    outX = outW - 1 - outX;
                }
                pixels[outY * outW + outX] = argb;
            }
        }

        Bitmap bitmap = Bitmap.createBitmap(outW, outH, Bitmap.Config.ARGB_8888);
        bitmap.setPixels(pixels, 0, outW, 0, 0, outW, outH);
        return bitmap;
    }
}
