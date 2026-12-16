import 'dart:typed_data';
import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../config/app_config.dart';

class ApiClient {
  ApiClient(this._ref) {
    _dio = Dio(
      BaseOptions(
        baseUrl: _ref.read(backendUrlProvider),
        connectTimeout: const Duration(seconds: 15),
        receiveTimeout: const Duration(seconds: 90),
      ),
    );
    _dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) async {
          options.baseUrl = _ref.read(backendUrlProvider);
          final token = await _ref.read(secureStorageProvider).getToken();
          if (token != null && token.isNotEmpty) {
            options.headers['Authorization'] = 'Bearer $token';
          }
          handler.next(options);
        },
      ),
    );
  }

  final Ref _ref;
  late final Dio _dio;

  Future<Map<String, dynamic>> health() async {
    final res = await _dio.get('/api/health');
    return Map<String, dynamic>.from(res.data);
  }

  Future<Map<String, dynamic>> register(String email, String password, String fullName) async {
    final res = await _dio.post('/api/auth/register', data: {
      'email': email,
      'password': password,
      'full_name': fullName,
    });
    return Map<String, dynamic>.from(res.data);
  }

  Future<Map<String, dynamic>> login(String email, String password) async {
    final res = await _dio.post('/api/auth/login', data: {
      'email': email,
      'password': password,
    });
    return Map<String, dynamic>.from(res.data);
  }

  Future<Map<String, dynamic>> uploadResume(String filePath, String filename) async {
    final form = FormData.fromMap({
      'file': await MultipartFile.fromFile(filePath, filename: filename),
    });
    final res = await _dio.post('/api/resumes/upload', data: form);
    return Map<String, dynamic>.from(res.data);
  }

  Future<Map<String, dynamic>> extractResume(String resumeId) async {
    final res = await _dio.post('/api/resumes/extract', data: {'resume_id': resumeId});
    return Map<String, dynamic>.from(res.data);
  }

  Future<Map<String, dynamic>> confirmResume(String resumeId, Map<String, dynamic> data) async {
    final res = await _dio.post('/api/resumes/confirm', data: {
      'resume_id': resumeId,
      'confirmed_data': data,
    });
    return Map<String, dynamic>.from(res.data);
  }

  Future<Map<String, dynamic>> analyzeResume(String resumeId) async {
    final res = await _dio.post('/api/resumes/analyze', data: {'resume_id': resumeId});
    return Map<String, dynamic>.from(res.data);
  }

  Future<void> deleteResume(String resumeId) async {
    await _dio.delete('/api/resumes/$resumeId');
  }

  Future<Map<String, dynamic>> generateInterview({
    String? resumeId,
    required String jobRole,
    required String experienceLevel,
    required String interviewType,
    required int durationMinutes,
    required String difficulty,
    required String languagePreference,
  }) async {
    final res = await _dio.post('/api/interviews/generate', data: {
      'resume_id': resumeId,
      'job_role': jobRole,
      'experience_level': experienceLevel,
      'interview_type': interviewType,
      'duration_minutes': durationMinutes,
      'difficulty': difficulty,
      'language_preference': languagePreference,
    });
    return Map<String, dynamic>.from(res.data);
  }

  Future<Map<String, dynamic>> startInterview(String sessionId, Map<String, dynamic> consent) async {
    final res = await _dio.post('/api/interviews/start', data: {
      'session_id': sessionId,
      'consent': consent,
    });
    return Map<String, dynamic>.from(res.data);
  }

  Future<Map<String, dynamic>> transcribeAudio({
    required String sessionId,
    required String languageMode,
    String? wavFilePath,
    String? fallbackText,
  }) async {
    final map = <String, dynamic>{
      'session_id': sessionId,
      'language_mode': languageMode,
      if (fallbackText != null) 'fallback_text': fallbackText,
    };
    if (wavFilePath != null) {
      map['audio'] = await MultipartFile.fromFile(wavFilePath, filename: 'answer.wav');
    }
    final res = await _dio.post('/api/interviews/transcribe', data: FormData.fromMap(map));
    return Map<String, dynamic>.from(res.data);
  }

  Future<Map<String, dynamic>> submitAnswer(Map<String, dynamic> body) async {
    final res = await _dio.post('/api/interviews/answer', data: body);
    return Map<String, dynamic>.from(res.data);
  }

  Future<Map<String, dynamic>> sendVisualObservations(Map<String, dynamic> body) async {
    final res = await _dio.post('/api/interviews/visual-observations', data: body);
    return Map<String, dynamic>.from(res.data);
  }

  Future<Map<String, dynamic>> getConfidenceAnalysis(String sessionId) async {
    final res = await _dio.get('/api/interviews/$sessionId/confidence-analysis');
    return Map<String, dynamic>.from(res.data);
  }

  Future<Map<String, dynamic>> evaluateSession(String sessionId) async {
    final res = await _dio.post('/api/interviews/evaluate', data: {'session_id': sessionId});
    return Map<String, dynamic>.from(res.data);
  }

  Future<Map<String, dynamic>> completeSession(String sessionId, {bool endedEarly = false}) async {
    final res = await _dio.post('/api/interviews/complete', data: {
      'session_id': sessionId,
      'ended_early': endedEarly,
    });
    return Map<String, dynamic>.from(res.data);
  }

  Future<Map<String, dynamic>> generateReport(String sessionId, {String reportLanguage = 'bilingual'}) async {
    final res = await _dio.post('/api/interviews/report', data: {
      'session_id': sessionId,
      'report_language': reportLanguage,
    });
    return Map<String, dynamic>.from(res.data);
  }

  Future<Map<String, dynamic>> getHistory() async {
    final res = await _dio.get('/api/interviews/history');
    return Map<String, dynamic>.from(res.data);
  }

  Future<Map<String, dynamic>> getDashboardProgress() async {
    final res = await _dio.get('/api/dashboard/progress');
    return Map<String, dynamic>.from(res.data);
  }

  Future<Map<String, dynamic>> getReportJson(String sessionId) async {
    final res = await _dio.get('/api/interviews/$sessionId/report', queryParameters: {'format': 'json'});
    return Map<String, dynamic>.from(res.data);
  }

  Future<Uint8List> downloadReportPdf(String sessionId) async {
    final res = await _dio.get<List<int>>(
      '/api/interviews/$sessionId/report',
      queryParameters: {'format': 'pdf'},
      options: Options(responseType: ResponseType.bytes),
    );
    return Uint8List.fromList(res.data ?? []);
  }

  Future<void> deleteSession(String sessionId) async {
    await _dio.delete('/api/interviews/$sessionId');
  }
}

final apiClientProvider = Provider<ApiClient>((ref) => ApiClient(ref));
