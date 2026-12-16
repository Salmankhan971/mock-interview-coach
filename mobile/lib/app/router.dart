import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../features/authentication/presentation/login_screen.dart';
import '../features/authentication/presentation/register_screen.dart';
import '../features/dashboard/presentation/home_dashboard_screen.dart';
import '../features/interview_reports/presentation/final_report_screen.dart';
import '../features/interview_reports/presentation/interview_history_screen.dart';
import '../features/interview_reports/presentation/pdf_viewer_screen.dart';
import '../features/interview_reports/presentation/presentation_analysis_screen.dart';
import '../features/interview_reports/presentation/question_analysis_screen.dart';
import '../features/interview_reports/presentation/speech_analysis_screen.dart';
import '../features/interview_room/presentation/camera_preview_screen.dart';
import '../features/interview_room/presentation/interview_completion_screen.dart';
import '../features/interview_room/presentation/interview_progress_screen.dart';
import '../features/interview_room/presentation/live_interview_screen.dart';
import '../features/interview_room/presentation/live_transcript_screen.dart';
import '../features/interview_room/presentation/permission_screens.dart';
import '../features/interview_setup/presentation/interview_setup_screen.dart';
import '../features/onboarding/presentation/onboarding_screen.dart';
import '../features/onboarding/presentation/splash_screen.dart';
import '../features/profile/presentation/profile_screen.dart';
import '../features/progress/presentation/improvement_plan_screen.dart';
import '../features/resume_analysis/presentation/cv_analysis_screen.dart';
import '../features/resume_upload/presentation/cv_upload_screen.dart';
import '../features/settings/presentation/settings_screen.dart';

final appRouterProvider = Provider<GoRouter>((ref) {
  return GoRouter(
    initialLocation: '/',
    routes: [
      GoRoute(path: '/', builder: (_, __) => const SplashScreen()),
      GoRoute(path: '/onboarding', builder: (_, __) => const OnboardingScreen()),
      GoRoute(path: '/login', builder: (_, __) => const LoginScreen()),
      GoRoute(path: '/register', builder: (_, __) => const RegisterScreen()),
      GoRoute(path: '/home', builder: (_, __) => const HomeDashboardScreen()),
      GoRoute(path: '/cv-upload', builder: (_, __) => const CvUploadScreen()),
      GoRoute(path: '/cv-analysis', builder: (_, __) => const CvAnalysisScreen()),
      GoRoute(path: '/interview-setup', builder: (_, __) => const InterviewSetupScreen()),
      GoRoute(path: '/mic-permission', builder: (_, __) => const MicrophonePermissionScreen()),
      GoRoute(path: '/camera-permission', builder: (_, __) => const CameraPermissionScreen()),
      GoRoute(path: '/camera-preview', builder: (_, __) => const CameraPreviewScreen()),
      GoRoute(path: '/live-interview', builder: (_, __) => const LiveInterviewScreen()),
      GoRoute(
        path: '/live-transcript',
        builder: (_, state) => LiveTranscriptScreen(transcript: (state.extra as String?) ?? ''),
      ),
      GoRoute(path: '/interview-progress', builder: (_, __) => const InterviewProgressScreen()),
      GoRoute(path: '/interview-completion', builder: (_, __) => const InterviewCompletionScreen()),
      GoRoute(path: '/question-analysis', builder: (_, __) => const QuestionAnalysisScreen()),
      GoRoute(path: '/presentation-analysis', builder: (_, __) => const PresentationAnalysisScreen()),
      GoRoute(path: '/speech-analysis', builder: (_, __) => const SpeechAnalysisScreen()),
      GoRoute(path: '/final-report', builder: (_, __) => const FinalReportScreen()),
      GoRoute(
        path: '/pdf-viewer',
        builder: (_, state) => PdfViewerScreen(sessionId: (state.extra as String?) ?? ''),
      ),
      GoRoute(path: '/history', builder: (_, __) => const InterviewHistoryScreen()),
      GoRoute(path: '/improvement-plan', builder: (_, __) => const ImprovementPlanScreen()),
      GoRoute(path: '/profile', builder: (_, __) => const ProfileScreen()),
      GoRoute(path: '/settings', builder: (_, __) => const SettingsScreen()),
    ],
  );
});
