package com.arenaia.phonewebcamtracker.config;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONObject;

import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Persists all application settings in SharedPreferences.
 * The gesture map is stored as a JSON object: {gesture: action}.
 */
public class ConfigStore {

    private static final String PREFS = "pwt_config";

    // Tracking modes
    public static final String MODE_HANDS = "hands";
    public static final String MODE_FACE = "face";
    public static final String MODE_BOTH = "both";

    // Gesture names recognised by the phone
    public static final List<String> HAND_GESTURES = Arrays.asList(
            "ThumbUp", "ThumbDown", "Fist", "OpenPalm", "Point", "V", "OK");
    public static final List<String> FACE_GESTURES = Arrays.asList(
            "FaceDetected", "MouthOpen");

    // Actions understood by the Windows app
    public static final List<String> ACTIONS = Arrays.asList(
            "none", "volume_up", "volume_down", "mute_toggle",
            "play_pause", "cursor_move", "cursor_click");

    public static final Map<String, String> DEFAULT_GESTURES = new HashMap<>();
    static {
        DEFAULT_GESTURES.put("ThumbUp", "volume_up");
        DEFAULT_GESTURES.put("ThumbDown", "volume_down");
        DEFAULT_GESTURES.put("Fist", "play_pause");
        DEFAULT_GESTURES.put("OK", "mute_toggle");
        DEFAULT_GESTURES.put("Point", "cursor_move");
        DEFAULT_GESTURES.put("OpenPalm", "none");
        DEFAULT_GESTURES.put("V", "none");
        DEFAULT_GESTURES.put("FaceDetected", "none");
        DEFAULT_GESTURES.put("MouthOpen", "none");
    }

    private final SharedPreferences prefs;

    public ConfigStore(Context context) {
        prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    public String getTrackingMode() {
        return prefs.getString("tracking_mode", MODE_BOTH);
    }

    public void setTrackingMode(String mode) {
        prefs.edit().putString("tracking_mode", mode).apply();
    }

    public boolean isHandsEnabled() {
        return prefs.getBoolean("hands_enabled", true);
    }

    public void setHandsEnabled(boolean enabled) {
        prefs.edit().putBoolean("hands_enabled", enabled).apply();
    }

    public boolean isFaceEnabled() {
        return prefs.getBoolean("face_enabled", true);
    }

    public void setFaceEnabled(boolean enabled) {
        prefs.edit().putBoolean("face_enabled", enabled).apply();
    }

    public int[] getResolution() {
        String[] parts = prefs.getString("resolution", "640x480").split("x");
        try {
            return new int[]{Integer.parseInt(parts[0]), Integer.parseInt(parts[1])};
        } catch (Exception e) {
            return new int[]{640, 480};
        }
    }

    public void setResolution(int w, int h) {
        prefs.edit().putString("resolution", w + "x" + h).apply();
    }

    public int getFps() {
        return prefs.getInt("fps", 24);
    }

    public void setFps(int fps) {
        prefs.edit().putInt("fps", fps).apply();
    }

    public int getJpegQuality() {
        return prefs.getInt("jpeg_quality", 75);
    }

    public void setJpegQuality(int quality) {
        prefs.edit().putInt("jpeg_quality", quality).apply();
    }

    public int getPort() {
        return prefs.getInt("port", 8765);
    }

    public void setPort(int port) {
        prefs.edit().putInt("port", port).apply();
    }

    public Map<String, String> getGestureMap() {
        Map<String, String> map = new HashMap<>(DEFAULT_GESTURES);
        try {
            String json = prefs.getString("gesture_map", "");
            if (json != null && !json.isEmpty()) {
                JSONObject obj = new JSONObject(json);
                java.util.Iterator<String> it = obj.keys();
                while (it.hasNext()) {
                    String key = it.next();
                    map.put(key, obj.getString(key));
                }
            }
        } catch (Exception ignored) {
        }
        return map;
    }

    public void setGestureMap(Map<String, String> map) {
        JSONObject obj = new JSONObject();
        try {
            for (Map.Entry<String, String> e : map.entrySet()) {
                obj.put(e.getKey(), e.getValue());
            }
        } catch (Exception ignored) {
        }
        prefs.edit().putString("gesture_map", obj.toString()).apply();
    }

    /** Serialise the full config as JSON (sent to the Windows app on connect). */
    public JSONObject toJson() {
        JSONObject obj = new JSONObject();
        try {
            obj.put("trackingMode", getTrackingMode());
            obj.put("hands", isHandsEnabled());
            obj.put("face", isFaceEnabled());
            int[] res = getResolution();
            obj.put("resolution", res[0] + "x" + res[1]);
            obj.put("fps", getFps());
            obj.put("jpegQuality", getJpegQuality());
            obj.put("port", getPort());
            JSONObject gestures = new JSONObject();
            for (Map.Entry<String, String> e : getGestureMap().entrySet()) {
                gestures.put(e.getKey(), e.getValue());
            }
            obj.put("gestures", gestures);
        } catch (Exception ignored) {
        }
        return obj;
    }
}
