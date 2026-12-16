import 'dart:convert';
import 'package:web_socket_channel/io.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../config/app_config.dart';

class InterviewWsClient {
  WebSocketChannel? _channel;

  Future<void> connect(
    String baseUrl,
    String sessionId,
    void Function(Map<String, dynamic>) onMessage, {
    String? token,
  }) async {
    final resolvedToken = token ?? await SecureStorageService().getToken();
    final wsBase = baseUrl.replaceFirst('https://', 'wss://').replaceFirst('http://', 'ws://');
    final uri = Uri.parse('$wsBase/ws/interviews/$sessionId');
    final headers = (resolvedToken != null && resolvedToken.isNotEmpty)
        ? {'Authorization': 'Bearer $resolvedToken'}
        : <String, dynamic>{};
    _channel = IOWebSocketChannel.connect(uri, headers: headers);
    _channel!.stream.listen((event) {
      try {
        final decoded = jsonDecode(event as String);
        if (decoded is Map<String, dynamic>) {
          onMessage(decoded);
        }
      } catch (_) {}
    });
  }

  void sendTranscriptPartial(String text) {
    _channel?.sink.add(jsonEncode({'type': 'transcript_partial', 'text': text}));
  }

  void sendVisualHeartbeat(int timestampMs, bool faceVisible) {
    _channel?.sink.add(jsonEncode({
      'type': 'visual_frame_metrics',
      'timestamp_ms': timestampMs,
      'face_visible': faceVisible,
    }));
  }

  void dispose() {
    _channel?.sink.close();
    _channel = null;
  }
}
