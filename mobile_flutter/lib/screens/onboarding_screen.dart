import 'package:flutter/material.dart';

import '../services/api_client.dart';
import '../widgets/common_widgets.dart';

class OnboardingScreen extends StatefulWidget {
  final ApiClient api;
  final Map<String, dynamic> user;
  final Future<void> Function(Map<String, dynamic> updatedUser) onCompleted;

  const OnboardingScreen({
    super.key,
    required this.api,
    required this.user,
    required this.onCompleted,
  });

  @override
  State<OnboardingScreen> createState() => _OnboardingScreenState();
}

class _OnboardingScreenState extends State<OnboardingScreen> {
  int _step = 0;
  bool _saving = false;

  late final TextEditingController _nameCtrl;
  late final TextEditingController _nickCtrl;
  late final TextEditingController _occCtrl;
  late final TextEditingController _workSchedCtrl;
  late final TextEditingController _incomeCtrl;
  late final TextEditingController _courseCtrl;
  late final TextEditingController _studySchedCtrl;
  late final TextEditingController _routineCtrl;
  late final TextEditingController _fixedCtrl;
  late final TextEditingController _interestsCtrl;
  final TextEditingController _goalTitleCtrl = TextEditingController();
  final TextEditingController _goalAmtCtrl = TextEditingController();

  bool _isStudent = false;
  String _defaultScope = 'couple';
  bool _sharePartner = true;
  String _goalScope = 'couple';

  @override
  void initState() {
    super.initState();
    final u = widget.user;
    _nameCtrl = TextEditingController(text: (u['full_name'] ?? '').toString());
    _nickCtrl = TextEditingController(text: (u['nickname'] ?? '').toString());
    _occCtrl = TextEditingController(text: (u['occupation'] ?? '').toString());
    _workSchedCtrl = TextEditingController(text: (u['work_schedule'] ?? '').toString());
    final inc = (u['monthly_income_est'] as num?)?.toDouble() ?? 0.0;
    _incomeCtrl = TextEditingController(text: inc > 0 ? inc.toStringAsFixed(0) : '');
    _isStudent = (u['is_student'] ?? 0) == 1;
    _courseCtrl = TextEditingController(text: (u['study_course'] ?? '').toString());
    _studySchedCtrl = TextEditingController(text: (u['study_schedule'] ?? '').toString());
    _routineCtrl = TextEditingController(text: (u['daily_routine'] ?? '').toString());
    _fixedCtrl = TextEditingController(text: (u['fixed_expenses_summary'] ?? '').toString());
    _interestsCtrl = TextEditingController(
      text: (u['interests_topics'] ?? '').toString().isNotEmpty
          ? (u['interests_topics'] ?? '').toString()
          : 'programacao, eventos, tecnologia',
    );
    _defaultScope = (u['default_scope'] ?? 'couple').toString() == 'personal' ? 'personal' : 'couple';
    _sharePartner = (u['share_finance_with_partner'] ?? 1) == 1;
  }

  @override
  void dispose() {
    _nameCtrl.dispose();
    _nickCtrl.dispose();
    _occCtrl.dispose();
    _workSchedCtrl.dispose();
    _incomeCtrl.dispose();
    _courseCtrl.dispose();
    _studySchedCtrl.dispose();
    _routineCtrl.dispose();
    _fixedCtrl.dispose();
    _interestsCtrl.dispose();
    _goalTitleCtrl.dispose();
    _goalAmtCtrl.dispose();
    super.dispose();
  }

  Future<void> _finish() async {
    setState(() => _saving = true);
    try {
      final income = double.tryParse(_incomeCtrl.text.trim().replaceAll(',', '.')) ?? 0.0;
      final goalAmt = double.tryParse(_goalAmtCtrl.text.trim().replaceAll(',', '.'));
      final res = await widget.api.submitOnboarding({
        'full_name': _nameCtrl.text.trim(),
        'nickname': _nickCtrl.text.trim(),
        'occupation': _occCtrl.text.trim(),
        'work_schedule': _workSchedCtrl.text.trim(),
        'monthly_income_est': income,
        'is_student': _isStudent ? 1 : 0,
        'study_course': _courseCtrl.text.trim(),
        'study_schedule': _studySchedCtrl.text.trim(),
        'daily_routine': _routineCtrl.text.trim(),
        'fixed_expenses_summary': _fixedCtrl.text.trim(),
        'interests_topics': _interestsCtrl.text.trim(),
        'default_scope': _defaultScope,
        'share_finance_with_partner': _sharePartner ? 1 : 0,
        'first_goal_title': _goalTitleCtrl.text.trim().isNotEmpty ? _goalTitleCtrl.text.trim() : null,
        'first_goal_amount': goalAmt != null && goalAmt > 0 ? goalAmt : null,
        'first_goal_scope': _goalScope,
      });
      final updated = Map<String, dynamic>.from((res['user'] as Map?) ?? widget.user);
      await widget.onCompleted(updated);
    } catch (e) {
      if (!mounted) return;
      showSnack(context, e.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final nick = _nickCtrl.text.trim().isNotEmpty ? _nickCtrl.text.trim() : 'você';
    return Scaffold(
      appBar: AppBar(
        title: Text('Configurar Perfil · $_step/3'.replaceFirst('$_step', '${_step + 1}')),
        actions: [
          TextButton(
            onPressed: _saving ? null : _finish,
            child: const Text('Pular'),
          ),
        ],
      ),
      body: SafeArea(
        child: Stepper(
          currentStep: _step,
          onStepContinue: () {
            if (_step < 2) {
              setState(() => _step += 1);
            } else {
              _finish();
            }
          },
          onStepCancel: () {
            if (_step > 0) setState(() => _step -= 1);
          },
          controlsBuilder: (ctx, details) => Padding(
            padding: const EdgeInsets.only(top: 12),
            child: Row(
              children: [
                FilledButton(
                  onPressed: _saving ? null : details.onStepContinue,
                  child: Text(_step == 2 ? (_saving ? 'Salvando...' : 'Concluir') : 'Continuar'),
                ),
                if (_step > 0) ...[
                  const SizedBox(width: 10),
                  TextButton(onPressed: details.onStepCancel, child: const Text('Voltar')),
                ],
              ],
            ),
          ),
          steps: [
            Step(
              title: Text('Olá, $nick! Quem é você?'),
              isActive: _step >= 0,
              content: Column(
                children: [
                  TextField(
                    controller: _nameCtrl,
                    decoration: const InputDecoration(labelText: 'Nome completo', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: _nickCtrl,
                    decoration: const InputDecoration(labelText: 'Como o agente deve te chamar', border: OutlineInputBorder()),
                    onChanged: (_) => setState(() {}),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: _occCtrl,
                    decoration: const InputDecoration(labelText: 'Trabalho / Profissão', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _workSchedCtrl,
                          decoration: const InputDecoration(labelText: 'Horário (ex.: 08h-18h)', border: OutlineInputBorder()),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: TextField(
                          controller: _incomeCtrl,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          decoration: const InputDecoration(labelText: 'Renda mensal (R\$)', border: OutlineInputBorder()),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Você estuda atualmente?'),
                    value: _isStudent,
                    onChanged: (v) => setState(() => _isStudent = v),
                  ),
                  if (_isStudent) ...[
                    TextField(
                      controller: _courseCtrl,
                      decoration: const InputDecoration(labelText: 'Curso / Faculdade', border: OutlineInputBorder()),
                    ),
                    const SizedBox(height: 10),
                    TextField(
                      controller: _studySchedCtrl,
                      decoration: const InputDecoration(labelText: 'Horário das aulas', border: OutlineInputBorder()),
                    ),
                  ],
                ],
              ),
            ),
            Step(
              title: const Text('Modo Casal, Rotina & Gastos'),
              isActive: _step >= 1,
              content: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Como prefere abrir o app inicialmente?', style: TextStyle(fontWeight: FontWeight.w600)),
                  const SizedBox(height: 8),
                  SegmentedButton<String>(
                    segments: const [
                      ButtonSegment(value: 'couple', label: Text('Em Conjunto (Casal)'), icon: Icon(Icons.favorite_outline)),
                      ButtonSegment(value: 'personal', label: Text('Separado (Individual)'), icon: Icon(Icons.person_outline)),
                    ],
                    selected: <String>{_defaultScope},
                    onSelectionChanged: (s) => setState(() => _defaultScope = s.first),
                  ),
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Somar minhas finanças na visão do Casal'),
                    value: _sharePartner,
                    onChanged: (v) => setState(() => _sharePartner = v),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    controller: _routineCtrl,
                    maxLines: 2,
                    decoration: const InputDecoration(
                      labelText: 'Sua rotina essencial do dia a dia',
                      hintText: 'Ex.: Academia 06h, trabalho até 18h, estudo à noite',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: _fixedCtrl,
                    maxLines: 2,
                    decoration: const InputDecoration(
                      labelText: 'Principais gastos fixos',
                      hintText: 'Ex.: Aluguel, internet, mercado, transporte',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: _interestsCtrl,
                    decoration: const InputDecoration(
                      labelText: 'Interesses & programações',
                      border: OutlineInputBorder(),
                    ),
                  ),
                ],
              ),
            ),
            Step(
              title: const Text('Primeiro Objetivo ou Sonho'),
              isActive: _step >= 2,
              content: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Qual é um sonho ou meta importante agora, $nick?',
                    style: const TextStyle(fontSize: 13),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: _goalTitleCtrl,
                    decoration: const InputDecoration(
                      labelText: 'Sonho / Objetivo (opcional)',
                      hintText: 'Ex.: Viagem de férias, Reserva, Notebook novo',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: _goalAmtCtrl,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    decoration: const InputDecoration(
                      labelText: 'Meta financeira (R\$)',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 10),
                  SegmentedButton<String>(
                    segments: const [
                      ButtonSegment(value: 'couple', label: Text('Sonho do Casal')),
                      ButtonSegment(value: 'personal', label: Text('Objetivo Meu')),
                    ],
                    selected: <String>{_goalScope},
                    onSelectionChanged: (s) => setState(() => _goalScope = s.first),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
