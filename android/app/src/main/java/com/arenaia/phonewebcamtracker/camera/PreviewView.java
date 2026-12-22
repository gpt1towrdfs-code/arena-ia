package com.arenaia.phonewebcamtracker.camera;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.util.AttributeSet;
import android.view.View;

/**
 * Simple View that draws the latest camera frame (a Bitmap) scaled to fit.
 * Frames are set from the camera thread; drawing happens on the UI thread.
 */
public class PreviewView extends View {

    private final Paint paint = new Paint(Paint.FILTER_BITMAP_FLAG | Paint.DITHER_FLAG);
    private volatile Bitmap frame;
    private final Matrix matrix = new Matrix();

    public PreviewView(Context context, AttributeSet attrs) {
        super(context, attrs);
    }

    public void setFrame(Bitmap bitmap) {
        this.frame = bitmap;
        invalidate();
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        Bitmap b = frame;
        if (b == null || b.isRecycled()) {
            return;
        }
        int vw = getWidth();
        int vh = getHeight();
        if (vw <= 0 || vh <= 0) {
            return;
        }
        float scale = Math.min((float) vw / b.getWidth(), (float) vh / b.getHeight());
        matrix.setScale(scale, scale);
        canvas.drawBitmap(b, matrix, paint);
    }
}
