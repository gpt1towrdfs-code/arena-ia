package com.audiobridge.client;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.Locale;

/** Tela do AudioBridge: mesmos estados, cores e textos do APK 1.0. */
public class MainActivity extends Activity implements AudioService.UiCallback {

    private static final int COLOR_GRAY = 0xFF9E9E9E;
    private static final int COLOR_AMBER = 0xFFFFA000;
    private static final int COLOR_GREEN = 0xFF4CAF50;
    private static final int COLOR_RED = 0xFFF44336;
    private static final long TICK_MS = 2000;

    private View indicator;
    private TextView statusText;
    private TextView infoText;
    private Button btnConnect;
    private Button btnDisconnect;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private long lastBytes = 0;
    private int shownState = AudioReceiver.STATE_STOPPED;

    private final Runnable ticker = new Runnable() {
        @Override
        public void run() {
            if (AudioService.isActive()) {
                long total = AudioService.getBytesReceived();
                long delta = total - lastBytes;
                lastBytes = total;
                double kbps = delta * 8 / 1000.0 / (TICK_MS / 1000.0);
                infoText.setText(String.format(Locale.US, "Recebido: %d KB  |  %.0f kbps",
                        total / 1024, kbps));
                handler.postDelayed(this, TICK_MS);
            }
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        buildUi();
    }

    private void buildUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER_HORIZONTAL);
        root.setBackgroundColor(0xFFFAFAFA);
        int pad = dp(24);
        root.setPadding(pad, dp(32), pad, pad);

        indicator = new View(this);
        indicator.setBackground(circle(COLOR_GRAY));
        root.addView(indicator, new LinearLayout.LayoutParams(dp(40), dp(40)));

        statusText = new TextView(this);
        statusText.setText("Desconectado");
        statusText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        statusText.setTextColor(0xFF212121);
        statusText.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(12);
        root.addView(statusText, lp);

        infoText = new TextView(this);
        infoText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        infoText.setTextColor(0xFF616161);
        infoText.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams ilp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        ilp.topMargin = dp(8);
        ilp.bottomMargin = dp(32);
        root.addView(infoText, ilp);

        btnConnect = new Button(this);
        btnConnect.setText("Conectar");
        btnConnect.setOnClickListener(v -> connect());
        root.addView(btnConnect, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        btnDisconnect = new Button(this);
        btnDisconnect.setText("Desconectar");
        btnDisconnect.setOnClickListener(v -> disconnect());
        LinearLayout.LayoutParams dlp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        dlp.topMargin = dp(12);
        root.addView(btnDisconnect, dlp);

        setContentView(root);
        applyState(AudioService.getState(), AudioService.getMessage());
    }

    @Override
    protected void onResume() {
        super.onResume();
        AudioService.setUiCallback(this);
        applyState(AudioService.getState(), AudioService.getMessage());
        handler.removeCallbacks(ticker);
        if (AudioService.isActive()) {
            lastBytes = AudioService.getBytesReceived();
            handler.postDelayed(ticker, TICK_MS);
        }
    }

    @Override
    protected void onPause() {
        AudioService.setUiCallback(null);
        handler.removeCallbacks(ticker);
        super.onPause();
    }

    private void connect() {
        if (AudioService.isActive()) return;
        lastBytes = 0;
        applyState(AudioReceiver.STATE_WAITING, "Iniciando...");
        Intent i = new Intent(this, AudioService.class).setAction(AudioService.ACTION_START);
        startService(i);
        handler.postDelayed(ticker, TICK_MS);
    }

    private void disconnect() {
        Intent i = new Intent(this, AudioService.class).setAction(AudioService.ACTION_STOP);
        startService(i);
    }

    @Override
    public void onServiceState(int state, String message) {
        runOnUiThread(() -> applyState(state, message));
    }

    private void applyState(int state, String message) {
        shownState = state;
        if (statusText == null) return;
        statusText.setText(message);
        switch (state) {
            case AudioReceiver.STATE_WAITING:
                updateIndicator(COLOR_AMBER);
                setButtons(true);
                break;
            case AudioReceiver.STATE_PLAYING:
                updateIndicator(COLOR_GREEN);
                setButtons(true);
                break;
            case AudioReceiver.STATE_ERROR:
                updateIndicator(COLOR_RED);
                setButtons(false);   // permite tentar de novo
                break;
            default:
                updateIndicator(COLOR_GRAY);
                infoText.setText("");
                setButtons(false);
                handler.removeCallbacks(ticker);
                break;
        }
    }

    private void setButtons(boolean connected) {
        btnConnect.setEnabled(!connected);
        btnDisconnect.setEnabled(connected);
    }

    private void updateIndicator(int color) {
        indicator.setBackground(circle(color));
    }

    private GradientDrawable circle(int color) {
        GradientDrawable d = new GradientDrawable();
        d.setShape(GradientDrawable.OVAL);
        d.setColor(color);
        return d;
    }

    private int dp(int value) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value,
                getResources().getDisplayMetrics());
    }
}
