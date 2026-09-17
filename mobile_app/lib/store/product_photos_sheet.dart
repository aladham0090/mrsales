import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/store_product_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';

/// Product photo management (fills the gap found while shipping the Enhance
/// round: `ProductImage` always had a `storage_url` column but nothing ever
/// let a store owner actually attach a file to it). Lists a product's
/// photos, lets the owner upload a new one from the gallery/file picker
/// (works on web and native — `withData: true` avoids needing `dart:io`),
/// remove one, and mark one primary.
Future<void> showProductPhotosSheet(
  BuildContext context, {
  required StoreProductApi api,
  required String productId,
  required String productName,
}) {
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    backgroundColor: Colors.transparent,
    builder: (_) => _ProductPhotosSheet(
      api: api,
      productId: productId,
      productName: productName,
    ),
  );
}

class _ProductPhotosSheet extends StatefulWidget {
  const _ProductPhotosSheet({
    required this.api,
    required this.productId,
    required this.productName,
  });

  final StoreProductApi api;
  final String productId;
  final String productName;

  @override
  State<_ProductPhotosSheet> createState() => _ProductPhotosSheetState();
}

class _ProductPhotosSheetState extends State<_ProductPhotosSheet> {
  late Future<List<ProductImage>> _future;
  bool _uploading = false;

  @override
  void initState() {
    super.initState();
    _future = widget.api.listImages(widget.productId);
  }

  void _reload() {
    setState(() => _future = widget.api.listImages(widget.productId));
  }

  Future<void> _upload() async {
    final result = await FilePicker.platform.pickFiles(
      type: FileType.image,
      withData: true,
    );
    final picked = result?.files.firstOrNull;
    final bytes = picked?.bytes;
    if (picked == null || bytes == null) return;
    if (!mounted) return;

    final tooLargeMsg = context.trOnce('products.photoTooLarge');
    if (bytes.length > 5 * 1024 * 1024) {
      Fluttertoast.showToast(msg: tooLargeMsg);
      return;
    }

    final uploadedMsg = context.trOnce('products.photoUploaded');
    final failedMsg = context.trOnce('products.photoUploadFailed');
    setState(() => _uploading = true);
    try {
      final existing = await widget.api.listImages(widget.productId);
      await widget.api.uploadImage(
        widget.productId,
        filename: picked.name,
        bytes: bytes,
        isPrimary: existing.isEmpty,
      );
      Fluttertoast.showToast(msg: uploadedMsg);
      _reload();
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message.isNotEmpty ? e.message : failedMsg);
    } catch (_) {
      Fluttertoast.showToast(msg: failedMsg);
    } finally {
      if (mounted) setState(() => _uploading = false);
    }
  }

  Future<void> _delete(ProductImage image) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(context.tr('products.photoDeleteQuestion')),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(context.tr('common.cancel')),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(context.tr('common.delete')),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    if (!mounted) return;

    final deletedMsg = context.trOnce('products.photoDeleted');
    final failedMsg = context.trOnce('products.photoDeleteFailed');
    try {
      await widget.api.deleteImage(widget.productId, image.id);
      Fluttertoast.showToast(msg: deletedMsg);
      _reload();
    } catch (_) {
      Fluttertoast.showToast(msg: failedMsg);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;

    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: Container(
        constraints: BoxConstraints(maxHeight: MediaQuery.of(context).size.height * 0.8),
        decoration: BoxDecoration(
          color: context.theme.scaffoldBackgroundColor,
          borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
        ),
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(context.tr('products.photos'), style: context.headlineSmall),
            const SizedBox(height: 2),
            Text(widget.productName, style: TextStyle(fontSize: 12.5, color: inkFaint)),
            const SizedBox(height: 16),
            Flexible(
              child: FutureBuilder<List<ProductImage>>(
                future: _future,
                builder: (context, snapshot) {
                  if (snapshot.connectionState == ConnectionState.waiting) {
                    return const Padding(
                      padding: EdgeInsets.symmetric(vertical: 24),
                      child: Center(child: CircularProgressIndicator()),
                    );
                  }
                  final images = snapshot.data ?? const [];
                  if (images.isEmpty) {
                    return Padding(
                      padding: const EdgeInsets.symmetric(vertical: 24),
                      child: Center(
                        child: Text(
                          context.tr('products.noPhotosYet'),
                          style: TextStyle(color: inkFaint, fontSize: 13),
                          textAlign: TextAlign.center,
                        ),
                      ),
                    );
                  }
                  return SingleChildScrollView(
                    child: Wrap(
                      spacing: 12,
                      runSpacing: 12,
                      children: [
                        for (final image in images)
                          _PhotoTile(
                            image: image,
                            url: widget.api.imageUrl(image.storageUrl),
                            line: line,
                            ink: ink,
                            onDelete: () => _delete(image),
                          ),
                      ],
                    ),
                  );
                },
              ),
            ),
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              height: 48,
              child: FilledButton.icon(
                onPressed: _uploading ? null : _upload,
                icon: _uploading
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                      )
                    : const Icon(Icons.add_photo_alternate_outlined, size: 18),
                label: Text(_uploading
                    ? context.tr('products.uploadingPhoto')
                    : context.tr('products.addPhoto')),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _PhotoTile extends StatelessWidget {
  const _PhotoTile({
    required this.image,
    required this.url,
    required this.line,
    required this.ink,
    required this.onDelete,
  });

  final ProductImage image;
  final Uri url;
  final Color line;
  final Color ink;
  final VoidCallback onDelete;

  @override
  Widget build(BuildContext context) {
    return Stack(
      children: [
        Container(
          width: 96,
          height: 96,
          decoration: BoxDecoration(
            border: Border.all(color: image.isPrimary ? ColorConstant.accent : line, width: image.isPrimary ? 2 : 1),
            borderRadius: BorderRadius.circular(12),
          ),
          clipBehavior: Clip.antiAlias,
          child: Image.network(
            url.toString(),
            fit: BoxFit.cover,
            errorBuilder: (context, error, stackTrace) => Container(
              color: ColorConstant.surface2,
              alignment: Alignment.center,
              child: const Icon(Icons.broken_image_outlined, size: 20),
            ),
          ),
        ),
        if (image.isPrimary)
          Positioned(
            left: 4,
            top: 4,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
              decoration: BoxDecoration(
                color: ColorConstant.accent,
                borderRadius: BorderRadius.circular(6),
              ),
              child: Text(
                context.tr('products.primaryPhoto'),
                style: const TextStyle(fontSize: 9, color: Colors.white, fontWeight: FontWeight.w700),
              ),
            ),
          ),
        Positioned(
          right: 2,
          top: 2,
          child: InkWell(
            borderRadius: BorderRadius.circular(12),
            onTap: onDelete,
            child: Container(
              width: 22,
              height: 22,
              decoration: const BoxDecoration(color: Colors.black54, shape: BoxShape.circle),
              child: const Icon(Icons.close_rounded, size: 14, color: Colors.white),
            ),
          ),
        ),
      ],
    );
  }
}
