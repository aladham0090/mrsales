import 'package:flutter/material.dart';
import 'package:fluttertoast/fluttertoast.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/api/api_exception.dart';
import 'package:mr_sales/api/hr_api.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/state/auth_state.dart';
import 'package:mr_sales/theme.dart';

/// HR (Enhance.txt item 8): salaries, overtime, and pay-period payout for
/// the store's team. Search an employee, set their salary and overtime, and
/// run payroll for a date range - reusing the same `store_user_id` the
/// Staff screen manages roles for, since HR data lives on that same row.
class StoreHrScreen extends StatefulWidget {
  const StoreHrScreen({super.key});

  @override
  State<StoreHrScreen> createState() => _StoreHrScreenState();
}

class _StoreHrScreenState extends State<StoreHrScreen> {
  HrApi? _api;
  Future<List<EmployeeSalary>>? _future;
  final _searchCtrl = TextEditingController();
  String _search = '';

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _api ??= HrApi(context.read<AuthState>().client);
    _future ??= _api!.listEmployees();
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> _reload() {
    final future = _api!.listEmployees();
    setState(() => _future = future);
    return future;
  }

  Future<void> _openEmployee(EmployeeSalary employee) async {
    final changed = await Navigator.push<bool>(
      context,
      MaterialPageRoute(builder: (_) => _EmployeeHrDetailScreen(api: _api!, employee: employee)),
    );
    if (changed == true) await _reload();
  }

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return Scaffold(
      appBar: CustomAppBar(title: context.tr('hr.title')),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: FutureBuilder<List<EmployeeSalary>>(
          future: _future,
          builder: (context, snapshot) {
            if (snapshot.connectionState == ConnectionState.waiting) {
              return const Center(child: CircularProgressIndicator());
            }
            if (snapshot.hasError) {
              return ListView(
                children: [
                  const SizedBox(height: 60),
                  Center(
                    child: Column(
                      children: [
                        Text(context.tr('hr.loadFailed'), style: TextStyle(color: inkFaint)),
                        const SizedBox(height: 12),
                        OutlinedButton(onPressed: _reload, child: Text(context.tr('common.retry'))),
                      ],
                    ),
                  ),
                ],
              );
            }
            final all = snapshot.data ?? const [];
            final q = _search.trim().toLowerCase();
            final employees =
                q.isEmpty ? all : all.where((e) => e.email.toLowerCase().contains(q)).toList();
            return Column(
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 14, 20, 8),
                  child: TextField(
                    controller: _searchCtrl,
                    onChanged: (v) => setState(() => _search = v),
                    decoration: InputDecoration(
                      isDense: true,
                      hintText: context.tr('hr.searchEmployee'),
                      prefixIcon: const Icon(Icons.search, size: 18),
                      border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                    ),
                  ),
                ),
                Expanded(
                  child: employees.isEmpty
                      ? ListView(
                          children: [
                            const SizedBox(height: 60),
                            Center(
                              child: Text(
                                all.isEmpty ? context.tr('hr.none') : context.tr('hr.noMatch'),
                                style: TextStyle(color: inkFaint),
                                textAlign: TextAlign.center,
                              ),
                            ),
                          ],
                        )
                      : ListView(
                          padding: const EdgeInsets.fromLTRB(20, 4, 20, 24),
                          children: [
                            for (final employee in employees)
                              Padding(
                                padding: const EdgeInsets.only(bottom: 10),
                                child: _EmployeeTile(
                                  employee: employee,
                                  surface: surface,
                                  line: line,
                                  ink: ink,
                                  inkFaint: inkFaint,
                                  onTap: () => _openEmployee(employee),
                                ),
                              ),
                          ],
                        ),
                ),
              ],
            );
          },
        ),
      ),
    );
  }
}

class _EmployeeTile extends StatelessWidget {
  const _EmployeeTile({
    required this.employee,
    required this.surface,
    required this.line,
    required this.ink,
    required this.inkFaint,
    required this.onTap,
  });

  final EmployeeSalary employee;
  final Color surface;
  final Color line;
  final Color ink;
  final Color inkFaint;
  final VoidCallback onTap;

  String _salarySummary(BuildContext context) {
    if (!employee.hasSalary) return context.tr('hr.noSalarySet');
    final amount = switch (employee.salaryBasis!) {
      SalaryBasis.monthly => employee.monthlySalary,
      SalaryBasis.daily => employee.dailySalary,
      SalaryBasis.hourly => employee.hourlySalary,
    };
    final basisLabel = switch (employee.salaryBasis!) {
      SalaryBasis.monthly => context.tr('hr.monthly'),
      SalaryBasis.daily => context.tr('hr.daily'),
      SalaryBasis.hourly => context.tr('hr.hourly'),
    };
    return '${amount?.toStringAsFixed(2) ?? '-'} · $basisLabel';
  }

  @override
  Widget build(BuildContext context) {
    return Material(
      color: surface,
      borderRadius: BorderRadius.circular(18),
      child: InkWell(
        borderRadius: BorderRadius.circular(18),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(border: Border.all(color: line), borderRadius: BorderRadius.circular(18)),
          child: Row(
            children: [
              Container(
                width: 42,
                height: 42,
                decoration: BoxDecoration(color: ColorConstant.surface2, borderRadius: BorderRadius.circular(12)),
                alignment: Alignment.center,
                child: Icon(Icons.badge_outlined, size: 18, color: inkFaint),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(employee.email,
                        style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: ink),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis),
                    const SizedBox(height: 1),
                    Text(_salarySummary(context), style: TextStyle(fontSize: 12, color: inkFaint)),
                  ],
                ),
              ),
              Icon(Icons.chevron_right_rounded, size: 20, color: inkFaint),
            ],
          ),
        ),
      ),
    );
  }
}

/// One employee's HR detail: set salary, adjust manual overtime, and run
/// payroll for a date range.
class _EmployeeHrDetailScreen extends StatefulWidget {
  const _EmployeeHrDetailScreen({required this.api, required this.employee});

  final HrApi api;
  final EmployeeSalary employee;

  @override
  State<_EmployeeHrDetailScreen> createState() => _EmployeeHrDetailScreenState();
}

class _EmployeeHrDetailScreenState extends State<_EmployeeHrDetailScreen> {
  late EmployeeSalary _employee = widget.employee;
  bool _changed = false;

  final _salaryFormKey = GlobalKey<FormState>();
  final _salaryAmountCtrl = TextEditingController();
  SalaryBasis _salaryBasis = SalaryBasis.monthly;
  bool _savingSalary = false;

  final _overtimeCtrl = TextEditingController();
  bool _savingOvertime = false;

  DateTimeRange? _payoutRange;
  bool _computingPayout = false;

  @override
  void initState() {
    super.initState();
    if (_employee.salaryBasis != null) {
      _salaryBasis = _employee.salaryBasis!;
      final amount = switch (_salaryBasis) {
        SalaryBasis.monthly => _employee.monthlySalary,
        SalaryBasis.daily => _employee.dailySalary,
        SalaryBasis.hourly => _employee.hourlySalary,
      };
      _salaryAmountCtrl.text = amount?.toStringAsFixed(2) ?? '';
    }
  }

  @override
  void dispose() {
    _salaryAmountCtrl.dispose();
    _overtimeCtrl.dispose();
    super.dispose();
  }

  Future<void> _saveSalary() async {
    if (!_salaryFormKey.currentState!.validate()) return;
    setState(() => _savingSalary = true);
    try {
      final updated = await widget.api.setSalary(
        _employee.storeUserId,
        basis: _salaryBasis,
        amount: double.parse(_salaryAmountCtrl.text.trim()),
      );
      if (!mounted) return;
      setState(() {
        _employee = updated;
        _changed = true;
      });
      Fluttertoast.showToast(msg: context.trOnce('hr.salarySaved'));
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      Fluttertoast.showToast(msg: context.trOnce('hr.salarySaveFailed'));
    } finally {
      if (mounted) setState(() => _savingSalary = false);
    }
  }

  Future<void> _saveOvertime() async {
    final text = _overtimeCtrl.text.trim();
    final hours = double.tryParse(text);
    if (hours == null || hours < 0) {
      Fluttertoast.showToast(msg: context.trOnce('hr.invalidHours'));
      return;
    }
    setState(() => _savingOvertime = true);
    try {
      final updated = await widget.api.setManualOvertime(_employee.storeUserId, hours);
      if (!mounted) return;
      setState(() {
        _employee = updated;
        _changed = true;
        _overtimeCtrl.clear();
      });
      Fluttertoast.showToast(msg: context.trOnce('hr.overtimeSaved'));
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      Fluttertoast.showToast(msg: context.trOnce('hr.overtimeSaveFailed'));
    } finally {
      if (mounted) setState(() => _savingOvertime = false);
    }
  }

  Future<void> _pickPayoutRange() async {
    final now = DateTime.now();
    final initial = _payoutRange ??
        DateTimeRange(start: DateTime(now.year, now.month, 1), end: now);
    final picked = await showDateRangePicker(
      context: context,
      firstDate: DateTime(now.year - 3),
      lastDate: now,
      initialDateRange: initial,
    );
    if (picked == null) return;
    setState(() => _payoutRange = picked);
  }

  Future<void> _runPayout() async {
    final range = _payoutRange;
    if (range == null) return;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(context.tr('hr.confirmPayoutTitle')),
        content: Text(context.tr('hr.confirmPayoutBody')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(context.tr('common.cancel'))),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(context.tr('hr.runPayout'))),
        ],
      ),
    );
    if (confirmed != true) return;
    if (!mounted) return;

    final failedMsg = context.trOnce('hr.payoutFailed');
    setState(() => _computingPayout = true);
    try {
      final end = DateTime(range.end.year, range.end.month, range.end.day, 23, 59, 59);
      final start = DateTime(range.start.year, range.start.month, range.start.day);
      final payout = await widget.api.computePayout(
        _employee.storeUserId,
        periodStart: start,
        periodEnd: end,
      );
      if (!mounted) return;
      _changed = true;
      await _showPayoutResult(payout);
    } on ApiException catch (e) {
      Fluttertoast.showToast(msg: e.message);
    } catch (e) {
      Fluttertoast.showToast(msg: failedMsg);
    } finally {
      if (mounted) setState(() => _computingPayout = false);
    }
  }

  Future<void> _showPayoutResult(EmployeePayout payout) async {
    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(context.tr('hr.payoutResultTitle')),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            _row(context.tr('hr.basePay'), '${payout.basePay.toStringAsFixed(2)} ${payout.currency}'),
            _row(context.tr('hr.shiftOvertimeHours'), payout.shiftOvertimeHours.toStringAsFixed(2)),
            _row(context.tr('hr.manualOvertimeHours'), payout.manualOvertimeHours.toStringAsFixed(2)),
            _row(context.tr('hr.overtimePay'), '${payout.overtimePay.toStringAsFixed(2)} ${payout.currency}'),
            const Divider(),
            _row(context.tr('hr.totalPay'), '${payout.totalPay.toStringAsFixed(2)} ${payout.currency}', bold: true),
          ],
        ),
        actions: [
          FilledButton(onPressed: () => Navigator.pop(ctx), child: Text(context.tr('common.done'))),
        ],
      ),
    );
  }

  Widget _row(String label, String value, {bool bold = false}) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(label, style: TextStyle(fontWeight: bold ? FontWeight.w800 : FontWeight.w600)),
            const SizedBox(width: 16),
            Text(value, style: TextStyle(fontWeight: bold ? FontWeight.w800 : FontWeight.w500)),
          ],
        ),
      );

  @override
  Widget build(BuildContext context) {
    final isDark = context.theme.brightness == Brightness.dark;
    final surface = isDark ? ColorConstant.bgDark2 : ColorConstant.surface;
    final line = isDark ? ColorConstant.bgDark2 : ColorConstant.line;
    final ink = isDark ? ColorConstant.inkOnDark : ColorConstant.ink;
    final inkFaint = isDark ? ColorConstant.inkOnDarkSoft : ColorConstant.inkFaint;

    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) Navigator.pop(context, _changed);
      },
      child: Scaffold(
        appBar: CustomAppBar(title: _employee.email),
        body: Builder(
          builder: (context) => ListView(
            padding: const EdgeInsets.fromLTRB(20, 16, 20, 32),
            children: [
              Text(context.tr('hr.salarySection'), style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 15)),
              const SizedBox(height: 10),
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(color: surface, border: Border.all(color: line), borderRadius: BorderRadius.circular(18)),
                child: Form(
                  key: _salaryFormKey,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      DropdownButtonFormField<SalaryBasis>(
                        initialValue: _salaryBasis,
                        decoration: InputDecoration(labelText: context.tr('hr.salaryBasis')),
                        items: [
                          DropdownMenuItem(value: SalaryBasis.monthly, child: Text(context.tr('hr.monthly'))),
                          DropdownMenuItem(value: SalaryBasis.daily, child: Text(context.tr('hr.daily'))),
                          DropdownMenuItem(value: SalaryBasis.hourly, child: Text(context.tr('hr.hourly'))),
                        ],
                        onChanged: (v) => setState(() => _salaryBasis = v ?? SalaryBasis.monthly),
                      ),
                      const SizedBox(height: 12),
                      TextFormField(
                        controller: _salaryAmountCtrl,
                        decoration: InputDecoration(labelText: context.tr('hr.amount')),
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        validator: (v) {
                          if (v == null || v.trim().isEmpty) return context.trOnce('auth.fieldRequired');
                          final n = double.tryParse(v.trim());
                          if (n == null || n <= 0) return context.trOnce('hr.invalidAmount');
                          return null;
                        },
                      ),
                      const SizedBox(height: 14),
                      SizedBox(
                        width: double.infinity,
                        height: 44,
                        child: FilledButton(
                          onPressed: _savingSalary ? null : _saveSalary,
                          child: Text(_savingSalary ? context.tr('hr.saving') : context.tr('hr.saveSalary')),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 22),
              Text(context.tr('hr.overtimeSection'), style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 15)),
              const SizedBox(height: 4),
              Text(
                context.tr('hr.overtimeHint').replaceFirst(
                    '{n}', _employee.manualOvertimeHours.toStringAsFixed(2)),
                style: TextStyle(fontSize: 12, color: inkFaint),
              ),
              const SizedBox(height: 10),
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(color: surface, border: Border.all(color: line), borderRadius: BorderRadius.circular(18)),
                child: Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _overtimeCtrl,
                        decoration: InputDecoration(labelText: context.tr('hr.manualHoursForPeriod')),
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      ),
                    ),
                    const SizedBox(width: 12),
                    FilledButton(
                      onPressed: _savingOvertime ? null : _saveOvertime,
                      child: Text(_savingOvertime ? context.tr('hr.saving') : context.tr('common.save')),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 22),
              Text(context.tr('hr.payoutSection'), style: AppTheme.headlineSmall.copyWith(color: ink, fontSize: 15)),
              const SizedBox(height: 4),
              Text(context.tr('hr.payoutHint'), style: TextStyle(fontSize: 12, color: inkFaint, height: 1.4)),
              const SizedBox(height: 10),
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(color: surface, border: Border.all(color: line), borderRadius: BorderRadius.circular(18)),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    InkWell(
                      borderRadius: BorderRadius.circular(12),
                      onTap: _pickPayoutRange,
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
                        decoration: BoxDecoration(border: Border.all(color: line), borderRadius: BorderRadius.circular(12)),
                        child: Row(
                          children: [
                            Icon(Icons.calendar_month_outlined, size: 17, color: inkFaint),
                            const SizedBox(width: 10),
                            Text(
                              _payoutRange == null
                                  ? context.tr('hr.selectPeriod')
                                  : '${_payoutRange!.start.toString().substring(0, 10)} → '
                                      '${_payoutRange!.end.toString().substring(0, 10)}',
                              style: TextStyle(fontSize: 13, color: ink),
                            ),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 14),
                    SizedBox(
                      width: double.infinity,
                      height: 44,
                      child: FilledButton(
                        onPressed: (_payoutRange == null || _computingPayout || !_employee.hasSalary)
                            ? null
                            : _runPayout,
                        style: FilledButton.styleFrom(backgroundColor: Colors.redAccent),
                        child: Text(_computingPayout ? context.tr('hr.computing') : context.tr('hr.runPayout')),
                      ),
                    ),
                    if (!_employee.hasSalary) ...[
                      const SizedBox(height: 8),
                      Text(context.tr('hr.setSalaryFirst'),
                          style: TextStyle(fontSize: 11.5, color: inkFaint)),
                    ],
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
