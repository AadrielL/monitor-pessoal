import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../services/update_service.dart';
import 'common_widgets.dart';

Future<void> openUpdateDownload(
  BuildContext context,
  UpdateCheckResult result,
) async {
  final target = result.recommendedApkUrl.isNotEmpty
      ? result.recommendedApkUrl
      : result.releaseUrl;
  final uri = Uri.tryParse(target);
  if (uri == null) {
    showSnack(context, 'Link de download inválido.', isError: true);
    return;
  }

  var launched = await launchUrl(uri, mode: LaunchMode.externalApplication);
  if (!launched && result.releaseUrl.isNotEmpty && result.releaseUrl != target) {
    final fallbackUri = Uri.tryParse(result.releaseUrl);
    if (fallbackUri != null) {
      launched = await launchUrl(fallbackUri, mode: LaunchMode.externalApplication);
    }
  }
  if (!context.mounted) return;
  if (!launched) {
    showSnack(
      context,
      'Não foi possível abrir o navegador para baixar o APK.',
      isError: true,
    );
  }
}

Future<void> showUpdateDialog(
  BuildContext context,
  UpdateCheckResult result,
) async {
  await showDialog<void>(
    context: context,
    builder: (ctx) {
      final scheme = Theme.of(ctx).colorScheme;
      final notes = result.releaseNotes.trim().isNotEmpty
          ? result.releaseNotes.trim()
          : 'Melhorias e correções publicadas no GitHub Releases.';
      return AlertDialog(
        title: Row(
          children: [
            Icon(Icons.system_update_outlined, color: scheme.primary),
            const SizedBox(width: 8),
            Expanded(
              child: Text('Nova Versão v${result.latestVersion}'),
            ),
          ],
        ),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              TagBadge(
                text: 'v${result.currentVersion} → v${result.latestVersion}',
                color: scheme.primary,
              ),
              const SizedBox(height: 10),
              Text(
                'APK recomendado para este aparelho:',
                style: TextStyle(
                  fontSize: 12,
                  color: scheme.onSurfaceVariant,
                  fontWeight: FontWeight.w600,
                ),
              ),
              const SizedBox(height: 2),
              Text(
                result.recommendedApkName,
                style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 12),
              Text(
                'O que há de novo:',
                style: TextStyle(
                  fontSize: 12,
                  color: scheme.onSurfaceVariant,
                  fontWeight: FontWeight.w600,
                ),
              ),
              const SizedBox(height: 4),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: scheme.surfaceContainerHighest.withAlpha(110),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Text(
                  notes,
                  style: const TextStyle(fontSize: 12.5, height: 1.35),
                ),
              ),
              if (result.serverUpdateAvailable) ...[
                const SizedBox(height: 10),
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(
                    color: const Color(0xFFF59E0B).withAlpha(28),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(
                      color: const Color(0xFFF59E0B).withAlpha(110),
                    ),
                  ),
                  child: const Text(
                    'O servidor no PC também tem esta versão nova. '
                    'No Windows, execute atualizar-servidor.bat (ou bash scripts/atualizar-wsl.sh no Ubuntu WSL2).',
                    style: TextStyle(fontSize: 12),
                  ),
                ),
              ],
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('Depois'),
          ),
          TextButton(
            onPressed: () async {
              final relUri = Uri.tryParse(result.releaseUrl);
              Navigator.of(ctx).pop();
              if (relUri != null) {
                await launchUrl(relUri, mode: LaunchMode.externalApplication);
              }
            },
            child: const Text('Ver Release'),
          ),
          FilledButton.icon(
            onPressed: () async {
              Navigator.of(ctx).pop();
              await openUpdateDownload(context, result);
            },
            icon: const Icon(Icons.download_outlined, size: 18),
            label: const Text('Baixar APK'),
          ),
        ],
      );
    },
  );
}

class UpdateAvailableBanner extends StatelessWidget {
  final UpdateCheckResult result;
  final VoidCallback? onDismiss;

  const UpdateAvailableBanner({
    super.key,
    required this.result,
    this.onDismiss,
  });

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      color: scheme.primaryContainer.withAlpha(140),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        child: Row(
          children: [
            CircleAvatar(
              radius: 18,
              backgroundColor: scheme.primary.withAlpha(36),
              child: Icon(Icons.system_update_outlined, color: scheme.primary, size: 20),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Nova versão v${result.latestVersion} disponível',
                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13.5),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    'Instalada: v${result.currentVersion} · ${result.recommendedApkName}',
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(fontSize: 11.5, color: scheme.onSurfaceVariant),
                  ),
                ],
              ),
            ),
            const SizedBox(width: 6),
            FilledButton.tonal(
              onPressed: () => showUpdateDialog(context, result),
              child: const Text('Atualizar'),
            ),
            if (onDismiss != null)
              IconButton(
                onPressed: onDismiss,
                tooltip: 'Lembrar depois',
                icon: const Icon(Icons.close, size: 18),
              ),
          ],
        ),
      ),
    );
  }
}
