import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

class ApiException implements Exception {
  final String message;
  final int? statusCode;

  const ApiException(this.message, [this.statusCode]);

  @override
  String toString() => message;
}

class ApiClient {
  String baseUrl;
  String? token;
  final http.Client _http = http.Client();

  ApiClient({required this.baseUrl, this.token});

  String get cleanBaseUrl => baseUrl.trim().replaceAll(RegExp(r'/+$'), '');

  Map<String, String> _headers({bool jsonBody = false}) {
    final map = <String, String>{};
    if (jsonBody) {
      map['Content-Type'] = 'application/json; charset=utf-8';
    }
    final tok = token;
    if (tok != null && tok.isNotEmpty) {
      map['Authorization'] = 'Bearer $tok';
    }
    return map;
  }

  Uri _uri(String path, [Map<String, String>? query]) {
    final normalized = path.startsWith('/') ? path : '/$path';
    final parsed = Uri.parse('$cleanBaseUrl$normalized');
    if (query == null || query.isEmpty) return parsed;
    return parsed.replace(queryParameters: query);
  }

  Future<Map<String, dynamic>> _send(
    Future<http.Response> Function() requestFn,
  ) async {
    try {
      final resp = await requestFn().timeout(const Duration(seconds: 25));
      final raw = utf8.decode(resp.bodyBytes);
      Map<String, dynamic> data = <String, dynamic>{};
      if (raw.trim().isNotEmpty) {
        final decoded = jsonDecode(raw);
        if (decoded is Map<String, dynamic>) {
          data = decoded;
        }
      }
      if (resp.statusCode >= 200 && resp.statusCode < 300) {
        return data;
      }
      final detail = data['detail']?.toString() ?? 'Erro HTTP ${resp.statusCode}';
      throw ApiException(detail, resp.statusCode);
    } on ApiException {
      rethrow;
    } on TimeoutException {
      throw const ApiException('Tempo limite esgotado. Verifique se o PC está ligado.');
    } on SocketException {
      throw const ApiException('Não foi possível conectar ao servidor do PC.');
    } catch (e) {
      throw ApiException('Erro de comunicação: $e');
    }
  }

  Future<Map<String, dynamic>> checkHealth() {
    return _send(() => http.get(_uri('/health')));
  }

  Future<Map<String, dynamic>> getProfiles() {
    return _send(() => http.get(_uri('/api/auth/profiles')));
  }

  Future<Map<String, dynamic>> registerProfile(Map<String, dynamic> body) {
    return _send(
      () => http.post(
        _uri('/api/auth/register-profile'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(body),
      ),
    );
  }

  Future<Map<String, dynamic>> login(String pin, {String? userSlug, int? userId}) async {
    final payload = <String, dynamic>{'pin': pin};
    if (userSlug != null && userSlug.isNotEmpty) payload['user_slug'] = userSlug;
    if (userId != null) payload['user_id'] = userId;
    final res = await _send(
      () => http.post(
        _uri('/api/auth/login'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(payload),
      ),
    );
    final newToken = res['token']?.toString();
    if (newToken != null && newToken.isNotEmpty) {
      token = newToken;
    }
    return res;
  }

  Future<Map<String, dynamic>> getMe() {
    return _send(() => http.get(_uri('/api/auth/me'), headers: _headers()));
  }

  Future<Map<String, dynamic>> changePin(String currentPin, String newPin) {
    return _send(
      () => http.post(
        _uri('/api/auth/change-pin'),
        headers: _headers(jsonBody: true),
        body: jsonEncode({'current_pin': currentPin, 'new_pin': newPin}),
      ),
    );
  }

  Future<Map<String, dynamic>> getProfile() {
    return _send(() => http.get(_uri('/api/users/profile'), headers: _headers()));
  }

  Future<Map<String, dynamic>> updateProfile(Map<String, dynamic> body) {
    return _send(
      () => http.patch(
        _uri('/api/users/profile'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(body),
      ),
    );
  }

  Future<Map<String, dynamic>> submitOnboarding(Map<String, dynamic> body) {
    return _send(
      () => http.post(
        _uri('/api/users/onboarding'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(body),
      ),
    );
  }

  Future<Map<String, dynamic>> getDashboard({String scope = 'personal'}) {
    return _send(
      () => http.get(_uri('/api/dashboard', {'scope': scope}), headers: _headers()),
    );
  }

  Future<Map<String, dynamic>> getPeriodDashboard({
    required String period,
    String? date,
    String scope = 'personal',
  }) {
    final q = <String, String>{'period': period, 'scope': scope};
    if (date != null && date.isNotEmpty) q['date'] = date;
    return _send(
      () => http.get(_uri('/api/analytics/dashboard', q), headers: _headers()),
    );
  }

  Future<Map<String, dynamic>> generateBriefing() {
    return _send(
      () => http.post(_uri('/api/briefing/generate'), headers: _headers()),
    );
  }

  Future<Map<String, dynamic>> getCheckin(String date) {
    return _send(
      () => http.get(_uri('/api/checkins', {'date': date}), headers: _headers()),
    );
  }

  Future<Map<String, dynamic>> saveCheckin(Map<String, dynamic> body) {
    return _send(
      () => http.put(
        _uri('/api/checkins'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(body),
      ),
    );
  }

  Future<Map<String, dynamic>> getGoals({String scope = 'all'}) {
    return _send(
      () => http.get(_uri('/api/goals', {'scope': scope}), headers: _headers()),
    );
  }

  Future<Map<String, dynamic>> createGoal(Map<String, dynamic> body) {
    return _send(
      () => http.post(
        _uri('/api/goals'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(body),
      ),
    );
  }

  Future<Map<String, dynamic>> updateGoal(int id, Map<String, dynamic> body) {
    return _send(
      () => http.patch(
        _uri('/api/goals/$id'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(body),
      ),
    );
  }

  Future<Map<String, dynamic>> deleteGoal(int id) {
    return _send(() => http.delete(_uri('/api/goals/$id'), headers: _headers()));
  }

  Future<Map<String, dynamic>> contributeGoal(int id, Map<String, dynamic> body) {
    return _send(
      () => http.post(
        _uri('/api/goals/$id/contribute'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(body),
      ),
    );
  }

  Future<Map<String, dynamic>> getWhatsApp({String resolved = '0'}) {
    return _send(
      () => http.get(
        _uri('/api/whatsapp', {'resolved': resolved}),
        headers: _headers(),
      ),
    );
  }

  Future<Map<String, dynamic>> updateWhatsApp(int id, Map<String, dynamic> body) {
    return _send(
      () => http.patch(
        _uri('/api/whatsapp/$id'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(body),
      ),
    );
  }

  Future<Map<String, dynamic>> sendTestWhatsApp() {
    return _send(
      () => http.post(
        _uri('/api/whatsapp/test'),
        headers: _headers(jsonBody: true),
        body: jsonEncode({
          'sender': 'Teste pelo Celular',
          'message': 'Oi! Consegue verificar o Pix de R\$ 45,00 hoje?',
        }),
      ),
    );
  }

  Future<Map<String, dynamic>> getEmails({String unread = 'all'}) {
    final q = unread == 'all' ? null : {'unread': unread};
    return _send(() => http.get(_uri('/api/emails', q), headers: _headers()));
  }

  Future<Map<String, dynamic>> updateEmail(int id, {required int isRead}) {
    return _send(
      () => http.patch(
        _uri('/api/emails/$id'),
        headers: _headers(jsonBody: true),
        body: jsonEncode({'is_read': isRead}),
      ),
    );
  }

  Future<Map<String, dynamic>> syncEmails() {
    return _send(() => http.post(_uri('/api/emails/sync'), headers: _headers()));
  }

  Future<Map<String, dynamic>> getFinanceSummary(String month, {String scope = 'personal'}) {
    return _send(
      () => http.get(
        _uri('/api/finance/summary', {'month': month, 'scope': scope}),
        headers: _headers(),
      ),
    );
  }

  Future<Map<String, dynamic>> getTransactions(String month, {String scope = 'personal'}) {
    return _send(
      () => http.get(
        _uri('/api/finance/transactions', {'month': month, 'scope': scope, 'limit': '120'}),
        headers: _headers(),
      ),
    );
  }

  Future<Map<String, dynamic>> createTransaction(Map<String, dynamic> body) {
    return _send(
      () => http.post(
        _uri('/api/finance/transactions'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(body),
      ),
    );
  }

  Future<Map<String, dynamic>> updateTransaction(int id, Map<String, dynamic> body) {
    return _send(
      () => http.patch(
        _uri('/api/finance/transactions/$id'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(body),
      ),
    );
  }

  Future<Map<String, dynamic>> deleteTransaction(int id) {
    return _send(
      () => http.delete(_uri('/api/finance/transactions/$id'), headers: _headers()),
    );
  }

  Future<Map<String, dynamic>> upsertBudget(String category, double monthlyLimit, {String scope = 'personal'}) {
    return _send(
      () => http.put(
        _uri('/api/finance/budgets'),
        headers: _headers(jsonBody: true),
        body: jsonEncode({'category': category, 'monthly_limit': monthlyLimit, 'scope': scope}),
      ),
    );
  }

  Future<Map<String, dynamic>> getBankNotifications() {
    return _send(() => http.get(_uri('/api/finance/bank-notifications'), headers: _headers()));
  }

  Future<Map<String, dynamic>> testBankNotification({String scope = 'personal'}) {
    return _send(
      () => http.post(
        _uri('/api/finance/test-bank-notification'),
        headers: _headers(jsonBody: true),
        body: jsonEncode({
          'bank': 'Nubank',
          'package': 'com.nu.production',
          'title': 'Compra aprovada',
          'message': 'Compra de R\$ 38,50 aprovada em Padaria Teste',
          'scope': scope,
        }),
      ),
    );
  }

  Future<Map<String, dynamic>> importFinanceBytes({
    required String filename,
    required List<int> bytes,
    String scope = 'personal',
  }) async {
    try {
      final req = http.MultipartRequest('POST', _uri('/api/finance/import', {'scope': scope}));
      final tok = token;
      if (tok != null && tok.isNotEmpty) {
        req.headers['Authorization'] = 'Bearer $tok';
      }
      req.files.add(http.MultipartFile.fromBytes('file', bytes, filename: filename));
      final streamed = await req.send().timeout(const Duration(seconds: 35));
      final resp = await http.Response.fromStream(streamed);
      final data = jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>;
      if (resp.statusCode >= 200 && resp.statusCode < 300) {
        return data;
      }
      throw ApiException(data['detail']?.toString() ?? 'Falha na importação', resp.statusCode);
    } on ApiException {
      rethrow;
    } catch (e) {
      throw ApiException('Erro ao enviar arquivo: $e');
    }
  }

  Future<Map<String, dynamic>> getTasks({String statusFilter = 'open', String scope = 'all'}) {
    return _send(
      () => http.get(
        _uri('/api/tasks', {'status_filter': statusFilter, 'scope': scope}),
        headers: _headers(),
      ),
    );
  }

  Future<Map<String, dynamic>> createTask(Map<String, dynamic> body) {
    return _send(
      () => http.post(
        _uri('/api/tasks'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(body),
      ),
    );
  }

  Future<Map<String, dynamic>> updateTask(int id, Map<String, dynamic> body) {
    return _send(
      () => http.patch(
        _uri('/api/tasks/$id'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(body),
      ),
    );
  }

  Future<Map<String, dynamic>> deleteTask(int id) {
    return _send(() => http.delete(_uri('/api/tasks/$id'), headers: _headers()));
  }

  Future<Map<String, dynamic>> getEvents({String scope = 'all'}) {
    return _send(() => http.get(_uri('/api/events', {'scope': scope}), headers: _headers()));
  }

  Future<Map<String, dynamic>> createEvent(Map<String, dynamic> body) {
    return _send(
      () => http.post(
        _uri('/api/events'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(body),
      ),
    );
  }

  Future<Map<String, dynamic>> deleteEvent(int id) {
    return _send(() => http.delete(_uri('/api/events/$id'), headers: _headers()));
  }

  Future<Map<String, dynamic>> getInterestItems({String topic = 'all', bool savedOnly = false}) {
    final q = <String, String>{};
    if (topic != 'all') q['topic'] = topic;
    if (savedOnly) q['saved'] = '1';
    return _send(() => http.get(_uri('/api/interests/items', q), headers: _headers()));
  }

  Future<Map<String, dynamic>> updateInterestItem(int id, Map<String, dynamic> body) {
    return _send(
      () => http.patch(
        _uri('/api/interests/items/$id'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(body),
      ),
    );
  }

  Future<Map<String, dynamic>> getInterestSources() {
    return _send(() => http.get(_uri('/api/interests/sources'), headers: _headers()));
  }

  Future<Map<String, dynamic>> createInterestSource(Map<String, dynamic> body) {
    return _send(
      () => http.post(
        _uri('/api/interests/sources'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(body),
      ),
    );
  }

  Future<Map<String, dynamic>> deleteInterestSource(int id) {
    return _send(() => http.delete(_uri('/api/interests/sources/$id'), headers: _headers()));
  }

  Future<Map<String, dynamic>> syncInterests() {
    return _send(() => http.post(_uri('/api/interests/sync'), headers: _headers()));
  }

  Future<Map<String, dynamic>> getAgents() {
    return _send(() => http.get(_uri('/api/agents'), headers: _headers()));
  }

  Future<Map<String, dynamic>> runAgent(String name) {
    return _send(() => http.post(_uri('/api/agents/run/$name'), headers: _headers()));
  }

  Future<Map<String, dynamic>> getChatHistory() {
    return _send(() => http.get(_uri('/api/assistant/chat'), headers: _headers()));
  }

  Future<Map<String, dynamic>> sendChatMessage(String message, {String scope = 'all'}) {
    return _send(
      () => http.post(
        _uri('/api/assistant/chat'),
        headers: _headers(jsonBody: true),
        body: jsonEncode({'message': message, 'scope': scope}),
      ),
    );
  }

  Future<Map<String, dynamic>> clearChatHistory() {
    return _send(() => http.delete(_uri('/api/assistant/chat'), headers: _headers()));
  }

  Future<Map<String, dynamic>> sendVoiceCommand({
    required String text,
    String scope = 'personal',
    bool requireConfirmation = false,
  }) {
    return _send(
      () => http.post(
        _uri('/api/assistant/voice-command'),
        headers: _headers(jsonBody: true),
        body: jsonEncode({
          'text': text,
          'scope': scope,
          'require_confirmation': requireConfirmation,
        }),
      ),
    );
  }

  Future<Map<String, dynamic>> getSystemStatus() {
    return _send(() => http.get(_uri('/api/system/status'), headers: _headers()));
  }

  Future<Map<String, dynamic>> updateSystemSettings(Map<String, dynamic> body) {
    return _send(
      () => http.patch(
        _uri('/api/system/settings'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(body),
      ),
    );
  }

  Future<Map<String, dynamic>> getCharts({String scope = 'personal', String? date}) {
    final q = <String, String>{'scope': scope};
    if (date != null && date.isNotEmpty) q['date'] = date;
    return _send(() => http.get(_uri('/api/analytics/charts', q), headers: _headers()));
  }

  Future<Map<String, dynamic>> getAval({String scope = 'personal', double extraExpense = 0}) {
    return _send(
      () => http.get(
        _uri('/api/assistant/aval', {
          'scope': scope,
          'extra_expense': extraExpense.toStringAsFixed(2),
        }),
        headers: _headers(),
      ),
    );
  }

  Future<Map<String, dynamic>> getEstimatedDebts({String scope = 'personal'}) {
    return _send(
      () => http.get(
        _uri('/api/finance/estimated', {'scope': scope}),
        headers: _headers(),
      ),
    );
  }

  Future<Map<String, dynamic>> resolveEstimatedTransaction(
    int id, {
    required double amount,
    bool markPaid = false,
    String? notes,
  }) {
    final payload = <String, dynamic>{
      'amount': amount,
      'mark_paid': markPaid,
    };
    if (notes != null) payload['notes'] = notes;
    return _send(
      () => http.post(
        _uri('/api/finance/transactions/$id/resolve-estimate'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(payload),
      ),
    );
  }

  Future<Map<String, dynamic>> getProposals({String status = 'pending'}) {
    return _send(
      () => http.get(
        _uri('/api/assistant/proposals', {'status_filter': status}),
        headers: _headers(),
      ),
    );
  }

  Future<Map<String, dynamic>> approveProposal(int id, [Map<String, dynamic>? overrides]) {
    return _send(
      () => http.post(
        _uri('/api/assistant/proposals/$id/approve'),
        headers: _headers(jsonBody: true),
        body: jsonEncode(overrides ?? <String, dynamic>{}),
      ),
    );
  }

  Future<Map<String, dynamic>> rejectProposal(int id) {
    return _send(
      () => http.post(
        _uri('/api/assistant/proposals/$id/reject'),
        headers: _headers(),
      ),
    );
  }

  Future<Map<String, dynamic>> sendReactMessage(String message, {String scope = 'personal'}) {
    return _send(
      () => http.post(
        _uri('/api/assistant/react'),
        headers: _headers(jsonBody: true),
        body: jsonEncode({'message': message, 'scope': scope}),
      ),
    );
  }

  Stream<Map<String, dynamic>> streamChatMessage(
    String message, {
    String scope = 'personal',
  }) async* {
    final req = http.Request('POST', _uri('/api/assistant/chat/stream'))
      ..headers.addAll(_headers(jsonBody: true))
      ..headers['Accept'] = 'text/event-stream'
      ..body = jsonEncode({'message': message, 'scope': scope});

    late final http.StreamedResponse streamed;
    try {
      streamed = await _http.send(req).timeout(const Duration(seconds: 40));
    } on TimeoutException {
      throw const ApiException('Tempo limite esgotado ao iniciar streaming.');
    } on SocketException {
      throw const ApiException('Não foi possível conectar ao servidor do PC.');
    } catch (e) {
      throw ApiException('Erro de streaming: $e');
    }

    if (streamed.statusCode < 200 || streamed.statusCode >= 300) {
      final errBody = await streamed.stream.bytesToString();
      throw ApiException(
        errBody.isNotEmpty ? errBody : 'Erro HTTP ${streamed.statusCode}',
        streamed.statusCode,
      );
    }

    final lines = streamed.stream
        .transform(utf8.decoder)
        .transform(const LineSplitter());

    await for (final line in lines) {
      final trimmed = line.trim();
      if (!trimmed.startsWith('data:')) continue;
      final rawJson = trimmed.substring(5).trim();
      if (rawJson.isEmpty) continue;
      try {
        final decoded = jsonDecode(rawJson);
        if (decoded is Map<String, dynamic>) {
          yield decoded;
        } else if (decoded is Map) {
          yield Map<String, dynamic>.from(decoded);
        }
      } catch (_) {
        // Ignora evento malformado no fluxo
      }
    }
  }

  Future<Map<String, dynamic>> getSecurityOverview({int hours = 24}) {
    return _send(
      () => http.get(
        _uri('/api/security/overview', {'hours': hours.toString()}),
        headers: _headers(),
      ),
    );
  }

  Future<Map<String, dynamic>> getSecurityLogs({String severity = 'all', int limit = 80}) {
    return _send(
      () => http.get(
        _uri('/api/security/logs', {'severity': severity, 'limit': limit.toString()}),
        headers: _headers(),
      ),
    );
  }

  Future<Map<String, dynamic>> getAssistantPersona() {
    return _send(() => http.get(_uri('/api/assistant/persona'), headers: _headers()));
  }

  Future<Map<String, dynamic>> deletePersonaTrait(int id) {
    return _send(() => http.delete(_uri('/api/assistant/persona/$id'), headers: _headers()));
  }

  Future<Map<String, dynamic>> checkUpdates({
    required String clientVersion,
    String? abi,
    bool force = false,
  }) {
    final q = <String, String>{
      'client_version': clientVersion,
      if (abi != null && abi.isNotEmpty) 'abi': abi,
      if (force) 'force': 'true',
    };
    return _send(() => http.get(_uri('/api/system/updates', q), headers: _headers()));
  }
}
