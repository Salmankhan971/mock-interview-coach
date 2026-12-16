import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/api_client.dart';
import '../../interview_setup/data/interview_session_provider.dart';

class InterviewHistoryScreen extends ConsumerStatefulWidget {
  const InterviewHistoryScreen({super.key});

  @override
  ConsumerState<InterviewHistoryScreen> createState() => _InterviewHistoryScreenState();
}

class _InterviewHistoryScreenState extends ConsumerState<InterviewHistoryScreen> {
  List<Map<String, dynamic>> _sessions = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final res = await ref.read(apiClientProvider).getHistory();
      _sessions = List<Map<String, dynamic>>.from(
        (res['sessions'] as List).map((e) => Map<String, dynamic>.from(e as Map)),
      );
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openReport(String sessionId) async {
    try {
      final rep = await ref.read(apiClientProvider).getReportJson(sessionId);
      ref.read(activeInterviewProvider.notifier).setLatestReport(rep);
      if (mounted) context.push('/final-report');
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Report unavailable: $e')));
      }
    }
  }

  Future<void> _deleteSession(String sessionId) async {
    await ref.read(apiClientProvider).deleteSession(sessionId);
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Interview History')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _sessions.isEmpty
              ? const Center(child: Text('No interviews recorded yet.'))
              : ListView.builder(
                  padding: const EdgeInsets.all(16),
                  itemCount: _sessions.length,
                  itemBuilder: (context, index) {
                    final s = _sessions[index];
                    return Card(
                      child: ListTile(
                        title: Text('${s['job_role']} (${s['interview_type']})'),
                        subtitle: Text('Mode: ${s['language_preference']} • Status: ${s['status']}'),
                        trailing: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              s['overall_score'] != null ? '${s['overall_score']}%' : '--',
                              style: const TextStyle(fontWeight: FontWeight.bold),
                            ),
                            IconButton(
                              icon: const Icon(Icons.delete_outline),
                              onPressed: () => _deleteSession(s['session_id'] as String),
                            ),
                          ],
                        ),
                        onTap: () => _openReport(s['session_id'] as String),
                      ),
                    );
                  },
                ),
    );
  }
}
