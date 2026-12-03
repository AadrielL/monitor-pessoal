import 'package:flutter_test/flutter_test.dart';
import 'package:monitor_pessoal/main.dart';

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
}
