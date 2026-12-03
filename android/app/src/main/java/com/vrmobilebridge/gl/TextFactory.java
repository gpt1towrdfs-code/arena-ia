package com.vrmobilebridge.gl;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;

/** Fábrica de bitmaps usados como textura: rótulos, botões, fundos de janela. */
public final class TextFactory {

    private TextFactory() {}

    /** Fundo arredondado com leve gradiente — usado atrás de ícones e janelas. */
    public static Bitmap roundedPanel(int w, int h, int topColor, int bottomColor, float radiusPx) {
        Bitmap bmp = Bitmap.createBitmap(Math.max(2, w), Math.max(2, h), Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(bmp);
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        p.setShader(new LinearGradient(0, 0, 0, h, topColor, bottomColor, Shader.TileMode.CLAMP));
        c.drawRoundRect(new RectF(0, 0, w, h), radiusPx, radiusPx, p);
        return bmp;
    }

    /** Texto centralizado com fundo transparente. */
    public static Bitmap label(String text, int w, int h, float textSizePx, int color) {
        Bitmap bmp = Bitmap.createBitmap(Math.max(2, w), Math.max(2, h), Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(bmp);
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        p.setColor(color);
        p.setTextSize(textSizePx);
        p.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        p.setTextAlign(Paint.Align.CENTER);
        float y = h / 2f - (p.descent() + p.ascent()) / 2f;
        c.drawText(text, w / 2f, y, p);
        return bmp;
    }

    /** Rótulo com fundo arredondado (botão). */
    public static Bitmap button(String text, int w, int h, float textSizePx,
                                int bg, int fg, boolean stroke) {
        Bitmap bmp = Bitmap.createBitmap(Math.max(2, w), Math.max(2, h), Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(bmp);
        Paint bgp = new Paint(Paint.ANTI_ALIAS_FLAG);
        bgp.setColor(bg);
        if (stroke) {
            bgp.setStyle(Paint.Style.STROKE);
            bgp.setStrokeWidth(Math.max(2f, h * 0.05f));
        }
        float r = h * 0.28f;
        c.drawRoundRect(new RectF(2, 2, w - 2, h - 2), r, r, bgp);

        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        p.setColor(fg);
        p.setTextSize(textSizePx);
        p.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        p.setTextAlign(Paint.Align.CENTER);
        float y = h / 2f - (p.descent() + p.ascent()) / 2f;
        c.drawText(text, w / 2f, y, p);
        return bmp;
    }

    /**
     * Ícone de app com o nome embaixo, num cartão arredondado mais claro.
     * Usado na grade do ambiente VR: no óculos, um ícone sozinho sobre fundo
     * escuro fica quase invisível e sem identificação.
     */
    public static Bitmap appTile(Bitmap icon, String name, int size) {
        Bitmap bmp = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(bmp);
        Paint bg = new Paint(Paint.ANTI_ALIAS_FLAG);
        bg.setColor(0x59FFFFFF);
        float r = size * 0.18f;
        c.drawRoundRect(new RectF(0, 0, size, size), r, r, bg);

        if (icon != null) {
            float pad = size * 0.20f;
            float top = size * 0.09f;
            float side = size - pad * 2f;
            c.drawBitmap(icon, null, new RectF(pad, top, pad + side, top + side), bg);
        }

        Paint tp = new Paint(Paint.ANTI_ALIAS_FLAG);
        tp.setColor(0xFFE8EEF7);
        tp.setTextSize(size * 0.125f);
        tp.setTextAlign(Paint.Align.CENTER);
        tp.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        String text = name == null ? "" : name;
        if (text.length() > 11) {
            text = text.substring(0, 10) + "…";
        }
        c.drawText(text, size / 2f, size * 0.95f, tp);
        return bmp;
    }

    /** Ícone de app com fundo arredondado translúcido. */
    public static Bitmap iconTile(Bitmap icon, int size) {
        Bitmap bmp = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(bmp);
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        p.setColor(0x33FFFFFF);
        float r = size * 0.22f;
        c.drawRoundRect(new RectF(0, 0, size, size), r, r, p);

        if (icon != null) {
            int pad = (int) (size * 0.12f);
            RectF dst = new RectF(pad, pad, size - pad, size - pad);
            c.drawBitmap(icon, null, dst, p);
        }
        return bmp;
    }

    /** Mensagem de estado em tela cheia (usada no painel grande). */
    public static Bitmap statusCard(String title, String subtitle, int w, int h) {
        Bitmap bmp = Bitmap.createBitmap(Math.max(2, w), Math.max(2, h), Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(bmp);
        Paint bg = new Paint(Paint.ANTI_ALIAS_FLAG);
        bg.setColor(0xF2141C28);
        float r = h * 0.06f;
        c.drawRoundRect(new RectF(0, 0, w, h), r, r, bg);

        Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG);
        stroke.setStyle(Paint.Style.STROKE);
        stroke.setStrokeWidth(3f);
        stroke.setColor(0xFF22303F);
        c.drawRoundRect(new RectF(1, 1, w - 1, h - 1), r, r, stroke);

        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        p.setColor(Color.WHITE);
        p.setTextSize(h * 0.11f);
        p.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        p.setTextAlign(Paint.Align.CENTER);
        c.drawText(title, w / 2f, h * 0.45f, p);

        p.setColor(0xFF8FA3BA);
        p.setTextSize(h * 0.055f);
        p.setTypeface(Typeface.create("sans-serif", Typeface.NORMAL));
        String[] lines = subtitle.split("\n");
        float y = h * 0.60f;
        for (String line : lines) {
            c.drawText(line, w / 2f, y, p);
            y += h * 0.07f;
        }
        return bmp;
    }
}
