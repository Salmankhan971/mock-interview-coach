import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:pdfx/pdfx.dart';
import 'package:printing/printing.dart';

import '../../../core/network/api_client.dart';

class PdfViewerScreen extends ConsumerStatefulWidget {
  const PdfViewerScreen({super.key, required this.sessionId});

  final String sessionId;

  @override
  ConsumerState<PdfViewerScreen> createState() => _PdfViewerScreenState();
}

class _PdfViewerScreenState extends ConsumerState<PdfViewerScreen> {
  PdfControllerPinch? _pdfController;
  Uint8List? _pdfBytes;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadPdf();
  }

  Future<void> _loadPdf() async {
    try {
      final bytes = await ref.read(apiClientProvider).downloadReportPdf(widget.sessionId);
      _pdfBytes = bytes;
      _pdfController = PdfControllerPinch(document: PdfDocument.openData(bytes));
      if (mounted) setState(() {});
    } catch (e) {
      if (mounted) setState(() => _error = 'Failed to load PDF: $e');
    }
  }

  @override
  void dispose() {
    _pdfController?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('PDF Interview Report'),
        actions: [
          if (_pdfBytes != null)
            IconButton(
              icon: const Icon(Icons.share),
              onPressed: () => Printing.sharePdf(
                bytes: _pdfBytes!,
                filename: 'mock_interview_${widget.sessionId}.pdf',
              ),
            ),
        ],
      ),
      body: _error != null
          ? Center(child: Text(_error!))
          : _pdfController == null
              ? const Center(child: CircularProgressIndicator())
              : PdfViewPinch(controller: _pdfController!),
    );
  }
}
