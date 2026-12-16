import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/app.dart';
import '../../../core/config/app_config.dart';
import '../../../core/network/api_client.dart';

class SettingsScreen extends ConsumerStatefulWidget {
  const SettingsScreen({super.key});

  @override
  ConsumerState<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends ConsumerState<SettingsScreen> {
  late final TextEditingController _urlCtrl;
  String _healthResult = '';

  @override
  void initState() {
    super.initState();
    _urlCtrl = TextEditingController(text: ref.read(backendUrlProvider));
  }

  @override
  void dispose() {
    _urlCtrl.dispose();
    super.dispose();
  }

  Future<void> _saveAndTestUrl() async {
    final clean = _urlCtrl.text.trim();
    ref.read(backendUrlProvider.notifier).state = clean;
    await ref.read(secureStorageProvider).saveBackendUrl(clean);
    try {
      final h = await ref.read(apiClientProvider).health();
      setState(() {
        _healthResult = 'Connected! Ollama available: ${h['ollama_available']}, Models: ${h['ollama_models']}';
      });
    } catch (e) {
      setState(() => _healthResult = 'Connection failed: $e');
    }
  }

  @override
  Widget build(BuildContext context) {
    final themeMode = ref.watch(themeModeProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('Settings')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          TextField(
            controller: _urlCtrl,
            decoration: const InputDecoration(
              labelText: 'Local FastAPI Server URL',
              helperText: 'Emulator: http://10.0.2.2:8000 | Phone LAN: http://<PC-IP>:8000',
            ),
          ),
          const SizedBox(height: 10),
          FilledButton(
            onPressed: _saveAndTestUrl,
            child: const Text('Save & Test Backend Connection'),
          ),
          if (_healthResult.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(_healthResult),
          ],
          const Divider(height: 32),
          DropdownButtonFormField<ThemeMode>(
            value: themeMode,
            decoration: const InputDecoration(labelText: 'App Theme'),
            items: const [
              DropdownMenuItem(value: ThemeMode.system, child: Text('System Default')),
              DropdownMenuItem(value: ThemeMode.light, child: Text('Light Mode')),
              DropdownMenuItem(value: ThemeMode.dark, child: Text('Dark Mode')),
            ],
            onChanged: (m) {
              if (m != null) ref.read(themeModeProvider.notifier).state = m;
            },
          ),
          const SizedBox(height: 16),
          ListTile(
            leading: const Icon(Icons.info_outline),
            title: const Text('Open-Source Licenses'),
            onTap: () => showLicensePage(
              context: context,
              applicationName: 'Mock Interview Coach',
              applicationVersion: '1.0.0',
            ),
          ),
        ],
      ),
    );
  }
}
