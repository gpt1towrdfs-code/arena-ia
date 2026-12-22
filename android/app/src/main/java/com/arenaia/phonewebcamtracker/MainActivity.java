package com.arenaia.phonewebcamtracker;

import android.os.Bundle;
import android.widget.TabHost;

import androidx.appcompat.app.AppCompatActivity;

/**
 * Main activity with two tabs: "Câmera" and "Configurações".
 */
public class MainActivity extends AppCompatActivity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        TabHost tabHost = findViewById(android.R.id.tabhost);
        tabHost.setup();

        tabHost.addTab(tabHost.newTabSpec("camera")
                .setIndicator(getString(R.string.tab_camera))
                .setContent(R.id.tab_camera));
        tabHost.addTab(tabHost.newTabSpec("config")
                .setIndicator(getString(R.string.tab_config))
                .setContent(R.id.tab_config));

        if (savedInstanceState == null) {
            getSupportFragmentManager().beginTransaction()
                    .replace(R.id.tab_camera, new CameraFragment())
                    .commit();
            getSupportFragmentManager().beginTransaction()
                    .replace(R.id.tab_config, new ConfigFragment())
                    .commit();
        }
    }
}
