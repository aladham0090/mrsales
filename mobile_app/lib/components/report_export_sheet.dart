import 'package:file_picker/file_picker.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:mr_sales/api/api_client.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/platform/open_url.dart';

/// Universal report download (Enhance.txt item 6): asks the owner/manager to
/// choose Excel or PDF, then either fetches the bytes and hands them to the
/// platform's native "Save As" dialog (mobile/desktop), or opens the export
/// URL in a new tab so the browser's own download flow takes over (web).
///
/// `path` is the `/reports/export/...` route (no leading format query — this
/// appends `?format=xlsx` or `?format=pdf` itself); `query` carries any other
/// filter params (date window, stock filter, etc.) already present on the
/// screen's own request.
Future<void> showReportDownloadSheet(
  BuildContext context, {
  required ApiClient client,
  required String path,
  required String filenameStem,
  Map<String, dynamic> query = const {},
}) async {
  final format = await showModalBottomSheet<_ExportFormat>(
    context: context,
    backgroundColor: Colors.transparent,
    builder: (_) => const _FormatPickerSheet(),
  );
  if (format == null || !context.mounted) return;

  final downloadingMsg = context.trOnce('reports.downloading');
  final failedMsg = context.trOnce('reports.exportFailed');
  Fluttertoast.showToast(msg: downloadingMsg);

  try {
    if (kIsWeb) {
      final token = await client.currentAccessToken;
      final url = client.buildUrl(path, {
        ...query,
        'format': format.value,
        if (token != null) 'access_token': token,
      });
      openUrlInNewTab(url);
      return;
    }

    final bytes = await client.getBytes(path, query: {
      ...query,
      'format': format.value,
    });
    final filename = '$filenameStem.${format.extension}';
    final savedPath = await FilePicker.platform.saveFile(
      fileName: filename,
      bytes: Uint8List.fromList(bytes),
      type: FileType.custom,
      allowedExtensions: [format.extension],
    );
    if (savedPath == null) return; // owner cancelled the save dialog
    if (!context.mounted) return;
    Fluttertoast.showToast(msg: context.trOnce('reports.downloaded'));
  } on ApiException catch (e) {
    Fluttertoast.showToast(msg: e.message);
  } catch (_) {
    Fluttertoast.showToast(msg: failedMsg);
  }
}

enum _ExportFormat {
  xlsx('XLSX', 'xlsx'),
  pdf('PDF', 'pdf');

  const _ExportFormat(this.value, this.extension);
  final String value;
  final String extension;
}

class _FormatPickerSheet extends StatelessWidget {
  const _FormatPickerSheet();

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Container(
      decoration: BoxDecoration(
        color: context.theme.scaffoldBackgroundColor,
        borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
      ),
      padding: const EdgeInsets.fromLTRB(20, 20, 20, 28),
      child: SafeArea(
        top: false,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(context.tr('reports.downloadReport'), style: context.headlineSmall),
            const SizedBox(height: 4),
            Text(
              context.tr('reports.chooseFormat'),
              style: TextStyle(fontSize: 12.5, color: inkFaint),
            ),
            const SizedBox(height: 16),
            _FormatTile(
              icon: Icons.table_chart_outlined,
              label: context.tr('reports.formatExcel'),
              line: line,
              ink: ink,
              onTap: () => Navigator.pop(context, _ExportFormat.xlsx),
            ),
            const SizedBox(height: 10),
            _FormatTile(
              icon: Icons.picture_as_pdf_outlined,
              label: context.tr('reports.formatPdf'),
              line: line,
              ink: ink,
              onTap: () => Navigator.pop(context, _ExportFormat.pdf),
            ),
          ],
        ),
      ),
    );
  }
}

class _FormatTile extends StatelessWidget {
  const _FormatTile({
    required this.icon,
    required this.label,
    required this.line,
    required this.ink,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final Color line;
  final Color ink;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.transparent,
      child: InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
          decoration: BoxDecoration(
            border: Border.all(color: line),
            borderRadius: BorderRadius.circular(14),
          ),
          child: Row(
            children: [
              Icon(icon, size: 20, color: ColorConstant.accent),
              const SizedBox(width: 12),
              Text(label,
                  style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: ink)),
              const Spacer(),
              Icon(Icons.chevron_right_rounded, size: 20, color: ink.withValues(alpha: 0.4)),
            ],
          ),
        ),
      ),
    );
  }
}
