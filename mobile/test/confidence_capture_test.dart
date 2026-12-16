import 'dart:ui';

import 'package:flutter_test/flutter_test.dart';
import 'package:mock_interview_coach/features/camera_analysis/data/camera_framing_service.dart';
import 'package:mock_interview_coach/features/camera_analysis/data/confidence_capture_service.dart';
import 'package:mock_interview_coach/features/camera_analysis/data/landmark_service.dart';

void main() {
  test('CameraFramingService extracts all required Face and Body features', () {
    final framing = CameraFramingService(minIntervalMs: 500, captureIntervalMs: 3000);
    const sample = LandmarkFrameResult(
      faceCount: 1,
      brightnessLuma: 130.0,
      lumaStd: 28.0,
      faceBoxNormalized: Rect.fromLTRB(0.38, 0.28, 0.62, 0.58),
      headYawDeg: 3.0,
      headPitchDeg: -2.0,
      headRollDeg: 1.0,
      nose: NormalizedPoint(x: 0.50, y: 0.43),
      leftEye: NormalizedPoint(x: 0.44, y: 0.38),
      rightEye: NormalizedPoint(x: 0.56, y: 0.38),
      mouthLeft: NormalizedPoint(x: 0.45, y: 0.49),
      mouthRight: NormalizedPoint(x: 0.55, y: 0.49),
      mouthBottom: NormalizedPoint(x: 0.50, y: 0.50),
      leftEyeOpenProb: 0.96,
      rightEyeOpenProb: 0.95,
      smilingProb: 0.40,
      leftShoulder: NormalizedPoint(x: 0.31, y: 0.76, visibility: 0.94),
      rightShoulder: NormalizedPoint(x: 0.69, y: 0.76, visibility: 0.94),
      leftHip: NormalizedPoint(x: 0.36, y: 0.96, visibility: 0.90),
      rightHip: NormalizedPoint(x: 0.64, y: 0.96, visibility: 0.90),
    );

    final obs = framing.calculateFeatures(sample, 3000);
    expect(obs['face_visible'], isTrue);
    expect(obs['face_centered'], isTrue);
    expect(obs['approx_camera_gaze'], 'toward_camera');
    expect(obs['head_roll_deg'], 1.0);
    expect(obs['shoulders_visible'], isTrue);
    expect(obs['upper_body_distance_status'], 'good');
    expect(obs['expression_features']['smiling_prob'], 0.4);
    expect(obs['body_features']['sitting_posture_status'], 'upright');
    expect(obs['body_features']['head_shoulder_aligned'], isTrue);
    expect(obs['prediction_metadata']['capture_interval_ms'], 3000);
    expect(obs['prediction_metadata']['landmark_completeness'], 1.0);
  });

  test('ConfidenceCaptureService deduplicates same 3-second bucket and buffers offline failures', () async {
    final framing = CameraFramingService(minIntervalMs: 500, captureIntervalMs: 3000);
    final sentBatches = <Map<String, dynamic>>[];
    bool failNetwork = false;

    final capture = ConfidenceCaptureService(
      framingService: framing,
      captureInterval: const Duration(seconds: 3),
      sendObservations: (body) async {
        if (failNetwork) {
          throw Exception('offline');
        }
        sentBatches.add(body);
        return {'saved_count': (body['observations'] as List).length};
      },
    );

    capture.start(
      sessionId: 'sess-1',
      questionId: 'q-1',
      elapsedMsProvider: () => 3000,
    );

    // Same 3-second bucket (3000ms and 3500ms) -> only 1 capture allowed
    await capture.captureAndSendTick(explicitTimestampMs: 3000);
    await capture.captureAndSendTick(explicitTimestampMs: 3500);
    expect(sentBatches.length, 1);
    expect(capture.persistedCount, 1);

    // Next 3-second bucket fails network -> buffered in pendingQueue
    failNetwork = true;
    await capture.captureAndSendTick(explicitTimestampMs: 6000);
    expect(capture.pendingCount, 1);

    // Network recovers -> flushPending delivers buffered observation
    failNetwork = false;
    await capture.flushPending();
    expect(capture.pendingCount, 0);
    expect(sentBatches.length, 2);

    await capture.dispose();
  });
}
