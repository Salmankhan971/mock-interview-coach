import 'package:camera/camera.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/api_client.dart';
import '../../interview_setup/data/interview_session_provider.dart';

class CameraPreviewScreen extends ConsumerStatefulWidget {
  const CameraPreviewScreen({super.key});

  @override
  ConsumerState<CameraPreviewScreen> createState() => _CameraPreviewScreenState();
}

class _CameraPreviewScreenState extends ConsumerState<CameraPreviewScreen> {
  CameraController? _controller;
  bool _consentChecked = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _initCam();
  }

  Future<void> _initCam() async {
    try {
      final cams = await availableCameras();
      final front = cams.firstWhere(
        (c) => c.lensDirection == CameraLensDirection.front,
        orElse: () => cams.first,
      );
      _controller = CameraController(front, ResolutionPreset.medium, enableAudio: false);
      await _controller!.initialize();
      if (mounted) setState(() {});
    } catch (e) {
      if (mounted) setState(() => _error = 'Camera preview unavailable: $e');
    }
  }

  @override
  void dispose() {
    _controller?.dispose();
    super.dispose();
  }

  Future<void> _startInterview() async {
    final active = ref.read(activeInterviewProvider);
    await ref.read(apiClientProvider).startInterview(active.sessionId!, {
      'camera_consent': true,
      'microphone_consent': active.microphoneConsent,
      'camera_analysis_enabled': true,
      'text_only_mode': false,
    });
    if (mounted) context.go('/live-interview');
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Camera Preview & Consent')),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Expanded(
              child: _controller != null && _controller!.value.isInitialized
                  ? ClipRRect(
                      borderRadius: BorderRadius.circular(16),
                      child: CameraPreview(_controller!),
                    )
                  : Center(child: Text(_error ?? 'Initializing camera preview...')),
            ),
            const SizedBox(height: 12),
            CheckboxListTile(
              value: _consentChecked,
              onChanged: (v) => setState(() => _consentChecked = v ?? false),
              title: const Text('I consent to live microphone & framing analysis (no raw video stored).'),
            ),
            FilledButton(
              onPressed: _consentChecked ? _startInterview : null,
              child: const Text('Start Live Interview'),
            ),
          ],
        ),
      ),
    );
  }
}
