import 'package:flutter/material.dart';

import '../services/api_client.dart';
import '../widgets/common_widgets.dart';

class AgendaScreen extends StatefulWidget {
  final ApiClient api;
  final String scope;
  final VoidCallback onOpenGoals;

  const AgendaScreen({
    super.key,
    required this.api,
    this.scope = 'personal',
    required this.onOpenGoals,
  });

  @override
  State<AgendaScreen> createState() => _AgendaScreenState();
}

class _AgendaScreenState extends State<AgendaScreen> {
  int _tab = 0; // 0 = Tarefas, 1 = Eventos
  bool _loading = true;
  List<dynamic> _tasks = <dynamic>[];
  List<dynamic> _events = <dynamic>[];

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(covariant AgendaScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.scope != widget.scope) {
      _load();
    }
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final tRes = await widget.api.getTasks(statusFilter: 'all', scope: widget.scope);
      final eRes = await widget.api.getEvents(scope: widget.scope);
      if (!mounted) return;
      setState(() {
        _tasks = (tRes['items'] as List<dynamic>?) ?? <dynamic>[];
        _events = (eRes['items'] as List<dynamic>?) ?? <dynamic>[];
      });
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _addTaskSheet() async {
    final titleCtrl = TextEditingController();
    String priority = 'media';
    String itemScope = widget.scope;
    DateTime? dueDate = DateTime.now();

    final ok = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) => Padding(
          padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.of(ctx).viewInsets.bottom + 16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text('Nova Tarefa', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
              const SizedBox(height: 12),
              TextField(
                controller: titleCtrl,
                decoration: const InputDecoration(
                  labelText: 'O que precisa ser feito?',
                  border: OutlineInputBorder(),
                ),
              ),
              const SizedBox(height: 10),
              SegmentedButton<String>(
                segments: const [
                  ButtonSegment(value: 'personal', label: Text('Minha')),
                  ButtonSegment(value: 'couple', label: Text('Do Casal')),
                ],
                selected: <String>{itemScope},
                onSelectionChanged: (s) => setModalState(() => itemScope = s.first),
              ),
              const SizedBox(height: 10),
              SegmentedButton<String>(
                segments: const [
                  ButtonSegment(value: 'alta', label: Text('Alta')),
                  ButtonSegment(value: 'media', label: Text('Média')),
                  ButtonSegment(value: 'baixa', label: Text('Baixa')),
                ],
                selected: <String>{priority},
                onSelectionChanged: (s) => setModalState(() => priority = s.first),
              ),
              const SizedBox(height: 10),
              OutlinedButton.icon(
                onPressed: () async {
                  final picked = await showDatePicker(
                    context: ctx,
                    initialDate: dueDate ?? DateTime.now(),
                    firstDate: DateTime(2020),
                    lastDate: DateTime(2035),
                  );
                  if (picked != null) setModalState(() => dueDate = picked);
                },
                icon: const Icon(Icons.calendar_today, size: 16),
                label: Text(
                  dueDate == null
                      ? 'Sem data definida'
                      : 'Prazo: ${dueDate!.day.toString().padLeft(2, '0')}/${dueDate!.month.toString().padLeft(2, '0')}/${dueDate!.year}',
                ),
              ),
              const SizedBox(height: 12),
              FilledButton(
                onPressed: () async {
                  if (titleCtrl.text.trim().isEmpty) return;
                  String? iso;
                  if (dueDate != null) {
                    iso =
                        '${dueDate!.year}-${dueDate!.month.toString().padLeft(2, '0')}-${dueDate!.day.toString().padLeft(2, '0')}';
                  }
                  await widget.api.createTask({
                    'title': titleCtrl.text.trim(),
                    'priority': priority,
                    'scope': itemScope,
                    'due_date': iso,
                  });
                  if (ctx.mounted) Navigator.pop(ctx, true);
                },
                child: const Text('Criar Tarefa'),
              ),
            ],
          ),
        ),
      ),
    );
    titleCtrl.dispose();
    if (ok == true) await _load();
  }

  Future<void> _addEventSheet() async {
    final titleCtrl = TextEditingController();
    DateTime evDate = DateTime.now();
    bool yearly = false;
    String itemScope = widget.scope;

    final ok = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) => Padding(
          padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.of(ctx).viewInsets.bottom + 16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text('Nova Data / Evento', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
              const SizedBox(height: 12),
              TextField(
                controller: titleCtrl,
                decoration: const InputDecoration(
                  labelText: 'Nome do evento ou data importante',
                  border: OutlineInputBorder(),
                ),
              ),
              const SizedBox(height: 10),
              SegmentedButton<String>(
                segments: const [
                  ButtonSegment(value: 'personal', label: Text('Pessoal')),
                  ButtonSegment(value: 'couple', label: Text('Do Casal')),
                ],
                selected: <String>{itemScope},
                onSelectionChanged: (s) => setModalState(() => itemScope = s.first),
              ),
              const SizedBox(height: 10),
              OutlinedButton.icon(
                onPressed: () async {
                  final picked = await showDatePicker(
                    context: ctx,
                    initialDate: evDate,
                    firstDate: DateTime(1950),
                    lastDate: DateTime(2040),
                  );
                  if (picked != null) setModalState(() => evDate = picked);
                },
                icon: const Icon(Icons.event, size: 16),
                label: Text(
                  'Data: ${evDate.day.toString().padLeft(2, '0')}/${evDate.month.toString().padLeft(2, '0')}/${evDate.year}',
                ),
              ),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Repetir todo ano (ex.: aniversário)'),
                value: yearly,
                onChanged: (v) => setModalState(() => yearly = v),
              ),
              const SizedBox(height: 10),
              FilledButton(
                onPressed: () async {
                  if (titleCtrl.text.trim().isEmpty) return;
                  final iso =
                      '${evDate.year}-${evDate.month.toString().padLeft(2, '0')}-${evDate.day.toString().padLeft(2, '0')}';
                  await widget.api.createEvent({
                    'title': titleCtrl.text.trim(),
                    'event_date': iso,
                    'scope': itemScope,
                    'is_recurring_yearly': yearly ? 1 : 0,
                  });
                  if (ctx.mounted) Navigator.pop(ctx, true);
                },
                child: const Text('Salvar Data'),
              ),
            ],
          ),
        ),
      ),
    );
    titleCtrl.dispose();
    if (ok == true) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final isCouple = widget.scope == 'couple';
    return Scaffold(
      appBar: AppBar(
        title: Text(isCouple ? 'Agenda (Casal)' : 'Tarefas & Datas'),
        actions: [
          IconButton(
            onPressed: widget.onOpenGoals,
            tooltip: 'Objetivos & Sonhos',
            icon: const Icon(Icons.flag_outlined),
          ),
          IconButton(
            onPressed: _tab == 0 ? _addTaskSheet : _addEventSheet,
            tooltip: _tab == 0 ? 'Nova tarefa' : 'Novo evento',
            icon: const Icon(Icons.add_circle_outline),
          ),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
            child: SegmentedButton<int>(
              segments: const [
                ButtonSegment(value: 0, label: Text('Tarefas'), icon: Icon(Icons.check_box_outlined)),
                ButtonSegment(value: 1, label: Text('Datas & Eventos'), icon: Icon(Icons.event)),
              ],
              selected: <int>{_tab},
              onSelectionChanged: (s) => setState(() => _tab = s.first),
            ),
          ),
          Expanded(
            child: RefreshIndicator(
              onRefresh: _load,
              child: _loading
                  ? const Center(child: CircularProgressIndicator())
                  : _tab == 0
                      ? _buildTasksList()
                      : _buildEventsList(),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildTasksList() {
    if (_tasks.isEmpty) {
      return ListView(
        padding: const EdgeInsets.all(16),
        children: const [
          EmptyStateCard(
            icon: Icons.task_alt,
            title: 'Nenhuma tarefa cadastrada',
            subtitle: 'Toque no botão + acima para criar sua primeira tarefa.',
          ),
        ],
      );
    }
    return ListView.builder(
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 88),
      itemCount: _tasks.length,
      itemBuilder: (context, idx) {
        final t = _tasks[idx] as Map<String, dynamic>;
        final id = t['id'] as int;
        final done = t['status'] == 'done';
        final prio = (t['priority'] ?? 'media').toString();
        final author = (t['author_name'] ?? '').toString();

        return Card(
          child: ListTile(
            leading: Checkbox(
              value: done,
              onChanged: (val) async {
                await widget.api.updateTask(id, {'status': val == true ? 'done' : 'todo'});
                await _load();
              },
            ),
            title: Text(
              t['title'].toString(),
              style: TextStyle(
                decoration: done ? TextDecoration.lineThrough : null,
              ),
            ),
            subtitle: Text(
              'Prazo: ${formatBrDate(t['due_date']?.toString())}'
              '${author.isNotEmpty ? ' · $author' : ''}',
            ),
            trailing: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                TagBadge(text: prio, color: urgencyColor(prio)),
                IconButton(
                  icon: const Icon(Icons.delete_outline, size: 20),
                  onPressed: () async {
                    await widget.api.deleteTask(id);
                    await _load();
                  },
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildEventsList() {
    if (_events.isEmpty) {
      return ListView(
        padding: const EdgeInsets.all(16),
        children: const [
          EmptyStateCard(
            icon: Icons.event_available,
            title: 'Nenhuma data cadastrada',
            subtitle: 'Adicione aniversários, prazos, viagens ou compromissos.',
          ),
        ],
      );
    }
    return ListView.builder(
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 88),
      itemCount: _events.length,
      itemBuilder: (context, idx) {
        final ev = _events[idx] as Map<String, dynamic>;
        final id = ev['id'] as int;
        final yearly = (ev['is_recurring_yearly'] ?? 0) == 1;

        return Card(
          child: ListTile(
            leading: const Icon(Icons.event_note, color: Color(0xFF38BDF8)),
            title: Text(ev['title'].toString()),
            subtitle: Text(
              '${formatBrDate(ev['event_date']?.toString())}${yearly ? ' · Anual' : ''}',
            ),
            trailing: IconButton(
              icon: const Icon(Icons.delete_outline, size: 20),
              onPressed: () async {
                await widget.api.deleteEvent(id);
                await _load();
              },
            ),
          ),
        );
      },
    );
  }
}
