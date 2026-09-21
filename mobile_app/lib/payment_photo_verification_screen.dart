import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/order_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/order_confirmed_screen.dart';
import 'package:mr_sales/state/auth_state.dart';

/// Payment-photo-verification round: shown for a WALLET_INSTAPAY/
/// WALLET_VODAFONE checkout. The order was already placed (PENDING) by the
/// time this screen opens; it only counts as confirmed once the customer
/// uploads a photo that passes verification. On a failure the customer sees
/// the model's reasoning and can upload a different photo; on a pass they
/// move straight to Order Confirmed, same destination as the cash path.
class PaymentPhotoVerificationScreen extends StatefulWidget {
  const PaymentPhotoVerificationScreen({super.key, required this.order});

  final Order order;

  @override
  State<PaymentPhotoVerificationScreen> createState() =>
      _PaymentPhotoVerificationScreenState();
}

enum _Stage { pickPhoto, verifying, failed }

class _PaymentPhotoVerificationScreenState
    extends State<PaymentPhotoVerificationScreen> {
  OrderApi? _api;
  _Stage _stage = _Stage.pickPhoto;
  PaymentVerification? _lastResult;

  // Demo wallet number, same placeholder as the store's own POS wallet sheet
  // (StorePosPaymentScreen._WalletSheet._walletNumber).
  static const _walletNumber = '01018606778';

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= OrderApi(context.read<AuthState>().client);
  }

  Future<void> _pickAndUpload() async {
    final result = await FilePicker.platform.pickFiles(
      type: FileType.image,
      withData: true,
    );
    final picked = result?.files.firstOrNull;
    final bytes = picked?.bytes;
    if (picked == null || bytes == null) return;
    if (!mounted) return;

    if (bytes.length > 5 * 1024 * 1024) {
      Fluttertoast.showToast(msg: context.trOnce('payVerify.photoTooLarge'));
      return;
    }

    setState(() => _stage = _Stage.verifying);
    try {
      final verification = await _api!.submitPaymentPhoto(
        widget.order.id,
        filename: picked.name,
        bytes: bytes,
      );
      if (!mounted) return;

      if (verification.isPassed) {
        Navigator.pushReplacement(
          context,
          MaterialPageRoute(builder: (_) => OrderConfirmedScreen(order: widget.order)),
        );
        return;
      }

      setState(() {
        _lastResult = verification;
        _stage = _Stage.failed;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(
        msg: e.message.isNotEmpty ? e.message : context.trOnce('payVerify.uploadFailed'),
      );
      setState(() => _stage = _Stage.pickPhoto);
    } on ApiConnectionException catch (e) {
      if (!mounted) return;
      Fluttertoast.showToast(msg: e.message);
      setState(() => _stage = _Stage.pickPhoto);
    }
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      // The order already exists PENDING; leaving this screen without a
      // passed verification must not look like a dead end, but also must
      // not silently confirm an unverified order — a back-swipe is allowed,
      // the order is simply findable later from Orders in whatever state
      // its verification left it in.
      canPop: true,
      child: Scaffold(
        appBar: CustomAppBar(title: context.tr('payVerify.title')),
        body: switch (_stage) {
          _Stage.pickPhoto => _PickPhotoView(
              order: widget.order,
              walletNumber: _walletNumber,
              onUpload: _pickAndUpload,
            ),
          _Stage.verifying => const _VerifyingView(),
          _Stage.failed => _FailedView(
              result: _lastResult,
              onRetry: () => setState(() => _stage = _Stage.pickPhoto),
            ),
        },
      ),
    );
  }
}

class _PickPhotoView extends StatelessWidget {
  const _PickPhotoView({
    required this.order,
    required this.walletNumber,
    required this.onUpload,
  });

  final Order order;
  final String walletNumber;
  final VoidCallback onUpload;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 24, 20, 32),
      children: [
        Text(
          order.formattedTotal,
          textAlign: TextAlign.center,
          style: TextStyle(fontSize: 30, fontWeight: FontWeight.w800, color: ink),
        ),
        const SizedBox(height: 12),
        Text(
          context.tr('payVerify.instructions'),
          textAlign: TextAlign.center,
          style: TextStyle(fontSize: 13.5, height: 1.5, color: inkFaint),
        ),
        const SizedBox(height: 20),
        Text(
          context.tr('payVerify.transferTo'),
          textAlign: TextAlign.center,
          style: TextStyle(fontSize: 12.5, color: inkFaint),
        ),
        const SizedBox(height: 8),
        Container(
          padding: const EdgeInsets.symmetric(vertical: 18),
          decoration: BoxDecoration(
            color: ColorConstant.surface2,
            borderRadius: BorderRadius.circular(14),
          ),
          alignment: Alignment.center,
          child: Text(
            walletNumber,
            style: TextStyle(
              fontSize: 24,
              fontWeight: FontWeight.w800,
              letterSpacing: 1.5,
              color: ink,
            ),
          ),
        ),
        const SizedBox(height: 28),
        SizedBox(
          width: double.infinity,
          child: FilledButton.icon(
            onPressed: onUpload,
            style: FilledButton.styleFrom(
              backgroundColor: ColorConstant.accent,
              padding: const EdgeInsets.symmetric(vertical: 16),
            ),
            icon: const Icon(Icons.add_photo_alternate_outlined, color: Colors.white),
            label: Text(
              context.tr('payVerify.addPhoto'),
              style: const TextStyle(fontWeight: FontWeight.w700, color: Colors.white),
            ),
          ),
        ),
      ],
    );
  }
}

class _VerifyingView extends StatelessWidget {
  const _VerifyingView();

  @override
  Widget build(BuildContext context) {
    final ink = context.theme.brightness == Brightness.dark
        ? ColorConstant.inkOnDark
        : ColorConstant.ink;
    final inkFaint = context.theme.brightness == Brightness.dark
        ? ColorConstant.inkOnDarkSoft
        : ColorConstant.inkFaint;

    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const CircularProgressIndicator(),
            const SizedBox(height: 20),
            Text(
              context.tr('payVerify.verifying'),
              style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: ink),
            ),
            const SizedBox(height: 8),
            Text(
              context.tr('payVerify.verifyingBody'),
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 12.5, height: 1.5, color: inkFaint),
            ),
          ],
        ),
      ),
    );
  }
}

class _FailedView extends StatelessWidget {
  const _FailedView({required this.result, required this.onRetry});

  final PaymentVerification? result;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final ink = context.theme.brightness == Brightness.dark
        ? ColorConstant.inkOnDark
        : ColorConstant.ink;
    final inkFaint = context.theme.brightness == Brightness.dark
        ? ColorConstant.inkOnDarkSoft
        : ColorConstant.inkFaint;

    return ListView(
      padding: const EdgeInsets.fromLTRB(24, 32, 24, 32),
      children: [
        const Icon(Icons.error_outline_rounded, color: Colors.redAccent, size: 44),
        const SizedBox(height: 14),
        Text(
          context.tr('payVerify.failed'),
          textAlign: TextAlign.center,
          style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: ink),
        ),
        const SizedBox(height: 8),
        Text(
          result?.reasoning ?? context.tr('payVerify.uploadFailed'),
          textAlign: TextAlign.center,
          style: TextStyle(fontSize: 13, height: 1.5, color: inkFaint),
        ),
        const SizedBox(height: 24),
        SizedBox(
          width: double.infinity,
          child: FilledButton(
            onPressed: onRetry,
            style: FilledButton.styleFrom(
              backgroundColor: ColorConstant.accent,
              padding: const EdgeInsets.symmetric(vertical: 16),
            ),
            child: Text(
              context.tr('payVerify.retakePhoto'),
              style: const TextStyle(fontWeight: FontWeight.w700, color: Colors.white),
            ),
          ),
        ),
      ],
    );
  }
}
