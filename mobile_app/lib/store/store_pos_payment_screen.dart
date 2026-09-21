import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/pos_order_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';

/// Payment step of the in-store POS flow. Three options:
///  - Cash    -> confirm, the sale completes, a receipt table is shown.
///  - Wallet  -> shows our wallet number (01018606778) and asks the customer
///               to transfer; the employee taps "Payment received" to
///               complete the sale, same as cash.
///  - Card    -> a blank placeholder page (a real bank/PSP integration goes
///               here later); the order is recorded PENDING.
class StorePosPaymentScreen extends StatefulWidget {
  const StorePosPaymentScreen({
    super.key,
    required this.api,
    required this.lines,
    this.combos = const [],
    required this.total,
    required this.currency,
  });

  final PosOrderApi api;
  final List<({String productId, int quantity})> lines;
  final List<({String comboId, int quantity})> combos;
  final double total;
  final String currency;

  @override
  State<StorePosPaymentScreen> createState() => _StorePosPaymentScreenState();
}

class _StorePosPaymentScreenState extends State<StorePosPaymentScreen> {
  bool _busy = false;
  // A fresh idempotency key per screen instance, reused across retries of the
  // same confirm so a double-tap or a network retry never rings up twice.
  final String _idempotencyKey = _randomKey();

  Future<void> _submit(String method) async {
    setState(() => _busy = true);
    try {
      final result = await widget.api.create(
        lines: widget.lines,
        combos: widget.combos,
        paymentMethod: method,
        idempotencyKey: _idempotencyKey,
      );
      if (!mounted) return;

      if (result.order.isPending) {
        // Card: go to the (stub) card page.
        await Navigator.push(
          context,
          MaterialPageRoute(
            builder: (_) => _CardPaymentStubScreen(
              posOrderId: result.order.id,
              total: widget.total,
              currency: widget.currency,
            ),
          ),
        );
        if (mounted) Navigator.pop(context, false);
        return;
      }

      // Cash / wallet completed — show the receipt.
      final receipt = await widget.api.receipt(result.order.id);
      if (!mounted) return;
      await Navigator.pushReplacement(
        context,
        MaterialPageRoute(
          builder: (_) => PosReceiptScreen(
            receipt: receipt,
            lowStock: result.lowStock,
          ),
        ),
      );
    } on ApiException catch (e) {
      if (mounted) Fluttertoast.showToast(msg: e.message);
    } on ApiConnectionException catch (e) {
      if (mounted) Fluttertoast.showToast(msg: e.message);
    } catch (_) {
      if (mounted) Fluttertoast.showToast(msg: context.trOnce('posPay.saleFailed'));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _openWalletSheet(String method, String label) async {
    final confirmed = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _WalletSheet(
        label: label,
        total: widget.total,
        currency: widget.currency,
      ),
    );
    if (confirmed == true) await _submit(method);
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint =
        isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Scaffold(
      appBar: CustomAppBar(title: context.tr('posPay.title')),
      body: AbsorbPointer(
        absorbing: _busy,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 20, 20, 32),
          children: [
            Text(context.tr('posPay.amountDue'),
                style: TextStyle(fontSize: 13, color: inkFaint)),
            const SizedBox(height: 4),
            Text(
              '${widget.total.toStringAsFixed(2)} ${widget.currency}',
              style: TextStyle(
                  fontSize: 30, fontWeight: FontWeight.w800, color: ink),
            ),
            const SizedBox(height: 28),
            _MethodTile(
              icon: Icons.payments_outlined,
              title: context.tr('posPay.cash'),
              subtitle: context.tr('posPay.cashSub'),
              onTap: () => _submit(PosPaymentMethod.cash),
            ),
            const SizedBox(height: 12),
            _MethodTile(
              icon: Icons.account_balance_wallet_outlined,
              title: context.tr('posPay.instapayTitle'),
              subtitle: context.tr('posPay.walletSub'),
              onTap: () => _openWalletSheet(
                  PosPaymentMethod.walletInstapay, context.tr('posPay.instapayShort')),
            ),
            const SizedBox(height: 12),
            _MethodTile(
              icon: Icons.account_balance_wallet_outlined,
              title: context.tr('posPay.vodafoneTitle'),
              subtitle: context.tr('posPay.walletSub'),
              onTap: () => _openWalletSheet(
                  PosPaymentMethod.walletVodafone, context.tr('posPay.vodafoneShort')),
            ),
            const SizedBox(height: 12),
            _MethodTile(
              icon: Icons.credit_card_outlined,
              title: context.tr('posPay.cardTitle'),
              subtitle: context.tr('posPay.cardSub'),
              onTap: () => _submit(PosPaymentMethod.card),
            ),
            if (_busy) ...[
              const SizedBox(height: 28),
              const Center(child: CircularProgressIndicator()),
            ],
          ],
        ),
      ),
    );
  }
}

String _randomKey() {
  final r = math.Random();
  return List.generate(24, (_) => r.nextInt(16).toRadixString(16)).join();
}

class _MethodTile extends StatelessWidget {
  const _MethodTile({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint =
        isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Material(
      color: surface,
      borderRadius: BorderRadius.circular(16),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            border: Border.all(color: line),
            borderRadius: BorderRadius.circular(16),
          ),
          child: Row(
            children: [
              Container(
                width: 42,
                height: 42,
                decoration: BoxDecoration(
                  color: ColorConstant.surface2,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Icon(icon, size: 20, color: ColorConstant.accent),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title,
                        style: TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.w700,
                            color: ink)),
                    Text(subtitle,
                        style: TextStyle(fontSize: 12, color: inkFaint)),
                  ],
                ),
              ),
              Icon(Icons.chevron_right, color: inkFaint),
            ],
          ),
        ),
      ),
    );
  }
}

class _WalletSheet extends StatelessWidget {
  const _WalletSheet({
    required this.label,
    required this.total,
    required this.currency,
  });

  final String label;
  final double total;
  final String currency;

  // Placeholder store wallet number for the demo (matches DEMO_WALLET_NUMBER
  // in app/schemas/pos_order.py).
  static const _walletNumber = '01018606778';

  @override
  Widget build(BuildContext context) {
    final ink = context.theme.brightness == Brightness.dark
        ? ColorConstant.inkOnDark
        : ColorConstant.ink;
    final inkFaint = context.theme.brightness == Brightness.dark
        ? ColorConstant.inkOnDarkSoft
        : ColorConstant.inkFaint;

    return Container(
      decoration: BoxDecoration(
        color: context.theme.scaffoldBackgroundColor,
        borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
      ),
      padding: const EdgeInsets.fromLTRB(22, 22, 22, 28),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('${context.tr('posPay.payByLabel')} $label',
              style: TextStyle(
                  fontSize: 17, fontWeight: FontWeight.w800, color: ink)),
          const SizedBox(height: 6),
          Text(
            '${context.tr('posPay.askTransfer')} '
            '${total.toStringAsFixed(2)} $currency ${context.tr('posPay.toThisNumber')}',
            style: TextStyle(fontSize: 13, height: 1.4, color: inkFaint),
          ),
          const SizedBox(height: 16),
          Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(vertical: 18),
            decoration: BoxDecoration(
              color: ColorConstant.surface2,
              borderRadius: BorderRadius.circular(14),
            ),
            alignment: Alignment.center,
            child: Text(
              _walletNumber,
              style: TextStyle(
                fontSize: 24,
                fontWeight: FontWeight.w800,
                letterSpacing: 1.5,
                color: ink,
              ),
            ),
          ),
          const SizedBox(height: 20),
          SizedBox(
            width: double.infinity,
            child: FilledButton(
              onPressed: () => Navigator.pop(context, true),
              style: FilledButton.styleFrom(
                backgroundColor: ColorConstant.accent,
                padding: const EdgeInsets.symmetric(vertical: 14),
              ),
              child: Text(context.tr('posPay.paymentReceived'),
                  style: const TextStyle(
                      fontWeight: FontWeight.w700, color: Colors.white)),
            ),
          ),
          const SizedBox(height: 8),
          Center(
            child: TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: Text(context.tr('common.cancel')),
            ),
          ),
        ],
      ),
    );
  }
}

/// Placeholder card page. A real bank/PSP integration will live here; for now
/// it just states the order is recorded and awaiting card payment.
class _CardPaymentStubScreen extends StatelessWidget {
  const _CardPaymentStubScreen({
    required this.posOrderId,
    required this.total,
    required this.currency,
  });

  final String posOrderId;
  final double total;
  final String currency;

  @override
  Widget build(BuildContext context) {
    final inkFaint = context.theme.brightness == Brightness.dark
        ? ColorConstant.inkOnDarkSoft
        : ColorConstant.inkFaint;
    return Scaffold(
      appBar: CustomAppBar(title: context.tr('posPay.cardPayment')),
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.credit_card_outlined, size: 44, color: inkFaint),
              const SizedBox(height: 14),
              Text(
                context.tr('posPay.cardComingSoon'),
                textAlign: TextAlign.center,
                style: TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w700,
                    color: inkFaint),
              ),
              const SizedBox(height: 8),
              Text(
                '(${total.toStringAsFixed(2)} $currency) — ${context.tr('posPay.cardRecordedBody')}',
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 12.5, height: 1.5, color: inkFaint),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// The receipt-style table shown after a completed cash/wallet sale, with a
/// button to start the next order.
class PosReceiptScreen extends StatelessWidget {
  const PosReceiptScreen({
    super.key,
    required this.receipt,
    this.lowStock = const [],
  });

  final PosReceipt receipt;
  final List<LowStockFlag> lowStock;

  String _methodLabel(BuildContext context) => switch (receipt.paymentMethod) {
        'CASH' => context.tr('posPay.cash'),
        'CARD' => context.tr('posPay.cardTitle'),
        'WALLET_INSTAPAY' => context.tr('posPay.instapayShort'),
        'WALLET_VODAFONE' => context.tr('posPay.vodafoneShort'),
        _ => receipt.paymentMethod,
      };

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint =
        isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;

    return PopScope(
      canPop: false,
      child: Scaffold(
        appBar: CustomAppBar(title: context.tr('posPay.receipt')),
        body: ListView(
          padding: const EdgeInsets.fromLTRB(20, 16, 20, 28),
          children: [
            Center(
              child: Column(
                children: [
                  const Icon(Icons.check_circle_rounded,
                      color: ColorConstant.good, size: 40),
                  const SizedBox(height: 8),
                  Text(context.tr('posPay.saleCompleted'),
                      style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w800,
                          color: ink)),
                  const SizedBox(height: 2),
                  Text(
                    receipt.receiptNumber != null
                        ? '${context.tr('posPay.receiptNo')}${receipt.receiptNumber}'
                        : '',
                    style: TextStyle(fontSize: 12.5, color: inkFaint),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 20),
            Container(
              decoration: BoxDecoration(
                border: Border.all(color: line),
                borderRadius: BorderRadius.circular(14),
              ),
              child: Column(
                children: [
                  Padding(
                    padding: const EdgeInsets.fromLTRB(14, 12, 14, 8),
                    child: Row(
                      children: [
                        Expanded(
                          child: Text(receipt.storeName,
                              style: TextStyle(
                                  fontSize: 13.5,
                                  fontWeight: FontWeight.w700,
                                  color: ink)),
                        ),
                        Text(_methodLabel(context),
                            style:
                                TextStyle(fontSize: 12, color: inkFaint)),
                      ],
                    ),
                  ),
                  Divider(height: 1, color: line),
                  ...receipt.lines.map(
                    (l) => Padding(
                      padding: const EdgeInsets.symmetric(
                          horizontal: 14, vertical: 8),
                      child: Row(
                        children: [
                          Expanded(
                            child: Text(
                              '${l.quantity} × ${l.name}',
                              style: TextStyle(fontSize: 12.5, color: ink),
                            ),
                          ),
                          Text(
                            l.lineTotal.toStringAsFixed(2),
                            style: TextStyle(
                                fontSize: 12.5,
                                fontWeight: FontWeight.w600,
                                color: ink),
                          ),
                        ],
                      ),
                    ),
                  ),
                  Divider(height: 1, color: line),
                  _totalRow(context.tr('posPay.subtotal'), receipt.subtotal,
                      receipt.currency, ink, inkFaint),
                  if (receipt.discountTotal > 0)
                    _totalRow(context.tr('posPay.discount'), -receipt.discountTotal,
                        receipt.currency, ink, inkFaint),
                  Padding(
                    padding: const EdgeInsets.fromLTRB(14, 8, 14, 12),
                    child: Row(
                      children: [
                        Text(context.tr('posPay.total'),
                            style: TextStyle(
                                fontSize: 14,
                                fontWeight: FontWeight.w800,
                                color: ink)),
                        const Spacer(),
                        Text(
                          '${receipt.total.toStringAsFixed(2)} ${receipt.currency}',
                          style: const TextStyle(
                              fontSize: 15,
                              fontWeight: FontWeight.w800,
                              color: ColorConstant.accent),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
            if (lowStock.isNotEmpty) ...[
              const SizedBox(height: 16),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: ColorConstant.accent.withValues(alpha: 0.10),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        const Icon(Icons.warning_amber_rounded,
                            size: 16, color: ColorConstant.accent),
                        const SizedBox(width: 6),
                        Text(context.tr('posPay.lowStockAfter'),
                            style: TextStyle(
                                fontSize: 12.5,
                                fontWeight: FontWeight.w700,
                                color: ink)),
                      ],
                    ),
                    const SizedBox(height: 6),
                    ...lowStock.map((f) => Text(
                          '• ${f.name} — ${f.remaining.toStringAsFixed(0)} ${context.tr('posPay.left')}',
                          style: TextStyle(fontSize: 12, color: inkFaint),
                        )),
                  ],
                ),
              ),
            ],
            const SizedBox(height: 22),
            SizedBox(
              width: double.infinity,
              child: FilledButton.icon(
                onPressed: () => Navigator.pop(context, true),
                style: FilledButton.styleFrom(
                  backgroundColor: ColorConstant.accent,
                  padding: const EdgeInsets.symmetric(vertical: 14),
                ),
                icon: const Icon(Icons.add, size: 18, color: Colors.white),
                label: Text(context.tr('posPay.newOrder'),
                    style: const TextStyle(
                        fontWeight: FontWeight.w700, color: Colors.white)),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _totalRow(
      String label, double value, String currency, Color ink, Color faint) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
      child: Row(
        children: [
          Text(label, style: TextStyle(fontSize: 12.5, color: faint)),
          const Spacer(),
          Text('${value.toStringAsFixed(2)} $currency',
              style: TextStyle(fontSize: 12.5, color: ink)),
        ],
      ),
    );
  }
}
