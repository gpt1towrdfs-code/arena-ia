package com.vrmobilebridge.vr;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.Shader;

/** Gera a textura do cursor da mão (anel com centro sólido). */
final class CursorBitmap {

    private CursorBitmap() {}

    static Bitmap create(int size) {
        Bitmap bmp = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(bmp);
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        float r = size / 2f;

        RadialGradient g = new RadialGradient(r, r, r,
                new int[]{0xCCFFFFFF, 0x33FFFFFF, 0x00FFFFFF},
                new float[]{0f, 0.55f, 1f}, Shader.TileMode.CLAMP);
        p.setShader(g);
        c.drawCircle(r, r, r, p);

        p.setShader(null);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(size * 0.07f);
        p.setColor(Color.WHITE);
        c.drawCircle(r, r, r * 0.72f, p);

        p.setStyle(Paint.Style.FILL);
        p.setColor(0xFFFFFFFF);
        c.drawCircle(r, r, r * 0.18f, p);
        return bmp;
    }
}
