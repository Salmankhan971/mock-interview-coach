import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class AppConfig {
  // Default points to Android emulator host loopback; configurable in Settings for real LAN devices.
  static const String defaultBackendUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://10.0.2.2:8000',
  );

  /// In release builds, plain HTTP is blocked except for local loopback hosts.
  static bool isBackendUrlAllowed(String url) {
    final uri = Uri.tryParse(url.trim());
    if (uri == null || !uri.hasScheme) return false;
    if (uri.scheme.toLowerCase() == 'https') return true;
    if (!kReleaseMode) return true;
    final host = uri.host.toLowerCase();
    return host == 'localhost' || host == '127.0.0.1' || host == '10.0.2.2';
  }
}

class SecureStorageService {
  final FlutterSecureStorage _storage = const FlutterSecureStorage();
  static const _tokenKey = 'auth_access_token';
  static const _backendUrlKey = 'backend_base_url';
  static const _userEmailKey = 'user_email';
  static const _userNameKey = 'user_full_name';

  Future<void> saveSession({
    required String token,
    required String email,
    required String fullName,
  }) async {
    await _storage.write(key: _tokenKey, value: token);
    await _storage.write(key: _userEmailKey, value: email);
    await _storage.write(key: _userNameKey, value: fullName);
  }

  Future<String?> getToken() => _storage.read(key: _tokenKey);
  Future<String?> getEmail() => _storage.read(key: _userEmailKey);
  Future<String?> getFullName() => _storage.read(key: _userNameKey);

  Future<void> saveBackendUrl(String url) => _storage.write(key: _backendUrlKey, value: url);
  Future<String> getBackendUrl() async =>
      (await _storage.read(key: _backendUrlKey)) ?? AppConfig.defaultBackendUrl;

  Future<void> clearAuth() async {
    await _storage.delete(key: _tokenKey);
    await _storage.delete(key: _userEmailKey);
    await _storage.delete(key: _userNameKey);
  }
}

final secureStorageProvider = Provider<SecureStorageService>((ref) => SecureStorageService());
final backendUrlProvider = StateProvider<String>((ref) => AppConfig.defaultBackendUrl);
