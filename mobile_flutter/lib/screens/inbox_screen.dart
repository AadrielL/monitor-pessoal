import 'package:flutter/material.dart';

import '../services/api_client.dart';
import '../widgets/common_widgets.dart';

class InboxScreen extends StatefulWidget {
  final ApiClient api;

  const InboxScreen({super.key, required this.api});

  @override
  State<InboxScreen> createState() => _InboxScreenState();
}

class _InboxScreenState extends State<InboxScreen> {
  int _channel = 0; // 0 = WhatsApp, 1 = Email
  bool _onlyPending = true;
  bool _loading = true;
  bool _syncing = false;
  List<dynamic> _waItems = <dynamic>[];
  List<dynamic> _emailItems = <dynamic>[];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final resWa = await widget.api.getWhatsApp(resolved: _onlyPending ? '0' : 'all');
      final resEm = await widget.api.getEmails(unread: _onlyPending ? '1' : 'all');
      if (!mounted) return;
      setState(() {
        _waItems = (resWa['items'] as List<dynamic>?) ?? <dynamic>[];
        _emailItems = (resEm['items'] as List<dynamic>?) ?? <dynamic>[];
      });
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _syncEmail() async {
    setState(() => _syncing = true);
    try {
      final res = await widget.api.syncEmails();
      final rep = (res['report'] as Map<String, dynamic>?) ?? <String, dynamic>{};
      if (!mounted) return;
      showSnack(context, (rep['summary'] ?? 'Sincronização concluída').toString());
      await _load();
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _syncing = false);
    }
  }

  Future<void> _testWhatsApp() async {
    try {
      await widget.api.sendTestWhatsApp();
      if (!mounted) return;
      showSnack(context, 'Notificação simulada registrada!');
      await _load();
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Mensagens & E-mail'),
        actions: [
          if (_channel == 0)
            IconButton(
              onPressed: _testWhatsApp,
              tooltip: 'Simular notificação',
              icon: const Icon(Icons.add_alert_outlined),
            )
          else
            IconButton(
              onPressed: _syncing ? null : _syncEmail,
              tooltip: 'Sincronizar IMAP',
              icon: _syncing
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.sync),
            ),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 4),
            child: Row(
              children: [
                Expanded(
                  child: SegmentedButton<int>(
                    segments: const [
                      ButtonSegment(value: 0, label: Text('WhatsApp'), icon: Icon(Icons.chat)),
                      ButtonSegment(value: 1, label: Text('E-mail'), icon: Icon(Icons.mail)),
                    ],
                    selected: <int>{_channel},
                    onSelectionChanged: (sel) => setState(() => _channel = sel.first),
                  ),
                ),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
            child: Row(
              children: [
                FilterChip(
                  label: Text(_channel == 0 ? 'Só Pendentes' : 'Só Não Lidos'),
                  selected: _onlyPending,
                  onSelected: (v) {
                    setState(() => _onlyPending = v);
                    _load();
                  },
                ),
              ],
            ),
          ),
          Expanded(
            child: RefreshIndicator(
              onRefresh: _load,
              child: _loading
                  ? const Center(child: CircularProgressIndicator())
                  : _channel == 0
                      ? _buildWhatsAppList()
                      : _buildEmailList(),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildWhatsAppList() {
    if (_waItems.isEmpty) {
      return ListView(
        padding: const EdgeInsets.all(16),
        children: const [
          EmptyStateCard(
            icon: Icons.chat_bubble_outline,
            title: 'Tudo em dia no WhatsApp',
            subtitle: 'Ative o leitor nativo em Mais -> Configurações para encaminhar notificações em tempo real.',
          ),
        ],
      );
    }
    return ListView.builder(
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 88),
      itemCount: _waItems.length,
      itemBuilder: (context, idx) {
        final item = _waItems[idx] as Map<String, dynamic>;
        final id = item['id'] as int;
        final urg = (item['urgency'] ?? 'media').toString();
        final resolved = (item['is_resolved'] ?? 0) == 1;
        final needsReply = (item['needs_reply'] ?? 0) == 1;
        final group = (item['group_name'] ?? '').toString();

        return Card(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        group.isNotEmpty ? '${item['sender']} ($group)' : (item['sender'] ?? '').toString(),
                        style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
                      ),
                    ),
                    TagBadge(text: urg.toUpperCase(), color: urgencyColor(urg)),
                  ],
                ),
                const SizedBox(height: 6),
                Text((item['message'] ?? '').toString(), style: const TextStyle(fontSize: 13.5)),
                const SizedBox(height: 8),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Row(
                      children: [
                        if (needsReply)
                          const TagBadge(text: 'Responder', color: Color(0xFF38BDF8)),
                      ],
                    ),
                    TextButton.icon(
                      onPressed: () async {
                        await widget.api.updateWhatsApp(id, {'is_resolved': resolved ? 0 : 1});
                        await _load();
                      },
                      icon: Icon(resolved ? Icons.undo : Icons.check_circle_outline, size: 18),
                      label: Text(resolved ? 'Reabrir' : 'Resolvido'),
                    ),
                  ],
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildEmailList() {
    if (_emailItems.isEmpty) {
      return ListView(
        padding: const EdgeInsets.all(16),
        children: const [
          EmptyStateCard(
            icon: Icons.mark_email_read_outlined,
            title: 'Nenhum e-mail pendente',
            subtitle: 'Toque no ícone de sincronizar acima para buscar seus e-mails via IMAP.',
          ),
        ],
      );
    }
    return ListView.builder(
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 88),
      itemCount: _emailItems.length,
      itemBuilder: (context, idx) {
        final item = _emailItems[idx] as Map<String, dynamic>;
        final id = item['id'] as int;
        final isRead = (item['is_read'] ?? 0) == 1;
        final hasFin = (item['has_financial_data'] ?? 0) == 1;
        final prio = (item['priority'] ?? 'media').toString();

        return Card(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        (item['subject'] ?? '(Sem assunto)').toString(),
                        style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
                      ),
                    ),
                    if (hasFin)
                      const TagBadge(text: 'Financeiro', color: Color(0xFF10B981)),
                    const SizedBox(width: 4),
                    TagBadge(text: prio, color: urgencyColor(prio)),
                  ],
                ),
                const SizedBox(height: 4),
                Text(
                  (item['sender'] ?? '').toString(),
                  style: TextStyle(fontSize: 12, color: Theme.of(context).colorScheme.onSurfaceVariant),
                ),
                const SizedBox(height: 6),
                Text(
                  (item['snippet'] ?? '').toString(),
                  maxLines: 3,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 13),
                ),
                Align(
                  alignment: Alignment.centerRight,
                  child: TextButton.icon(
                    onPressed: () async {
                      await widget.api.updateEmail(id, isRead: isRead ? 0 : 1);
                      await _load();
                    },
                    icon: Icon(isRead ? Icons.mark_email_unread : Icons.done, size: 18),
                    label: Text(isRead ? 'Marcar não lido' : 'Marcar lido'),
                  ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }
}
