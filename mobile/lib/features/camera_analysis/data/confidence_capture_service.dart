import 'dart:async';

import 'camera_framing_service.dart';

typedef SendVisualObservationsFn = Future<Map<String, dynamic>> Function(Map<String, dynamic> body);

/// Manages the strict 3-second numerical feature capture & persistence cycle.
///
/// Guarantees:
/// - Never creates duplicate capture operations when a timer tick overlaps with
///   an in-flight HTTP upload (enforced via [_isCapturing] + monotonic bucket tracking).
/// - Buffers unsent 3-second records on transient network failure and flushes cleanly.
/// - Never saves or transmits raw video frames.
class ConfidenceCaptureService {
  ConfidenceCaptureService({
    required CameraFramingService framingService,
    required SendVisualObservationsFn sendObservations,
    this.captureInterval = const Duration(seconds: 3),
  })  : _framingService = framingService,
        _sendObservations = sendObservations;

  final CameraFramingService _framingService;
  final SendVisualObservationsFn _sendObservations;
  final Duration captureInterval;

  final List<Map<String, dynamic>> _pendingQueue = [];
  Timer? _timer;
  String? _sessionId;
  String? _questionId;
  int Function()? _elapsedMsProvider;
  void Function(Map<String, dynamic> latestObservation)? _onCaptureTick;

  bool _running = false;
  bool _paused = false;
  bool _isCapturing = false;
  int _lastCapturedBucket = -1;
  int _persistedCount = 0;

  bool get isRunning => _running;
  bool get isPaused => _paused;
  int get pendingCount => _pendingQueue.length;
  int get persistedCount => _persistedCount;

  void start({
    required String sessionId,
    String? questionId,
    required int Function() elapsedMsProvider,
    void Function(Map<String, dynamic> latestObservation)? onCaptureTick,
  }) {
    if (_running) return;
    _sessionId = sessionId;
    _questionId = questionId;
    _elapsedMsProvider = elapsedMsProvider;
    _onCaptureTick = onCaptureTick;
    _running = true;
    _paused = false;
    _lastCapturedBucket = -1;

    _timer = Timer.periodic(captureInterval, (_) {
      unawaited(captureAndSendTick());
    });
  }

  void updateQuestionId(String? questionId) {
    _questionId = questionId;
  }

  void pause() {
    _paused = true;
  }

  void resume() {
    _paused = false;
  }

  /// Executes a single 3-second capture + backend persistence cycle.
  /// Guarded by [_isCapturing] and monotonic bucket deduplication so timer
  /// callbacks never produce duplicate captures.
  Future<void> captureAndSendTick({int? explicitTimestampMs}) async {
    if (!_running || _paused || _isCapturing) return;
    final sessionId = _sessionId;
    if (sessionId == null) return;

    final rawMs = explicitTimestampMs ?? (_elapsedMsProvider?.call() ?? 0);
    final intervalMs = captureInterval.inMilliseconds;
    final bucket = intervalMs > 0 ? (rawMs ~/ intervalMs) : rawMs;
    if (bucket <= _lastCapturedBucket) {
      return;
    }

    _isCapturing = true;
    _lastCapturedBucket = bucket;
    final alignedTimestampMs = bucket == 0 ? intervalMs : bucket * intervalMs;

    try {
      final snapshot = _framingService.captureSnapshot(
        alignedTimestampMs,
        overrideIntervalMs: intervalMs,
      );
      _pendingQueue.add(snapshot);
      _onCaptureTick?.call(snapshot);

      await _flushQueue(sessionId: sessionId, questionId: _questionId);
    } finally {
      _isCapturing = false;
    }
  }

  /// Flushes any buffered 3-second records (e.g., before submitting an answer or
  /// finishing the interview).
  Future<void> flushPending({String? questionId, String? answerId}) async {
    final sessionId = _sessionId;
    if (sessionId == null || _pendingQueue.isEmpty) return;

    // Wait briefly if a tick is currently in flight
    int waits = 0;
    while (_isCapturing && waits < 10) {
      await Future<void>.delayed(const Duration(milliseconds: 50));
      waits++;
    }
    if (_isCapturing) return;

    _isCapturing = true;
    try {
      await _flushQueue(
        sessionId: sessionId,
        questionId: questionId ?? _questionId,
        answerId: answerId,
      );
    } finally {
      _isCapturing = false;
    }
  }

  Future<void> _flushQueue({
    required String sessionId,
    String? questionId,
    String? answerId,
  }) async {
    if (_pendingQueue.isEmpty) return;
    final batch = List<Map<String, dynamic>>.from(_pendingQueue);
    try {
      await _sendObservations({
        'session_id': sessionId,
        if (questionId != null) 'question_id': questionId,
        if (answerId != null) 'answer_id': answerId,
        'observations': batch,
      });
      _pendingQueue.removeRange(0, batch.length);
      _persistedCount += batch.length;
    } catch (_) {
      // Keep buffered records in _pendingQueue so transient network drops do not lose data
    }
  }

  Future<void> stop({bool flush = true}) async {
    _running = false;
    _timer?.cancel();
    _timer = null;
    if (flush) {
      await flushPending();
    }
  }

  Future<void> dispose() async {
    await stop(flush: false);
    _pendingQueue.clear();
  }
}
