import 'package:flutter/material.dart';

import '../services/api_client.dart';
import '../widgets/common_widgets.dart';

class AgentsScreen extends StatefulWidget {
  final ApiClient api;

  const AgentsScreen({super.key, required this.api});

  @override
  State<AgentsScreen> createState() => _AgentsScreenState();
}

class _AgentsScreenState extends State<AgentsScreen> {
  List<dynamic> _agents = <dynamic>[];
  bool _loading = true;
  String? _runningAgent;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final res = await widget.api.getAgents();
      if (!mounted) return;
      setState(() => _agents = (res['items'] as List<dynamic>?) ?? <dynamic>[]);
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _run(String name) async {
    setState(() => _runningAgent = name);
    try {
      await widget.api.runAgent(name);
      if (!mounted) return;
      showSnack(context, name == 'all' ? 'Todos os agentes executados!' : 'Agente $name atualizado!');
      await _load();
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _runningAgent = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Meus Agentes'),
        actions: [
          TextButton.icon(
            onPressed: _runningAgent != null ? null : () => _run('all'),
            icon: const Icon(Icons.play_arrow),
            label: const Text('Rodar Todos'),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: _loading
            ? const Center(child: CircularProgressIndicator())
            : ListView.builder(
                padding: const EdgeInsets.all(16),
                itemCount: _agents.length,
                itemBuilder: (context, idx) {
                  final ag = _agents[idx] as Map<String, dynamic>;
                  final name = ag['name'].toString();
                  final lastRun = ag['last_run'] as Map<String, dynamic>?;
                  final status = (lastRun?['status'] ?? 'nunca').toString();
                  final isRunning = _runningAgent == name || _runningAgent == 'all';

                  Color badgeColor = const Color(0xFF64748B);
                  if (status == 'ok') badgeColor = const Color(0xFF10B981);
                  if (status == 'warning') badgeColor = const Color(0xFFF59E0B);
                  if (status == 'error') badgeColor = const Color(0xFFEF4444);

                  return Card(
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Expanded(
                                child: Text(
                                  ag['display_name'].toString(),
                                  style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                                ),
                              ),
                              TagBadge(text: status.toUpperCase(), color: badgeColor),
                            ],
                          ),
                          const SizedBox(height: 4),
                          Text(ag['description'].toString(), style: const TextStyle(fontSize: 12.5)),
                          if (lastRun != null) ...[
                            const SizedBox(height: 8),
                            Text(
                              (lastRun['summary'] ?? '').toString(),
                              style: TextStyle(
                                fontSize: 12,
                                color: Theme.of(context).colorScheme.onSurfaceVariant,
                              ),
                            ),
                          ],
                          const SizedBox(height: 8),
                          Align(
                            alignment: Alignment.centerRight,
                            child: OutlinedButton.icon(
                              onPressed: isRunning ? null : () => _run(name),
                              icon: isRunning
                                  ? const SizedBox(
                                      width: 16,
                                      height: 16,
                                      child: CircularProgressIndicator(strokeWidth: 2),
                                    )
                                  : const Icon(Icons.play_arrow, size: 18),
                              label: const Text('Executar Agora'),
                            ),
                          ),
                        ],
                      ),
                    ),
                  );
                },
              ),
      ),
    );
  }
}
