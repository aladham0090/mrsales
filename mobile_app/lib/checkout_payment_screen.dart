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
import 'package:mr_sales/payment_photo_verification_screen.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/state/cart_state.dart';

/// Payment method step of customer checkout, between the cart and order
/// confirmation (payment-photo-verification round). Cash keeps the previous
/// behaviour exactly (place the order, go straight to Order Confirmed).
/// A wallet method places the order the same way, then routes to the photo
/// upload/verification screen instead of confirming immediately — the order
/// only counts as confirmed once that verification passes. Card stays a
/// demo stub, same as the store's own POS card path.
class CheckoutPaymentScreen extends StatefulWidget {
  const CheckoutPaymentScreen({super.key});

  @override
  State<CheckoutPaymentScreen> createState() => _CheckoutPaymentScreenState();
}

class _CheckoutPaymentScreenState extends State<CheckoutPaymentScreen> {
  OrderApi? _api;
  bool _busy = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= OrderApi(context.read<AuthState>().client);
  }

  Future<void> _pay(String method) async {
    final cart = context.read<CartState>();
    setState(() => _busy = true);
    try {
      final order = await cart.checkout(_api!, paymentMethod: method);
      if (!mounted) return;

      if (method == PaymentMethod.card) {
        await Navigator.push(
          context,
          MaterialPageRoute(builder: (_) => _CardPaymentStubScreen(order: order)),
        );
        if (mounted) Navigator.pop(context);
        return;
      }

      if (PaymentMethod.isWallet(method)) {
        Navigator.pushReplacement(
          context,
          MaterialPageRoute(
            builder: (_) => PaymentPhotoVerificationScreen(order: order),
          ),
        );
        return;
      }

      // Cash: unchanged behaviour, straight to Order Confirmed.
      Navigator.pushReplacement(
        context,
        MaterialPageRoute(builder: (_) => OrderConfirmedScreen(order: order)),
      );
    } on ApiException catch (e) {
      Fluttertoast.showToast(
        msg: e.message.isNotEmpty
            ? e.message
            : context.trOnce('checkoutPay.orderFailed'),
      );
    } on ApiConnectionException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final cart = context.watch<CartState>();
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Scaffold(
      appBar: CustomAppBar(title: context.tr('checkoutPay.title')),
      body: AbsorbPointer(
        absorbing: _busy,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 20, 20, 32),
          children: [
            Text(context.tr('checkoutPay.amountDue'),
                style: TextStyle(fontSize: 13, color: inkFaint)),
            const SizedBox(height: 4),
            Text(
              '${cart.subtotal.toStringAsFixed(2)} ${cart.currency}',
              style: TextStyle(fontSize: 30, fontWeight: FontWeight.w800, color: ink),
            ),
            const SizedBox(height: 28),
            _MethodTile(
              icon: Icons.local_shipping_outlined,
              title: context.tr('checkoutPay.cash'),
              subtitle: context.tr('checkoutPay.cashSub'),
              onTap: () => _pay(PaymentMethod.cash),
            ),
            const SizedBox(height: 12),
            _MethodTile(
              icon: Icons.account_balance_wallet_outlined,
              title: context.tr('checkoutPay.instapayTitle'),
              subtitle: context.tr('checkoutPay.walletSub'),
              onTap: () => _pay(PaymentMethod.walletInstapay),
            ),
            const SizedBox(height: 12),
            _MethodTile(
              icon: Icons.account_balance_wallet_outlined,
              title: context.tr('checkoutPay.vodafoneTitle'),
              subtitle: context.tr('checkoutPay.walletSub'),
              onTap: () => _pay(PaymentMethod.walletVodafone),
            ),
            const SizedBox(height: 12),
            _MethodTile(
              icon: Icons.credit_card_outlined,
              title: context.tr('checkoutPay.cardTitle'),
              subtitle: context.tr('checkoutPay.cardSub'),
              onTap: () => _pay(PaymentMethod.card),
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
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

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
                            fontSize: 14, fontWeight: FontWeight.w700, color: ink)),
                    Text(subtitle, style: TextStyle(fontSize: 12, color: inkFaint)),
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

/// Placeholder card page, same demo shape as the store's own POS card stub:
/// the order is already placed (PENDING); a real bank/PSP integration goes
/// here later.
class _CardPaymentStubScreen extends StatelessWidget {
  const _CardPaymentStubScreen({required this.order});

  final Order order;

  @override
  Widget build(BuildContext context) {
    final inkFaint = context.theme.brightness == Brightness.dark
        ? ColorConstant.inkOnDarkSoft
        : ColorConstant.inkFaint;
    return Scaffold(
      appBar: CustomAppBar(title: context.tr('checkoutPay.cardTitle')),
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.credit_card_outlined, size: 44, color: inkFaint),
              const SizedBox(height: 14),
              Text(
                context.tr('checkoutPay.cardComingSoon'),
                textAlign: TextAlign.center,
                style:
                    TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: inkFaint),
              ),
              const SizedBox(height: 8),
              Text(
                '(${order.formattedTotal}) — ${context.tr('checkoutPay.cardRecordedBody')}',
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
