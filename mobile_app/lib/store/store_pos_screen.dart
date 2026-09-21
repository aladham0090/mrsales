import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/category_api.dart';
import 'package:mr_sales/api/combo_api.dart';
import 'package:mr_sales/api/pos_order_api.dart';
import 'package:mr_sales/api/pos_shift_api.dart';
import 'package:mr_sales/api/store_product_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/store/store_pos_payment_screen.dart';

/// In-store point of sale ("Create Orders"). An employee builds a walk-in
/// order from the store's own products — tap a product to add it, adjust the
/// quantity on the running order — then goes to payment.
///
/// Layout follows the reference screenshot: product grid on the right, the
/// running order + total on the left. Stacks vertically on a narrow screen.
class StorePosScreen extends StatefulWidget {
  const StorePosScreen({super.key});

  @override
  State<StorePosScreen> createState() => _StorePosScreenState();
}

class _CartLine {
  _CartLine({required this.product});
  final StoreOwnedProduct product;
  int quantity = 1;

  double get lineTotal => product.price * quantity;
}

class _StorePosScreenState extends State<StorePosScreen> {
  late final PosOrderApi _api;
  late final StoreProductApi _productApi;
  late final PosShiftApi _shiftApi;
  late final CategoryApi _categoryApi;
  late final ComboApi _comboApi;
  Future<List<StoreOwnedProduct>>? _productsFuture;
  Future<List<Category>>? _categoriesFuture;
  Future<List<StoreCombo>>? _combosFuture;
  // Cached once the FutureBuilder below resolves it, so the order panel's
  // running total can read combo prices synchronously without awaiting.
  List<StoreCombo>? _combosCache;
  // Combos are rung up separately from the keypad-driven product cart
  // (Items/Batches/Combos round): a simple tap-to-add/remove count per
  // combo, combined with the product cart only when going to payment.
  final Map<String, int> _comboCart = {};
  // null = "All"; otherwise the id of the selected category chip.
  String? _selectedCategoryId;
  PosCashSummary? _summary;

  // The caller's currently open shift, or null. `_shiftBusy` guards the
  // start/end button while a request is in flight; `_shiftTicker` redraws the
  // running timer once a second.
  PosShift? _shift;
  bool _shiftBusy = false;
  Timer? _shiftTicker;

  // Insertion-ordered so the calculator's "current line" and the list agree.
  final Map<String, _CartLine> _cart = {};
  final _searchCtrl = TextEditingController();
  String _search = '';

  // The order line the numeric keypad edits. Null until a line is tapped or a
  // product is added (adding selects it).
  String? _selectedProductId;
  // Digits typed on the keypad since the last product was selected. Empty
  // means "no override yet" — the line keeps its current quantity.
  String _keypadBuffer = '';

  @override
  void initState() {
    super.initState();
    final client = context.read<AuthState>().client;
    _api = PosOrderApi(client);
    _productApi = StoreProductApi(client);
    _shiftApi = PosShiftApi(client);
    _categoryApi = CategoryApi(client);
    _comboApi = ComboApi(client);
    _loadCurrentShift();
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // The /products endpoint caps `limit` at 100.
    _productsFuture ??= _productApi.list(includeInactive: false, limit: 100);
    _combosFuture ??= _comboApi.list(includeInactive: false, limit: 100);
    // Only active categories in the picker; a store with none just sees "All".
    _categoriesFuture ??= _categoryApi.list(includeInactive: false);
    _refreshSummary();
  }

  @override
  void dispose() {
    _shiftTicker?.cancel();
    _searchCtrl.dispose();
    super.dispose();
  }

  // --- employee shift -------------------------------------------------

  Future<void> _loadCurrentShift() async {
    try {
      final s = await _shiftApi.current();
      if (!mounted) return;
      setState(() => _shift = s);
      _syncTicker();
    } catch (_) {
      /* non-fatal: the shift control just shows "Start shift" */
    }
  }

  void _syncTicker() {
    _shiftTicker?.cancel();
    if (_shift?.isRunning == true) {
      _shiftTicker = Timer.periodic(
        const Duration(seconds: 1),
        (_) {
          if (mounted) setState(() {});
        },
      );
    }
  }

  Future<void> _startShift() async {
    setState(() => _shiftBusy = true);
    try {
      final s = await _shiftApi.open();
      if (!mounted) return;
      setState(() => _shift = s);
      _syncTicker();
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.message)));
      }
    } finally {
      if (mounted) setState(() => _shiftBusy = false);
    }
  }

  Future<void> _endShift() async {
    final open = _shift;
    if (open == null) return;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('End shift?'),
        content: const Text(
          'This closes your shift and saves its report. You can start a '
          'new shift afterwards.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('End shift'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;

    setState(() => _shiftBusy = true);
    try {
      final closed = await _shiftApi.close(open.id);
      if (!mounted) return;
      setState(() => _shift = null);
      _shiftTicker?.cancel();
      await _showShiftSummary(closed);
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.message)));
      }
    } finally {
      if (mounted) setState(() => _shiftBusy = false);
    }
  }

  Future<void> _showShiftSummary(PosShift s) async {
    final started = s.startedAt.toLocal();
    final ended = (s.endedAt ?? DateTime.now()).toLocal();
    final dur = ended.difference(started);
    final owner = context.read<AuthState>().storeName ?? 'This account';
    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Shift ended'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            _summaryRow('Shift owner', owner),
            _summaryRow('Started', _fmtDateTime(started)),
            _summaryRow('Ended', _fmtDateTime(ended)),
            _summaryRow('Duration', _fmtDuration(dur)),
            const Divider(),
            _summaryRow('Total orders', '${s.ordersTotal}'),
            _summaryRow('Completed', '${s.ordersCompleted}'),
            _summaryRow('Cancelled', '${s.ordersVoided}'),
            _summaryRow(
              'Net sales',
              '${s.netSales.toStringAsFixed(2)} ${s.currency}',
            ),
          ],
        ),
        actions: [
          FilledButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Done'),
          ),
        ],
      ),
    );
  }

  static Widget _summaryRow(String label, String value) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(label, style: const TextStyle(fontWeight: FontWeight.w600)),
            const SizedBox(width: 16),
            Flexible(child: Text(value, textAlign: TextAlign.right)),
          ],
        ),
      );

  static String _fmtDateTime(DateTime d) =>
      '${d.year}-${_two(d.month)}-${_two(d.day)} '
      '${_two(d.hour)}:${_two(d.minute)}';

  static String _fmtDuration(Duration d) {
    final h = d.inHours;
    final m = d.inMinutes % 60;
    final s = d.inSeconds % 60;
    return '${_two(h)}:${_two(m)}:${_two(s)}';
  }

  static String _two(int n) => n.toString().padLeft(2, '0');

  Future<void> _refreshSummary() async {
    try {
      final s = await _api.summary();
      if (mounted) setState(() => _summary = s);
    } catch (_) {
      /* non-fatal */
    }
  }

  double get _cartTotal =>
      _cart.values.fold(0, (sum, l) => sum + l.lineTotal);

  int get _cartCount => _cart.values.fold(0, (sum, l) => sum + l.quantity);

  // --- combo cart (Items/Batches/Combos round) ---------------------------

  double _comboCartTotal(List<StoreCombo> combos) {
    final byId = {for (final c in combos) c.id: c};
    return _comboCart.entries.fold<double>(
      0,
      (sum, entry) => sum + (byId[entry.key]?.price ?? 0) * entry.value,
    );
  }

  int get _comboCartCount => _comboCart.values.fold(0, (sum, q) => sum + q);

  void _addCombo(StoreCombo combo) {
    setState(() => _comboCart[combo.id] = (_comboCart[combo.id] ?? 0) + 1);
  }

  void _removeCombo(StoreCombo combo) {
    setState(() {
      final current = _comboCart[combo.id] ?? 0;
      if (current <= 1) {
        _comboCart.remove(combo.id);
      } else {
        _comboCart[combo.id] = current - 1;
      }
    });
  }

  void _add(StoreOwnedProduct p) {
    setState(() {
      final existing = _cart[p.id];
      if (existing == null) {
        _cart[p.id] = _CartLine(product: p);
      } else {
        existing.quantity += 1;
      }
      _selectLine(p.id);
    });
  }

  void _selectLine(String productId) {
    _selectedProductId = productId;
    _keypadBuffer = '';
  }

  void _setQty(String productId, int qty) {
    setState(() {
      if (qty <= 0) {
        _cart.remove(productId);
        if (_selectedProductId == productId) {
          _selectedProductId = null;
          _keypadBuffer = '';
        }
      } else {
        _cart[productId]?.quantity = qty;
      }
    });
  }

  // --- numeric keypad ---------------------------------------------------

  void _keyDigit(String d) {
    final id = _selectedProductId;
    if (id == null || _cart[id] == null) return;
    setState(() {
      // Cap at 4 digits (the API allows up to 1000).
      if (_keypadBuffer.length >= 4) return;
      _keypadBuffer = (_keypadBuffer + d);
      final n = int.tryParse(_keypadBuffer) ?? 0;
      _cart[id]!.quantity = n.clamp(0, 1000);
    });
  }

  void _keyBackspace() {
    final id = _selectedProductId;
    if (id == null || _cart[id] == null) return;
    setState(() {
      if (_keypadBuffer.isNotEmpty) {
        _keypadBuffer = _keypadBuffer.substring(0, _keypadBuffer.length - 1);
      }
      final n = _keypadBuffer.isEmpty ? 1 : (int.tryParse(_keypadBuffer) ?? 1);
      _cart[id]!.quantity = n.clamp(1, 1000);
    });
  }

  /// Clears the whole order (every line), not just the selected line's
  /// quantity — triggered by the keypad's X button.
  void _clearCart() {
    setState(() {
      _cart.clear();
      _comboCart.clear();
      _selectedProductId = null;
      _keypadBuffer = '';
    });
  }

  void _keyPlusMinus() {
    final id = _selectedProductId;
    final line = id == null ? null : _cart[id];
    if (line == null) return;
    setState(() {
      final next = line.quantity - 1;
      if (next <= 0) {
        _cart.remove(id);
        _selectedProductId = null;
      } else {
        line.quantity = next;
      }
      _keypadBuffer = '';
    });
  }

  Future<void> _goToPayment() async {
    if (_cart.isEmpty && _comboCart.isEmpty) return;
    final lines = _cart.values
        .map((l) => (productId: l.product.id, quantity: l.quantity))
        .toList();
    final combos = _comboCart.entries
        .map((e) => (comboId: e.key, quantity: e.value))
        .toList();
    final combosList = _combosCache ?? const <StoreCombo>[];
    final currency = _cart.isNotEmpty
        ? _cart.values.first.product.currency
        : (combosList.isNotEmpty ? combosList.first.currency : 'EGP');
    final total = _cartTotal + _comboCartTotal(combosList);
    final completed = await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) => StorePosPaymentScreen(
          api: _api,
          lines: lines,
          combos: combos,
          total: total,
          currency: currency,
        ),
      ),
    );
    if (completed == true && mounted) {
      // The sale decremented stock server-side — re-pull the product grid so
      // quantities on screen match, and refresh the cash-pool badge.
      setState(() {
        _cart.clear();
        _comboCart.clear();
        _selectedProductId = null;
        _keypadBuffer = '';
        _productsFuture =
            _productApi.list(includeInactive: false, limit: 100);
        _combosFuture = _comboApi.list(includeInactive: false, limit: 100);
      });
      await _refreshSummary();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: CustomAppBar(
        title: context.tr('pos.createOrder'),
        actions: [
          if (_summary != null)
            Padding(
              padding: const EdgeInsets.only(right: 6),
              child: Center(
                child: Text(
                  'Pool ${_summary!.poolBalance.toStringAsFixed(0)} '
                  '${_summary!.currency}',
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                    color: ColorConstant.accent,
                  ),
                ),
              ),
            ),
        ],
      ),
      body: Column(
        children: [
          _ShiftBar(
            shift: _shift,
            busy: _shiftBusy,
            elapsed: _shift?.isRunning == true
                ? DateTime.now()
                    .toUtc()
                    .difference(_shift!.startedAt.toUtc())
                : null,
            onStart: _startShift,
            onEnd: _endShift,
          ),
          const Divider(height: 1),
          Expanded(child: _buildPosBody()),
        ],
      ),
    );
  }

  Widget _buildPosBody() {
    return LayoutBuilder(
        builder: (context, constraints) {
          final wide = constraints.maxWidth >= 720;
          final comboTotal = _comboCartTotal(_combosCache ?? const <StoreCombo>[]);
          final order = _OrderPanel(
            lines: _cart.values.toList(),
            total: _cartTotal + comboTotal,
            count: _cartCount + _comboCartCount,
            currency: _cart.isEmpty
                ? 'EGP'
                : _cart.values.first.product.currency,
            selectedProductId: _selectedProductId,
            onSelect: (id) => setState(() => _selectLine(id)),
            onQty: _setQty,
            onDigit: _keyDigit,
            onBackspace: _keyBackspace,
            onCheckout: ((_cart.isEmpty && _comboCart.isEmpty) || _shift?.isRunning != true)
                ? null
                : _goToPayment,
            onClearCart: _clearCart,
            onPlusMinus: _keyPlusMinus,
          );
          final grid = _ProductGrid(
            future: _productsFuture!,
            categoriesFuture: _categoriesFuture!,
            combosFuture: _combosFuture,
            comboCart: _comboCart,
            onCombosLoaded: (combos) => _combosCache = combos,
            onAddCombo: _addCombo,
            onRemoveCombo: _removeCombo,
            selectedCategoryId: _selectedCategoryId,
            onSelectCategory: (id) => setState(() => _selectedCategoryId = id),
            search: _search,
            searchCtrl: _searchCtrl,
            onSearch: (v) => setState(() => _search = v),
            onPick: _add,
          );
          if (wide) {
            return Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SizedBox(width: 360, child: order),
                const VerticalDivider(width: 1),
                Expanded(child: grid),
              ],
            );
          }
          return Column(
            children: [
              Expanded(flex: 3, child: grid),
              const Divider(height: 1),
              Expanded(flex: 4, child: order),
            ],
          );
        },
    );
  }
}

// ---------------------------------------------------------------------------

/// The shift control strip at the top of the Create Order screen. Shows a
/// "(+) Start shift" button when no shift is open, and an "End shift" button
/// with a live HH:MM:SS timer while one is running.
class _ShiftBar extends StatelessWidget {
  const _ShiftBar({
    required this.shift,
    required this.busy,
    required this.elapsed,
    required this.onStart,
    required this.onEnd,
  });

  final PosShift? shift;
  final bool busy;
  final Duration? elapsed;
  final VoidCallback onStart;
  final VoidCallback onEnd;

  static String _two(int n) => n.toString().padLeft(2, '0');

  String get _timerText {
    final d = elapsed ?? Duration.zero;
    return '${_two(d.inHours)}:${_two(d.inMinutes % 60)}:'
        '${_two(d.inSeconds % 60)}';
  }

  @override
  Widget build(BuildContext context) {
    final running = shift?.isRunning == true;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      child: Row(
        children: [
          if (running) ...[
            const Icon(Icons.timer_outlined, size: 18),
            const SizedBox(width: 6),
            Text(
              'Shift $_timerText',
              style: const TextStyle(
                fontWeight: FontWeight.w700,
                fontFeatures: [FontFeature.tabularFigures()],
              ),
            ),
            const Spacer(),
            FilledButton.icon(
              onPressed: busy ? null : onEnd,
              icon: const Icon(Icons.stop_circle_outlined, size: 18),
              label: Text(context.tr('pos.endShift')),
              style: FilledButton.styleFrom(
                backgroundColor: Colors.redAccent,
              ),
            ),
          ] else ...[
            Text(
              context.tr('pos.noOpenShift'),
              style: const TextStyle(fontWeight: FontWeight.w600),
            ),
            const Spacer(),
            FilledButton.icon(
              onPressed: busy ? null : onStart,
              icon: const Icon(Icons.add, size: 20),
              label: Text(context.tr('pos.startShift')),
            ),
          ],
        ],
      ),
    );
  }
}

// ---------------------------------------------------------------------------

class _ProductGrid extends StatelessWidget {
  const _ProductGrid({
    required this.future,
    required this.categoriesFuture,
    this.combosFuture,
    this.comboCart = const {},
    this.onCombosLoaded,
    this.onAddCombo,
    this.onRemoveCombo,
    required this.selectedCategoryId,
    required this.onSelectCategory,
    required this.search,
    required this.searchCtrl,
    required this.onSearch,
    required this.onPick,
  });

  final Future<List<StoreOwnedProduct>> future;
  final Future<List<Category>> categoriesFuture;
  final Future<List<StoreCombo>>? combosFuture;
  final Map<String, int> comboCart;
  final ValueChanged<List<StoreCombo>>? onCombosLoaded;
  final void Function(StoreCombo)? onAddCombo;
  final void Function(StoreCombo)? onRemoveCombo;
  final String? selectedCategoryId;
  final ValueChanged<String?> onSelectCategory;
  final String search;
  final TextEditingController searchCtrl;
  final ValueChanged<String> onSearch;
  final void Function(StoreOwnedProduct) onPick;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final inkFaint =
        isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 10, 12, 6),
          child: TextField(
            controller: searchCtrl,
            onChanged: onSearch,
            decoration: InputDecoration(
              isDense: true,
              hintText: context.tr('products.searchProducts'),
              prefixIcon: const Icon(Icons.search, size: 18),
              border: OutlineInputBorder(
                borderRadius: BorderRadius.circular(12),
              ),
            ),
          ),
        ),
        // Horizontal category filter, like the reference cashier app: tap a
        // chip to narrow the grid to that category before hunting for a
        // product. Hidden entirely when the store has no categories.
        FutureBuilder<List<Category>>(
          future: categoriesFuture,
          builder: (context, snap) {
            final categories = snap.data ?? const <Category>[];
            if (categories.isEmpty) return const SizedBox.shrink();
            return SizedBox(
              height: 40,
              child: ListView(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.fromLTRB(12, 0, 12, 4),
                children: [
                  _CategoryChip(
                    label: context.tr('pos.all'),
                    selected: selectedCategoryId == null,
                    onTap: () => onSelectCategory(null),
                  ),
                  for (final c in categories)
                    _CategoryChip(
                      label: c.name,
                      selected: selectedCategoryId == c.id,
                      onTap: () => onSelectCategory(c.id),
                    ),
                ],
              ),
            );
          },
        ),
        // Combos row (Items/Batches/Combos round): a horizontal strip of the
        // store's active combo deals, each with a tap-to-add/remove stepper.
        // Hidden entirely when the store has no combos or this screen
        // wasn't given a combosFuture.
        if (combosFuture != null)
          FutureBuilder<List<StoreCombo>>(
            future: combosFuture,
            builder: (context, snap) {
              final combos = snap.data ?? const <StoreCombo>[];
              if (combos.isEmpty) return const SizedBox.shrink();
              WidgetsBinding.instance.addPostFrameCallback((_) {
                onCombosLoaded?.call(combos);
              });
              return SizedBox(
                height: 64,
                child: ListView(
                  scrollDirection: Axis.horizontal,
                  padding: const EdgeInsets.fromLTRB(12, 0, 12, 8),
                  children: [
                    for (final combo in combos)
                      _ComboTile(
                        combo: combo,
                        count: comboCart[combo.id] ?? 0,
                        onAdd: () => onAddCombo?.call(combo),
                        onRemove: () => onRemoveCombo?.call(combo),
                      ),
                  ],
                ),
              );
            },
          ),
        Expanded(
          child: FutureBuilder<List<StoreOwnedProduct>>(
            future: future,
            builder: (context, snapshot) {
              if (snapshot.connectionState == ConnectionState.waiting) {
                return const Center(child: CircularProgressIndicator());
              }
              if (snapshot.hasError) {
                return Center(
                  child: Text(
                    snapshot.error is ApiException
                        ? (snapshot.error as ApiException).message
                        : "Couldn't load products.",
                    style: TextStyle(color: inkFaint),
                  ),
                );
              }
              final q = search.trim().toLowerCase();
              final products = (snapshot.data ?? const [])
                  .where((p) =>
                      (q.isEmpty || p.name.toLowerCase().contains(q)) &&
                      (selectedCategoryId == null ||
                          p.categoryId == selectedCategoryId))
                  .toList();
              if (products.isEmpty) {
                return Center(
                  child: Text(context.tr('pos.noProducts'), style: TextStyle(color: inkFaint)),
                );
              }
              return GridView.builder(
                padding: const EdgeInsets.fromLTRB(12, 4, 12, 16),
                gridDelegate:
                    const SliverGridDelegateWithMaxCrossAxisExtent(
                  maxCrossAxisExtent: 150,
                  mainAxisSpacing: 10,
                  crossAxisSpacing: 10,
                  childAspectRatio: 0.95,
                ),
                itemCount: products.length,
                itemBuilder: (context, i) =>
                    _ProductTile(product: products[i], onTap: () => onPick(products[i])),
              );
            },
          ),
        ),
      ],
    );
  }
}

class _CategoryChip extends StatelessWidget {
  const _CategoryChip({
    required this.label,
    required this.selected,
    required this.onTap,
  });

  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final inkFaint =
        isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Padding(
      padding: const EdgeInsets.only(right: 8),
      child: ChoiceChip(
        label: Text(label),
        selected: selected,
        onSelected: (_) => onTap(),
        selectedColor: ColorConstant.accentSoft,
        backgroundColor: surface,
        side: BorderSide(color: line),
        labelStyle: TextStyle(
          fontSize: 12.5,
          fontWeight: FontWeight.w600,
          color: selected ? ColorConstant.accent : inkFaint,
        ),
      ),
    );
  }
}

/// One combo deal in the cashier's combo row (Items/Batches/Combos round).
/// Tap adds one; a stepper appears once at least one is in the cart.
class _ComboTile extends StatelessWidget {
  const _ComboTile({
    required this.combo,
    required this.count,
    required this.onAdd,
    required this.onRemove,
  });

  final StoreCombo combo;
  final int count;
  final VoidCallback onAdd;
  final VoidCallback onRemove;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;
    final selected = count > 0;

    return Padding(
      padding: const EdgeInsets.only(right: 8),
      child: Material(
        color: selected ? ColorConstant.accentSoft : surface,
        borderRadius: BorderRadius.circular(14),
        child: InkWell(
          borderRadius: BorderRadius.circular(14),
          onTap: onAdd,
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            decoration: BoxDecoration(
              border: Border.all(color: selected ? ColorConstant.accent : line),
              borderRadius: BorderRadius.circular(14),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(Icons.inventory_2_outlined,
                    size: 16, color: selected ? ColorConstant.accent : inkFaint),
                const SizedBox(width: 6),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Text(combo.name,
                        style: TextStyle(
                            fontSize: 12.5, fontWeight: FontWeight.w700, color: ink)),
                    Text(combo.formattedPrice,
                        style: TextStyle(fontSize: 11, color: inkFaint)),
                  ],
                ),
                if (selected) ...[
                  const SizedBox(width: 8),
                  InkWell(
                    onTap: onRemove,
                    borderRadius: BorderRadius.circular(20),
                    child: const Icon(Icons.remove_circle_outline, size: 18),
                  ),
                  const SizedBox(width: 4),
                  Text('$count',
                      style: TextStyle(fontWeight: FontWeight.w800, color: ink)),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _ProductTile extends StatelessWidget {
  const _ProductTile({required this.product, required this.onTap});

  final StoreOwnedProduct product;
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
      borderRadius: BorderRadius.circular(14),
      child: InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.all(10),
          decoration: BoxDecoration(
            border: Border.all(color: line),
            borderRadius: BorderRadius.circular(14),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Container(
                  width: double.infinity,
                  decoration: BoxDecoration(
                    color: ColorConstant.surface2,
                    borderRadius: BorderRadius.circular(10),
                  ),
                  alignment: Alignment.center,
                  child: Icon(Icons.inventory_2_outlined,
                      size: 22, color: inkFaint),
                ),
              ),
              const SizedBox(height: 6),
              Text(
                product.name,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                    fontSize: 11.5, fontWeight: FontWeight.w600, color: ink),
              ),
              const SizedBox(height: 2),
              Text(
                product.formattedPrice,
                style: TextStyle(fontSize: 11, color: ColorConstant.accent),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

// ---------------------------------------------------------------------------

class _OrderPanel extends StatelessWidget {
  const _OrderPanel({
    required this.lines,
    required this.total,
    required this.count,
    required this.currency,
    required this.selectedProductId,
    required this.onSelect,
    required this.onQty,
    required this.onDigit,
    required this.onBackspace,
    required this.onCheckout,
    required this.onClearCart,
    required this.onPlusMinus,
  });

  final List<_CartLine> lines;
  final double total;
  final int count;
  final String currency;
  final String? selectedProductId;
  final void Function(String productId) onSelect;
  final void Function(String productId, int qty) onQty;
  final void Function(String digit) onDigit;
  final VoidCallback onBackspace;
  final VoidCallback? onCheckout;
  final VoidCallback onClearCart;
  final VoidCallback onPlusMinus;

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint =
        isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    _CartLine? selected;
    for (final l in lines) {
      if (l.product.id == selectedProductId) selected = l;
    }

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 6),
          child: Row(
            children: [
              Text(context.tr('pos.currentOrder'),
                  style: TextStyle(
                      fontSize: 14, fontWeight: FontWeight.w800, color: ink)),
              const Spacer(),
              Text('$count item${count == 1 ? '' : 's'}',
                  style: TextStyle(fontSize: 12, color: inkFaint)),
            ],
          ),
        ),
        const Divider(height: 1),
        // Order lines — flexible, scrolls when long.
        Expanded(
          child: lines.isEmpty
              ? Center(
                  child: Text(context.tr('pos.tapProductToAdd'),
                      style: TextStyle(color: inkFaint, fontSize: 12.5)),
                )
              : ListView.separated(
                  padding: const EdgeInsets.symmetric(vertical: 6),
                  itemCount: lines.length,
                  separatorBuilder: (_, __) => const Divider(height: 1),
                  itemBuilder: (context, i) {
                    final l = lines[i];
                    return _OrderRow(
                      line: l,
                      selected: l.product.id == selectedProductId,
                      onSelect: () => onSelect(l.product.id),
                      onQty: (q) => onQty(l.product.id, q),
                      ink: ink,
                      inkFaint: inkFaint,
                    );
                  },
                ),
        ),
        const Divider(height: 1),
        // Always-visible total the customer pays.
        Container(
          width: double.infinity,
          color: ColorConstant.accent.withValues(alpha: 0.08),
          padding: const EdgeInsets.fromLTRB(16, 10, 16, 10),
          child: Row(
            children: [
              Text(context.tr('pos.total'),
                  style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w800,
                      letterSpacing: 0.8,
                      color: inkFaint)),
              const Spacer(),
              Text('${total.toStringAsFixed(2)} $currency',
                  style: const TextStyle(
                      fontSize: 20,
                      fontWeight: FontWeight.w800,
                      color: ColorConstant.accent)),
            ],
          ),
        ),
        const Divider(height: 1),
        // Numeric keypad — sets the quantity of the selected line.
        _Keypad(
          selectedLabel: selected == null
              ? 'Select a line to set its quantity'
              : '${selected.product.name}  ·  qty ${selected.quantity}',
          enabled: selected != null,
          onDigit: onDigit,
          onBackspace: onBackspace,
          onCheckout: onCheckout,
          onClearCart: onClearCart,
          onPlusMinus: onPlusMinus,
          ink: ink,
          inkFaint: inkFaint,
        ),
      ],
    );
  }
}

class _Keypad extends StatelessWidget {
  const _Keypad({
    required this.selectedLabel,
    required this.enabled,
    required this.onDigit,
    required this.onBackspace,
    required this.onCheckout,
    required this.onClearCart,
    required this.onPlusMinus,
    required this.ink,
    required this.inkFaint,
  });

  final String selectedLabel;
  final bool enabled;
  final void Function(String digit) onDigit;
  final VoidCallback onBackspace;

  /// Bottom-row "Checkout" key — goes to the payment screen (was "Clear",
  /// which used to reset the selected line's quantity).
  final VoidCallback? onCheckout;

  /// Bottom-row "X" key — clears the entire order, not just one line.
  final VoidCallback onClearCart;
  final VoidCallback onPlusMinus;
  final Color ink;
  final Color inkFaint;

  @override
  Widget build(BuildContext context) {
    Widget key(String label,
        {VoidCallback? onTap,
        IconData? icon,
        bool wide = false,
        bool gateOnSelection = true,
        Color? accentColor}) {
      final active = gateOnSelection ? enabled : onTap != null;
      final color = accentColor ?? ink;
      return Expanded(
        flex: wide ? 2 : 1,
        child: Padding(
          padding: const EdgeInsets.all(3),
          child: Material(
            color: ColorConstant.surface2,
            borderRadius: BorderRadius.circular(10),
            child: InkWell(
              borderRadius: BorderRadius.circular(10),
              onTap: active ? onTap : null,
              child: Container(
                height: 44,
                alignment: Alignment.center,
                child: icon != null
                    ? Icon(icon,
                        size: 18,
                        color: active ? color : inkFaint.withValues(alpha: 0.5))
                    : Text(label,
                        style: TextStyle(
                            fontSize: 17,
                            fontWeight: FontWeight.w700,
                            color: active
                                ? color
                                : inkFaint.withValues(alpha: 0.5))),
              ),
            ),
          ),
        ),
      );
    }

    return Padding(
      padding: const EdgeInsets.fromLTRB(9, 6, 9, 2),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Align(
            alignment: Alignment.centerLeft,
            child: Padding(
              padding: const EdgeInsets.only(left: 4, bottom: 2),
              child: Text(selectedLabel,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(fontSize: 11.5, color: inkFaint)),
            ),
          ),
          Row(children: [key('1', onTap: () => onDigit('1')), key('2', onTap: () => onDigit('2')), key('3', onTap: () => onDigit('3'))]),
          Row(children: [key('4', onTap: () => onDigit('4')), key('5', onTap: () => onDigit('5')), key('6', onTap: () => onDigit('6'))]),
          Row(children: [key('7', onTap: () => onDigit('7')), key('8', onTap: () => onDigit('8')), key('9', onTap: () => onDigit('9'))]),
          Row(children: [
            key('−1', onTap: onPlusMinus),
            key('0', onTap: () => onDigit('0')),
            key('', icon: Icons.backspace_outlined, onTap: onBackspace),
          ]),
          Row(children: [
            key(context.tr('pos.checkout'),
                onTap: onCheckout,
                wide: true,
                gateOnSelection: false,
                accentColor: ColorConstant.accent),
            key('', icon: Icons.close, onTap: onClearCart, gateOnSelection: false),
          ]),
        ],
      ),
    );
  }
}

class _OrderRow extends StatelessWidget {
  const _OrderRow({
    required this.line,
    required this.selected,
    required this.onSelect,
    required this.onQty,
    required this.ink,
    required this.inkFaint,
  });

  final _CartLine line;
  final bool selected;
  final VoidCallback onSelect;
  final ValueChanged<int> onQty;
  final Color ink;
  final Color inkFaint;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onSelect,
      child: Container(
        color: selected
            ? ColorConstant.accent.withValues(alpha: 0.10)
            : Colors.transparent,
        padding: const EdgeInsets.fromLTRB(14, 8, 8, 8),
        child: Row(
          children: [
            if (selected)
              Container(
                width: 3,
                height: 30,
                margin: const EdgeInsets.only(right: 8),
                color: ColorConstant.accent,
              ),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(line.product.name,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                          fontSize: 12.5,
                          fontWeight: FontWeight.w600,
                          color: ink)),
                  Text(
                    '${line.quantity} × ${line.product.price.toStringAsFixed(2)}',
                    style: TextStyle(fontSize: 11, color: inkFaint),
                  ),
                ],
              ),
            ),
            _QtyButton(
                icon: Icons.remove, onTap: () => onQty(line.quantity - 1)),
            SizedBox(
              width: 26,
              child: Text('${line.quantity}',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                      fontSize: 13, fontWeight: FontWeight.w700, color: ink)),
            ),
            _QtyButton(icon: Icons.add, onTap: () => onQty(line.quantity + 1)),
            const SizedBox(width: 8),
            SizedBox(
              width: 66,
              child: Text(
                line.lineTotal.toStringAsFixed(2),
                textAlign: TextAlign.right,
                style: TextStyle(
                    fontSize: 12.5, fontWeight: FontWeight.w700, color: ink),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _QtyButton extends StatelessWidget {
  const _QtyButton({required this.icon, required this.onTap});

  final IconData icon;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkResponse(
      onTap: onTap,
      radius: 18,
      child: Container(
        width: 28,
        height: 28,
        decoration: BoxDecoration(
          color: ColorConstant.surface2,
          borderRadius: BorderRadius.circular(8),
        ),
        child: Icon(icon, size: 16, color: ColorConstant.ink),
      ),
    );
  }
}
