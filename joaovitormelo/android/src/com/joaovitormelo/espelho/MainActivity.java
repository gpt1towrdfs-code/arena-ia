/*
 * joaovitormelo - companion app (Android 10+)
 *
 * Este aplicativo e um companheiro do cliente de PC. Ele:
 *  1) pergunta se o usuario quer espelhar a tela inteira ou um app especifico;
 *  2) permite escolher o modo Qualidade ou Jogo e os parametros (resolucao, bitrate, FPS, latencia);
 *  3) grava essas escolhas em Download/joaovitormelo/config.json, que o cliente de PC le via ADB.
 *
 * Injecao de toques/teclas e captura de tela NAO sao feitas por este app comum:
 * elas dependem do servidor ADB (shell), iniciado pelo cliente de PC.
 */
package com.joaovitormelo.espelho;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.MediaStore;
import android.text.InputType;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.OutputStream;
import java.nio.charset.StandardCharsets;

public class MainActivity extends Activity {

    static final String FILE_NAME = "config.json";
    static final String REL_PATH = "Download/joaovitormelo/";

    private String scope = "full";      // "full" ou "app"
    private String mode = "quality";    // "quality" ou "game"

    private EditText etPackage, etMaxSize, etBitrate, etFps;
    private CheckBox cbLowLatency, cbScreenOff, cbRestoreBrightness;
    private TextView tvStatus, tvMode;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(buildUi());
        askScope();
    }

    // ------------------------------------------------------------------ UI

    private ScrollView buildUi() {
        ScrollView sv = new ScrollView(this);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(20);
        root.setPadding(pad, pad, pad, pad);
        sv.addView(root);

        root.addView(title("joaovitormelo"));
        root.addView(text("Escolha o modo e os parametros. Depois, conecte o cabo USB ao PC e abra o cliente de PC."));

        tvMode = text("");
        root.addView(tvMode);

        LinearLayout presets = new LinearLayout(this);
        presets.setOrientation(LinearLayout.HORIZONTAL);
        Button bQ = button("Modo Qualidade");
        Button bG = button("Modo Jogo");
        bQ.setOnClickListener(v -> applyPreset("quality"));
        bG.setOnClickListener(v -> applyPreset("game"));
        presets.addView(bQ, weight());
        presets.addView(bG, weight());
        root.addView(presets);

        root.addView(label("Resolucao maxima (px, lado maior)"));
        etMaxSize = numberField();
        root.addView(etMaxSize);

        root.addView(label("Bitrate de video (Mbps)"));
        etBitrate = numberField();
        root.addView(etBitrate);

        root.addView(label("Taxa de quadros (FPS)"));
        etFps = numberField();
        root.addView(etFps);

        cbLowLatency = new CheckBox(this);
        cbLowLatency.setText("Latencia minima");
        root.addView(cbLowLatency);

        cbScreenOff = new CheckBox(this);
        cbScreenOff.setText("Apagar a tela do celular durante o espelhamento (carregando pelo cabo)");
        root.addView(cbScreenOff);

        cbRestoreBrightness = new CheckBox(this);
        cbRestoreBrightness.setText("Restaurar o brilho ao encerrar a sessao");
        cbRestoreBrightness.setChecked(true);
        root.addView(cbRestoreBrightness);

        Button bScope = button("Alterar: tela inteira ou app especifico");
        bScope.setOnClickListener(v -> askScope());
        root.addView(bScope);

        Button bSave = button("Salvar configuracao");
        bSave.setOnClickListener(v -> save());
        root.addView(bSave);

        tvStatus = text("");
        tvStatus.setTextColor(Color.DKGRAY);
        root.addView(tvStatus);

        applyPreset("quality");
        return sv;
    }

    private void applyPreset(String m) {
        mode = m;
        if ("game".equals(m)) {
            etMaxSize.setText("1280");
            etBitrate.setText("8");
            etFps.setText("120");
            cbLowLatency.setChecked(true);
            tvMode.setText("Modo atual: JOGO (fluidez e baixa latencia)");
        } else {
            etMaxSize.setText("2560");
            etBitrate.setText("16");
            etFps.setText("60");
            cbLowLatency.setChecked(false);
            tvMode.setText("Modo atual: QUALIDADE (fidelidade visual)");
        }
        updateScopeText();
    }

    private void updateScopeText() {
        String s = "full".equals(scope)
                ? "Espelhamento: TELA INTEIRA"
                : "Espelhamento: APP ESPECIFICO (" + (etPackage == null ? "" : etPackage.getText()) + ")";
        if (tvStatus != null) tvStatus.setText(s);
    }

    // ------------------------------------------------------------ Escopo

    private void askScope() {
        new AlertDialog.Builder(this)
                .setTitle("Espelhar o que?")
                .setMessage("Voce quer espelhar um jogo/aplicativo especifico ou a tela inteira?")
                .setPositiveButton("App especifico", (d, w) -> askPackage())
                .setNegativeButton("Tela inteira", (d, w) -> {
                    scope = "full";
                    updateScopeText();
                })
                .setCancelable(false)
                .show();
    }

    private void askPackage() {
        EditText input = new EditText(this);
        input.setHint("ex.: com.exemplo.jogo");
        input.setInputType(InputType.TYPE_CLASS_TEXT);
        if (etPackage != null) input.setText(etPackage.getText());
        new AlertDialog.Builder(this)
                .setTitle("Pacote do aplicativo")
                .setMessage("Informe o nome do pacote (ex.: com.exemplo.jogo).")
                .setView(input)
                .setPositiveButton("OK", (d, w) -> {
                    String p = input.getText().toString().trim();
                    if (!p.matches("[A-Za-z][A-Za-z0-9_]*(\\.[A-Za-z][A-Za-z0-9_]*)+")) {
                        Toast.makeText(this, "Pacote invalido. Usando tela inteira.", Toast.LENGTH_LONG).show();
                        scope = "full";
                    } else {
                        scope = "app";
                        if (etPackage == null) etPackage = new EditText(this);
                        etPackage.setText(p);
                    }
                    updateScopeText();
                })
                .setNegativeButton("Cancelar", (d, w) -> {
                    scope = "full";
                    updateScopeText();
                })
                .setCancelable(false)
                .show();
    }

    // ------------------------------------------------------------ Salvar

    private void save() {
        int maxSize, bitrate, fps;
        try {
            maxSize = Integer.parseInt(etMaxSize.getText().toString().trim());
            bitrate = Integer.parseInt(etBitrate.getText().toString().trim());
            fps = Integer.parseInt(etFps.getText().toString().trim());
        } catch (NumberFormatException e) {
            Toast.makeText(this, "Preencha resolucao, bitrate e FPS com numeros.", Toast.LENGTH_LONG).show();
            return;
        }
        if (maxSize < 480 || maxSize > 4096 || bitrate < 1 || bitrate > 50 || fps < 15 || fps > 240) {
            Toast.makeText(this, "Valores fora do limite (res 480-4096, bitrate 1-50, FPS 15-240).", Toast.LENGTH_LONG).show();
            return;
        }
        if ("app".equals(scope) && (etPackage == null || etPackage.getText().toString().trim().isEmpty())) {
            Toast.makeText(this, "Informe o pacote do app.", Toast.LENGTH_LONG).show();
            return;
        }
        try {
            JSONObject o = new JSONObject();
            o.put("format", 1);
            o.put("scope", scope);
            o.put("package", "app".equals(scope) ? etPackage.getText().toString().trim() : "");
            o.put("mode", mode);
            o.put("max_size", maxSize);
            o.put("bitrate_mbps", bitrate);
            o.put("max_fps", fps);
            o.put("low_latency", cbLowLatency.isChecked());
            o.put("screen_off", cbScreenOff.isChecked());
            o.put("restore_brightness", cbRestoreBrightness.isChecked());
            writeConfig(o.toString(2).getBytes(StandardCharsets.UTF_8));
            tvStatus.setText("Configuracao salva em " + REL_PATH + FILE_NAME);
            tvStatus.setTextColor(Color.rgb(0, 110, 0));
        } catch (Exception e) {
            tvStatus.setText("Erro ao salvar: " + e.getMessage());
            tvStatus.setTextColor(Color.RED);
        }
    }

    /** Grava o arquivo em Download/joaovitormelo/ usando MediaStore (funciona no Android 10+ sem permissao extra). */
    private void writeConfig(byte[] data) throws Exception {
        ContentResolver cr = getContentResolver();
        Uri collection = MediaStore.Downloads.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY);

        // Remove a versao anterior criada por este app (apps so podem apagar arquivos proprios).
        cr.delete(collection,
                MediaStore.MediaColumns.DISPLAY_NAME + "=? AND " + MediaStore.MediaColumns.RELATIVE_PATH + "=?",
                new String[]{FILE_NAME, REL_PATH});

        ContentValues v = new ContentValues();
        v.put(MediaStore.MediaColumns.DISPLAY_NAME, FILE_NAME);
        v.put(MediaStore.MediaColumns.MIME_TYPE, "application/json");
        v.put(MediaStore.MediaColumns.RELATIVE_PATH, REL_PATH);
        Uri uri = cr.insert(collection, v);
        if (uri == null) throw new IllegalStateException("MediaStore recusou o arquivo");
        try (OutputStream os = cr.openOutputStream(uri)) {
            if (os == null) throw new IllegalStateException("Sem acesso de escrita");
            os.write(data);
        }
    }

    // ------------------------------------------------------- helpers de UI

    private int dp(int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics());
    }

    private TextView title(String s) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 26);
        t.setGravity(Gravity.START);
        t.setPadding(0, 0, 0, dp(8));
        return t;
    }

    private TextView text(String s) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        t.setPadding(0, dp(6), 0, dp(6));
        return t;
    }

    private TextView label(String s) {
        TextView t = text(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        t.setTextColor(Color.DKGRAY);
        return t;
    }

    private Button button(String s) {
        Button b = new Button(this);
        b.setText(s);
        b.setAllCaps(false);
        return b;
    }

    private EditText numberField() {
        EditText e = new EditText(this);
        e.setInputType(InputType.TYPE_CLASS_NUMBER);
        return e;
    }

    private LinearLayout.LayoutParams weight() {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        lp.setMargins(dp(2), dp(4), dp(2), dp(4));
        return lp;
    }
}
