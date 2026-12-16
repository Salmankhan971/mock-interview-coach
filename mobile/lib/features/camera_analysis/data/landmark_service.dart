import 'dart:math' as math;
import 'dart:ui';

import 'package:camera/camera.dart';
import 'package:flutter/foundation.dart';
import 'package:google_mlkit_face_detection/google_mlkit_face_detection.dart';
import 'package:google_mlkit_pose_detection/google_mlkit_pose_detection.dart';

/// Normalized 2D/3D landmark coordinate in [0.0, 1.0] image space.
class NormalizedPoint {
  const NormalizedPoint({
    required this.x,
    required this.y,
    this.z = 0.0,
    this.visibility = 1.0,
  });

  final double x;
  final double y;
  final double z;
  final double visibility;
}

/// Extracted on-device face & body landmarks + luma telemetry for a single sampled frame.
class LandmarkFrameResult {
  const LandmarkFrameResult({
    required this.faceCount,
    required this.brightnessLuma,
    required this.lumaStd,
    this.detectorName = 'on_device_mlkit_mediapipe',
    this.faceBoxNormalized,
    this.headYawDeg,
    this.headPitchDeg,
    this.headRollDeg,
    this.nose,
    this.leftEye,
    this.rightEye,
    this.mouthLeft,
    this.mouthRight,
    this.mouthBottom,
    this.leftEyeOpenProb,
    this.rightEyeOpenProb,
    this.smilingProb,
    this.leftShoulder,
    this.rightShoulder,
    this.leftHip,
    this.rightHip,
  });

  final int faceCount;
  final double brightnessLuma;
  final double lumaStd;
  final String detectorName;
  final Rect? faceBoxNormalized;
  final double? headYawDeg;
  final double? headPitchDeg;
  final double? headRollDeg;
  final NormalizedPoint? nose;
  final NormalizedPoint? leftEye;
  final NormalizedPoint? rightEye;
  final NormalizedPoint? mouthLeft;
  final NormalizedPoint? mouthRight;
  final NormalizedPoint? mouthBottom;
  final double? leftEyeOpenProb;
  final double? rightEyeOpenProb;
  final double? smilingProb;
  final NormalizedPoint? leftShoulder;
  final NormalizedPoint? rightShoulder;
  final NormalizedPoint? leftHip;
  final NormalizedPoint? rightHip;
}

/// Abstraction for on-device face & MediaPipe BlazePose landmark detection.
abstract class LandmarkDetector {
  Future<LandmarkFrameResult?> detect(
    CameraImage image, {
    required int sensorOrientation,
    required bool isFrontCamera,
  });

  Future<void> dispose();
}

/// Computes sparse Y-plane luma mean and standard deviation without copying full frames.
({double mean, double std}) computeLumaStats(CameraImage image) {
  if (image.planes.isEmpty) {
    return (mean: 128.0, std: 25.0);
  }
  final bytes = image.planes.first.bytes;
  if (bytes.isEmpty) {
    return (mean: 128.0, std: 25.0);
  }
  double sum = 0.0;
  double sumSq = 0.0;
  int count = 0;
  for (int i = 0; i < bytes.length; i += 64) {
    final v = bytes[i].toDouble();
    sum += v;
    sumSq += v * v;
    count++;
  }
  if (count == 0) {
    return (mean: 128.0, std: 25.0);
  }
  final mean = sum / count;
  final variance = math.max(0.0, (sumSq / count) - (mean * mean));
  return (mean: mean, std: math.sqrt(variance));
}

/// On-device Google ML Kit Face + MediaPipe BlazePose landmark detector.
/// Discards image buffers immediately after landmark inference.
class MlKitLandmarkDetector implements LandmarkDetector {
  MlKitLandmarkDetector()
      : _faceDetector = FaceDetector(
          options: FaceDetectorOptions(
            enableLandmarks: true,
            enableClassification: true,
            enableTracking: true,
            performanceMode: FaceDetectorMode.fast,
          ),
        ),
        _poseDetector = PoseDetector(
          options: PoseDetectorOptions(
            mode: PoseDetectionMode.stream,
            model: PoseDetectionModel.base,
          ),
        );

  final FaceDetector _faceDetector;
  final PoseDetector _poseDetector;
  bool _disposed = false;

  @override
  Future<LandmarkFrameResult?> detect(
    CameraImage image, {
    required int sensorOrientation,
    required bool isFrontCamera,
  }) async {
    if (_disposed) return null;

    final lumaStats = computeLumaStats(image);
    final inputImage = _toInputImage(image, sensorOrientation);
    if (inputImage == null) {
      return LandmarkFrameResult(
        faceCount: 0,
        brightnessLuma: lumaStats.mean,
        lumaStd: lumaStats.std,
      );
    }

    final width = image.width.toDouble();
    final height = image.height.toDouble();
    final rotated = sensorOrientation == 90 || sensorOrientation == 270;
    final normW = math.max(1.0, rotated ? height : width);
    final normH = math.max(1.0, rotated ? width : height);

    final faces = await _faceDetector.processImage(inputImage);
    final poses = await _poseDetector.processImage(inputImage);

    Face? primaryFace;
    if (faces.isNotEmpty) {
      faces.sort((a, b) =>
          (b.boundingBox.width * b.boundingBox.height).compareTo(a.boundingBox.width * a.boundingBox.height));
      primaryFace = faces.first;
    }

    Rect? normBox;
    NormalizedPoint? nosePt;
    NormalizedPoint? lEyePt;
    NormalizedPoint? rEyePt;
    NormalizedPoint? mLeftPt;
    NormalizedPoint? mRightPt;
    NormalizedPoint? mBottomPt;

    if (primaryFace != null) {
      final box = primaryFace.boundingBox;
      normBox = Rect.fromLTRB(
        (box.left / normW).clamp(0.0, 1.0),
        (box.top / normH).clamp(0.0, 1.0),
        (box.right / normW).clamp(0.0, 1.0),
        (box.bottom / normH).clamp(0.0, 1.0),
      );
      nosePt = _faceLandmark(primaryFace, FaceLandmarkType.noseBase, normW, normH);
      lEyePt = _faceLandmark(primaryFace, FaceLandmarkType.leftEye, normW, normH);
      rEyePt = _faceLandmark(primaryFace, FaceLandmarkType.rightEye, normW, normH);
      mLeftPt = _faceLandmark(primaryFace, FaceLandmarkType.leftMouth, normW, normH);
      mRightPt = _faceLandmark(primaryFace, FaceLandmarkType.rightMouth, normW, normH);
      mBottomPt = _faceLandmark(primaryFace, FaceLandmarkType.bottomMouth, normW, normH);
    }

    NormalizedPoint? lShoulder;
    NormalizedPoint? rShoulder;
    NormalizedPoint? lHip;
    NormalizedPoint? rHip;
    if (poses.isNotEmpty) {
      final pose = poses.first;
      lShoulder = _poseLandmark(pose, PoseLandmarkType.leftShoulder, normW, normH);
      rShoulder = _poseLandmark(pose, PoseLandmarkType.rightShoulder, normW, normH);
      lHip = _poseLandmark(pose, PoseLandmarkType.leftHip, normW, normH);
      rHip = _poseLandmark(pose, PoseLandmarkType.rightHip, normW, normH);
    }

    return LandmarkFrameResult(
      faceCount: faces.length,
      brightnessLuma: lumaStats.mean,
      lumaStd: lumaStats.std,
      detectorName: 'on_device_mlkit_mediapipe',
      faceBoxNormalized: normBox,
      headYawDeg: primaryFace?.headEulerAngleY,
      headPitchDeg: primaryFace?.headEulerAngleX,
      headRollDeg: primaryFace?.headEulerAngleZ,
      nose: nosePt,
      leftEye: lEyePt,
      rightEye: rEyePt,
      mouthLeft: mLeftPt,
      mouthRight: mRightPt,
      mouthBottom: mBottomPt,
      leftEyeOpenProb: primaryFace?.leftEyeOpenProbability,
      rightEyeOpenProb: primaryFace?.rightEyeOpenProbability,
      smilingProb: primaryFace?.smilingProbability,
      leftShoulder: lShoulder,
      rightShoulder: rShoulder,
      leftHip: lHip,
      rightHip: rHip,
    );
  }

  NormalizedPoint? _faceLandmark(Face face, FaceLandmarkType type, double w, double h) {
    final lm = face.landmarks[type];
    if (lm == null) return null;
    return NormalizedPoint(
      x: (lm.position.x / w).clamp(0.0, 1.0),
      y: (lm.position.y / h).clamp(0.0, 1.0),
    );
  }

  NormalizedPoint? _poseLandmark(Pose pose, PoseLandmarkType type, double w, double h) {
    final lm = pose.landmarks[type];
    if (lm == null) return null;
    return NormalizedPoint(
      x: (lm.x / w).clamp(0.0, 1.0),
      y: (lm.y / h).clamp(0.0, 1.0),
      z: lm.z,
      visibility: lm.likelihood.clamp(0.0, 1.0),
    );
  }

  InputImage? _toInputImage(CameraImage image, int sensorOrientation) {
    final rotation = InputImageRotationValue.fromRawValue(sensorOrientation) ?? InputImageRotation.rotation0deg;
    final format = InputImageFormatValue.fromRawValue(image.format.raw);
    if (format == null) return null;

    if (image.planes.isEmpty) return null;
    final WriteBuffer allBytes = WriteBuffer();
    for (final Plane plane in image.planes) {
      allBytes.putUint8List(plane.bytes);
    }
    final bytes = allBytes.done().buffer.asUint8List();

    return InputImage.fromBytes(
      bytes: bytes,
      metadata: InputImageMetadata(
        size: Size(image.width.toDouble(), image.height.toDouble()),
        rotation: rotation,
        format: format,
        bytesPerRow: image.planes.first.bytesPerRow,
      ),
    );
  }

  @override
  Future<void> dispose() async {
    _disposed = true;
    await _faceDetector.close();
    await _poseDetector.close();
  }
}
