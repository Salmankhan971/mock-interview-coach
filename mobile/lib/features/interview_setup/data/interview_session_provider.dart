import 'package:flutter_riverpod/flutter_riverpod.dart';

class ActiveInterviewState {
  const ActiveInterviewState({
    this.resumeId,
    this.structuredCv,
    this.cvAnalysis,
    this.sessionId,
    this.openingPrompt = '',
    this.questions = const [],
    this.currentIndex = 0,
    this.languagePreference = 'bilingual',
    this.cameraEnabled = true,
    this.textOnlyMode = false,
    this.cameraConsent = false,
    this.microphoneConsent = false,
    this.latestReport,
  });

  final String? resumeId;
  final Map<String, dynamic>? structuredCv;
  final Map<String, dynamic>? cvAnalysis;
  final String? sessionId;
  final String openingPrompt;
  final List<Map<String, dynamic>> questions;
  final int currentIndex;
  final String languagePreference;
  final bool cameraEnabled;
  final bool textOnlyMode;
  final bool cameraConsent;
  final bool microphoneConsent;
  final Map<String, dynamic>? latestReport;

  ActiveInterviewState copyWith({
    String? resumeId,
    Map<String, dynamic>? structuredCv,
    Map<String, dynamic>? cvAnalysis,
    String? sessionId,
    String? openingPrompt,
    List<Map<String, dynamic>>? questions,
    int? currentIndex,
    String? languagePreference,
    bool? cameraEnabled,
    bool? textOnlyMode,
    bool? cameraConsent,
    bool? microphoneConsent,
    Map<String, dynamic>? latestReport,
  }) {
    return ActiveInterviewState(
      resumeId: resumeId ?? this.resumeId,
      structuredCv: structuredCv ?? this.structuredCv,
      cvAnalysis: cvAnalysis ?? this.cvAnalysis,
      sessionId: sessionId ?? this.sessionId,
      openingPrompt: openingPrompt ?? this.openingPrompt,
      questions: questions ?? this.questions,
      currentIndex: currentIndex ?? this.currentIndex,
      languagePreference: languagePreference ?? this.languagePreference,
      cameraEnabled: cameraEnabled ?? this.cameraEnabled,
      textOnlyMode: textOnlyMode ?? this.textOnlyMode,
      cameraConsent: cameraConsent ?? this.cameraConsent,
      microphoneConsent: microphoneConsent ?? this.microphoneConsent,
      latestReport: latestReport ?? this.latestReport,
    );
  }
}

class ActiveInterviewNotifier extends StateNotifier<ActiveInterviewState> {
  ActiveInterviewNotifier() : super(const ActiveInterviewState());

  void setResume(String resumeId, Map<String, dynamic> structuredCv) {
    state = state.copyWith(resumeId: resumeId, structuredCv: structuredCv);
  }

  void setCvAnalysis(Map<String, dynamic> analysis) {
    state = state.copyWith(cvAnalysis: analysis);
  }

  void setGeneratedSession({
    required String sessionId,
    required String openingPrompt,
    required List<Map<String, dynamic>> questions,
    required String languagePreference,
    required bool cameraEnabled,
    required bool textOnlyMode,
  }) {
    state = state.copyWith(
      sessionId: sessionId,
      openingPrompt: openingPrompt,
      questions: questions,
      currentIndex: 0,
      languagePreference: languagePreference,
      cameraEnabled: cameraEnabled,
      textOnlyMode: textOnlyMode,
    );
  }

  void setConsent({bool? cameraConsent, bool? microphoneConsent}) {
    state = state.copyWith(
      cameraConsent: cameraConsent ?? state.cameraConsent,
      microphoneConsent: microphoneConsent ?? state.microphoneConsent,
    );
  }

  void advanceQuestion() {
    state = state.copyWith(currentIndex: state.currentIndex + 1);
  }

  void setLatestReport(Map<String, dynamic> report) {
    state = state.copyWith(latestReport: report);
  }
}

final activeInterviewProvider =
    StateNotifierProvider<ActiveInterviewNotifier, ActiveInterviewState>(
  (ref) => ActiveInterviewNotifier(),
);
