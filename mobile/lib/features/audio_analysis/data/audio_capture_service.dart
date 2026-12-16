import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';

class AudioCaptureService {
  final AudioRecorder _recorder = AudioRecorder();
  bool isRecording = false;
  String? _currentPath;

  Future<bool> hasPermission() => _recorder.hasPermission();

  Future<String?> startAnswerRecording(String questionId) async {
    if (!await _recorder.hasPermission()) {
      return null;
    }
    final dir = await getTemporaryDirectory();
    _currentPath = '${dir.path}/answer_$questionId.wav';
    await _recorder.start(
      const RecordConfig(
        encoder: AudioEncoder.wav,
        sampleRate: 16000,
        numChannels: 1,
      ),
      path: _currentPath!,
    );
    isRecording = true;
    return _currentPath;
  }

  Future<String?> stopAnswerRecording() async {
    if (!isRecording) return null;
    isRecording = false;
    return await _recorder.stop();
  }

  Future<void> dispose() async {
    if (isRecording) {
      await _recorder.stop();
    }
    await _recorder.dispose();
  }
}
