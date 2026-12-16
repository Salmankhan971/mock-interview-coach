import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/api_client.dart';
import '../../interview_setup/data/interview_session_provider.dart';

class CvUploadScreen extends ConsumerStatefulWidget {
  const CvUploadScreen({super.key});

  @override
  ConsumerState<CvUploadScreen> createState() => _CvUploadScreenState();
}

class _CvUploadScreenState extends ConsumerState<CvUploadScreen> {
  bool _busy = false;
  String? _status;
  String? _error;

  Future<void> _pickAndUpload() async {
    setState(() {
      _error = null;
      _status = null;
    });

    final result = await FilePicker.platform.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['pdf'],
    );
    if (result == null || result.files.single.path == null) return;

    final file = result.files.single;
    setState(() {
      _busy = true;
      _status = 'Uploading & validating ${file.name}...';
    });

    try {
      final api = ref.read(apiClientProvider);
      final up = await api.uploadResume(file.path!, file.name);
      final resumeId = up['resume_id'] as String;

      setState(() => _status = 'Running text extraction & OCR fallback...');
      final ext = await api.extractResume(resumeId);
      final structured = Map<String, dynamic>.from(ext['structured_cv'] as Map);

      ref.read(activeInterviewProvider.notifier).setResume(resumeId, structured);

      setState(() => _status = 'Analyzing CV profile with local AI...');
      final ana = await api.analyzeResume(resumeId);
      ref.read(activeInterviewProvider.notifier).setCvAnalysis(
            Map<String, dynamic>.from(ana['analysis'] as Map),
          );

      if (mounted) context.push('/cv-analysis');
    } catch (e) {
      setState(() => _error = 'Failed: $e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Upload Resume (PDF)')),
      body: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Card(
              child: Padding(
                padding: EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Supported Resumes', style: TextStyle(fontWeight: FontWeight.bold)),
                    SizedBox(height: 8),
                    Text('• Digital or scanned PDF resumes (up to 15 pages / 15 MB)'),
                    Text('• Processed locally via pypdf + RapidOCR'),
                    Text('• Never uploaded to external cloud AI services'),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 24),
            if (_busy) ...[
              const LinearProgressIndicator(),
              const SizedBox(height: 12),
              Text(_status ?? 'Processing...'),
            ],
            if (_error != null) ...[
              const SizedBox(height: 12),
              Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
            ],
            const Spacer(),
            FilledButton.icon(
              onPressed: _busy ? null : _pickAndUpload,
              icon: const Icon(Icons.picture_as_pdf),
              label: const Text('Select PDF Resume'),
            ),
          ],
        ),
      ),
    );
  }
}
