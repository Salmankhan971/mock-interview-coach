import 'dart:math' as math;

import 'package:camera/camera.dart';

import 'landmark_service.dart';

/// Processes live camera frames at a throttled non-blocking rate (~2 FPS) using
/// on-device MediaPipe/ML Kit landmarks to compute numerical Face & Body features
/// without transmitting or storing raw video frames.
///
/// Frame processing frequency (~500 ms) is intentionally decoupled from the
/// 3-second persistence frequency managed by [ConfidenceCaptureService].
class CameraFramingService {
  CameraFramingService({
    LandmarkDetector? detector,
    this.minIntervalMs = 500,
    this.captureIntervalMs = 3000,
  }) : _detector = detector;

  final LandmarkDetector? _detector;
  final int minIntervalMs;
  final int captureIntervalMs;

  final List<Map<String, dynamic>> bufferedObservations = [];
  int _lastSampleMs = -1000;
  bool _isProcessingFrame = false;
  bool _cameraInterrupted = false;
  String? _interruptionReason;
  Map<String, dynamic>? _latestObservation;

  Map<String, dynamic>? get latestObservation => _latestObservation;
  bool get isCameraInterrupted => _cameraInterrupted;
  String? get interruptionReason => _interruptionReason;

  void markCameraInterrupted(String reason) {
    _cameraInterrupted = true;
    _interruptionReason = reason;
  }

  void clearCameraInterruption() {
    _cameraInterrupted = false;
    _interruptionReason = null;
  }

  /// Non-blocking camera stream handler. Drops incoming frames while an earlier
  /// frame is still being inferred or before [minIntervalMs] elapses.
  Future<void> processCameraImage(
    CameraImage image,
    int elapsedSessionMs, {
    int sensorOrientation = 270,
    bool isFrontCamera = true,
  }) async {
    if (_isProcessingFrame) return;
    if (elapsedSessionMs - _lastSampleMs < minIntervalMs) return;

    _isProcessingFrame = true;
    _lastSampleMs = elapsedSessionMs;
    try {
      clearCameraInterruption();
      final LandmarkFrameResult result;
      if (_detector != null) {
        final detected = await _detector.detect(
          image,
          sensorOrientation: sensorOrientation,
          isFrontCamera: isFrontCamera,
        );
        if (detected == null) return;
        result = detected;
      } else {
        final luma = computeLumaStats(image);
        result = LandmarkFrameResult(
          faceCount: 0,
          brightnessLuma: luma.mean,
          lumaStd: luma.std,
          detectorName: 'luma_only_fallback',
        );
      }

      final obs = calculateFeatures(result, elapsedSessionMs, captureIntervalMs: captureIntervalMs);
      _latestObservation = obs;
    } catch (e) {
      markCameraInterrupted('Frame inference failed: $e');
    } finally {
      _isProcessingFrame = false;
    }
  }

  /// Compute all Face, Body, Quality, and Prediction Metadata numerical features
  /// from on-device MediaPipe/ML Kit landmarks.
  Map<String, dynamic> calculateFeatures(
    LandmarkFrameResult lm,
    int timestampMs, {
    int captureIntervalMs = 3000,
  }) {
    final flags = <String>[];
    if (lm.brightnessLuma < 45.0) {
      flags.add('low_lighting');
    }
    if (lm.lumaStd < 6.5) {
      flags.add('camera_obstructed');
    }

    final faceVisible = lm.faceCount > 0;
    if (lm.faceCount > 1) {
      flags.add('multiple_faces');
    }

    double? headCenterX;
    double? headCenterY;
    double? faceAreaRatio;
    bool facePartiallyOutside = false;
    bool faceCentered = false;
    String gazeStatus = 'unavailable';
    double? gazeHOffset;
    double? gazeVOffset;

    if (faceVisible) {
      final box = lm.faceBoxNormalized;
      if (box != null) {
        headCenterX = _round4((box.left + box.right) / 2.0);
        headCenterY = _round4((box.top + box.bottom) / 2.0);
        faceAreaRatio = _round4(math.max(0.0, box.width * box.height));
        facePartiallyOutside = box.left < 0.02 || box.right > 0.98 || box.top < 0.02 || box.bottom > 0.98;
      } else if (lm.nose != null) {
        headCenterX = _round4(lm.nose!.x);
        headCenterY = _round4(lm.nose!.y);
        facePartiallyOutside = headCenterX < 0.05 || headCenterX > 0.95 || headCenterY < 0.05 || headCenterY > 0.95;
      }

      if (headCenterX != null && headCenterY != null) {
        faceCentered = (headCenterX >= 0.28 && headCenterX <= 0.72) &&
            (headCenterY >= 0.20 && headCenterY <= 0.78) &&
            !facePartiallyOutside;
      }
      if (facePartiallyOutside || !faceCentered) {
        flags.add('poor_framing');
      }

      final yaw = lm.headYawDeg;
      final pitch = lm.headPitchDeg;
      if (yaw != null && pitch != null) {
        final headForward = yaw.abs() <= 18.0 && pitch.abs() <= 16.0;
        gazeStatus = headForward ? 'toward_camera' : 'away_from_camera';
        gazeHOffset = _round3(yaw / 45.0);
        gazeVOffset = _round3(pitch / 45.0);
      }
    } else {
      flags.add('face_outside_frame');
    }

    // Observable geometric facial expression ratios (never psychological emotion labels)
    Map<String, dynamic>? exprFeatures;
    if (faceVisible) {
      double? smileRatio;
      double? mouthOpenRatio;
      double? browEyeRatio;
      if (lm.mouthLeft != null && lm.mouthRight != null) {
        final mouthW = _dist2d(lm.mouthLeft!.x, lm.mouthLeft!.y, lm.mouthRight!.x, lm.mouthRight!.y);
        final eyeSpan = (lm.leftEye != null && lm.rightEye != null)
            ? _dist2d(lm.leftEye!.x, lm.leftEye!.y, lm.rightEye!.x, lm.rightEye!.y)
            : (lm.faceBoxNormalized?.width ?? 0.25);
        smileRatio = _round3(mouthW / math.max(1e-4, eyeSpan));
        if (lm.mouthBottom != null) {
          final mMidY = (lm.mouthLeft!.y + lm.mouthRight!.y) / 2.0;
          mouthOpenRatio = _round3((lm.mouthBottom!.y - mMidY).abs() / math.max(1e-4, mouthW));
        }
      }
      if (lm.leftEye != null && lm.faceBoxNormalized != null) {
        browEyeRatio = _round3((lm.leftEye!.y - lm.faceBoxNormalized!.top).abs() /
            math.max(1e-4, lm.faceBoxNormalized!.height));
      }

      exprFeatures = {
        if (mouthOpenRatio != null) 'mouth_open_ratio': mouthOpenRatio,
        if (smileRatio != null) 'smile_ratio': smileRatio,
        if (browEyeRatio != null) 'brow_eye_distance_ratio': browEyeRatio,
        if (lm.leftEyeOpenProb != null) 'left_eye_open_prob': _round3(lm.leftEyeOpenProb!),
        if (lm.rightEyeOpenProb != null) 'right_eye_open_prob': _round3(lm.rightEyeOpenProb!),
        if (lm.smilingProb != null) 'smiling_prob': _round3(lm.smilingProb!),
      };
      if (exprFeatures.isEmpty) {
        exprFeatures = null;
      }
    }

    // Body: shoulders, shoulder alignment, neck alignment, upper-body inclination, sitting posture
    final lSh = lm.leftShoulder;
    final rSh = lm.rightShoulder;
    final shouldersVisible =
        lSh != null && rSh != null && lSh.visibility >= 0.45 && rSh.visibility >= 0.45;

    double? shoulderTiltDeg;
    String distanceStatus = 'unavailable';
    double? shoulderWidthRatio;
    double? neckInclinationDeg;
    double? neckOffsetX;
    double? upperBodyInclinationDeg;
    String sittingPostureStatus = 'unavailable';
    double? headToShoulderOffsetX;
    double? headToShoulderRatioY;
    bool? headShoulderAligned;

    if (shouldersVisible) {
      final sDx = (lSh.x - rSh.x).abs();
      final sDy = lSh.y - rSh.y;
      shoulderWidthRatio = _round4(sDx);
      shoulderTiltDeg = _round1(math.atan2(sDy, math.max(1e-4, sDx)).abs() * (180.0 / math.pi));

      if (sDx > 0.68) {
        distanceStatus = 'too_close';
      } else if (sDx < 0.20) {
        distanceStatus = 'too_far';
      } else {
        distanceStatus = 'good';
      }

      final shMidX = (lSh.x + rSh.x) / 2.0;
      final shMidY = (lSh.y + rSh.y) / 2.0;

      if (headCenterX != null && headCenterY != null) {
        headToShoulderOffsetX = _round4(headCenterX - shMidX);
        neckOffsetX = _round3(headToShoulderOffsetX.abs() / math.max(1e-4, sDx));
        final dyNeck = math.max(1e-4, shMidY - headCenterY);
        headToShoulderRatioY = _round3(dyNeck / math.max(1e-4, sDx));
        neckInclinationDeg = _round1(math.atan2(headToShoulderOffsetX.abs(), dyNeck) * (180.0 / math.pi));
        headShoulderAligned =
            headToShoulderOffsetX.abs() <= math.max(0.08, sDx * 0.22) && neckInclinationDeg <= 15.0;
      }

      final lHip = lm.leftHip;
      final rHip = lm.rightHip;
      if (lHip != null && rHip != null && lHip.visibility >= 0.45 && rHip.visibility >= 0.45) {
        final hipMidX = (lHip.x + rHip.x) / 2.0;
        final hipMidY = (lHip.y + rHip.y) / 2.0;
        final torsoDx = (shMidX - hipMidX).abs();
        final torsoDy = math.max(1e-4, hipMidY - shMidY);
        upperBodyInclinationDeg = _round1(math.atan2(torsoDx, torsoDy) * (180.0 / math.pi));
      } else {
        upperBodyInclinationDeg = neckInclinationDeg ?? shoulderTiltDeg;
      }

      if (distanceStatus == 'too_close') {
        sittingPostureStatus = 'too_close';
      } else if (distanceStatus == 'too_far') {
        sittingPostureStatus = 'too_far';
      } else if ((headToShoulderRatioY != null && headToShoulderRatioY < 0.28) ||
          (lm.headPitchDeg != null && lm.headPitchDeg! > 20.0)) {
        sittingPostureStatus = 'slouched';
      } else if (shoulderTiltDeg > 10.0 || upperBodyInclinationDeg > 14.0) {
        sittingPostureStatus = 'leaning';
      } else {
        sittingPostureStatus = 'upright';
      }
    }

    final missingLandmarks = <String>[];
    if (!faceVisible) missingLandmarks.add('face');
    if (lm.headYawDeg == null) missingLandmarks.add('head_pose');
    if (gazeStatus == 'unavailable') missingLandmarks.add('eye_gaze');
    if (!shouldersVisible) missingLandmarks.add('shoulders');
    if (exprFeatures == null) missingLandmarks.add('facial_expression_geometry');

    final completeness = double.parse(((5 - missingLandmarks.length) / 5.0).toStringAsFixed(2));
    final processingFps = minIntervalMs > 0 ? double.parse((1000.0 / minIntervalMs).toStringAsFixed(2)) : 2.0;

    return {
      'timestamp_ms': timestampMs,
      'capture_interval_ms': captureIntervalMs,
      'face_visible': faceVisible,
      'face_count': lm.faceCount,
      'face_centered': faceCentered,
      'face_partially_outside': facePartiallyOutside,
      'approx_camera_gaze': gazeStatus,
      'head_center_x': headCenterX,
      'head_center_y': headCenterY,
      'face_box_area_ratio': faceAreaRatio,
      'head_yaw_deg': lm.headYawDeg != null ? _round1(lm.headYawDeg!) : null,
      'head_pitch_deg': lm.headPitchDeg != null ? _round1(lm.headPitchDeg!) : null,
      'head_roll_deg': lm.headRollDeg != null ? _round1(lm.headRollDeg!) : null,
      'gaze_horizontal_offset': gazeHOffset,
      'gaze_vertical_offset': gazeVOffset,
      'shoulders_visible': shouldersVisible,
      'shoulder_tilt_deg': shoulderTiltDeg,
      'upper_body_distance_status': distanceStatus,
      'brightness_luma': _round1(lm.brightnessLuma),
      'quality_flags': flags,
      if (exprFeatures != null) 'expression_features': exprFeatures,
      'body_features': {
        'left_shoulder_x': lSh != null ? _round4(lSh.x) : null,
        'left_shoulder_y': lSh != null ? _round4(lSh.y) : null,
        'left_shoulder_visibility': lSh != null ? _round3(lSh.visibility) : null,
        'right_shoulder_x': rSh != null ? _round4(rSh.x) : null,
        'right_shoulder_y': rSh != null ? _round4(rSh.y) : null,
        'right_shoulder_visibility': rSh != null ? _round3(rSh.visibility) : null,
        'shoulder_width_ratio': shoulderWidthRatio,
        'neck_inclination_deg': neckInclinationDeg,
        'neck_offset_x': neckOffsetX,
        'upper_body_inclination_deg': upperBodyInclinationDeg,
        'sitting_posture_status': sittingPostureStatus,
        'head_to_shoulder_offset_x': headToShoulderOffsetX,
        'head_to_shoulder_ratio_y': headToShoulderRatioY,
        'head_shoulder_aligned': headShoulderAligned,
      },
      'prediction_metadata': {
        'detector': lm.detectorName,
        'frame_processing_fps': processingFps,
        'capture_interval_ms': captureIntervalMs,
        'landmark_completeness': completeness,
        'missing_landmarks': missingLandmarks,
        'low_light_detected': flags.contains('low_lighting'),
        'framing_ready': faceVisible && faceCentered && !facePartiallyOutside,
        'posture_flag': sittingPostureStatus,
        'gaze_flag': gazeStatus,
      },
    };
  }

  /// Returns a 3-second snapshot ready for backend persistence without copying
  /// or storing raw image frames.
  Map<String, dynamic> captureSnapshot(int timestampMs, {int? overrideIntervalMs}) {
    final interval = overrideIntervalMs ?? captureIntervalMs;
    final latest = _latestObservation;
    if (latest != null && !_cameraInterrupted) {
      final copy = Map<String, dynamic>.from(latest);
      copy['timestamp_ms'] = timestampMs;
      copy['capture_interval_ms'] = interval;
      final meta = Map<String, dynamic>.from((latest['prediction_metadata'] as Map?) ?? {});
      meta['capture_interval_ms'] = interval;
      copy['prediction_metadata'] = meta;
      return copy;
    }

    return {
      'timestamp_ms': timestampMs,
      'capture_interval_ms': interval,
      'face_visible': false,
      'face_count': 0,
      'face_centered': false,
      'face_partially_outside': false,
      'approx_camera_gaze': 'unavailable',
      'shoulders_visible': false,
      'upper_body_distance_status': 'unavailable',
      'brightness_luma': 0.0,
      'quality_flags': <String>['face_outside_frame'],
      'prediction_metadata': {
        'detector': 'unavailable',
        'capture_interval_ms': interval,
        'landmark_completeness': 0.0,
        'missing_landmarks': ['face', 'head_pose', 'eye_gaze', 'shoulders', 'facial_expression_geometry'],
        'camera_interrupted': _cameraInterrupted,
        if (_interruptionReason != null) 'interruption_reason': _interruptionReason,
      },
    };
  }

  List<Map<String, dynamic>> drainObservations() {
    final copy = List<Map<String, dynamic>>.from(bufferedObservations);
    bufferedObservations.clear();
    return copy;
  }

  static double _dist2d(double ax, double ay, double bx, double by) {
    final dx = ax - bx;
    final dy = ay - by;
    return math.sqrt(dx * dx + dy * dy);
  }
  static double _round1(double v) => double.parse(v.toStringAsFixed(1));
  static double _round3(double v) => double.parse(v.toStringAsFixed(3));
  static double _round4(double v) => double.parse(v.toStringAsFixed(4));
}
