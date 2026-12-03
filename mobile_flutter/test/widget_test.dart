import 'package:flutter_test/flutter_test.dart';
import 'package:monitor_pessoal/main.dart';

void main() {
  testWidgets('Exibe tela inicial de login e conexao com o PC', (WidgetTester tester) async {
    await tester.pumpWidget(const MonitorPessoalApp(skipAutoRestore: true));
    await tester.pumpAndSettle();

    expect(find.text('Monitor Pessoal'), findsOneWidget);
    expect(find.text('URL do Servidor'), findsOneWidget);
    expect(find.text('PIN de Acesso'), findsOneWidget);
    expect(find.text('Entrar'), findsOneWidget);
  });
}
