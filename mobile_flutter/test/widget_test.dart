import 'package:flutter_test/flutter_test.dart';
import 'package:monitor_pessoal/main.dart';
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
}
