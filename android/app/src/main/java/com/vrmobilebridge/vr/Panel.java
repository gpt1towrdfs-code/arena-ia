package com.vrmobilebridge.vr;

/**
 * Um retângulo flutuante no espaço VR.
 *
 * Sistema de coordenadas: câmera na origem olhando para -Z, X para a direita,
 * Y para cima. O painel fica a {@link #z} metros à frente (z positivo = distância),
 * centrado em (x, y) e com tamanho (w, h) em metros.
 */
public class Panel {

    public static final int TYPE_GRID_ITEM = 0;
    public static final int TYPE_BUTTON = 1;
    public static final int TYPE_WINDOW = 2;
    public static final int TYPE_LABEL = 3;
    public static final int TYPE_CURSOR = 4;

    public int id;
    public int type;
    public String label = "";

    public float x, y, z = 2.0f;
    public float w = 0.3f, h = 0.3f;

    public int texture;
    /** Bitmap enviado para a GPU no próximo frame (upload feito na thread do GL). */
    public android.graphics.Bitmap bitmap;
    public boolean bitmapDirty;
    public boolean oes;
    public float alpha = 1f;
    public float[] tint = {1f, 1f, 1f, 1f};
    public boolean visible = true;
    public boolean sphere;
    /** -1 = ambos os olhos, 0 = só esquerdo, 1 = só direito (estereoscopia lado a lado). */
    public int onlyEye = -1;
    /** Recorte horizontal da textura: u' = aUV.x * uScale + uOffset. */
    public float uScale = 1f;
    public float uOffset = 0f;
    public Object tag;

    public Panel(int id, int type) {
        this.id = id;
        this.type = type;
    }

    public boolean containsNdc(float ndcX, float ndcY, float tanHalfX, float tanHalfY) {
        if (!visible) {
            return false;
        }
        float halfW = (w * 0.5f) / (tanHalfX * z);
        float halfH = (h * 0.5f) / (tanHalfY * z);
        float cx = x / (tanHalfX * z);
        float cy = y / (tanHalfY * z);
        return ndcX >= cx - halfW && ndcX <= cx + halfW
                && ndcY >= cy - halfH && ndcY <= cy + halfH;
    }
}
