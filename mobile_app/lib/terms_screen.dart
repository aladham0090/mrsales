import 'package:flutter/material.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/custom_appbar.dart';
import 'package:mr_sales/components/terms_text.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';

/// Full-text Terms & Conditions screen, read from the bundled
/// [kTermsAndConditionsText] constant so it works offline and needs no
/// backend call. Reached from the "Terms & Conditions" link on the sign-up
/// checkbox (both customer and store flows).
class TermsScreen extends StatelessWidget {
  const TermsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: CustomAppBar(title: context.tr('auth.termsAndConditions')),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
          child: Text(
            kTermsAndConditionsText,
            style: context.bodyMedium?.copyWith(color: ColorConstant.manatee, height: 1.5),
          ),
        ),
      ),
    );
  }
}
