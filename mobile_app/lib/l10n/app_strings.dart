import 'package:flutter/widgets.dart';
import 'package:provider/provider.dart';
import 'package:mr_sales/state/locale_notifier.dart';

/// Lightweight hand-written localisation (V1.0.0.7).
///
/// English is the source of truth; Arabic is a parallel map. A missing
/// Arabic key falls back to English rather than showing the raw key, so a
/// half-translated screen still reads correctly. Call it as
/// `context.tr('some.key')`.
///
/// This is deliberately not the full `flutter_localizations` / `.arb`
/// pipeline yet — it covers the high-traffic screens now and can be
/// migrated later without changing call sites much.
class AppStrings {
  const AppStrings._();

  static const Map<String, String> _en = {
    // --- generic ---
    'common.cancel': 'Cancel',
    'common.save': 'Save',
    'common.delete': 'Delete',
    'common.retry': 'Retry',
    'common.close': 'Close',
    'common.change': 'Change',
    'common.done': 'Done',
    'common.search': 'Search',
    'common.loading': 'Loading...',

    // --- auth ---
    'auth.welcome': 'Welcome',
    'auth.welcomeBack': 'Welcome back',
    'auth.getStarted': 'Let’s Get Started',
    'auth.email': 'Email Address',
    'auth.password': 'Password',
    'auth.username': 'Username',
    'auth.login': 'Login',
    'auth.signUp': 'Sign Up',
    'auth.signingIn': 'Signing in...',
    'auth.creatingAccount': 'Creating account...',
    'auth.rememberMe': 'Remember me',
    'auth.forgotPassword': 'Forget Password?',
    'auth.continueWithGoogle': 'Continue with Google',
    'auth.continueWithEmail': 'Continue with Email',
    'auth.createAnAccount': 'Create An Account',
    'auth.alreadyHaveAccount': 'Already have an account?',
    'auth.signin': 'Signin',
    'auth.dontHaveStoreAccount': 'Don\'t have a store account?',
    'auth.register': 'Register',
    'auth.acceptTerms': 'I accept the ',
    'auth.termsAndConditions': 'Terms & Conditions',
    'auth.storeSignIn': 'Store sign in',
    'auth.manageYourStore': 'Sign in to manage your store',
    'auth.fieldRequired': 'Field is required',
    'auth.enterValidEmail': 'Enter a valid email address',
    'auth.passwordTooShort': 'Password should be 8 characters long',

    // --- store nav / dashboard ---
    'nav.chat': 'Chat',
    'nav.orders': 'Orders',
    'nav.categories': 'Categories',
    'nav.reports': 'Reports',
    'nav.settings': 'Settings',
    'nav.shop': 'Shop',

    // --- store drawer (slide bar) ---
    'drawer.storeAccount': 'Store account',
    'drawer.signOut': 'Sign out',
    'drawer.sectionManage': 'Manage',
    'drawer.sectionGrow': 'Grow',
    'drawer.sectionInsights': 'Insights',
    'drawer.sectionStock': 'Stock & purchasing',
    'drawer.sectionTeam': 'Team',
    'drawer.categories': 'Categories',
    'drawer.createOrder': 'Create order',
    'drawer.posSales': 'POS sales',
    'drawer.shifts': 'Shifts',
    'drawer.deliveries': 'Deliveries',
    'drawer.locations': 'Locations',
    'drawer.discounts': 'Discounts',
    'drawer.subscription': 'Subscription',
    'drawer.campaigns': 'Campaigns',
    'drawer.assistant': 'Assistant',
    'drawer.inventory': 'Inventory',
    'drawer.suppliers': 'Suppliers',
    'drawer.purchaseOrders': 'Purchase orders',
    'drawer.staffRoles': 'Staff & roles',
    'drawer.storeProfile': 'Store profile',

    // --- settings ---
    'settings.title': 'Settings',
    'settings.account': 'Account',
    'settings.password': 'Password',
    'settings.notifications': 'Notifications',
    'settings.appearance': 'Appearance',
    'settings.language': 'Language',
    'settings.helpSupport': 'Help & support',
    'settings.signOut': 'Sign out',
    'settings.chooseLanguage': 'Choose your language',
    'settings.languageEnglish': 'English',
    'settings.languageArabic': 'العربية',
    'settings.changePassword': 'Change password',
    'settings.oldPassword': 'Old password',
    'settings.newPassword': 'New password',
    'settings.confirmNewPassword': 'Confirm new password',
    'settings.passwordChanged': 'Password changed.',
    'settings.passwordsDontMatch': 'New passwords don\'t match.',
    'settings.enterCurrentThenNew':
        'Enter your current password, then choose a new one.',
    'settings.changing': 'Changing...',

    // --- help & support ---
    'help.title': 'Help & support',
    'help.chatWithAi': 'Chat with our AI',
    'help.contactUs': 'Contact us',
    'help.emailUsAt': 'Email us at: ',

    // --- categories ---
    'categories.title': 'Categories',
    'categories.newCategory': 'New category',
    'categories.renameCategory': 'Rename category',
    'categories.categoryName': 'Category name',
    'categories.uncategorised': 'Uncategorised',
    'categories.created': 'Category created',
    'categories.deleted': 'Category deleted',
    'categories.deleteQuestion': 'Delete category?',
    'categories.rename': 'Rename',
    'categories.emptyHint':
        'No categories yet. Tap + to add one,\nthen open it to add products.',
    'categories.deleteBody':
        'Products in it are kept and become uncategorised.',
    'categories.loadFailed': 'Couldn\'t load categories.',

    // --- products ---
    'products.title': 'Products',
    'products.newProduct': 'New product',
    'products.name': 'Name',
    'products.descriptionOptional': 'Description (optional)',
    'products.price': 'Price',
    'products.unit': 'Unit (e.g. kg, piece)',
    'products.createProduct': 'Create product',
    'products.creating': 'Creating...',
    'products.created': 'Product created',
    'products.deleted': 'Product deleted',
    'products.deleteQuestion': 'Delete product?',
    'products.searchProducts': 'Search products',
    'products.searchYourProducts': 'Search your products',
    'products.noProductsYet': 'No products yet. Tap + to add one.',
    'products.noProductsInCategory':
        'No products in this category yet. Tap + to add one.',
    'products.loadFailed': 'Couldn\'t load products.',

    // --- create order (POS) ---
    'pos.createOrder': 'Create order',
    'pos.all': 'All',
    'pos.currentOrder': 'Current order',
    'pos.total': 'TOTAL',
    'pos.checkout': 'Checkout',
    'pos.startShift': 'Start shift',
    'pos.endShift': 'End shift',
    'pos.noOpenShift': 'No open shift',
    'pos.tapProductToAdd': 'Tap a product to add it',
    'pos.noProducts': 'No products',
  };

  static const Map<String, String> _ar = {
    // --- generic ---
    'common.cancel': 'إلغاء',
    'common.save': 'حفظ',
    'common.delete': 'حذف',
    'common.retry': 'إعادة المحاولة',
    'common.close': 'إغلاق',
    'common.change': 'تغيير',
    'common.done': 'تم',
    'common.search': 'بحث',
    'common.loading': 'جارٍ التحميل...',

    // --- auth ---
    'auth.welcome': 'مرحبًا',
    'auth.welcomeBack': 'مرحبًا بعودتك',
    'auth.getStarted': 'لنبدأ',
    'auth.email': 'البريد الإلكتروني',
    'auth.password': 'كلمة المرور',
    'auth.username': 'اسم المستخدم',
    'auth.login': 'تسجيل الدخول',
    'auth.signUp': 'إنشاء حساب',
    'auth.signingIn': 'جارٍ تسجيل الدخول...',
    'auth.creatingAccount': 'جارٍ إنشاء الحساب...',
    'auth.rememberMe': 'تذكرني',
    'auth.forgotPassword': 'نسيت كلمة المرور؟',
    'auth.continueWithGoogle': 'المتابعة عبر Google',
    'auth.continueWithEmail': 'المتابعة عبر البريد الإلكتروني',
    'auth.createAnAccount': 'إنشاء حساب',
    'auth.alreadyHaveAccount': 'لديك حساب بالفعل؟',
    'auth.signin': 'تسجيل الدخول',
    'auth.dontHaveStoreAccount': 'ليس لديك حساب متجر؟',
    'auth.register': 'تسجيل',
    'auth.acceptTerms': 'أوافق على ',
    'auth.termsAndConditions': 'الشروط والأحكام',
    'auth.storeSignIn': 'تسجيل دخول المتجر',
    'auth.manageYourStore': 'سجّل الدخول لإدارة متجرك',
    'auth.fieldRequired': 'هذا الحقل مطلوب',
    'auth.enterValidEmail': 'أدخل بريدًا إلكترونيًا صحيحًا',
    'auth.passwordTooShort': 'يجب أن تكون كلمة المرور 8 أحرف على الأقل',

    // --- store nav / dashboard ---
    'nav.chat': 'المحادثة',
    'nav.orders': 'الطلبات',
    'nav.categories': 'الفئات',
    'nav.reports': 'التقارير',
    'nav.settings': 'الإعدادات',
    'nav.shop': 'المتجر',

    // --- store drawer (slide bar) ---
    'drawer.storeAccount': 'حساب المتجر',
    'drawer.signOut': 'تسجيل الخروج',
    'drawer.sectionManage': 'الإدارة',
    'drawer.sectionGrow': 'النمو',
    'drawer.sectionInsights': 'التحليلات',
    'drawer.sectionStock': 'المخزون والمشتريات',
    'drawer.sectionTeam': 'الفريق',
    'drawer.categories': 'الفئات',
    'drawer.createOrder': 'إنشاء طلب',
    'drawer.posSales': 'مبيعات نقطة البيع',
    'drawer.shifts': 'الورديات',
    'drawer.deliveries': 'التوصيلات',
    'drawer.locations': 'الفروع',
    'drawer.discounts': 'الخصومات',
    'drawer.subscription': 'الاشتراك',
    'drawer.campaigns': 'الحملات',
    'drawer.assistant': 'المساعد',
    'drawer.inventory': 'المخزون',
    'drawer.suppliers': 'الموردون',
    'drawer.purchaseOrders': 'أوامر الشراء',
    'drawer.staffRoles': 'الموظفون والصلاحيات',
    'drawer.storeProfile': 'ملف المتجر',

    // --- settings ---
    'settings.title': 'الإعدادات',
    'settings.account': 'الحساب',
    'settings.password': 'كلمة المرور',
    'settings.notifications': 'الإشعارات',
    'settings.appearance': 'المظهر',
    'settings.language': 'اللغة',
    'settings.helpSupport': 'المساعدة والدعم',
    'settings.signOut': 'تسجيل الخروج',
    'settings.chooseLanguage': 'اختر لغتك',
    'settings.languageEnglish': 'English',
    'settings.languageArabic': 'العربية',
    'settings.changePassword': 'تغيير كلمة المرور',
    'settings.oldPassword': 'كلمة المرور الحالية',
    'settings.newPassword': 'كلمة المرور الجديدة',
    'settings.confirmNewPassword': 'تأكيد كلمة المرور الجديدة',
    'settings.passwordChanged': 'تم تغيير كلمة المرور.',
    'settings.passwordsDontMatch': 'كلمتا المرور غير متطابقتين.',
    'settings.enterCurrentThenNew':
        'أدخل كلمة المرور الحالية، ثم اختر كلمة مرور جديدة.',
    'settings.changing': 'جارٍ التغيير...',

    // --- help & support ---
    'help.title': 'المساعدة والدعم',
    'help.chatWithAi': 'تحدّث مع الذكاء الاصطناعي',
    'help.contactUs': 'تواصل معنا',
    'help.emailUsAt': 'راسلنا على: ',

    // --- categories ---
    'categories.title': 'الفئات',
    'categories.newCategory': 'فئة جديدة',
    'categories.renameCategory': 'إعادة تسمية الفئة',
    'categories.categoryName': 'اسم الفئة',
    'categories.uncategorised': 'بدون فئة',
    'categories.created': 'تم إنشاء الفئة',
    'categories.deleted': 'تم حذف الفئة',
    'categories.deleteQuestion': 'حذف الفئة؟',
    'categories.rename': 'إعادة تسمية',
    'categories.emptyHint':
        'لا توجد فئات بعد. اضغط + لإضافة فئة،\nثم افتحها لإضافة المنتجات.',
    'categories.deleteBody': 'تبقى المنتجات وتصبح بدون فئة.',
    'categories.loadFailed': 'تعذّر تحميل الفئات.',

    // --- products ---
    'products.title': 'المنتجات',
    'products.newProduct': 'منتج جديد',
    'products.name': 'الاسم',
    'products.descriptionOptional': 'الوصف (اختياري)',
    'products.price': 'السعر',
    'products.unit': 'الوحدة (مثل كجم، قطعة)',
    'products.createProduct': 'إنشاء منتج',
    'products.creating': 'جارٍ الإنشاء...',
    'products.created': 'تم إنشاء المنتج',
    'products.deleted': 'تم حذف المنتج',
    'products.deleteQuestion': 'حذف المنتج؟',
    'products.searchProducts': 'ابحث عن المنتجات',
    'products.searchYourProducts': 'ابحث في منتجاتك',
    'products.noProductsYet': 'لا توجد منتجات بعد. اضغط + لإضافة منتج.',
    'products.noProductsInCategory':
        'لا توجد منتجات في هذه الفئة بعد. اضغط + لإضافة منتج.',
    'products.loadFailed': 'تعذّر تحميل المنتجات.',

    // --- create order (POS) ---
    'pos.createOrder': 'إنشاء طلب',
    'pos.all': 'الكل',
    'pos.currentOrder': 'الطلب الحالي',
    'pos.total': 'الإجمالي',
    'pos.checkout': 'الدفع',
    'pos.startShift': 'بدء الوردية',
    'pos.endShift': 'إنهاء الوردية',
    'pos.noOpenShift': 'لا توجد وردية مفتوحة',
    'pos.tapProductToAdd': 'اضغط على منتج لإضافته',
    'pos.noProducts': 'لا توجد منتجات',
  };

  static String resolve(String key, String languageCode) {
    if (languageCode == 'ar') {
      return _ar[key] ?? _en[key] ?? key;
    }
    return _en[key] ?? key;
  }
}

extension AppStringsX on BuildContext {
  /// Translate [key] for the currently selected language. Falls back to the
  /// English string, then to the raw key, so nothing ever renders blank.
  String tr(String key) {
    final code = watch<LocaleNotifier>().locale.languageCode;
    return AppStrings.resolve(key, code);
  }

  /// Non-reactive variant for use outside build (dialog builders, toasts).
  String trOnce(String key) {
    final code = read<LocaleNotifier>().locale.languageCode;
    return AppStrings.resolve(key, code);
  }
}
