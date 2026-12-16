import 'package:flutter_tts/flutter_tts.dart';

class InterviewerTtsService {
  final FlutterTts _tts = FlutterTts();
  bool urduSupported = false;

  Future<void> init() async {
    await _tts.setSpeechRate(0.48);
    await _tts.setPitch(1.0);
    try {
      final avail = await _tts.isLanguageAvailable('ur-PK');
      urduSupported = avail == true || avail == 1;
    } catch (_) {
      urduSupported = false;
    }
  }

  Future<bool> speakQuestion({
    required String englishText,
    String? urduText,
    required String languageMode,
  }) async {
    await _tts.stop();
    if (languageMode == 'ur') {
      if (urduSupported && urduText != null && urduText.isNotEmpty) {
        await _tts.setLanguage('ur-PK');
        await _tts.speak(urduText);
        return true;
      }
      // Graceful fallback: Urdu TTS absent on device -> caller displays RTL text
      return false;
    }
    await _tts.setLanguage('en-US');
    await _tts.speak(englishText);
    return true;
  }

  Future<void> stop() => _tts.stop();
}
