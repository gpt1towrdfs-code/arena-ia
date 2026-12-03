package com.vrmobilebridge.vr;

import android.opengl.GLES11Ext;
import android.opengl.GLES20;
import android.opengl.GLSurfaceView;
import android.opengl.Matrix;

import com.vrmobilebridge.gl.GlUtil;

import java.nio.FloatBuffer;
import java.util.List;

import javax.microedition.khronos.egl.EGLConfig;
import javax.microedition.khronos.opengles.GL10;

/**
 * Renderiza a cena em estéreo (olho esquerdo/direito) para um framebuffer e depois
 * aplica distorção de lente ao desenhar na tela — o que faz a imagem "bater" em
 * óculos VR de papelão/plástico simples.
 */
public class SceneRenderer implements GLSurfaceView.Renderer {

    private static final float FOV_Y = 90f;      // graus
    private static final float IPD = 0.063f;     // distância entre olhos (m)
    private static final float Z_NEAR = 0.05f;
    private static final float Z_FAR = 60f;

    // ---- shaders -------------------------------------------------------
    private static final String QUAD_VS =
            "uniform mat4 uMVP;\n" +
            "uniform float uUScale;\n" +
            "uniform float uUOffset;\n" +
            "attribute vec2 aPos;\n" +
            "attribute vec2 aUV;\n" +
            "varying vec2 vUV;\n" +
            "void main(){ vUV = vec2(aUV.x * uUScale + uUOffset, aUV.y);\n" +
            "  gl_Position = uMVP * vec4(aPos, 0.0, 1.0); }";

    private static final String QUAD_FS =
            "precision mediump float;\n" +
            "uniform sampler2D uTex;\n" +
            "uniform float uAlpha;\n" +
            "uniform vec4 uTint;\n" +
            "uniform float uUseTex;\n" +
            "varying vec2 vUV;\n" +
            "void main(){\n" +
            "  vec4 c = uTint;\n" +
            "  if (uUseTex > 0.5) { c = texture2D(uTex, vUV) * uTint; }\n" +
            "  gl_FragColor = vec4(c.rgb, c.a * uAlpha);\n" +
            "}";

    private static final String OES_FS =
            "#extension GL_OES_EGL_image_external : require\n" +
            "precision mediump float;\n" +
            "uniform samplerExternalOES uTex;\n" +
            "uniform float uAlpha;\n" +
            "uniform vec4 uTint;\n" +
            "varying vec2 vUV;\n" +
            "void main(){ gl_FragColor = texture2D(uTex, vUV) * uTint * uAlpha; }";

    private static final String SPHERE_VS =
            "uniform mat4 uMVP;\n" +
            "uniform float uUScale;\n" +
            "uniform float uUOffset;\n" +
            "attribute vec3 aPos;\n" +
            "attribute vec2 aUV;\n" +
            "varying vec2 vUV;\n" +
            "void main(){ vUV = vec2(aUV.x * uUScale + uUOffset, aUV.y);\n" +
            "  gl_Position = uMVP * vec4(aPos, 1.0); }";

    private static final String SPHERE_FS_OES =
            "#extension GL_OES_EGL_image_external : require\n" +
            "precision mediump float;\n" +
            "uniform samplerExternalOES uTex;\n" +
            "uniform float uAlpha;\n" +
            "varying vec2 vUV;\n" +
            "void main(){ gl_FragColor = texture2D(uTex, vUV) * uAlpha; }";

    private static final String SPHERE_FS =
            "precision mediump float;\n" +
            "uniform sampler2D uTex;\n" +
            "uniform float uAlpha;\n" +
            "varying vec2 vUV;\n" +
            "void main(){ gl_FragColor = texture2D(uTex, vUV) * uAlpha; }";

    private static final String DIST_VS =
            "attribute vec2 aPos;\n" +
            "varying vec2 vUV;\n" +
            "void main(){ vUV = aPos * 0.5 + 0.5; gl_Position = vec4(aPos, 0.0, 1.0); }";

    private static final String DIST_FS =
            "precision mediump float;\n" +
            "uniform sampler2D uTex;\n" +
            "uniform float uK;\n" +
            "uniform float uXOff;\n" +
            "uniform vec2 uCenter;\n" +
            "uniform float uScale;\n" +
            "varying vec2 vUV;\n" +
            "void main(){\n" +
            "  vec2 c = (vUV - uCenter) / uScale;\n" +
            "  float r2 = dot(c, c);\n" +
            "  vec2 d = c * (1.0 + uK * r2);\n" +
            "  vec2 uv = d * uScale + uCenter;\n" +
            "  if (uv.x < 0.0 || uv.x > 1.0 || uv.y < 0.0 || uv.y > 1.0) {\n" +
            "    gl_FragColor = vec4(0.0, 0.0, 0.0, 1.0);\n" +
            "  } else {\n" +
            "    gl_FragColor = texture2D(uTex, vec2(uXOff + uv.x * 0.5, uv.y));\n" +
            "  }\n" +
            "}";

    // ---- estado --------------------------------------------------------
    private final List<Panel> panels = new java.util.concurrent.CopyOnWriteArrayList<>();
    // cache de locations: consultar o driver a cada frame custa caro em GPU fraca
    private final java.util.Map<String, Integer> locCache = new java.util.HashMap<>();

    private int loc(int prog, String name) {
        String key = prog + ":" + name;
        Integer v = locCache.get(key);
        if (v == null) {
            v = GLES20.glGetUniformLocation(prog, name);
            locCache.put(key, v);
        }
        return v;
    }

    private int attr(int prog, String name) {
        String key = "a" + prog + ":" + name;
        Integer v = locCache.get(key);
        if (v == null) {
            v = GLES20.glGetAttribLocation(prog, name);
            locCache.put(key, v);
        }
        return v;
    }
    private final float[] headRot = new float[16];
    private final float[] proj = new float[16];
    private final float[] view = new float[16];
    private final float[] model = new float[16];
    private final float[] mvp = new float[16];
    private final float[] vp = new float[16];

    private int quadProg, oesProg, sphereProg, sphereOesProg, distProg;
    private int sphereVbo, sphereCount;
    private FloatBuffer quadVerts;
    private GlUtil.Fbo fbo;

    private int screenW = 1, screenH = 1;
    private int eyeW = 1, eyeH = 1;

    public float lensK = 0.22f;   // correção de lente (0 = sem distorção)
    // 1.0 = rastreamento 1:1. Valores menores "amortecem" a cabeça, mas como o fator é
    // aplicado ao eixo de rotação inteiro, ele inclina o mundo em aparelhos deitados
    // (paisagem). Por isso o padrão é 1:1.
    public float uiRotationFactor = 1f;
    public float cursorNdcX = 0f, cursorNdcY = 0f;
    public boolean cursorVisible;
    public int cursorTex;
    public float cursorPinch; // 0..1 animação

    /** Executado no início de cada frame, na thread do GL. */
    public Runnable beforeFrame;

    public SceneRenderer() {
        Matrix.setIdentityM(headRot, 0);
    }

    public List<Panel> panels() {
        return panels;
    }

    public void setHeadRotation(float[] rot) {
        System.arraycopy(rot, 0, headRot, 0, 16);
    }

    public int screenWidth() {
        return screenW;
    }

    public int screenHeight() {
        return screenH;
    }

    public float tanHalfY() {
        return (float) Math.tan(Math.toRadians(FOV_Y) * 0.5);
    }

    public float tanHalfX() {
        return tanHalfY() * ((float) eyeW / (float) eyeH);
    }

    // ------------------------------------------------------------------
    @Override
    public void onSurfaceCreated(GL10 unused, EGLConfig config) {
        quadProg = GlUtil.program(QUAD_VS, QUAD_FS);
        oesProg = GlUtil.program(QUAD_VS, OES_FS);
        sphereProg = GlUtil.program(SPHERE_VS, SPHERE_FS);
        sphereOesProg = GlUtil.program(SPHERE_VS, SPHERE_FS_OES);
        distProg = GlUtil.program(DIST_VS, DIST_FS);

        quadVerts = GlUtil.floats(new float[]{
                // x, y, u, v
                -0.5f, -0.5f, 0f, 1f,
                0.5f, -0.5f, 1f, 1f,
                -0.5f, 0.5f, 0f, 0f,
                0.5f, 0.5f, 1f, 0f
        });
        buildSphere();
        if (cursorTex == 0) {
            cursorTex = GlUtil.textureFromBitmap(CursorBitmap.create(96));
        }
        GLES20.glEnable(GLES20.GL_BLEND);
        GLES20.glBlendFunc(GLES20.GL_SRC_ALPHA, GLES20.GL_ONE_MINUS_SRC_ALPHA);
    }

    private void buildSphere() {
        // esfera UV (equiretangular), vista por dentro
        int stacks = 24, slices = 48;
        int verts = (stacks + 1) * (slices + 1);
        float[] data = new float[verts * 5];
        int i = 0;
        for (int st = 0; st <= stacks; st++) {
            float v = (float) st / stacks;
            float phi = v * (float) Math.PI;
            for (int sl = 0; sl <= slices; sl++) {
                float u = (float) sl / slices;
                float theta = u * (float) (Math.PI * 2);
                float x = (float) (Math.sin(phi) * Math.cos(theta));
                float y = (float) Math.cos(phi);
                float z = (float) (Math.sin(phi) * Math.sin(theta));
                data[i++] = x;
                data[i++] = y;
                data[i++] = z;
                data[i++] = u;
                data[i++] = 1f - v;
            }
        }
        int[] idx = new int[stacks * slices * 6];
        int k = 0;
        for (int st = 0; st < stacks; st++) {
            for (int sl = 0; sl < slices; sl++) {
                int a = st * (slices + 1) + sl;
                int b = a + slices + 1;
                idx[k++] = a;
                idx[k++] = b;
                idx[k++] = a + 1;
                idx[k++] = a + 1;
                idx[k++] = b;
                idx[k++] = b + 1;
            }
        }
        int[] vbo = new int[1];
        GLES20.glGenBuffers(1, vbo, 0);
        sphereVbo = vbo[0];
        GLES20.glBindBuffer(GLES20.GL_ARRAY_BUFFER, sphereVbo);
        java.nio.FloatBuffer fb = GlUtil.floats(data);
        GLES20.glBufferData(GLES20.GL_ARRAY_BUFFER, data.length * 4, fb, GLES20.GL_STATIC_DRAW);

        int[] ibo = new int[1];
        GLES20.glGenBuffers(1, ibo, 0);
        java.nio.IntBuffer ib = java.nio.ByteBuffer
                .allocateDirect(idx.length * 4).order(java.nio.ByteOrder.nativeOrder()).asIntBuffer();
        ib.put(idx).position(0);
        GLES20.glBindBuffer(GLES20.GL_ELEMENT_ARRAY_BUFFER, ibo[0]);
        GLES20.glBufferData(GLES20.GL_ELEMENT_ARRAY_BUFFER, idx.length * 4, ib, GLES20.GL_STATIC_DRAW);
        sphereCount = idx.length;
        this.sphereIbo = ibo[0];
        GLES20.glBindBuffer(GLES20.GL_ARRAY_BUFFER, 0);
    }

    private int sphereIbo;

    @Override
    public void onSurfaceChanged(GL10 unused, int width, int height) {
        screenW = Math.max(2, width);
        screenH = Math.max(2, height);
        eyeW = Math.max(1, screenW / 2);
        eyeH = screenH;
        if (fbo != null) {
            fbo.release();
        }
        fbo = GlUtil.Fbo.create(eyeW * 2, eyeH);
    }

    @Override
    public void onDrawFrame(GL10 unused) {
        if (fbo == null) {
            return;
        }
        if (beforeFrame != null) {
            beforeFrame.run();
        }
        uploadPendingTextures();
        // 1) desenha cada olho em metade do framebuffer
        GLES20.glBindFramebuffer(GLES20.GL_FRAMEBUFFER, fbo.fbo);
        GLES20.glClearColor(0.03f, 0.04f, 0.06f, 1f);
        GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT | GLES20.GL_DEPTH_BUFFER_BIT);
        GLES20.glEnable(GLES20.GL_DEPTH_TEST);

        Matrix.perspectiveM(proj, 0, FOV_Y, (float) eyeW / (float) eyeH, Z_NEAR, Z_FAR);

        for (int eye = 0; eye < 2; eye++) {
            GLES20.glViewport(eye * eyeW, 0, eyeW, eyeH);
            float eyeX = (eye == 0 ? -0.5f : 0.5f) * IPD;
            buildView(eyeX);
            drawScene(eye);
        }

        // 2) passe final: correção de lente para a tela
        GLES20.glBindFramebuffer(GLES20.GL_FRAMEBUFFER, 0);
        GLES20.glDisable(GLES20.GL_DEPTH_TEST);
        GLES20.glClearColor(0f, 0f, 0f, 1f);
        GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT);

        GLES20.glUseProgram(distProg);
        GLES20.glActiveTexture(GLES20.GL_TEXTURE0);
        GLES20.glBindTexture(GLES20.GL_TEXTURE_2D, fbo.tex);
        GLES20.glUniform1i(loc(distProg, "uTex"), 0);
        GLES20.glUniform1f(loc(distProg, "uK"), lensK);
        GLES20.glUniform2f(loc(distProg, "uCenter"), 0.5f, 0.5f);
        GLES20.glUniform1f(loc(distProg, "uScale"), 1.0f);

        int aPos = attr(distProg, "aPos");
        GLES20.glEnableVertexAttribArray(aPos);
        GLES20.glVertexAttribPointer(aPos, 2, GLES20.GL_FLOAT, false, 16, quadVerts);

        int halfW = screenW / 2;
        for (int eye = 0; eye < 2; eye++) {
            GLES20.glViewport(eye * halfW, 0, halfW, screenH);
            GLES20.glUniform1f(loc(distProg, "uXOff"), eye == 0 ? 0f : 0.5f);
            GLES20.glDrawArrays(GLES20.GL_TRIANGLE_STRIP, 0, 4);
        }
        GLES20.glDisableVertexAttribArray(aPos);
    }

    private void buildView(float eyeX) {
        // rotação suavizada para a UI (evita enjoo) + translação do olho
        float[] rot = new float[16];
        lerpRotation(headRot, uiRotationFactor, rot);
        float[] inv = new float[16];
        Matrix.transposeM(inv, 0, rot, 0);
        Matrix.setIdentityM(view, 0);
        Matrix.multiplyMM(view, 0, inv, 0, view, 0);
        Matrix.translateM(view, 0, -eyeX, 0f, 0f);
    }

    /** Interpola matrizes de rotação em eixo-ângulo, para suavizar o rastreamento. */
    private void lerpRotation(float[] src, float factor, float[] out) {
        float angle = (float) Math.acos(Math.max(-1, Math.min(1, (src[0] + src[5] + src[10] - 1f) * 0.5f)));
        if (angle < 0.0001f) {
            System.arraycopy(src, 0, out, 0, 16);
            return;
        }
        float s = (float) Math.sin(angle);
        float ax = (src[6] - src[9]) / (2 * s);
        float ay = (src[8] - src[2]) / (2 * s);
        float az = (src[1] - src[4]) / (2 * s);
        float a2 = angle * factor;
        Matrix.setIdentityM(out, 0);
        Matrix.rotateM(out, 0, (float) Math.toDegrees(a2), ax, ay, az);
    }

    private void drawScene(int eye) {
        GLES20.glUseProgram(quadProg);
        String[] uq = {"uMVP", "uTex", "uAlpha", "uTint", "uUseTex"};
        int[] luq = new int[uq.length];
        for (int i = 0; i < uq.length; i++) {
            luq[i] = GLES20.glGetUniformLocation(quadProg, uq[i]);
        }
        int qaPos = attr(quadProg, "aPos");
        int qaUV = attr(quadProg, "aUV");

        int[] luo = new int[]{loc(oesProg, "uMVP"),
                loc(oesProg, "uAlpha"),
                loc(oesProg, "uTint")};
        int oaPos = attr(oesProg, "aPos");
        int oaUV = attr(oesProg, "aUV");

        for (Panel p : panels) {
            if (!p.visible || (p.onlyEye != -1 && p.onlyEye != eye)) {
                continue;
            }
            Matrix.setIdentityM(model, 0);
            if (p.sphere) {
                if (p.texture != 0) {
                    drawSphere(p, eye);
                }
                continue;
            }
            Matrix.translateM(model, 0, p.x, p.y, -p.z);
            Matrix.scaleM(model, 0, p.w, p.h, 1f);
            Matrix.multiplyMM(vp, 0, view, 0, model, 0);
            Matrix.multiplyMM(mvp, 0, proj, 0, vp, 0);

            if (p.oes) {
                GLES20.glUseProgram(oesProg);
                GLES20.glUniformMatrix4fv(loc(oesProg, "uMVP"), 1, false, mvp, 0);
                GLES20.glUniform1f(loc(oesProg, "uAlpha"), p.alpha);
                GLES20.glUniform4fv(loc(oesProg, "uTint"), 1, p.tint, 0);
                GLES20.glUniform1f(loc(oesProg, "uUScale"), p.uScale);
                GLES20.glUniform1f(loc(oesProg, "uUOffset"), p.uOffset);
                GLES20.glActiveTexture(GLES20.GL_TEXTURE0);
                GLES20.glBindTexture(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, p.texture);
                GLES20.glUniform1i(loc(oesProg, "uTex"), 0);
                bindQuadOes(oaPos, oaUV);
            } else {
                GLES20.glUseProgram(quadProg);
                GLES20.glUniformMatrix4fv(loc(quadProg, "uMVP"), 1, false, mvp, 0);
                GLES20.glUniform1f(loc(quadProg, "uAlpha"), p.alpha);
                GLES20.glUniform4fv(loc(quadProg, "uTint"), 1, p.tint, 0);
                GLES20.glUniform1f(loc(quadProg, "uUseTex"), p.texture != 0 ? 1f : 0f);
                GLES20.glUniform1f(loc(quadProg, "uUScale"), p.uScale);
                GLES20.glUniform1f(loc(quadProg, "uUOffset"), p.uOffset);
                GLES20.glActiveTexture(GLES20.GL_TEXTURE0);
                GLES20.glBindTexture(GLES20.GL_TEXTURE_2D, p.texture);
                GLES20.glUniform1i(loc(quadProg, "uTex"), 0);
                bindQuad(qaPos, qaUV);
            }
            GLES20.glDrawArrays(GLES20.GL_TRIANGLE_STRIP, 0, 4);
        }

        if (cursorVisible) {
            drawCursor();
        }
    }

    /** Envia para a GPU qualquer bitmap marcado como sujo (ícones, vídeo, frames do PC). */
    private void uploadPendingTextures() {
        for (Panel p : panels) {
            if (p.bitmap != null && p.bitmapDirty) {
                if (p.texture == 0) {
                    p.texture = GlUtil.textureFromBitmap(p.bitmap);
                } else {
                    GLES20.glBindTexture(GLES20.GL_TEXTURE_2D, p.texture);
                    android.opengl.GLUtils.texImage2D(GLES20.GL_TEXTURE_2D, 0, p.bitmap, 0);
                    GLES20.glBindTexture(GLES20.GL_TEXTURE_2D, 0);
                }
                p.bitmapDirty = false;
                p.bitmap = null;
            }
        }
    }

    private void bindQuad(int aPos, int aUV) {
        quadVerts.position(0);
        GLES20.glEnableVertexAttribArray(aPos);
        GLES20.glVertexAttribPointer(aPos, 2, GLES20.GL_FLOAT, false, 16, quadVerts);
        quadVerts.position(2);
        GLES20.glEnableVertexAttribArray(aUV);
        GLES20.glVertexAttribPointer(aUV, 2, GLES20.GL_FLOAT, false, 16, quadVerts);
    }

    private void bindQuadOes(int aPos, int aUV) {
        bindQuad(aPos, aUV);
    }

    private void drawSphere(Panel p, int eye) {
        float[] rot = new float[16];
        System.arraycopy(headRot, 0, rot, 0, 16);
        float[] inv = new float[16];
        Matrix.transposeM(inv, 0, rot, 0);
        float[] eyeView = new float[16];
        Matrix.setIdentityM(eyeView, 0);
        Matrix.multiplyMM(eyeView, 0, inv, 0, eyeView, 0);
        Matrix.scaleM(eyeView, 0, 8f, 8f, 8f);
        Matrix.multiplyMM(vp, 0, eyeView, 0, model, 0);
        Matrix.multiplyMM(mvp, 0, proj, 0, vp, 0);

        int prog = p.oes ? sphereOesProg : sphereProg;
        GLES20.glUseProgram(prog);
        GLES20.glDisable(GLES20.GL_CULL_FACE);
        GLES20.glUniformMatrix4fv(loc(prog, "uMVP"), 1, false, mvp, 0);
        GLES20.glUniform1f(loc(prog, "uAlpha"), p.alpha);
        GLES20.glUniform1f(loc(prog, "uUScale"), p.uScale);
        GLES20.glUniform1f(loc(prog, "uUOffset"), p.uOffset);
        GLES20.glActiveTexture(GLES20.GL_TEXTURE0);
        if (p.oes) {
            GLES20.glBindTexture(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, p.texture);
        } else {
            GLES20.glBindTexture(GLES20.GL_TEXTURE_2D, p.texture);
        }
        GLES20.glUniform1i(loc(prog, "uTex"), 0);

        GLES20.glBindBuffer(GLES20.GL_ARRAY_BUFFER, sphereVbo);
        int aPos = attr(prog, "aPos");
        int aUV = attr(prog, "aUV");
        GLES20.glEnableVertexAttribArray(aPos);
        GLES20.glVertexAttribPointer(aPos, 3, GLES20.GL_FLOAT, false, 20, 0);
        GLES20.glEnableVertexAttribArray(aUV);
        GLES20.glVertexAttribPointer(aUV, 2, GLES20.GL_FLOAT, false, 20, 12);
        GLES20.glBindBuffer(GLES20.GL_ELEMENT_ARRAY_BUFFER, sphereIbo);
        GLES20.glDrawElements(GLES20.GL_TRIANGLES, sphereCount, GLES20.GL_UNSIGNED_INT, 0);
        GLES20.glBindBuffer(GLES20.GL_ARRAY_BUFFER, 0);
        GLES20.glBindBuffer(GLES20.GL_ELEMENT_ARRAY_BUFFER, 0);
    }

    private void drawCursor() {
        float d = 1.4f;
        float th = tanHalfY(), tw = tanHalfX();
        float cx = cursorNdcX * tw * d;
        float cy = cursorNdcY * th * d;
        float size = 0.035f * (1f - 0.25f * cursorPinch);

        Matrix.setIdentityM(model, 0);
        Matrix.translateM(model, 0, cx, cy, -d);
        Matrix.scaleM(model, 0, size, size, 1f);
        Matrix.multiplyMM(vp, 0, view, 0, model, 0);
        Matrix.multiplyMM(mvp, 0, proj, 0, vp, 0);

        GLES20.glUseProgram(quadProg);
        GLES20.glUniformMatrix4fv(loc(quadProg, "uMVP"), 1, false, mvp, 0);
        GLES20.glUniform1f(loc(quadProg, "uAlpha"), 1f);
        GLES20.glUniform4fv(loc(quadProg, "uTint"), 1,
                new float[]{1f, 0.85f, 0.2f, 1f - 0.3f * cursorPinch}, 0);
        GLES20.glUniform1f(loc(quadProg, "uUseTex"), 1f);
        GLES20.glActiveTexture(GLES20.GL_TEXTURE0);
        GLES20.glBindTexture(GLES20.GL_TEXTURE_2D, cursorTex);
        GLES20.glUniform1i(loc(quadProg, "uTex"), 0);
        int aPos = attr(quadProg, "aPos");
        int aUV = attr(quadProg, "aUV");
        bindQuad(aPos, aUV);
        GLES20.glDrawArrays(GLES20.GL_TRIANGLE_STRIP, 0, 4);
    }
}
