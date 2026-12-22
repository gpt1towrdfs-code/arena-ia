package com.arenaia.phonewebcamtracker.track;

import com.google.mediapipe.formats.proto.LandmarkProto;

import java.util.List;

/**
 * Heuristic gesture classification from MediaPipe landmarks.
 *
 * Hand landmark indices (21 per hand):
 *   0 wrist; thumb 1(cmc) 2(mcp) 3(ip) 4(tip);
 *   index 5(mcp) 6(pip) 7(dip) 8(tip);
 *   middle 9(mcp) 10(pip) 11(dip) 12(tip);
 *   ring 13(mcp) 14(pip) 15(dip) 16(tip);
 *   pinky 17(mcp) 18(pip) 19(dip) 20(tip).
 */
public final class GestureClassifier {

    private GestureClassifier() {
    }

    private static double dist(float ax, float ay, float bx, float by) {
        double dx = ax - bx;
        double dy = ay - by;
        return Math.sqrt(dx * dx + dy * dy);
    }

    /** Angle (degrees) at vertex b formed by a-b-c. 180° = straight. */
    private static double angleAt(float ax, float ay, float bx, float by, float cx, float cy) {
        double v1x = ax - bx;
        double v1y = ay - by;
        double v2x = cx - bx;
        double v2y = cy - by;
        double dot = v1x * v2x + v1y * v2y;
        double n1 = Math.hypot(v1x, v1y);
        double n2 = Math.hypot(v2x, v2y);
        if (n1 < 1e-9 || n2 < 1e-9) {
            return 0;
        }
        return Math.toDegrees(Math.acos(Math.max(-1, Math.min(1, dot / (n1 * n2)))));
    }

    /**
     * Classifies one hand. Returns one of ThumbUp/ThumbDown/Fist/OpenPalm/
     * Point/V/OK or null.
     */
    public static String classifyHand(List<LandmarkProto.NormalizedLandmark> handIn) {
        if (handIn == null || handIn.size() < 21) {
            return null;
        }

        // Extract coordinates, then rotate so that wrist -> middle-MCP points
        // "up" (negative y), making the rules below orientation independent.
        float[] x = new float[21];
        float[] y = new float[21];
        for (int i = 0; i < 21; i++) {
            x[i] = handIn.get(i).getX();
            y[i] = handIn.get(i).getY();
        }

        float wx = x[0], wy = y[0];
        double dx = x[9] - wx;
        double dy = y[9] - wy;
        double angle = Math.atan2(dy, dx); // direction of the hand axis
        double cos = Math.cos(-angle);
        double sin = Math.sin(-angle);
        for (int i = 0; i < 21; i++) {
            double nx = (x[i] - wx) * cos - (y[i] - wy) * sin;
            double ny = (x[i] - wx) * sin + (y[i] - wy) * cos;
            x[i] = (float) (nx + wx);
            y[i] = (float) (ny + wy);
        }

        boolean thumb = angleAt(x[2], y[2], x[3], y[3], x[4], y[4]) > 150;
        boolean index = angleAt(x[5], y[5], x[6], y[6], x[8], y[8]) > 150;
        boolean middle = angleAt(x[9], y[9], x[10], y[10], x[12], y[12]) > 150;
        boolean ring = angleAt(x[13], y[13], x[14], y[14], x[16], y[16]) > 150;
        boolean pinky = angleAt(x[17], y[17], x[18], y[18], x[20], y[20]) > 150;

        // OK: thumb + index form a circle, other fingers folded
        if (thumb && index && !middle && !ring && !pinky) {
            double d = dist(x[4], y[4], x[8], y[8]);
            double scale = dist(x[0], y[0], x[9], y[9]);
            if (scale > 1e-9 && d < 0.3 * scale) {
                return "OK";
            }
        }

        if (thumb && !index && !middle && !ring && !pinky) {
            return y[4] < y[0] ? "ThumbUp" : "ThumbDown";
        }
        if (thumb && index && middle && ring && pinky) {
            return "OpenPalm";
        }
        if (index && middle && !ring && !pinky) {
            return "V";
        }
        if (index && !middle && !ring && !pinky) {
            return "Point";
        }
        if (!thumb && !index && !middle && !ring && !pinky) {
            return "Fist";
        }
        return null;
    }

    /**
     * Heuristic "mouth open" check from the 468 face landmarks.
     * 13 = upper inner lip, 14 = lower inner lip.
     */
    public static boolean isMouthOpen(List<LandmarkProto.NormalizedLandmark> face) {
        if (face == null || face.size() < 14) {
            return false;
        }
        double mouth = dist(face.get(13).getX(), face.get(13).getY(),
                face.get(14).getX(), face.get(14).getY());
        double faceHeight = dist(face.get(0).getX(), face.get(0).getY(),
                face.get(152).getX(), face.get(152).getY()); // forehead-top to jaw
        if (faceHeight < 1e-9) {
            return false;
        }
        return (mouth / faceHeight) > 0.20;
    }
}
