import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

void main() {
  runApp(const BotControlApp());
}

class BotControlApp extends StatelessWidget {
  const BotControlApp({super.key});

  @override
  Widget build(BuildContext context) {
    final scheme = ColorScheme.fromSeed(
      seedColor: const Color(0xFF0B7D62),
      brightness: Brightness.light,
    );

    return MaterialApp(
      title: 'aiTrader Controller',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: scheme,
        useMaterial3: true,
        scaffoldBackgroundColor: const Color(0xFFF4F8F6),
      ),
      home: const BotControlPage(),
    );
  }
}

class BotControlPage extends StatefulWidget {
  const BotControlPage({super.key});

  @override
  State<BotControlPage> createState() => _BotControlPageState();
}

class _BotControlPageState extends State<BotControlPage> {
  final TextEditingController _baseUrlCtrl =
      TextEditingController(text: 'http://127.0.0.1:5000');
  final TextEditingController _symbolCtrl =
      TextEditingController(text: 'BTC/USD');
  final TextEditingController _intervalCtrl =
      TextEditingController(text: '60');

  bool _dryRun = true;
  bool _loading = false;
  String _message = '';
  Map<String, dynamic>? _status;

  Future<void> _callApi({
    required String method,
    required String path,
    Map<String, dynamic>? body,
  }) async {
    setState(() {
      _loading = true;
      _message = '';
    });

    final baseUrl = _baseUrlCtrl.text.trim().replaceAll(RegExp(r'/$'), '');
    final uri = Uri.parse('$baseUrl$path');

    try {
      late http.Response response;
      final headers = {'Content-Type': 'application/json'};
      final payload = body == null ? null : jsonEncode(body);

      if (method == 'GET') {
        response = await http.get(uri, headers: headers);
      } else if (method == 'POST') {
        response = await http.post(uri, headers: headers, body: payload);
      } else {
        throw Exception('Unsupported method: $method');
      }

      final decoded = jsonDecode(response.body) as Map<String, dynamic>;
      final maybeState = decoded['state'];
      setState(() {
        if (maybeState is Map<String, dynamic>) {
          _status = maybeState;
        }
        _message = const JsonEncoder.withIndent('  ').convert(decoded);
      });
    } catch (e) {
      setState(() {
        _message = 'Request failed: $e';
      });
    } finally {
      setState(() {
        _loading = false;
      });
    }
  }

  Future<void> _refreshStatus() async {
    await _callApi(method: 'GET', path: '/bot/status');
  }

  Future<void> _startBot() async {
    final interval = double.tryParse(_intervalCtrl.text.trim());
    if (interval == null || interval < 1) {
      setState(() {
        _message = 'Invalid interval. Use a number >= 1 second.';
      });
      return;
    }

    await _callApi(
      method: 'POST',
      path: '/bot/start',
      body: {
        'symbol': _symbolCtrl.text.trim(),
        'interval_sec': interval,
        'dry_run': _dryRun,
      },
    );
  }

  Future<void> _stopBot() async {
    await _callApi(method: 'POST', path: '/bot/stop', body: {});
  }

  Future<void> _runOnce() async {
    await _callApi(
      method: 'POST',
      path: '/bot/run-once',
      body: {
        'symbol': _symbolCtrl.text.trim(),
        'dry_run': _dryRun,
      },
    );
  }

  @override
  void initState() {
    super.initState();
    _refreshStatus();
  }

  @override
  Widget build(BuildContext context) {
    final running = (_status?['running'] == true);

    return Scaffold(
      appBar: AppBar(
        title: const Text('aiTrader Controller'),
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 760),
          child: ListView(
            padding: const EdgeInsets.all(20),
            children: [
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'Connection',
                        style: TextStyle(fontWeight: FontWeight.w700),
                      ),
                      const SizedBox(height: 12),
                      TextField(
                        controller: _baseUrlCtrl,
                        decoration: const InputDecoration(
                          labelText: 'API base URL',
                          hintText: 'http://127.0.0.1:5000',
                          border: OutlineInputBorder(),
                        ),
                      ),
                      const SizedBox(height: 12),
                      Row(
                        children: [
                          Expanded(
                            child: TextField(
                              controller: _symbolCtrl,
                              decoration: const InputDecoration(
                                labelText: 'Symbol',
                                border: OutlineInputBorder(),
                              ),
                            ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: TextField(
                              controller: _intervalCtrl,
                              keyboardType: const TextInputType.numberWithOptions(
                                decimal: true,
                              ),
                              decoration: const InputDecoration(
                                labelText: 'Interval (sec)',
                                border: OutlineInputBorder(),
                              ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      SwitchListTile(
                        contentPadding: EdgeInsets.zero,
                        title: const Text('Dry run'),
                        subtitle: const Text('If enabled, no real orders are sent'),
                        value: _dryRun,
                        onChanged: (value) => setState(() => _dryRun = value),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 12),
              Wrap(
                spacing: 10,
                runSpacing: 10,
                children: [
                  FilledButton.icon(
                    onPressed: _loading ? null : _startBot,
                    icon: const Icon(Icons.play_arrow),
                    label: const Text('Start bot'),
                  ),
                  OutlinedButton.icon(
                    onPressed: _loading ? null : _stopBot,
                    icon: const Icon(Icons.stop),
                    label: const Text('Stop bot'),
                  ),
                  OutlinedButton.icon(
                    onPressed: _loading ? null : _runOnce,
                    icon: const Icon(Icons.flash_on),
                    label: const Text('Run once'),
                  ),
                  TextButton.icon(
                    onPressed: _loading ? null : _refreshStatus,
                    icon: const Icon(Icons.refresh),
                    label: const Text('Refresh status'),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              Card(
                child: ListTile(
                  title: Text(
                    running ? 'Bot status: RUNNING' : 'Bot status: STOPPED',
                    style: TextStyle(
                      color: running ? Colors.green.shade700 : Colors.red.shade700,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  subtitle: Text(
                    _status == null
                        ? 'No status yet'
                        : 'Runs: ${_status?['run_count']} | '
                            'Last run: ${_status?['last_run_at'] ?? '-'}',
                  ),
                ),
              ),
              const SizedBox(height: 12),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: SelectableText(
                    _message.isEmpty ? 'Response output will appear here.' : _message,
                    style: const TextStyle(fontFamily: 'monospace', fontSize: 12),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
