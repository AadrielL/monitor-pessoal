import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:monitor_pessoal/main.dart';
import 'package:monitor_pessoal/services/api_client.dart';
import 'package:monitor_pessoal/services/update_service.dart';
import 'package:monitor_pessoal/theme/app_theme.dart';
import 'package:monitor_pessoal/widgets/common_widgets.dart';
import 'package:monitor_pessoal/widgets/copilot_widgets.dart';
import 'package:monitor_pessoal/widgets/finance_charts.dart';
import 'package:monitor_pessoal/widgets/update_banner.dart';
import 'package:monitor_pessoal/widgets/voice_agent_dock.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  testWidgets('Exibe tela inicial com seletor de perfis Adriel e Ludmylla', (WidgetTester tester) async {
    await tester.pumpWidget(const MonitorPessoalApp(skipAutoRestore: true));
    await tester.pumpAndSettle();

    expect(find.text('Monitor Pessoal'), findsOneWidget);
    expect(find.text('Adriel'), findsOneWidget);
    expect(find.text('Ludmylla'), findsOneWidget);
    expect(find.text('URL do Servidor'), findsOneWidget);
    expect(find.text('PIN de Acesso'), findsOneWidget);
    expect(find.text('Entrar'), findsOneWidget);
  });

  testWidgets('Exibe assistente de permissoes na primeira abertura e avanca para login', (WidgetTester tester) async {
    SharedPreferences.setMockInitialValues(<String, Object>{});
    await tester.pumpWidget(
      const MonitorPessoalApp(
        skipAutoRestore: true,
        showPermissionsWizard: true,
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Permissões do Celular'), findsOneWidget);
    expect(find.text('Microfone (Assistente de Voz)'), findsOneWidget);
    expect(find.text('Notificações (WhatsApp e Nubank/Bancos)'), findsOneWidget);

    await tester.scrollUntilVisible(
      find.text('Segundo Plano sem Restrições (Bateria)'),
      200,
    );
    expect(find.text('Segundo Plano sem Restrições (Bateria)'), findsOneWidget);

    await tester.scrollUntilVisible(
      find.text('Continuar para o Login'),
      200,
    );
    await tester.pumpAndSettle();
    expect(find.text('Continuar para o Login'), findsOneWidget);

    await tester.tap(find.text('Continuar para o Login'));
    await tester.pumpAndSettle();

    expect(find.text('PIN de Acesso'), findsOneWidget);
  });

  testWidgets('Renderiza graficos financeiros e card de debito estimado em amarelo', (WidgetTester tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(
            child: Column(
              children: [
                const CommitmentGaugeBar(
                  commitment: {
                    'income': 3000.0,
                    'paid_expense': 1200.0,
                    'pending_confirmed': 200.0,
                    'estimated_pending': 650.0,
                    'projected_balance': 950.0,
                  },
                ),
                const CategoryDonutChart(
                  categories: [
                    {'category': 'Alimentação', 'spent': 800.0, 'limit': 1000.0, 'share_pct': 66.7},
                    {'category': 'Transporte', 'spent': 400.0, 'limit': 400.0, 'share_pct': 33.3},
                  ],
                ),
                const CashflowSixMonthChart(
                  monthlyTrend: [
                    {'label': 'Jul', 'income': 2800.0, 'expense': 1900.0, 'estimated': 0.0},
                    {'label': 'Ago', 'income': 3000.0, 'expense': 1200.0, 'estimated': 650.0},
                  ],
                ),
                const MonthlyBurnLineChart(
                  dailyCumulative: [
                    {'day': 1, 'cumulative_expense': 200.0, 'ideal_pace': 100.0},
                    {'day': 2, 'cumulative_expense': 450.0, 'ideal_pace': 200.0},
                  ],
                ),
                EstimatedAlertCard(
                  tx: const {
                    'id': 1,
                    'description': 'Regularização / Moto apreendida',
                    'amount': 650.0,
                    'estimated_min': 350.0,
                    'estimated_max': 1200.0,
                    'needs_update_reason': 'Confirmar taxas de guincho e pátio.',
                  },
                  onResolve: () {},
                ),
              ],
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Comprometimento & Previsão'), findsOneWidget);
    expect(find.text('Distribuição de Gastos por Categoria'), findsOneWidget);
    expect(find.text('Fluxo dos Últimos 6 Meses'), findsOneWidget);
    expect(find.text('Ritmo Acumulado de Gastos no Mês'), findsOneWidget);
    expect(find.text('ESTIMADO · ATUALIZAR'), findsOneWidget);
  });

  testWidgets('Transita entre as 5 cores suaves e gera temas claro/escuro validos', (WidgetTester tester) async {
    final tabKeys = <String>[
      resolvePaletteKey('auto', 0),
      resolvePaletteKey('auto', 1),
      resolvePaletteKey('auto', 2),
      resolvePaletteKey('auto', 3),
      resolvePaletteKey('auto', 4),
    ];
    expect(tabKeys, ['verde', 'azul', 'coral', 'rosa', 'branco']);

    for (final key in tabKeys) {
      final light = buildSoftTheme(key, Brightness.light);
      final dark = buildSoftTheme(key, Brightness.dark);
      await tester.pumpWidget(
        MaterialApp(
          theme: light,
          darkTheme: dark,
          home: Scaffold(
            body: Center(child: Text('Paleta $key')),
          ),
        ),
      );
      expect(find.text('Paleta $key'), findsOneWidget);
    }
  });

  testWidgets('Compara SemVer e renderiza banner de nova versao disponivel', (WidgetTester tester) async {
    expect(isNewerSemver('0.4.1', '0.4.0'), isTrue);
    expect(isNewerSemver('0.10.0', '0.4.9'), isTrue);
    expect(isNewerSemver('0.4.0', '0.4.0'), isFalse);
    expect(isNewerSemver('0.3.9', '0.4.0'), isFalse);

    const sample = UpdateCheckResult(
      currentVersion: '0.4.0',
      latestVersion: '0.4.1',
      serverVersion: '0.4.0',
      appUpdateAvailable: true,
      serverUpdateAvailable: true,
      recommendedApkName: 'monitor-pessoal-redmi-arm64-v8a.apk',
      recommendedApkUrl: 'https://github.com/AadrielL/monitor-pessoal/releases/latest',
      releaseUrl: 'https://github.com/AadrielL/monitor-pessoal/releases/latest',
      releaseNotes: 'Atualizador automático adicionado.',
    );

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: UpdateAvailableBanner(
            result: sample,
            onDismiss: () {},
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Nova versão v0.4.1 disponível'), findsOneWidget);
    expect(find.text('Atualizar'), findsOneWidget);
    expect(formatLatencyLabel(0), '');
    expect(formatLatencyLabel(45), '45ms');
    expect(formatLatencyLabel(1800), '1.8s');
  });

  testWidgets('Renderiza barra flutuante do Agente de Voz em modo compacto', (WidgetTester tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: const Center(child: Text('Conteúdo')),
          bottomNavigationBar: VoiceAgentDock(
            api: ApiClient(baseUrl: 'http://127.0.0.1:8765'),
            scope: 'personal',
            currentUser: const {'nickname': 'Adriel'},
            onAction: (_) async {},
            onDataChanged: () {},
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Agente de Voz'), findsOneWidget);
    expect(find.text('Contínuo'), findsOneWidget);
  });
}
