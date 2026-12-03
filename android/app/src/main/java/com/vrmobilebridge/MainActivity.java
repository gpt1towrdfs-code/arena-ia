package com.vrmobilebridge;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import com.vrmobilebridge.vr.VRActivity;

/** Tela inicial: escolher o modo e já entrar no ambiente VR. */
public class MainActivity extends Activity {

    private static final int BG = 0xFF0B0F16;
    private static final int CARD = 0xFF141C28;
    private static final int LINE = 0xFF22303F;
    private static final int TXT = 0xFFE8EEF7;
    private static final int DIM = 0xFF8FA3BA;
    private static final int ACC = 0xFF3D8BFF;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);

        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(BG);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(20);
        root.setPadding(pad, dp(28), pad, dp(28));
        scroll.addView(root);

        TextView title = new TextView(this);
        title.setText("VR Mobile Bridge");
        title.setTextColor(TXT);
        title.setTextSize(26);
        title.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        root.addView(title);

        TextView sub = new TextView(this);
        sub.setText("Ambiente VR leve, sem root. Use as mãos no ar ou o toque na tela.");
        sub.setTextColor(DIM);
        sub.setTextSize(13);
        sub.setPadding(0, dp(6), 0, dp(18));
        root.addView(sub);

        root.addView(card("Ambiente VR", "Grade com todos os apps instalados, janelas flutuantes,\n"
                        + "vídeo 180°/360°/estéreo e espelhamento da tela.",
                "Abrir ambiente", v -> startVR(null, null, null)));

        root.addView(card("Vídeo VR", "Escolha um vídeo do celular e assista em tela plana,\n"
                        + "180°, 360° ou estéreo lado a lado.",
                "Escolher vídeo", v -> startVR("video", null, null)));

        // pareamento com o PC
        LinearLayout pair = new LinearLayout(this);
        pair.setOrientation(LinearLayout.VERTICAL);
        pair.setBackgroundColor(CARD);
        pair.setPadding(dp(16), dp(16), dp(16), dp(16));

        TextView t4 = new TextView(this);
        t4.setText("Receptor (PC)");
        t4.setTextColor(TXT);
        t4.setTextSize(16);
        t4.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        pair.addView(t4);

        TextView d4 = new TextView(this);
        d4.setText("Abra o VR Mobile Bridge no Windows, veja o PIN no painel e conecte\npor Wi-Fi (IP) ou por cabo USB. O celular recebe a imagem do PC.");
        d4.setTextColor(DIM);
        d4.setTextSize(12);
        d4.setPadding(0, dp(4), 0, dp(10));
        pair.addView(d4);

        final EditText host = new EditText(this);
        host.setHint("IP do PC (ex: 192.168.0.10)");
        host.setTextColor(TXT);
        host.setHintTextColor(DIM);
        pair.addView(host);

        final EditText pin = new EditText(this);
        pin.setHint("PIN de 4 dígitos");
        pin.setTextColor(TXT);
        pin.setHintTextColor(DIM);
        pin.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
        pair.addView(pin);

        Button connect = new Button(this);
        connect.setText("Conectar por Wi-Fi");
        connect.setAllCaps(false);
        connect.setTextColor(Color.WHITE);
        connect.setBackgroundColor(ACC);
        connect.setOnClickListener(v ->
                startVR("receiver", host.getText().toString().trim(), pin.getText().toString().trim()));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(10);
        pair.addView(connect, lp);

        Button usb = new Button(this);
        usb.setText("Conectar por cabo USB");
        usb.setAllCaps(false);
        usb.setTextColor(Color.WHITE);
        usb.setBackgroundColor(0xFF1F7A4D);
        usb.setOnClickListener(v -> {
            // com "adb reverse" o celular chega no PC por 127.0.0.1 — sem Wi-Fi
            startVR("receiver", "127.0.0.1", pin.getText().toString().trim());
        });
        LinearLayout.LayoutParams lp2 = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp2.topMargin = dp(8);
        pair.addView(usb, lp2);

        TextView usbHint = new TextView(this);
        usbHint.setText("USB: no PC, clique em \"Ativar USB (adb reverse)\" com o cabo plugado\n"
                + "e a depuração USB ligada. O PIN continua sendo o do painel.");
        usbHint.setTextColor(DIM);
        usbHint.setTextSize(11);
        usbHint.setPadding(0, dp(8), 0, 0);
        pair.addView(usbHint);

        LinearLayout.LayoutParams pairLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        pairLp.bottomMargin = dp(12);
        root.addView(pair, pairLp);

        root.addView(card("Espelhar a tela", "Mostra a tela do celular dentro de uma janela no VR\n"
                        + "(precisa autorizar a captura — o Android sempre pede).",
                "Espelhar", v -> startVR("mirror", null, null)));

        TextView foot = new TextView(this);
        foot.setText("\nDicas\n• Gire a cabeça para olhar ao redor (usa o giroscópio).\n"
                + "• Botão MÃOS liga/desliga a câmera de rastreamento.\n"
                + "• Sem as mãos, toque na tela para mover o cursor e abrir apps.\n"
                + "• Em óculos VR de papelão, use o modo vídeo 360° para imersão total.");
        foot.setTextColor(DIM);
        foot.setTextSize(12);
        root.addView(foot);

        setContentView(scroll);
    }

    private View card(String title, String desc, String action, View.OnClickListener onAction) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setBackgroundColor(CARD);
        box.setPadding(dp(16), dp(16), dp(16), dp(16));

        TextView t = new TextView(this);
        t.setText(title);
        t.setTextColor(TXT);
        t.setTextSize(16);
        t.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        box.addView(t);

        TextView d = new TextView(this);
        d.setText(desc);
        d.setTextColor(DIM);
        d.setTextSize(12);
        d.setPadding(0, dp(4), 0, dp(10));
        box.addView(d);

        Button btn = new Button(this);
        btn.setText(action);
        btn.setAllCaps(false);
        btn.setTextColor(Color.WHITE);
        btn.setBackgroundColor(ACC);
        btn.setOnClickListener(onAction);
        btn.setGravity(Gravity.CENTER);
        box.addView(btn);

        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(12);
        box.setLayoutParams(lp);
        return box;
    }

    private void startVR(String start, String host, String pin) {
        Intent i = new Intent(this, VRActivity.class);
        if (start != null) {
            i.putExtra(VRActivity.EXTRA_START, start);
        }
        if (host != null) {
            i.putExtra(VRActivity.EXTRA_HOST, host);
        }
        if (pin != null) {
            i.putExtra(VRActivity.EXTRA_PIN, pin);
        }
        startActivity(i);
    }

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density);
    }
}
