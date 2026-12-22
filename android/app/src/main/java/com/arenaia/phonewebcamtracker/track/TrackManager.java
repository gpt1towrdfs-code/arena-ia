package com.arenaia.phonewebcamtracker.track;

import android.content.Context;
import android.graphics.Bitmap;

import com.google.mediapipe.formats.proto.LandmarkProto;
import com.google.mediapipe.solutions.facemesh.FaceMesh;
import com.google.mediapipe.solutions.facemesh.FaceMeshOptions;
import com.google.mediapipe.solutions.facemesh.FaceMeshResult;
import com.google.mediapipe.solutions.hands.Hands;
import com.google.mediapipe.solutions.hands.HandsOptions;
import com.google.mediapipe.solutions.hands.HandsResult;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;

/**
 * Wraps the MediaPipe legacy Solutions API (Hands + FaceMesh) running on CPU.
 *
 * Compatibility notes (verified before choosing these dependencies):
 *  - MediaPipe Solutions 0.10.20 supports minSdk 21 / Android 5.0.
 *  - solution-core 0.10.20 ships native libs for armeabi-v7a (32-bit ARMv7),
 *    which is required by this project. The newer tasks-vision ImageGenerator
 *    artifact only ships arm64-v8a, so the legacy Solutions API is used here.
 *
 * In 0.10.20 the API is listener based: build the solution with
 * `new Hands(context, options)`, feed frames with `send(bitmap)` and read
 * results through the result listener (synchronized via waitUntilIdle()).
 */
public class TrackManager {

    private Hands hands;
    private FaceMesh faceMesh;

    public volatile boolean handsEnabled = true;
    public volatile boolean faceEnabled = true;

    private final AtomicReference<TrackResult> lastResult = new AtomicReference<>();

    public void init(Context context) {
        HandsOptions handsOptions = HandsOptions.builder()
                .setMaxNumHands(2)                 // up to 2 hands -> 42 landmarks
                .setModelComplexity(1)             // full model (1 = full, 0 = lite)
                .setMinDetectionConfidence(0.5f)
                .setMinTrackingConfidence(0.5f)
                .setStaticImageMode(false)         // video mode
                .setRunOnGpu(false)                // CPU only (ARMv7 compatible)
                .build();
        hands = new Hands(context, handsOptions);
        hands.setResultListener(new com.google.mediapipe.solutioncore.ResultListener<HandsResult>() {
            @Override
            public void run(HandsResult result) {
                TrackResult tr = lastResult.get();
                if (tr != null) {
                    tr.hands = toLandmarkLists(result.multiHandLandmarks());
                    tr.handedness = result.multiHandedness();
                }
            }
        });
        hands.setErrorListener((tag, ex) -> { });

        FaceMeshOptions faceOptions = FaceMeshOptions.builder()
                .setMaxNumFaces(1)
                .setRefineLandmarks(false)
                .setMinDetectionConfidence(0.5f)
                .setMinTrackingConfidence(0.5f)
                .setRunOnGpu(false)
                .build();
        faceMesh = new FaceMesh(context, faceOptions);
        faceMesh.setResultListener(new com.google.mediapipe.solutioncore.ResultListener<FaceMeshResult>() {
            @Override
            public void run(FaceMeshResult result) {
                TrackResult tr = lastResult.get();
                if (tr != null) {
                    tr.faces = toLandmarkLists(result.multiFaceLandmarks());
                }
            }
        });
        faceMesh.setErrorListener((tag, ex) -> { });
    }

    public static class TrackResult {
        public List<List<LandmarkProto.NormalizedLandmark>> hands;   // up to 2, 21 each
        public List<List<LandmarkProto.NormalizedLandmark>> faces;   // up to 1, 468
        public List<com.google.mediapipe.formats.proto.ClassificationProto.Classification> handedness;
    }

    /** Runs tracking on the given frame (must be called from a background thread). */
    public TrackResult detect(Bitmap frame) {
        lastResult.set(new TrackResult());
        TrackResult result = lastResult.get();
        try {
            if (handsEnabled && hands != null) {
                hands.send(frame);
                hands.waitUntilIdle();
            }
        } catch (Exception ignored) {
        }
        try {
            if (faceEnabled && faceMesh != null) {
                faceMesh.send(frame);
                faceMesh.waitUntilIdle();
            }
        } catch (Exception ignored) {
        }
        return result;
    }

    private static List<List<LandmarkProto.NormalizedLandmark>> toLandmarkLists(
            com.google.common.collect.ImmutableList<LandmarkProto.NormalizedLandmarkList> source) {
        List<List<LandmarkProto.NormalizedLandmark>> out = new ArrayList<>();
        if (source == null) {
            return out;
        }
        for (LandmarkProto.NormalizedLandmarkList list : source) {
            out.add(new ArrayList<>(list.getLandmarkList()));
        }
        return out;
    }

    public void close() {
        try {
            if (hands != null) {
                hands.close();
            }
        } catch (Exception ignored) {
        }
        try {
            if (faceMesh != null) {
                faceMesh.close();
            }
        } catch (Exception ignored) {
        }
    }
}
