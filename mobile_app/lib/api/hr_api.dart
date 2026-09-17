import 'package:mr_sales/api/api_client.dart';

enum SalaryBasis {
  monthly('MONTHLY'),
  daily('DAILY'),
  hourly('HOURLY');

  const SalaryBasis(this.value);
  final String value;

  static SalaryBasis? fromValue(String? value) {
    for (final basis in SalaryBasis.values) {
      if (basis.value == value) return basis;
    }
    return null;
  }
}

class EmployeeSalary {
  EmployeeSalary({
    required this.storeUserId,
    required this.userId,
    required this.email,
    required this.role,
    required this.salaryBasis,
    required this.monthlySalary,
    required this.dailySalary,
    required this.hourlySalary,
    required this.manualOvertimeHours,
  });

  factory EmployeeSalary.fromJson(Map<String, dynamic> json) => EmployeeSalary(
        storeUserId: json['store_user_id'] as String,
        userId: json['user_id'] as String,
        email: json['email'] as String,
        role: json['role'] as String,
        salaryBasis: SalaryBasis.fromValue(json['salary_basis'] as String?),
        monthlySalary: json['monthly_salary'] == null
            ? null
            : double.parse(json['monthly_salary'].toString()),
        dailySalary: json['daily_salary'] == null
            ? null
            : double.parse(json['daily_salary'].toString()),
        hourlySalary: json['hourly_salary'] == null
            ? null
            : double.parse(json['hourly_salary'].toString()),
        manualOvertimeHours: double.parse(json['manual_overtime_hours'].toString()),
      );

  final String storeUserId;
  final String userId;
  final String email;
  final String role;
  final SalaryBasis? salaryBasis;
  final double? monthlySalary;
  final double? dailySalary;
  final double? hourlySalary;
  final double manualOvertimeHours;

  bool get hasSalary => salaryBasis != null;
}

class EmployeePayout {
  EmployeePayout({
    required this.storeUserId,
    required this.email,
    required this.periodStart,
    required this.periodEnd,
    required this.basePay,
    required this.shiftOvertimeHours,
    required this.manualOvertimeHours,
    required this.overtimeHourlyRate,
    required this.overtimePay,
    required this.totalPay,
    required this.currency,
  });

  factory EmployeePayout.fromJson(Map<String, dynamic> json) => EmployeePayout(
        storeUserId: json['store_user_id'] as String,
        email: json['email'] as String,
        periodStart: DateTime.parse(json['period_start'] as String),
        periodEnd: DateTime.parse(json['period_end'] as String),
        basePay: double.parse(json['base_pay'].toString()),
        shiftOvertimeHours: double.parse(json['shift_overtime_hours'].toString()),
        manualOvertimeHours: double.parse(json['manual_overtime_hours'].toString()),
        overtimeHourlyRate: double.parse(json['overtime_hourly_rate'].toString()),
        overtimePay: double.parse(json['overtime_pay'].toString()),
        totalPay: double.parse(json['total_pay'].toString()),
        currency: json['currency'] as String,
      );

  final String storeUserId;
  final String email;
  final DateTime periodStart;
  final DateTime periodEnd;
  final double basePay;
  final double shiftOvertimeHours;
  final double manualOvertimeHours;
  final double overtimeHourlyRate;
  final double overtimePay;
  final double totalPay;
  final String currency;
}

/// Wraps the store-side HR endpoints (Enhance.txt item 8): employee salary
/// setup and pay-period payout. `computePayout` is a real payroll action on
/// the backend - it resets the employee's pending manual overtime to 0 once
/// run, so the UI must confirm before calling it, not treat it as a preview.
class HrApi {
  HrApi(this._client);

  final ApiClient _client;

  Future<List<EmployeeSalary>> listEmployees({int limit = 100, int offset = 0}) async {
    final data = await _client.get(
      '/hr/employees',
      query: {'limit': limit, 'offset': offset},
    );
    final items = data as List;
    return items.map((e) => EmployeeSalary.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<EmployeeSalary> getEmployee(String storeUserId) async {
    final data = await _client.get('/hr/employees/$storeUserId');
    return EmployeeSalary.fromJson(data as Map<String, dynamic>);
  }

  Future<EmployeeSalary> setSalary(
    String storeUserId, {
    required SalaryBasis basis,
    required double amount,
  }) async {
    final data = await _client.put(
      '/hr/employees/$storeUserId/salary',
      body: {'salary_basis': basis.value, 'amount': amount},
    );
    return EmployeeSalary.fromJson(data as Map<String, dynamic>);
  }

  Future<EmployeeSalary> setManualOvertime(String storeUserId, double hours) async {
    final data = await _client.put(
      '/hr/employees/$storeUserId/overtime',
      body: {'hours': hours},
    );
    return EmployeeSalary.fromJson(data as Map<String, dynamic>);
  }

  /// Runs payroll for `[periodStart, periodEnd)`: computes base + overtime
  /// pay and resets pending manual overtime to 0. Not idempotent - calling
  /// it twice for the same period pays base pay twice.
  Future<EmployeePayout> computePayout(
    String storeUserId, {
    required DateTime periodStart,
    required DateTime periodEnd,
  }) async {
    final data = await _client.get(
      '/hr/employees/$storeUserId/payout',
      query: {
        'period_start': periodStart.toIso8601String(),
        'period_end': periodEnd.toIso8601String(),
      },
    );
    return EmployeePayout.fromJson(data as Map<String, dynamic>);
  }
}
