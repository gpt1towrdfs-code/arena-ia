package com.arenaia.phonewebcamtracker;

import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.SeekBar;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.ArrayAdapter;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;

import com.arenaia.phonewebcamtracker.config.ConfigStore;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * Settings tab: tracking mode (hands / face / both) with individual toggles,
 * stream parameters and the gesture -> action mapping.
 */
public class ConfigFragment extends Fragment {

    private ConfigStore config;
    private RadioGroup rgMode;
    private RadioButton rbHands;
    private RadioButton rbFace;
    private RadioButton rbBoth;
    private CheckBox cbHands;
    private CheckBox cbFace;
    private Spinner spResolution;
    private Spinner spFps;
    private SeekBar sbQuality;
    private EditText etPort;
    private LinearLayout gestureRows;
    private Button btnSave;
    private TextView tvSaved;

    private static final String[] RESOLUTIONS = {"320x240", "480x360", "640x480", "800x600", "1280x720"};
    private static final String[] FPS_OPTIONS = {"15", "20", "24", "30"};

    @Nullable
    @Override
    public View onCreateView(@NonNull LayoutInflater inflater, @Nullable ViewGroup container,
                             @Nullable Bundle savedInstanceState) {
        return inflater.inflate(R.layout.fragment_config, container, false);
    }

    @Override
    public void onViewCreated(@NonNull View view, @Nullable Bundle savedInstanceState) {
        super.onViewCreated(view, savedInstanceState);
        config = new ConfigStore(requireContext());

        rgMode = view.findViewById(R.id.rgMode);
        rbHands = view.findViewById(R.id.rbHands);
        rbFace = view.findViewById(R.id.rbFace);
        rbBoth = view.findViewById(R.id.rbBoth);
        cbHands = view.findViewById(R.id.cbHands);
        cbFace = view.findViewById(R.id.cbFace);
        spResolution = view.findViewById(R.id.spResolution);
        spFps = view.findViewById(R.id.spFps);
        sbQuality = view.findViewById(R.id.sbQuality);
        etPort = view.findViewById(R.id.etPort);
        gestureRows = view.findViewById(R.id.gestureRows);
        btnSave = view.findViewById(R.id.btnSave);
        tvSaved = view.findViewById(R.id.tvSaved);

        ArrayAdapter<String> resAdapter = new ArrayAdapter<>(requireContext(),
                android.R.layout.simple_spinner_dropdown_item, RESOLUTIONS);
        spResolution.setAdapter(resAdapter);
        ArrayAdapter<String> fpsAdapter = new ArrayAdapter<>(requireContext(),
                android.R.layout.simple_spinner_dropdown_item, FPS_OPTIONS);
        spFps.setAdapter(fpsAdapter);

        loadConfig();

        cbHands.setOnCheckedChangeListener((button, isChecked) -> syncModeFromCheckboxes());
        cbFace.setOnCheckedChangeListener((button, isChecked) -> syncModeFromCheckboxes());

        btnSave.setOnClickListener(v -> saveConfig());
    }

    private void loadConfig() {
        String mode = config.getTrackingMode();
        cbHands.setChecked(config.isHandsEnabled());
        cbFace.setChecked(config.isFaceEnabled());
        syncRadiosFromMode(mode);

        int[] res = config.getResolution();
        String resStr = res[0] + "x" + res[1];
        for (int i = 0; i < RESOLUTIONS.length; i++) {
            if (RESOLUTIONS[i].equals(resStr)) {
                spResolution.setSelection(i);
                break;
            }
        }
        int fps = config.getFps();
        for (int i = 0; i < FPS_OPTIONS.length; i++) {
            if (Integer.parseInt(FPS_OPTIONS[i]) == fps) {
                spFps.setSelection(i);
                break;
            }
        }
        sbQuality.setProgress(config.getJpegQuality());
        etPort.setText(String.valueOf(config.getPort()));

        buildGestureRows();
    }

    private void syncRadiosFromMode(String mode) {
        if (ConfigStore.MODE_HANDS.equals(mode)) {
            rgMode.check(rbHands.getId());
        } else if (ConfigStore.MODE_FACE.equals(mode)) {
            rgMode.check(rbFace.getId());
        } else {
            rgMode.check(rbBoth.getId());
        }
    }

    private void syncModeFromCheckboxes() {
        boolean h = cbHands.isChecked();
        boolean f = cbFace.isChecked();
        if (h && f) {
            rgMode.check(rbBoth.getId());
        } else if (h) {
            rgMode.check(rbHands.getId());
        } else if (f) {
            rgMode.check(rbFace.getId());
        } else {
            rgMode.check(rbHands.getId());
            cbHands.setChecked(true);
        }
    }

    private void buildGestureRows() {
        gestureRows.removeAllViews();
        Map<String, String> map = config.getGestureMap();
        List<String> gestures = new ArrayList<>(ConfigStore.HAND_GESTURES);
        gestures.addAll(ConfigStore.FACE_GESTURES);

        String[] actionLabels = getResources().getStringArray(R.array.action_labels);
        ArrayAdapter<String> actionAdapter = new ArrayAdapter<>(requireContext(),
                android.R.layout.simple_spinner_dropdown_item, actionLabels);

        for (String gesture : gestures) {
            LinearLayout row = new LinearLayout(requireContext());
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setLayoutParams(new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

            TextView label = new TextView(requireContext());
            label.setText(gesture);
            label.setTextSize(14f);
            label.setPadding(0, 0, 8, 0);
            label.setLayoutParams(new LinearLayout.LayoutParams(0,
                    LinearLayout.LayoutParams.WRAP_CONTENT, 1f));

            Spinner spinner = new Spinner(requireContext());
            spinner.setAdapter(actionAdapter);
            spinner.setLayoutParams(new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT));
            int idx = ConfigStore.ACTIONS.indexOf(map.get(gesture));
            if (idx < 0) {
                idx = ConfigStore.ACTIONS.indexOf("none");
            }
            spinner.setSelection(idx);
            spinner.setTag(gesture);

            row.addView(label);
            row.addView(spinner);
            gestureRows.addView(row);
        }
    }

    private void saveConfig() {
        // Tracking mode
        int checked = rgMode.getCheckedRadioButtonId();
        String mode;
        if (checked == rbHands.getId()) {
            mode = ConfigStore.MODE_HANDS;
        } else if (checked == rbFace.getId()) {
            mode = ConfigStore.MODE_FACE;
        } else {
            mode = ConfigStore.MODE_BOTH;
        }
        config.setTrackingMode(mode);
        config.setHandsEnabled(cbHands.isChecked());
        config.setFaceEnabled(cbFace.isChecked());

        // Stream
        String[] res = spResolution.getSelectedItem().toString().split("x");
        config.setResolution(Integer.parseInt(res[0]), Integer.parseInt(res[1]));
        config.setFps(Integer.parseInt(spFps.getSelectedItem().toString()));
        config.setJpegQuality(sbQuality.getProgress());
        try {
            config.setPort(Integer.parseInt(etPort.getText().toString().trim()));
        } catch (Exception ignored) {
        }

        // Gesture map
        Map<String, String> map = config.getGestureMap();
        for (int i = 0; i < gestureRows.getChildCount(); i++) {
            LinearLayout row = (LinearLayout) gestureRows.getChildAt(i);
            Spinner spinner = (Spinner) row.getChildAt(1);
            String gesture = (String) spinner.getTag();
            String action = ConfigStore.ACTIONS.get(spinner.getSelectedItemPosition());
            map.put(gesture, action);
        }
        config.setGestureMap(map);

        tvSaved.setText(R.string.config_saved);
    }
}
