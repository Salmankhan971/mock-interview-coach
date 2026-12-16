import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/api_client.dart';
import '../data/interview_session_provider.dart';

class InterviewSetupScreen extends ConsumerStatefulWidget {
  const InterviewSetupScreen({super.key});

  @override
  ConsumerState<InterviewSetupScreen> createState() => _InterviewSetupScreenState();
}

class _InterviewSetupScreenState extends ConsumerState<InterviewSetupScreen> {
  final _roleCtrl = TextEditingController(text: 'Software Engineer');
  String _experience = 'entry';
  String _category = 'mixed';
  String _difficulty = 'adaptive';
  int _duration = 15;
  String _language = 'bilingual';
  bool _textOnly = false;
  bool _cameraEnabled = true;
  bool _generating = false;
  String? _error;

  @override
  void dispose() {
    _roleCtrl.dispose();
    super.dispose();
  }

  Future<void> _generateAndProceed() async {
    setState(() {
      _generating = true;
      _error = null;
    });
    try {
      final active = ref.read(activeInterviewProvider);
      final res = await ref.read(apiClientProvider).generateInterview(
            resumeId: active.resumeId,
            jobRole: _roleCtrl.text.trim(),
            experienceLevel: _experience,
            interviewType: _category,
            durationMinutes: _duration,
            difficulty: _difficulty,
            languagePreference: _language,
          );
      final plan = Map<String, dynamic>.from(res['plan'] as Map);
      final qs = List<Map<String, dynamic>>.from(
        (plan['questions'] as List).map((e) => Map<String, dynamic>.from(e as Map)),
      );
      ref.read(activeInterviewProvider.notifier).setGeneratedSession(
            sessionId: res['session_id'] as String,
            openingPrompt: res['opening_prompt'] as String,
            questions: qs,
            languagePreference: _language,
            cameraEnabled: !_textOnly && _cameraEnabled,
            textOnlyMode: _textOnly,
          );

      if (!mounted) return;
      if (_textOnly) {
        await ref.read(apiClientProvider).startInterview(res['session_id'] as String, {
          'camera_consent': false,
          'microphone_consent': false,
          'camera_analysis_enabled': false,
          'text_only_mode': true,
        });
        if (mounted) context.go('/live-interview');
      } else {
        context.push('/mic-permission');
      }
    } catch (e) {
      setState(() => _error = '$e');
    } finally {
      if (mounted) setState(() => _generating = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Interview Setup')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          TextField(controller: _roleCtrl, decoration: const InputDecoration(labelText: 'Target Job Role')),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            value: _experience,
            decoration: const InputDecoration(labelText: 'Experience Level'),
            items: const [
              DropdownMenuItem(value: 'student', child: Text('Student')),
              DropdownMenuItem(value: 'entry', child: Text('Entry / Fresh Graduate')),
              DropdownMenuItem(value: 'junior', child: Text('Junior (1-2 yrs)')),
              DropdownMenuItem(value: 'mid', child: Text('Mid-Level')),
              DropdownMenuItem(value: 'senior', child: Text('Senior')),
            ],
            onChanged: (v) => setState(() => _experience = v ?? 'entry'),
          ),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            value: _category,
            decoration: const InputDecoration(labelText: 'Interview Category'),
            items: const [
              DropdownMenuItem(value: 'mixed', child: Text('Mixed (Technical + HR + Behavioral)')),
              DropdownMenuItem(value: 'technical', child: Text('Technical')),
              DropdownMenuItem(value: 'hr', child: Text('HR')),
              DropdownMenuItem(value: 'behavioral', child: Text('Behavioral (STAR)')),
            ],
            onChanged: (v) => setState(() => _category = v ?? 'mixed'),
          ),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            value: _difficulty,
            decoration: const InputDecoration(labelText: 'Difficulty'),
            items: const [
              DropdownMenuItem(value: 'adaptive', child: Text('Adaptive')),
              DropdownMenuItem(value: 'easy', child: Text('Easy')),
              DropdownMenuItem(value: 'medium', child: Text('Medium')),
              DropdownMenuItem(value: 'hard', child: Text('Hard')),
            ],
            onChanged: (v) => setState(() => _difficulty = v ?? 'adaptive'),
          ),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            value: _language,
            decoration: const InputDecoration(labelText: 'Language Mode'),
            items: const [
              DropdownMenuItem(value: 'bilingual', child: Text('Urdu + English (Bilingual)')),
              DropdownMenuItem(value: 'en', child: Text('English Only')),
              DropdownMenuItem(value: 'ur', child: Text('Urdu Only')),
              DropdownMenuItem(value: 'auto', child: Text('Automatic Detection')),
            ],
            onChanged: (v) => setState(() => _language = v ?? 'bilingual'),
          ),
          const SizedBox(height: 12),
          ListTile(
            title: Text('Duration: $_duration minutes'),
            subtitle: Slider(
              min: 5,
              max: 45,
              divisions: 8,
              value: _duration.toDouble(),
              onChanged: (v) => setState(() => _duration = v.round()),
            ),
          ),
          SwitchListTile(
            title: const Text('Text-Only Interview Mode'),
            subtitle: const Text('Disables camera and microphone requirements'),
            value: _textOnly,
            onChanged: (v) => setState(() => _textOnly = v),
          ),
          if (!_textOnly)
            SwitchListTile(
              title: const Text('Camera Presentation Analysis'),
              subtitle: const Text('Observable framing & posture only (no video stored, no emotion analysis)'),
              value: _cameraEnabled,
              onChanged: (v) => setState(() => _cameraEnabled = v),
            ),
          if (_error != null) ...[
            const SizedBox(height: 8),
            Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
          ],
          const SizedBox(height: 16),
          FilledButton(
            onPressed: _generating ? null : _generateAndProceed,
            child: _generating
                ? const CircularProgressIndicator()
                : const Text('Generate Personalized Questions'),
          ),
        ],
      ),
    );
  }
}
