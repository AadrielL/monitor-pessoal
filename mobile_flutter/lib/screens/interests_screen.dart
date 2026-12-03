import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../services/api_client.dart';
import '../widgets/common_widgets.dart';

class InterestsScreen extends StatefulWidget {
  final ApiClient api;

  const InterestsScreen({super.key, required this.api});

  @override
  State<InterestsScreen> createState() => _InterestsScreenState();
}

class _InterestsScreenState extends State<InterestsScreen> {
  String _topic = 'all';
  bool _savedOnly = false;
  bool _loading = true;
  bool _syncing = false;
  List<dynamic> _items = <dynamic>[];
  List<dynamic> _sources = <dynamic>[];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final itemsRes = await widget.api.getInterestItems(topic: _topic, savedOnly: _savedOnly);
      final srcRes = await widget.api.getInterestSources();
      if (!mounted) return;
      setState(() {
        _items = (itemsRes['items'] as List<dynamic>?) ?? <dynamic>[];
        _sources = (srcRes['items'] as List<dynamic>?) ?? <dynamic>[];
      });
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _syncNow() async {
    setState(() => _syncing = true);
    try {
      final res = await widget.api.syncInterests();
      final rep = (res['report'] as Map<String, dynamic>?) ?? <String, dynamic>{};
      if (!mounted) return;
      showSnack(context, (rep['summary'] ?? 'Fontes atualizadas').toString());
      await _load();
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _syncing = false);
    }
  }

  Future<void> _openUrl(String rawUrl) async {
    final uri = Uri.tryParse(rawUrl);
    if (uri == null) return;
    final launched = await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (!launched && mounted) {
      showSnack(context, 'Não foi possível abrir o link.', isError: true);
    }
  }

  Future<void> _openSourcesDialog() async {
    final nameCtrl = TextEditingController();
    final urlCtrl = TextEditingController();
    final kwCtrl = TextEditingController();
    String srcType = 'rss';
    String topic = 'programacao';

    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) => Padding(
          padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.of(ctx).viewInsets.bottom + 16),
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text('Fontes Monitoradas', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
                const SizedBox(height: 8),
                ..._sources.map((raw) {
                  final s = raw as Map<String, dynamic>;
                  return ListTile(
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    title: Text(s['name'].toString()),
                    subtitle: Text('${s['source_type']} · ${s['topic']}'),
                    trailing: IconButton(
                      icon: const Icon(Icons.delete_outline, size: 18),
                      onPressed: () async {
                        await widget.api.deleteInterestSource(s['id'] as int);
                        await _load();
                        if (ctx.mounted) Navigator.pop(ctx);
                      },
                    ),
                  );
                }),
                const Divider(height: 20),
                const Text('Adicionar Nova Fonte', style: TextStyle(fontWeight: FontWeight.w600)),
                const SizedBox(height: 8),
                TextField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(labelText: 'Nome', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: urlCtrl,
                  keyboardType: TextInputType.url,
                  decoration: const InputDecoration(labelText: 'URL (RSS ou Site)', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: DropdownButtonFormField<String>(
                        value: srcType,
                        decoration: const InputDecoration(labelText: 'Tipo', border: OutlineInputBorder()),
                        items: const [
                          DropdownMenuItem(value: 'rss', child: Text('RSS / Atom')),
                          DropdownMenuItem(value: 'web_watch', child: Text('Monitor Site')),
                        ],
                        onChanged: (v) {
                          if (v != null) setModalState(() => srcType = v);
                        },
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: DropdownButtonFormField<String>(
                        value: topic,
                        decoration: const InputDecoration(labelText: 'Tópico', border: OutlineInputBorder()),
                        items: const [
                          DropdownMenuItem(value: 'programacao', child: Text('Programação')),
                          DropdownMenuItem(value: 'tecnologia', child: Text('Tecnologia')),
                          DropdownMenuItem(value: 'eventos', child: Text('Programações/Eventos')),
                        ],
                        onChanged: (v) {
                          if (v != null) setModalState(() => topic = v);
                        },
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: kwCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Palavras-chave (opcional, vírgula)',
                    border: OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 10),
                FilledButton(
                  onPressed: () async {
                    if (nameCtrl.text.trim().isEmpty || urlCtrl.text.trim().isEmpty) return;
                    await widget.api.createInterestSource({
                      'name': nameCtrl.text.trim(),
                      'url': urlCtrl.text.trim(),
                      'source_type': srcType,
                      'topic': topic,
                      'keywords': kwCtrl.text.trim(),
                    });
                    await _load();
                    if (ctx.mounted) Navigator.pop(ctx);
                  },
                  child: const Text('Adicionar Fonte'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
    nameCtrl.dispose();
    urlCtrl.dispose();
    kwCtrl.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Programações & Tech'),
        actions: [
          IconButton(
            onPressed: _openSourcesDialog,
            tooltip: 'Gerenciar fontes',
            icon: const Icon(Icons.rss_feed),
          ),
          IconButton(
            onPressed: _syncing ? null : _syncNow,
            tooltip: 'Buscar novidades',
            icon: _syncing
                ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.sync),
          ),
        ],
      ),
      body: Column(
        children: [
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            child: Row(
              children: [
                ChoiceChip(
                  label: const Text('Todos'),
                  selected: !_savedOnly && _topic == 'all',
                  onSelected: (_) {
                    setState(() {
                      _savedOnly = false;
                      _topic = 'all';
                    });
                    _load();
                  },
                ),
                const SizedBox(width: 8),
                ChoiceChip(
                  label: const Text('Programação'),
                  selected: !_savedOnly && _topic == 'programacao',
                  onSelected: (_) {
                    setState(() {
                      _savedOnly = false;
                      _topic = 'programacao';
                    });
                    _load();
                  },
                ),
                const SizedBox(width: 8),
                ChoiceChip(
                  label: const Text('Tecnologia'),
                  selected: !_savedOnly && _topic == 'tecnologia',
                  onSelected: (_) {
                    setState(() {
                      _savedOnly = false;
                      _topic = 'tecnologia';
                    });
                    _load();
                  },
                ),
                const SizedBox(width: 8),
                ChoiceChip(
                  label: const Text('Eventos'),
                  selected: !_savedOnly && _topic == 'eventos',
                  onSelected: (_) {
                    setState(() {
                      _savedOnly = false;
                      _topic = 'eventos';
                    });
                    _load();
                  },
                ),
                const SizedBox(width: 8),
                FilterChip(
                  label: const Text('Salvos'),
                  selected: _savedOnly,
                  onSelected: (v) {
                    setState(() => _savedOnly = v);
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
                  : _items.isEmpty
                      ? ListView(
                          padding: const EdgeInsets.all(16),
                          children: const [
                            EmptyStateCard(
                              icon: Icons.explore_outlined,
                              title: 'Nenhuma novidade ainda',
                              subtitle: 'Toque no ícone de sincronizar acima para buscar seus feeds e sites.',
                            ),
                          ],
                        )
                      : ListView.builder(
                          padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
                          itemCount: _items.length,
                          itemBuilder: (context, idx) {
                            final it = _items[idx] as Map<String, dynamic>;
                            final id = it['id'] as int;
                            final saved = (it['is_saved'] ?? 0) == 1;
                            final url = (it['url'] ?? '').toString();
                            return Card(
                              child: ListTile(
                                onTap: url.isNotEmpty ? () => _openUrl(url) : null,
                                title: Text(
                                  it['title'].toString(),
                                  style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 14),
                                ),
                                subtitle: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    const SizedBox(height: 4),
                                    Text(
                                      (it['summary'] ?? '').toString(),
                                      maxLines: 3,
                                      overflow: TextOverflow.ellipsis,
                                      style: const TextStyle(fontSize: 12.5),
                                    ),
                                    const SizedBox(height: 6),
                                    Text(
                                      '${it['source_name']} · ${it['topic']}',
                                      style: TextStyle(
                                        fontSize: 11,
                                        color: Theme.of(context).colorScheme.primary,
                                      ),
                                    ),
                                  ],
                                ),
                                trailing: IconButton(
                                  icon: Icon(saved ? Icons.bookmark : Icons.bookmark_border),
                                  onPressed: () async {
                                    await widget.api.updateInterestItem(id, {'is_saved': saved ? 0 : 1});
                                    await _load();
                                  },
                                ),
                              ),
                            );
                          },
                        ),
            ),
          ),
        ],
      ),
    );
  }
}
