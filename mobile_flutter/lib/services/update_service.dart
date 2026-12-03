import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../version.dart';
import 'api_client.dart';
import 'permissions_bridge.dart';

final RegExp _semverRegex = RegExp(r'v?(\d+)\.(\d+)\.(\d+)');

List<int> parseSemver(String raw) {
  final match = _semverRegex.firstMatch(raw.trim());
  if (match == null) return const <int>[0, 0, 0];
  return <int>[
    int.tryParse(match.group(1) ?? '0') ?? 0,
    int.tryParse(match.group(2) ?? '0') ?? 0,
    int.tryParse(match.group(3) ?? '0') ?? 0,
  ];
}

bool isNewerSemver(String latest, String current) {
  final a = parseSemver(latest);
  final b = parseSemver(current);
  for (int i = 0; i < 3; i++) {
    if (a[i] > b[i]) return true;
    if (a[i] < b[i]) return false;
  }
  return false;
}

class UpdateCheckResult {
  final String currentVersion;
  final String latestVersion;
  final String serverVersion;
  final bool appUpdateAvailable;
  final bool serverUpdateAvailable;
  final String recommendedApkName;
  final String recommendedApkUrl;
  final String releaseUrl;
  final String releaseNotes;
  final String publishedAt;
  final String source;
  final bool isDismissed;

  const UpdateCheckResult({
    required this.currentVersion,
    required this.latestVersion,
    this.serverVersion = '',
    required this.appUpdateAvailable,
    this.serverUpdateAvailable = false,
    required this.recommendedApkName,
    required this.recommendedApkUrl,
    required this.releaseUrl,
    this.releaseNotes = '',
    this.publishedAt = '',
    this.source = 'github',
    this.isDismissed = false,
  });

  bool get shouldShowBanner => appUpdateAvailable && !isDismissed;
}

class UpdateService {
  static const String _dismissedKey = 'dismissed_update_version';

  static Future<String?> getDismissedVersion() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final val = prefs.getString(_dismissedKey)?.trim();
      return (val == null || val.isEmpty) ? null : val;
    } catch (_) {
      return null;
    }
  }

  static Future<void> dismissVersion(String version) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(_dismissedKey, version.trim());
    } catch (_) {
      // Ignorado em ambiente sem SharedPreferences persistente
    }
  }

  static Map<String, String> _pickBestApk(
    Map<String, dynamic> mappedAssets,
    List<String> abis,
    String fallbackUrl,
  ) {
    final normalizedAbis = abis.map((e) => e.toLowerCase()).toList();
    for (final abi in normalizedAbis) {
      if (abi.contains('arm64-v8a') && mappedAssets['arm64'] is Map) {
        final item = Map<String, dynamic>.from(mappedAssets['arm64'] as Map);
        return <String, String>{
          'name': (item['name'] ?? 'monitor-pessoal-redmi-arm64-v8a.apk').toString(),
          'url': (item['url'] ?? fallbackUrl).toString(),
        };
      }
    }
    for (final abi in normalizedAbis) {
      if (abi.contains('armeabi-v7a') && mappedAssets['armv7'] is Map) {
        final item = Map<String, dynamic>.from(mappedAssets['armv7'] as Map);
        return <String, String>{
          'name': (item['name'] ?? 'monitor-pessoal-moto-e7-armeabi-v7a.apk').toString(),
          'url': (item['url'] ?? fallbackUrl).toString(),
        };
      }
    }
    if (mappedAssets['universal'] is Map) {
      final item = Map<String, dynamic>.from(mappedAssets['universal'] as Map);
      return <String, String>{
        'name': (item['name'] ?? 'monitor-pessoal-universal.apk').toString(),
        'url': (item['url'] ?? fallbackUrl).toString(),
      };
    }
    for (final key in const <String>['arm64', 'armv7']) {
      if (mappedAssets[key] is Map) {
        final item = Map<String, dynamic>.from(mappedAssets[key] as Map);
        return <String, String>{
          'name': (item['name'] ?? 'APK').toString(),
          'url': (item['url'] ?? fallbackUrl).toString(),
        };
      }
    }
    return <String, String>{
      'name': 'Página da Release (GitHub)',
      'url': fallbackUrl,
    };
  }

  static Map<String, dynamic> _extractGithubAssets(List<dynamic> rawAssets) {
    final mapped = <String, dynamic>{};
    for (final raw in rawAssets) {
      if (raw is! Map) continue;
      final name = (raw['name'] ?? '').toString().trim();
      final url = (raw['browser_download_url'] ?? '').toString().trim();
      if (!name.toLowerCase().endsWith('.apk') || url.isEmpty) continue;
      final info = <String, dynamic>{'name': name, 'url': url};
      final lower = name.toLowerCase();
      if (lower.contains('arm64-v8a')) {
        mapped['arm64'] = info;
      } else if (lower.contains('armeabi-v7a')) {
        mapped['armv7'] = info;
      } else if (lower.contains('universal')) {
        mapped['universal'] = info;
      }
    }
    return mapped;
  }

  static Future<UpdateCheckResult?> checkForUpdates(
    ApiClient api, {
    bool force = false,
  }) async {
    final abis = await PermissionsBridge.getDeviceAbis();
    final abiCsv = abis.join(',');
    final dismissed = force ? null : await getDismissedVersion();

    try {
      final data = await api.checkUpdates(
        clientVersion: kAppVersion,
        abi: abiCsv,
        force: force,
      );
      final latestVersion = (data['latest_version'] ?? kAppVersion).toString().trim();
      final fallbackUrl = 'https://github.com/$kGithubRepo/releases/latest';
      final releaseUrl = (data['release_url'] ?? fallbackUrl).toString().trim();
      final apkName = (data['recommended_apk_name'] ?? 'Página da Release (GitHub)').toString();
      final apkUrl = (data['recommended_apk_url'] ?? releaseUrl).toString();
      final appAvail = data['app_update_available'] == true ||
          isNewerSemver(latestVersion, kAppVersion);

      return UpdateCheckResult(
        currentVersion: kAppVersion,
        latestVersion: latestVersion,
        serverVersion: (data['current_server_version'] ?? '').toString(),
        appUpdateAvailable: appAvail,
        serverUpdateAvailable: data['server_update_available'] == true,
        recommendedApkName: apkName,
        recommendedApkUrl: apkUrl,
        releaseUrl: releaseUrl,
        releaseNotes: (data['release_notes'] ?? '').toString(),
        publishedAt: (data['published_at'] ?? '').toString(),
        source: (data['source'] ?? 'backend').toString(),
        isDismissed: !force && dismissed == latestVersion,
      );
    } catch (_) {
      // Fallback direto para a API pública do GitHub Releases se o servidor estiver offline.
    }

    try {
      final uri = Uri.parse('https://api.github.com/repos/$kGithubRepo/releases/latest');
      final resp = await http
          .get(
            uri,
            headers: const <String, String>{
              'Accept': 'application/vnd.github+json',
              'User-Agent': 'MonitorPessoal/$kAppVersion',
            },
          )
          .timeout(const Duration(seconds: 8));
      if (resp.statusCode != 200) return null;

      final data = jsonDecode(utf8.decode(resp.bodyBytes));
      if (data is! Map<String, dynamic>) return null;

      final tag = (data['tag_name'] ?? '').toString().trim();
      final parsed = parseSemver(tag);
      final latestVersion = (parsed[0] == 0 && parsed[1] == 0 && parsed[2] == 0)
          ? tag.replaceFirst(RegExp(r'^[vV]'), '')
          : '${parsed[0]}.${parsed[1]}.${parsed[2]}';
      if (latestVersion.isEmpty) return null;

      final fallbackUrl = 'https://github.com/$kGithubRepo/releases/latest';
      final releaseUrl = (data['html_url'] ?? fallbackUrl).toString();
      final mappedAssets = _extractGithubAssets(
        (data['assets'] as List<dynamic>?) ?? const <dynamic>[],
      );
      final picked = _pickBestApk(mappedAssets, abis, releaseUrl);
      var notes = (data['body'] ?? '').toString().trim();
      if (notes.length > 1200) {
        notes = '${notes.substring(0, 1197).trimRight()}...';
      }

      return UpdateCheckResult(
        currentVersion: kAppVersion,
        latestVersion: latestVersion,
        appUpdateAvailable: isNewerSemver(latestVersion, kAppVersion),
        recommendedApkName: picked['name'] ?? 'Página da Release (GitHub)',
        recommendedApkUrl: picked['url'] ?? releaseUrl,
        releaseUrl: releaseUrl,
        releaseNotes: notes,
        publishedAt: (data['published_at'] ?? '').toString(),
        source: 'github_direct',
        isDismissed: !force && dismissed == latestVersion,
      );
    } catch (_) {
      return null;
    }
  }
}
