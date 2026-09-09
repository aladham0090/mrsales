import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/components/colors.dart';
import 'package:mr_sales/components/language_picker.dart';
import 'package:mr_sales/extensions/context_extension.dart';
import 'package:mr_sales/l10n/app_strings.dart';
import 'package:mr_sales/sign_in_screen.dart';
import 'package:mr_sales/state/locale_notifier.dart';

class IntroductionScreen extends StatefulWidget {
  const IntroductionScreen({super.key});

  @override
  State<IntroductionScreen> createState() => _IntroductionScreenState();
}

class _IntroductionScreenState extends State<IntroductionScreen> {
  bool? isMale;

  @override
  Widget build(BuildContext context) {
    const borderRadius = BorderRadius.all(Radius.circular(10));
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: context.theme.appBarTheme.systemOverlayStyle!.copyWith(
        statusBarColor: Colors.transparent,
        statusBarIconBrightness: Brightness.light,
        statusBarBrightness: Brightness.dark,
        systemNavigationBarColor: ColorConstant.scaffoldDark,
      ),
      child: Scaffold(
        backgroundColor: ColorConstant.primary,
        body: SafeArea(
            child: Stack(
          children: [
            Align(alignment: Alignment.center, child: Image.asset('assets/images/intro.png')),
            // Language switch, reachable before login (the only other place
            // is Settings). Strings-only — no backend.
            Align(
              alignment: AlignmentDirectional.topEnd,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
                child: _LanguageButton(),
              ),
            ),
            Align(
              alignment: Alignment.bottomCenter,
              child: Container(
                margin: const EdgeInsets.all(15),
                decoration: BoxDecoration(
                  color: context.theme.scaffoldBackgroundColor,
                  borderRadius: const BorderRadius.all(Radius.circular(20)),
                ),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Padding(
                      padding: const EdgeInsets.fromLTRB(25, 25, 25, 10),
                      child: Column(
                        children: [
                          Text(context.tr('intro.headline'), style: context.headlineMedium),
                          const SizedBox(height: 10.0),
                          Text(
                            context.tr('intro.subtitle'),
                            style: context.bodyMedium?.copyWith(color: ColorConstant.manatee),
                            textAlign: TextAlign.center,
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 20),
                    Column(
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                          children: [
                            InkWell(
                              onTap: () {
                                setState(() {
                                  isMale = true;
                                });
                              },
                              borderRadius: borderRadius,
                              child: AnimatedContainer(
                                duration: const Duration(milliseconds: 300),
                                width: 150,
                                padding: const EdgeInsets.symmetric(vertical: 20),
                                decoration: BoxDecoration(
                                    borderRadius: borderRadius,
                                    color: isMale != null && isMale == true
                                        ? ColorConstant.primary
                                        : context.theme.cardColor),
                                child: Text(
                                  context.tr('intro.men'),
                                  style: context.bodyLarge?.copyWith(
                                    color: isMale != null && isMale == true ? Colors.white : const Color(0xff8F959E),
                                  ),
                                  textAlign: TextAlign.center,
                                ),
                              ),
                            ),
                            InkWell(
                              onTap: () {
                                setState(() {
                                  isMale = false;
                                });
                              },
                              borderRadius: borderRadius,
                              child: AnimatedContainer(
                                duration: const Duration(milliseconds: 300),
                                width: 150,
                                padding: const EdgeInsets.symmetric(vertical: 20),
                                decoration: BoxDecoration(
                                    borderRadius: borderRadius,
                                    color: isMale != null && isMale == false
                                        ? ColorConstant.primary
                                        : context.theme.cardColor),
                                child: Text(
                                  context.tr('intro.women'),
                                  style: context.bodyLarge?.copyWith(
                                    color: isMale != null && isMale == false ? Colors.white : const Color(0xff8F959E),
                                  ),
                                  textAlign: TextAlign.center,
                                ),
                              ),
                            ),
                          ],
                        ),
                        Padding(
                          padding: const EdgeInsets.symmetric(vertical: 10.0),
                          child: TextButton(
                            onPressed: () => Navigator.push(
                              context,
                              MaterialPageRoute(builder: (context) => const SignInScreen()),
                            ),
                            child: Padding(
                              padding: const EdgeInsets.symmetric(horizontal: 16.0),
                              child: Text(isMale != null
                                  ? context.tr('intro.next')
                                  : context.tr('intro.skip')),
                            ),
                          ),
                        ),
                      ],
                    )
                  ],
                ),
              ),
            ),
          ],
        )),
      ),
    );
  }
}

/// A compact "globe + EN/ع" pill on the intro screen. Tapping it opens the
/// shared [LanguagePickerSheet]. Sits on the accent-coloured background, so
/// it uses white foreground.
class _LanguageButton extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    final isArabic = context.watch<LocaleNotifier>().isArabic;
    return Material(
      color: Colors.white.withValues(alpha: 0.15),
      borderRadius: BorderRadius.circular(20),
      child: InkWell(
        borderRadius: BorderRadius.circular(20),
        onTap: () => LanguagePickerSheet.show(context),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.language_rounded, size: 16, color: Colors.white),
              const SizedBox(width: 6),
              Text(
                isArabic ? 'ع' : 'EN',
                style: const TextStyle(
                    color: Colors.white,
                    fontSize: 12.5,
                    fontWeight: FontWeight.w700),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
