import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:mr_sales/api/purchase_order_api.dart' show ImportFailure;
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';

/// A spreadsheet the owner chose, already read into memory.
class PickedImportFile {
  PickedImportFile({required this.name, required this.bytes});

  final String name;
  final List<int> bytes;
}

/// Opens the platform file picker for a .csv/.xlsx and returns its bytes.
///
/// `withData: true` is what makes this work on Flutter web as well as mobile:
/// it hands back the bytes directly rather than a path, so no `dart:io File`
/// is ever needed. Returns null when the owner backs out of the picker.
Future<PickedImportFile?> pickImportFile() async {
  final result = await FilePicker.platform.pickFiles(
    type: FileType.custom,
    allowedExtensions: const ['csv', 'xlsx'],
    withData: true,
  );
  if (result == null || result.files.isEmpty) return null;
  final file = result.files.first;
  final bytes = file.bytes;
  if (bytes == null) return null;
  return PickedImportFile(name: file.name, bytes: bytes);
}

/// Renders a rejected bulk import as a readable list of row complaints
/// ("Row 3: price - must be >= 0") rather than a raw JSON dump, and states
/// plainly that nothing was imported - the backend validates every row before
/// writing anything, so a failure is always all-or-nothing.
Future<void> showImportFailureSheet(
  BuildContext context,
  ImportFailure failure,
) {
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    backgroundColor: Colors.transparent,
    builder: (context) {
      final isDark = context.theme.brightness == Brightness.dark;
      final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
      final inkFaint =
          isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

      return Container(
        constraints: BoxConstraints(
          maxHeight: MediaQuery.of(context).size.height * 0.75,
        ),
        decoration: BoxDecoration(
          color: context.theme.scaffoldBackgroundColor,
          borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
        ),
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.error_outline_rounded,
                    color: Colors.redAccent, size: 22),
                const SizedBox(width: 10),
                Expanded(
                  child: Text('Import rejected', style: context.headlineSmall),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Text(failure.message, style: TextStyle(fontSize: 13, color: ink)),
            const SizedBox(height: 6),
            Text(
              'Nothing was imported. Fix the file and upload it again.',
              style: TextStyle(fontSize: 12.5, color: inkFaint),
            ),
            if (failure.rows.isNotEmpty) ...[
              const SizedBox(height: 16),
              Text(
                failure.rowsRead == null
                    ? 'Problems found'
                    : 'Problems found in ${failure.rowsRead} row(s) read',
                style: TextStyle(
                    fontSize: 12, fontWeight: FontWeight.w700, color: inkFaint),
              ),
              const SizedBox(height: 8),
              Flexible(
                child: ListView.builder(
                  shrinkWrap: true,
                  itemCount: failure.rows.length,
                  itemBuilder: (context, index) {
                    final row = failure.rows[index];
                    return Padding(
                      padding: const EdgeInsets.only(bottom: 6),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('•  ', style: TextStyle(color: inkFaint)),
                          Expanded(
                            child: Text(
                              row.toString(),
                              style: TextStyle(fontSize: 12.5, color: ink),
                            ),
                          ),
                        ],
                      ),
                    );
                  },
                ),
              ),
            ],
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              height: 48,
              child: FilledButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('Close'),
              ),
            ),
          ],
        ),
      );
    },
  );
}
