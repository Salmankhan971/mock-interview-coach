import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/config/app_config.dart';
import '../../../core/network/api_client.dart';

class AuthState {
  const AuthState({
    this.isAuthenticated = false,
    this.isLoading = false,
    this.userId,
    this.email,
    this.fullName,
    this.error,
  });

  final bool isAuthenticated;
  final bool isLoading;
  final String? userId;
  final String? email;
  final String? fullName;
  final String? error;

  AuthState copyWith({
    bool? isAuthenticated,
    bool? isLoading,
    String? userId,
    String? email,
    String? fullName,
    String? error,
  }) {
    return AuthState(
      isAuthenticated: isAuthenticated ?? this.isAuthenticated,
      isLoading: isLoading ?? this.isLoading,
      userId: userId ?? this.userId,
      email: email ?? this.email,
      fullName: fullName ?? this.fullName,
      error: error,
    );
  }
}

class AuthNotifier extends StateNotifier<AuthState> {
  AuthNotifier(this._ref) : super(const AuthState());

  final Ref _ref;

  Future<void> restoreSession() async {
    final storage = _ref.read(secureStorageProvider);
    final url = await storage.getBackendUrl();
    _ref.read(backendUrlProvider.notifier).state = url;
    final token = await storage.getToken();
    if (token != null && token.isNotEmpty) {
      state = AuthState(
        isAuthenticated: true,
        email: await storage.getEmail(),
        fullName: await storage.getFullName(),
      );
    }
  }

  Future<bool> login(String email, String password) async {
    final backendUrl = _ref.read(backendUrlProvider);
    if (!AppConfig.isBackendUrlAllowed(backendUrl)) {
      state = state.copyWith(
        isLoading: false,
        error: 'Plain HTTP is blocked in release builds. Configure an HTTPS backend URL in Settings.',
      );
      return false;
    }
    state = state.copyWith(isLoading: true, error: null);
    try {
      final res = await _ref.read(apiClientProvider).login(email, password);
      await _ref.read(secureStorageProvider).saveSession(
            token: res['access_token'] as String,
            email: res['email'] as String,
            fullName: res['full_name'] as String,
          );
      state = AuthState(
        isAuthenticated: true,
        userId: res['user_id'] as String?,
        email: res['email'] as String?,
        fullName: res['full_name'] as String?,
      );
      return true;
    } catch (e) {
      state = state.copyWith(isLoading: false, error: e.toString());
      return false;
    }
  }

  Future<bool> register(String email, String password, String fullName) async {
    final backendUrl = _ref.read(backendUrlProvider);
    if (!AppConfig.isBackendUrlAllowed(backendUrl)) {
      state = state.copyWith(
        isLoading: false,
        error: 'Plain HTTP is blocked in release builds. Configure an HTTPS backend URL in Settings.',
      );
      return false;
    }
    state = state.copyWith(isLoading: true, error: null);
    try {
      final res = await _ref.read(apiClientProvider).register(email, password, fullName);
      await _ref.read(secureStorageProvider).saveSession(
            token: res['access_token'] as String,
            email: res['email'] as String,
            fullName: res['full_name'] as String,
          );
      state = AuthState(
        isAuthenticated: true,
        userId: res['user_id'] as String?,
        email: res['email'] as String?,
        fullName: res['full_name'] as String?,
      );
      return true;
    } catch (e) {
      state = state.copyWith(isLoading: false, error: e.toString());
      return false;
    }
  }

  Future<void> logout() async {
    await _ref.read(secureStorageProvider).clearAuth();
    state = const AuthState();
  }
}

final authProvider = StateNotifierProvider<AuthNotifier, AuthState>((ref) => AuthNotifier(ref));
