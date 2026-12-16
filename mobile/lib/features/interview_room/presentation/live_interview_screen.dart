import 'dart:async';
import 'package:camera/camera.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/config/app_config.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/ws_client.dart';
import '../../../core/tts/interviewer_tts_service.dart';
import '../../audio_analysis/data/audio_capture_service.dart';
import '../../bilingual_transcription/presentation/bilingual_transcript_widget.dart';
import '../../camera_analysis/data/camera_framing_service.dart';
import '../../camera_analysis/data/confidence_capture_service.dart';
import '../../camera_analysis/data/landmark_service.dart';
import '../../interview_setup/data/interview_session_provider.dart';

class LiveInterviewScreen extends ConsumerStatefulWidget {
  const LiveInterviewScreen({super.key});

  @override
  ConsumerState<LiveInterviewScreen> createState() => _LiveInterviewScreenState();
}

class _LiveInterviewScreenState extends ConsumerState<LiveInterviewScreen> {
  final _tts = InterviewerTtsService();
  final _audio = AudioCaptureService();
  late final LandmarkDetector _landmarkDetector;
  late final CameraFramingService _framing;
  late final ConfidenceCaptureService _captureService;
  final _ws = InterviewWsClient();
  final _textReplyCtrl = TextEditingController();

  CameraController? _camController;
  Timer? _timer;
  int _elapsedSeconds = 0;
  int _answerStartMs = 0;
  bool _paused = false;
  bool _recordingAnswer = false;
  bool _submitting = false;
  String _liveTranscript = '';
  String _detectedLang = 'bilingual';
  bool _urduTtsWarning = false;
  String? _cameraWarning;
  String _framingHint = '3s capture ready';

  @override
  void initState() {
    super.initState();
    _landmarkDetector = MlKitLandmarkDetector();
    _framing = CameraFramingService(
      detector: _landmarkDetector,
      minIntervalMs: 500,
      captureIntervalMs: 3000,
    );
    _captureService = ConfidenceCaptureService(
      framingService: _framing,
      sendObservations: (body) => ref.read(apiClientProvider).sendVisualObservations(body),
      captureInterval: const Duration(seconds: 3),
    );
    _setupRoom();
  }

  Future<void> _setupRoom() async {
    await _tts.init();
    final active = ref.read(activeInterviewProvider);
    if (active.sessionId != null) {
      _ws.connect(ref.read(backendUrlProvider), active.sessionId!, (_) {});
    }
    if (active.cameraEnabled) {
      try {
        final cams = await availableCameras();
        if (cams.isEmpty) {
          _framing.markCameraInterrupted('No device camera found.');
          if (mounted) setState(() => _cameraWarning = 'No camera detected — continuing audio-only.');
        } else {
          final front = cams.firstWhere(
            (c) => c.lensDirection == CameraLensDirection.front,
            orElse: () => cams.first,
          );
          _camController = CameraController(
            front,
            ResolutionPreset.low,
            enableAudio: false,
            imageFormatGroup: defaultTargetPlatform == TargetPlatform.android
                ? ImageFormatGroup.nv21
                : ImageFormatGroup.bgra8888,
          );
          await _camController!.initialize();
          await _camController!.startImageStream((img) {
            if (!_paused && mounted) {
              unawaited(
                _framing.processCameraImage(
                  img,
                  _elapsedSeconds * 1000,
                  sensorOrientation: front.sensorOrientation,
                  isFrontCamera: front.lensDirection == CameraLensDirection.front,
                ),
              );
            }
          });
          if (active.sessionId != null) {
            final firstQId = active.questions.isNotEmpty
                ? active.questions.first['question_id'] as String?
                : null;
            _captureService.start(
              sessionId: active.sessionId!,
              questionId: firstQId,
              elapsedMsProvider: () => _elapsedSeconds * 1000,
              onCaptureTick: _handleCaptureTick,
            );
          }
          if (mounted) setState(() {});
        }
      } on CameraException catch (e) {
        _framing.markCameraInterrupted('Camera error: ${e.description ?? e.code}');
        if (mounted) {
          setState(() => _cameraWarning = 'Camera unavailable (${e.code}). Audio coaching remains active.');
        }
      } catch (e) {
        _framing.markCameraInterrupted('Camera error: $e');
        if (mounted) {
          setState(() => _cameraWarning = 'Camera stream interrupted. Audio coaching remains active.');
        }
      }
    }

    _timer = Timer.periodic(const Duration(seconds: 1), (_) {
      if (!_paused && mounted) {
        setState(() => _elapsedSeconds++);
      }
    });

    await _speakCurrentQuestion();
  }

  void _handleCaptureTick(Map<String, dynamic> obs) {
    if (!mounted) return;
    final flags = List<String>.from((obs['quality_flags'] as List?) ?? const []);
    final posture = (obs['body_features'] as Map?)?['sitting_posture_status'] as String? ?? 'unavailable';
    String hint;
    if (flags.contains('camera_obstructed')) {
      hint = 'Camera obstructed';
    } else if (flags.contains('low_lighting')) {
      hint = 'Low lighting detected';
    } else if (flags.contains('face_outside_frame')) {
      hint = 'Face outside frame';
    } else if (flags.contains('poor_framing')) {
      hint = 'Center your face in frame';
    } else {
      hint = 'Framing OK • Posture: $posture';
    }
    setState(() => _framingHint = hint);
  }

  Future<void> _speakCurrentQuestion() async {
    final active = ref.read(activeInterviewProvider);
    if (active.currentIndex >= active.questions.length) return;
    final q = active.questions[active.currentIndex];
    final spoken = await _tts.speakQuestion(
      englishText: q['question'] as String,
      urduText: q['question_ur'] as String?,
      languageMode: active.languagePreference,
    );
    if (mounted) {
      setState(() => _urduTtsWarning = !spoken && active.languagePreference == 'ur');
    }
  }

  Future<void> _toggleRecordAnswer() async {
    final active = ref.read(activeInterviewProvider);
    if (active.currentIndex >= active.questions.length) return;
    final q = active.questions[active.currentIndex];
    final qId = q['question_id'] as String;

    if (!_recordingAnswer) {
      _answerStartMs = _elapsedSeconds * 1000;
      await _tts.stop();
      final path = await _audio.startAnswerRecording(qId);
      if (path != null && mounted) {
        setState(() => _recordingAnswer = true);
      }
    } else {
      setState(() => _submitting = true);
      final wavPath = await _audio.stopAnswerRecording();
      setState(() => _recordingAnswer = false);
      await _submitCurrentAnswer(qId: qId, wavPath: wavPath);
    }
  }

  Future<void> _submitCurrentAnswer({required String qId, String? wavPath, bool skipped = false}) async {
    final active = ref.read(activeInterviewProvider);
    final api = ref.read(apiClientProvider);
    final endMs = _elapsedSeconds * 1000;

    try {
      String transcriptText = _textReplyCtrl.text.trim();
      Map<String, dynamic>? speechMetrics;

      if (!skipped && wavPath != null) {
        try {
          final tr = await api.transcribeAudio(
            sessionId: active.sessionId!,
            languageMode: active.languagePreference,
            wavFilePath: wavPath,
            fallbackText: transcriptText.isNotEmpty ? transcriptText : null,
          );
          final tObj = Map<String, dynamic>.from(tr['transcript'] as Map);
          transcriptText = tObj['original_transcript'] as String? ?? '';
          _detectedLang = tObj['primary_language'] as String? ?? 'unknown';
          if (tr['speech_metrics'] != null) {
            speechMetrics = Map<String, dynamic>.from(tr['speech_metrics'] as Map);
          }
        } catch (_) {}
      }

      if (mounted) {
        setState(() => _liveTranscript = transcriptText);
      }

      final ansRes = await api.submitAnswer({
        'session_id': active.sessionId!,
        'question_id': qId,
        'answer_start_ms': _answerStartMs,
        'answer_end_ms': endMs < _answerStartMs ? _answerStartMs + 1000 : endMs,
        'skipped': skipped,
        'transcript_text': transcriptText,
        'language_mode': active.languagePreference,
        if (speechMetrics != null) 'speech_metrics': speechMetrics,
      });

      if (active.cameraEnabled) {
        await _captureService.flushPending(
          questionId: qId,
          answerId: ansRes['answer_id'] as String?,
        );
      }

      _textReplyCtrl.clear();
      ref.read(activeInterviewProvider.notifier).advanceQuestion();
      final nextState = ref.read(activeInterviewProvider);
      if (nextState.currentIndex >= nextState.questions.length) {
        await _finishInterview(early: false);
      } else {
        final nextQId = nextState.questions[nextState.currentIndex]['question_id'] as String?;
        _captureService.updateQuestionId(nextQId);
        await _speakCurrentQuestion();
      }
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<void> _finishInterview({required bool early}) async {
    await _captureService.stop(flush: true);
    final active = ref.read(activeInterviewProvider);
    final api = ref.read(apiClientProvider);
    await api.evaluateSession(active.sessionId!);
    await api.completeSession(active.sessionId!, endedEarly: early);
    final rep = await api.generateReport(
      active.sessionId!,
      reportLanguage: active.languagePreference == 'auto' ? 'bilingual' : active.languagePreference,
    );
    ref.read(activeInterviewProvider.notifier).setLatestReport(rep);
    if (mounted) context.go('/interview-completion');
  }

  @override
  void dispose() {
    _timer?.cancel();
    unawaited(_captureService.dispose());
    if (_camController?.value.isStreamingImages == true) {
      unawaited(_camController!.stopImageStream().catchError((_) {}));
    }
    _camController?.dispose();
    unawaited(_landmarkDetector.dispose());
    _audio.dispose();
    _tts.stop();
    _ws.dispose();
    _textReplyCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final active = ref.watch(activeInterviewProvider);
    final total = active.questions.length;
    final idx = active.currentIndex;
    final currentQ = idx < total ? active.questions[idx] : null;

    return Scaffold(
      appBar: AppBar(
        title: Text('Question ${idx + 1} of $total'),
        actions: [
          Center(
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 12),
              child: Text(
                '${(_elapsedSeconds ~/ 60).toString().padLeft(2, '0')}:${(_elapsedSeconds % 60).toString().padLeft(2, '0')}',
                style: const TextStyle(fontWeight: FontWeight.bold),
              ),
            ),
          ),
          IconButton(
            icon: const Icon(Icons.subtitles),
            onPressed: () => context.push('/live-transcript', extra: _liveTranscript),
          ),
          IconButton(
            icon: const Icon(Icons.timeline),
            onPressed: () => context.push('/interview-progress'),
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          LinearProgressIndicator(value: total > 0 ? (idx / total) : 0),
          const SizedBox(height: 12),
          if (active.cameraEnabled) ...[
            SizedBox(
              height: 180,
              child: _camController != null && _camController!.value.isInitialized
                  ? ClipRRect(
                      borderRadius: BorderRadius.circular(14),
                      child: CameraPreview(_camController!),
                    )
                  : Card(
                      child: Center(
                        child: Text(_cameraWarning ?? 'Camera Active (Preview initializing)'),
                      ),
                    ),
            ),
            const SizedBox(height: 6),
            Text(
              _cameraWarning ?? _framingHint,
              style: Theme.of(context).textTheme.bodySmall,
              textAlign: TextAlign.center,
            ),
          ],
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      const CircleAvatar(child: Icon(Icons.smart_toy)),
                      const SizedBox(width: 10),
                      Text('AI Interviewer (${currentQ?['category'] ?? ''})'),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Text(
                    currentQ?['question'] as String? ?? 'Completing session...',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  if (currentQ?['question_ur'] != null) ...[
                    const SizedBox(height: 8),
                    Text('${currentQ!['question_ur']}', style: Theme.of(context).textTheme.bodyMedium),
                  ],
                  if (_urduTtsWarning)
                    const Padding(
                      padding: EdgeInsets.only(top: 6),
                      child: Text(
                        'Urdu system TTS voice unavailable on this device — showing Urdu text.',
                        style: TextStyle(fontSize: 12),
                      ),
                    ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 10),
          BilingualTranscriptWidget(
            originalTranscript: _liveTranscript,
            primaryLanguage: _detectedLang,
          ),
          if (active.textOnlyMode) ...[
            const SizedBox(height: 10),
            TextField(
              controller: _textReplyCtrl,
              maxLines: 3,
              decoration: const InputDecoration(labelText: 'Type your answer (English, Urdu, or Roman Urdu)'),
            ),
          ],
          const SizedBox(height: 16),
          if (!active.textOnlyMode)
            FilledButton.icon(
              onPressed: _submitting ? null : _toggleRecordAnswer,
              icon: Icon(_recordingAnswer ? Icons.stop : Icons.mic),
              label: Text(_recordingAnswer ? 'Stop & Submit Spoken Answer' : 'Start Recording Answer'),
            )
          else
            FilledButton(
              onPressed: _submitting || currentQ == null
                  ? null
                  : () => _submitCurrentAnswer(qId: currentQ['question_id'] as String),
              child: const Text('Submit Text Answer'),
            ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            children: [
              OutlinedButton.icon(
                onPressed: () {
                  setState(() => _paused = !_paused);
                  if (_paused) {
                    _captureService.pause();
                  } else {
                    _captureService.resume();
                  }
                },
                icon: Icon(_paused ? Icons.play_arrow : Icons.pause),
                label: Text(_paused ? 'Resume' : 'Pause'),
              ),
              OutlinedButton.icon(
                onPressed: _speakCurrentQuestion,
                icon: const Icon(Icons.replay),
                label: const Text('Repeat'),
              ),
              OutlinedButton(
                onPressed: currentQ == null || _submitting
                    ? null
                    : () => _submitCurrentAnswer(qId: currentQ['question_id'] as String, skipped: true),
                child: const Text('Skip'),
              ),
              TextButton(
                onPressed: _submitting ? null : () => _finishInterview(early: true),
                child: const Text('End Interview'),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
