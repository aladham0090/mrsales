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
    'common.add': 'Add',
    'common.edit': 'Edit',
    'common.confirm': 'Confirm',
    'common.somethingWrong': 'Something went wrong.',
    'common.genericError': 'Couldn\'t complete that. Please try again.',

    // --- order / POS status labels (shared) ---
    'status.pending': 'Pending',
    'status.confirmed': 'Confirmed',
    'status.processing': 'Processing',
    'status.outForDelivery': 'Out for delivery',
    'status.delivered': 'Delivered',
    'status.cancelled': 'Cancelled',
    'status.failed': 'Failed',
    'status.completed': 'Completed',
    'status.voided': 'Voided',
    'status.running': 'Running',
    'status.ended': 'Ended',
    'status.claimed': 'Claimed',
    'status.pickedUp': 'Picked up',

    // --- store orders ---
    'orders.title': 'Orders',
    'orders.loadFailed': 'Couldn\'t load orders.',
    'orders.none': 'No orders yet.',
    'orders.updateFailed': 'Couldn\'t update the order.',
    'orders.updatedTo': 'Order updated',
    'orders.order': 'Order',
    'orders.mark': 'Mark',
    'orders.itemsCount': 'items',
    'orders.itemCount': 'item',

    // --- store reports ---
    'reports.title': 'Reports',
    'reports.loadFailed': 'Couldn\'t load reports.',
    'reports.exportCsv': 'Export CSV',
    'reports.exportFailed': 'Couldn\'t export orders.',
    'reports.days7': '7 days',
    'reports.days30': '30 days',
    'reports.days90': '90 days',
    'reports.customRange': 'Custom range',
    'reports.revenue': 'Revenue',
    'reports.ordersKpi': 'Orders',
    'reports.customers': 'Customers',
    'reports.discountsGiven': 'Discounts given',
    'reports.posRevenue': 'POS revenue',
    'reports.posOrders': 'POS orders',
    'reports.cashPoolAllTime': 'Cash pool (all-time)',
    'reports.voidedThisRange': 'Voided (this range)',
    'reports.inStoreSales': 'In-store sales (POS)',
    'reports.inStoreSalesSub': 'Walk-in orders rung up on the Create Order screen.',
    'reports.orderStatus': 'Order status',
    'reports.noOrdersRange': 'No orders in this range.',
    'reports.topProducts': 'Top products',
    'reports.noSalesRange': 'No sales in this range.',
    'reports.sold': 'sold',

    // --- store shifts ---
    'shifts.title': 'Shifts',
    'shifts.loadFailed': 'Couldn\'t load shifts.',
    'shifts.none': 'No shifts yet.',
    'shifts.runningStarted': 'Running — started',
    'shifts.duration': 'Duration',
    'shifts.completed': 'completed',
    'shifts.cancelled': 'cancelled',
    'shifts.net': 'net',
    'shifts.shift': 'Shift',
    'shifts.shiftOwner': 'Shift owner',
    'shifts.status': 'Status',
    'shifts.totalOrders': 'Total orders',
    'shifts.completedLabel': 'Completed',
    'shifts.cancelledLabel': 'Cancelled',
    'shifts.gross': 'Gross',
    'shifts.netLabel': 'Net',
    'shifts.noOrdersInShift': 'No orders in this shift.',
    'shifts.shiftDetails': 'Shift details',
    'shifts.ordersInShift': 'ORDERS IN THIS SHIFT',
    'shifts.receipt': 'Receipt',
    'shifts.total': 'Total',
    'shifts.subtotal': 'Subtotal',
    'shifts.discount': 'Discount',
    'shifts.couldNotLoadShift': 'Couldn\'t load this shift.',
    'shifts.couldNotLoadOrder': 'Couldn\'t load the order.',

    // --- POS sales history ---
    'posHistory.title': 'POS sales',
    'posHistory.loadFailed': 'Couldn\'t load POS sales.',
    'posHistory.none': 'No POS sales yet.',
    'posHistory.cashPool': 'Cash pool',
    'posHistory.today': 'Today',
    'posHistory.all': 'All',
    'posHistory.completed': 'Completed',
    'posHistory.pending': 'Pending',
    'posHistory.voided': 'Voided',
    'posHistory.receiptNo': 'Receipt #',
    'posHistory.void': 'Void',
    'posHistory.voidQuestion': 'Void receipt',
    'posHistory.voidBody':
        'This reverses the sale: stock is restocked and the amount is removed from the cash pool.',

    // --- POS payment ---
    'posPay.title': 'Payment',
    'posPay.amountDue': 'Amount due',
    'posPay.paymentMethod': 'Payment method',
    'posPay.cash': 'Cash',
    'posPay.card': 'Card',
    'posPay.instapay': 'InstaPay wallet',
    'posPay.vodafone': 'Vodafone wallet',
    'posPay.charge': 'Charge',
    'posPay.charging': 'Charging...',
    'posPay.paymentFailed': 'Payment failed. Please try again.',
    'posPay.sendToWallet': 'Send to this wallet number',

    // --- deliveries ---
    'deliveries.title': 'Deliveries',
    'deliveries.loadFailed': 'Couldn\'t load deliveries.',
    'deliveries.none': 'No deliveries yet.',
    'deliveries.assign': 'Assign',
    'deliveries.unassigned': 'Unassigned',

    // --- locations ---
    'locations.title': 'Locations',
    'locations.loadFailed': 'Couldn\'t load locations.',
    'locations.none': 'No locations yet. Tap + to add one.',
    'locations.newLocation': 'New location',
    'locations.editLocation': 'Edit location',
    'locations.name': 'Name',
    'locations.address': 'Address',
    'locations.city': 'City',
    'locations.phone': 'Phone',
    'locations.created': 'Location added',
    'locations.deleted': 'Location deleted',
    'locations.deleteQuestion': 'Delete location?',

    // --- discounts ---
    'discounts.title': 'Discounts',
    'discounts.loadFailed': 'Couldn\'t load discounts.',
    'discounts.none': 'No discounts yet. Tap + to add one.',
    'discounts.newDiscount': 'New discount',
    'discounts.code': 'Code',
    'discounts.percentOff': '% off',
    'discounts.created': 'Discount created',
    'discounts.deleted': 'Discount deleted',
    'discounts.deleteQuestion': 'Delete discount?',
    'discounts.active': 'Active',
    'discounts.inactive': 'Inactive',

    // --- subscription ---
    'subscription.title': 'Subscription',
    'subscription.loadFailed': 'Couldn\'t load subscription.',
    'subscription.currentPlan': 'Current plan',
    'subscription.free': 'Free',
    'subscription.paid': 'Paid',
    'subscription.upgrade': 'Upgrade',
    'subscription.manage': 'Manage',

    // --- campaigns ---
    'campaigns.title': 'Campaigns',
    'campaigns.loadFailed': 'Couldn\'t load campaigns.',
    'campaigns.none': 'No campaigns yet.',
    'campaigns.newCampaign': 'New campaign',
    'campaigns.created': 'Campaign created',

    // --- assistant ---
    'assistant.title': 'Assistant',
    'assistant.newConversation': 'Start a new conversation',
    'assistant.askAboutStore': 'Ask about your store...',
    'assistant.emptyHint':
        'Ask about your sales, stock, or suppliers.\nEvery figure comes straight from your own reports.',
    'assistant.loadFailed': 'Couldn\'t start the assistant.',
    'assistant.tryAgain': 'Try again',
    'assistant.suggestWeek': 'How did we do this week?',
    'assistant.suggestLow': 'What\'s running low?',
    'assistant.suggestOwe': 'What do we owe suppliers?',

    // --- inventory ---
    'inventory.title': 'Inventory',
    'inventory.loadFailed': 'Couldn\'t load inventory.',
    'inventory.none': 'No inventory data yet.',
    'inventory.lowStock': 'Low stock',
    'inventory.inStock': 'In stock',
    'inventory.adjust': 'Adjust',

    // --- suppliers ---
    'suppliers.title': 'Suppliers',
    'suppliers.loadFailed': 'Couldn\'t load suppliers.',
    'suppliers.none': 'No suppliers yet. Tap + to add one.',
    'suppliers.newSupplier': 'New supplier',
    'suppliers.name': 'Name',
    'suppliers.contactPerson': 'Contact person',
    'suppliers.phone': 'Phone',
    'suppliers.email': 'Email',
    'suppliers.created': 'Supplier created',
    'suppliers.deactivated': 'Supplier deactivated',
    'suppliers.report': 'Supplier report',

    // --- purchase orders ---
    'purchaseOrders.title': 'Purchase orders',
    'purchaseOrders.loadFailed': 'Couldn\'t load purchase orders.',
    'purchaseOrders.none': 'No purchase orders yet.',
    'purchaseOrders.newPo': 'New purchase order',
    'purchaseOrders.created': 'Purchase order created',
    'purchaseOrders.sent': 'Sent',
    'purchaseOrders.received': 'Received',

    // --- staff ---
    'staff.title': 'Staff & roles',
    'staff.loadFailed': 'Couldn\'t load staff.',
    'staff.none': 'No staff yet. Invite someone to help run the store.',
    'staff.invite': 'Invite',
    'staff.role': 'Role',
    'staff.removed': 'Staff member removed',

    // --- store profile ---
    'storeProfile.title': 'Store profile',
    'storeProfile.loadFailed': 'Couldn\'t load the store profile.',
    'storeProfile.storeName': 'Store name',
    'storeProfile.description': 'Description',
    'storeProfile.phone': 'Phone',
    'storeProfile.whatsapp': 'WhatsApp number',
    'storeProfile.email': 'Email',
    'storeProfile.saved': 'Store profile saved',
    'storeProfile.saveFailed': 'Couldn\'t save the store profile.',

    // --- store placeholder (coming soon) ---
    'placeholder.comingSoon': 'Coming soon',

    // --- bulk import result ---
    'import.title': 'Import results',
    'import.someRowsFailed': 'Some rows could not be imported',
    'import.rowLabel': 'Row',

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
    'auth.creatingStore': 'Creating store...',
    'auth.createStoreAccount': 'Create Store Account',
    'auth.registerYourStore': 'Register your store',
    'auth.storeName': 'Store name',
    'auth.ownerName': 'Owner name',
    'auth.enterStoreName': 'Enter your store name',
    'auth.enterOwnerName': 'Enter the owner name',
    'auth.alreadyHaveStoreAccount': 'Already have a store account?',
    'auth.signInShort': 'Sign in',
    'auth.registerAsProvider': 'Register as a provider',
    'auth.acceptTermsToContinue':
        'Please accept the Terms & Conditions to continue.',
    'auth.couldNotCreateAccount': 'Could not create your account.',
    'auth.couldNotCreateStore': 'Could not create your store account.',
    'auth.couldNotSignIn': 'Could not sign in.',
    'auth.enterDataToContinue': 'Please enter your data to continue',
    'auth.confirmEmail': 'Confirm Email',
    'auth.confirmCode': 'Confirm Code',
    'auth.verificationCode': 'Verification Code',
    'auth.forgotPasswordTitle': 'Forgot Password',
    'auth.newPasswordTitle': 'New Password',
    'auth.resetPassword': 'Reset Password',
    'auth.confirmPassword': 'Confirm Password',
    'auth.forgotPasswordHint':
        'Please write your email to receive a confirmation code to set a new password.',
    'auth.newPasswordHint': 'Please write your new password.',
    'auth.resendCode': ' resend confirmation code.',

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
    'common.add': 'إضافة',
    'common.edit': 'تعديل',
    'common.confirm': 'تأكيد',
    'common.somethingWrong': 'حدث خطأ ما.',
    'common.genericError': 'تعذّر إتمام ذلك. يرجى المحاولة مرة أخرى.',

    // --- order / POS status labels (shared) ---
    'status.pending': 'قيد الانتظار',
    'status.confirmed': 'مؤكد',
    'status.processing': 'قيد التجهيز',
    'status.outForDelivery': 'خارج للتوصيل',
    'status.delivered': 'تم التوصيل',
    'status.cancelled': 'ملغى',
    'status.failed': 'فشل',
    'status.completed': 'مكتمل',
    'status.voided': 'ملغى',
    'status.running': 'جارية',
    'status.ended': 'منتهية',
    'status.claimed': 'تم الاستلام',
    'status.pickedUp': 'تم الالتقاط',

    // --- store orders ---
    'orders.title': 'الطلبات',
    'orders.loadFailed': 'تعذّر تحميل الطلبات.',
    'orders.none': 'لا توجد طلبات بعد.',
    'orders.updateFailed': 'تعذّر تحديث الطلب.',
    'orders.updatedTo': 'تم تحديث الطلب',
    'orders.order': 'طلب',
    'orders.mark': 'وضع كـ',
    'orders.itemsCount': 'عناصر',
    'orders.itemCount': 'عنصر',

    // --- store reports ---
    'reports.title': 'التقارير',
    'reports.loadFailed': 'تعذّر تحميل التقارير.',
    'reports.exportCsv': 'تصدير CSV',
    'reports.exportFailed': 'تعذّر تصدير الطلبات.',
    'reports.days7': '7 أيام',
    'reports.days30': '30 يومًا',
    'reports.days90': '90 يومًا',
    'reports.customRange': 'نطاق مخصص',
    'reports.revenue': 'الإيرادات',
    'reports.ordersKpi': 'الطلبات',
    'reports.customers': 'العملاء',
    'reports.discountsGiven': 'الخصومات الممنوحة',
    'reports.posRevenue': 'إيرادات نقطة البيع',
    'reports.posOrders': 'طلبات نقطة البيع',
    'reports.cashPoolAllTime': 'رصيد الصندوق (الإجمالي)',
    'reports.voidedThisRange': 'الملغاة (هذا النطاق)',
    'reports.inStoreSales': 'المبيعات داخل المتجر (نقطة البيع)',
    'reports.inStoreSalesSub': 'طلبات العملاء المسجّلة على شاشة إنشاء الطلب.',
    'reports.orderStatus': 'حالة الطلب',
    'reports.noOrdersRange': 'لا توجد طلبات في هذا النطاق.',
    'reports.topProducts': 'أفضل المنتجات',
    'reports.noSalesRange': 'لا توجد مبيعات في هذا النطاق.',
    'reports.sold': 'مباع',

    // --- store shifts ---
    'shifts.title': 'الورديات',
    'shifts.loadFailed': 'تعذّر تحميل الورديات.',
    'shifts.none': 'لا توجد ورديات بعد.',
    'shifts.runningStarted': 'جارية — بدأت',
    'shifts.duration': 'المدة',
    'shifts.completed': 'مكتملة',
    'shifts.cancelled': 'ملغاة',
    'shifts.net': 'صافي',
    'shifts.shift': 'وردية',
    'shifts.shiftOwner': 'صاحب الوردية',
    'shifts.status': 'الحالة',
    'shifts.totalOrders': 'إجمالي الطلبات',
    'shifts.completedLabel': 'المكتملة',
    'shifts.cancelledLabel': 'الملغاة',
    'shifts.gross': 'الإجمالي',
    'shifts.netLabel': 'الصافي',
    'shifts.noOrdersInShift': 'لا توجد طلبات في هذه الوردية.',
    'shifts.shiftDetails': 'تفاصيل الوردية',
    'shifts.ordersInShift': 'طلبات هذه الوردية',
    'shifts.receipt': 'إيصال',
    'shifts.total': 'الإجمالي',
    'shifts.subtotal': 'المجموع الفرعي',
    'shifts.discount': 'الخصم',
    'shifts.couldNotLoadShift': 'تعذّر تحميل هذه الوردية.',
    'shifts.couldNotLoadOrder': 'تعذّر تحميل الطلب.',

    // --- POS sales history ---
    'posHistory.title': 'مبيعات نقطة البيع',
    'posHistory.loadFailed': 'تعذّر تحميل مبيعات نقطة البيع.',
    'posHistory.none': 'لا توجد مبيعات نقطة بيع بعد.',
    'posHistory.cashPool': 'رصيد الصندوق',
    'posHistory.today': 'اليوم',
    'posHistory.all': 'الكل',
    'posHistory.completed': 'المكتملة',
    'posHistory.pending': 'قيد الانتظار',
    'posHistory.voided': 'الملغاة',
    'posHistory.receiptNo': 'إيصال رقم',
    'posHistory.void': 'إلغاء',
    'posHistory.voidQuestion': 'إلغاء الإيصال',
    'posHistory.voidBody':
        'هذا يلغي عملية البيع: تتم إعادة المخزون ويُخصم المبلغ من رصيد الصندوق.',

    // --- POS payment ---
    'posPay.title': 'الدفع',
    'posPay.amountDue': 'المبلغ المستحق',
    'posPay.paymentMethod': 'طريقة الدفع',
    'posPay.cash': 'نقدًا',
    'posPay.card': 'بطاقة',
    'posPay.instapay': 'محفظة InstaPay',
    'posPay.vodafone': 'محفظة فودافون',
    'posPay.charge': 'تحصيل',
    'posPay.charging': 'جارٍ التحصيل...',
    'posPay.paymentFailed': 'فشل الدفع. يرجى المحاولة مرة أخرى.',
    'posPay.sendToWallet': 'أرسل إلى رقم المحفظة هذا',

    // --- deliveries ---
    'deliveries.title': 'التوصيلات',
    'deliveries.loadFailed': 'تعذّر تحميل التوصيلات.',
    'deliveries.none': 'لا توجد توصيلات بعد.',
    'deliveries.assign': 'تعيين',
    'deliveries.unassigned': 'غير معيّن',

    // --- locations ---
    'locations.title': 'الفروع',
    'locations.loadFailed': 'تعذّر تحميل الفروع.',
    'locations.none': 'لا توجد فروع بعد. اضغط + لإضافة فرع.',
    'locations.newLocation': 'فرع جديد',
    'locations.editLocation': 'تعديل الفرع',
    'locations.name': 'الاسم',
    'locations.address': 'العنوان',
    'locations.city': 'المدينة',
    'locations.phone': 'الهاتف',
    'locations.created': 'تمت إضافة الفرع',
    'locations.deleted': 'تم حذف الفرع',
    'locations.deleteQuestion': 'حذف الفرع؟',

    // --- discounts ---
    'discounts.title': 'الخصومات',
    'discounts.loadFailed': 'تعذّر تحميل الخصومات.',
    'discounts.none': 'لا توجد خصومات بعد. اضغط + لإضافة خصم.',
    'discounts.newDiscount': 'خصم جديد',
    'discounts.code': 'الرمز',
    'discounts.percentOff': '% خصم',
    'discounts.created': 'تم إنشاء الخصم',
    'discounts.deleted': 'تم حذف الخصم',
    'discounts.deleteQuestion': 'حذف الخصم؟',
    'discounts.active': 'مفعّل',
    'discounts.inactive': 'غير مفعّل',

    // --- subscription ---
    'subscription.title': 'الاشتراك',
    'subscription.loadFailed': 'تعذّر تحميل الاشتراك.',
    'subscription.currentPlan': 'الباقة الحالية',
    'subscription.free': 'مجانية',
    'subscription.paid': 'مدفوعة',
    'subscription.upgrade': 'ترقية',
    'subscription.manage': 'إدارة',

    // --- campaigns ---
    'campaigns.title': 'الحملات',
    'campaigns.loadFailed': 'تعذّر تحميل الحملات.',
    'campaigns.none': 'لا توجد حملات بعد.',
    'campaigns.newCampaign': 'حملة جديدة',
    'campaigns.created': 'تم إنشاء الحملة',

    // --- assistant ---
    'assistant.title': 'المساعد',
    'assistant.newConversation': 'بدء محادثة جديدة',
    'assistant.askAboutStore': 'اسأل عن متجرك...',
    'assistant.emptyHint':
        'اسأل عن مبيعاتك أو مخزونك أو مورديك.\nكل رقم يأتي مباشرة من تقاريرك.',
    'assistant.loadFailed': 'تعذّر بدء المساعد.',
    'assistant.tryAgain': 'حاول مرة أخرى',
    'assistant.suggestWeek': 'كيف كان أداؤنا هذا الأسبوع؟',
    'assistant.suggestLow': 'ما الذي أوشك على النفاد؟',
    'assistant.suggestOwe': 'كم ندين للموردين؟',

    // --- inventory ---
    'inventory.title': 'المخزون',
    'inventory.loadFailed': 'تعذّر تحميل المخزون.',
    'inventory.none': 'لا توجد بيانات مخزون بعد.',
    'inventory.lowStock': 'مخزون منخفض',
    'inventory.inStock': 'متوفر',
    'inventory.adjust': 'تعديل',

    // --- suppliers ---
    'suppliers.title': 'الموردون',
    'suppliers.loadFailed': 'تعذّر تحميل الموردين.',
    'suppliers.none': 'لا يوجد موردون بعد. اضغط + لإضافة مورد.',
    'suppliers.newSupplier': 'مورد جديد',
    'suppliers.name': 'الاسم',
    'suppliers.contactPerson': 'الشخص المسؤول',
    'suppliers.phone': 'الهاتف',
    'suppliers.email': 'البريد الإلكتروني',
    'suppliers.created': 'تم إنشاء المورد',
    'suppliers.deactivated': 'تم إلغاء تفعيل المورد',
    'suppliers.report': 'تقرير الموردين',

    // --- purchase orders ---
    'purchaseOrders.title': 'أوامر الشراء',
    'purchaseOrders.loadFailed': 'تعذّر تحميل أوامر الشراء.',
    'purchaseOrders.none': 'لا توجد أوامر شراء بعد.',
    'purchaseOrders.newPo': 'أمر شراء جديد',
    'purchaseOrders.created': 'تم إنشاء أمر الشراء',
    'purchaseOrders.sent': 'مُرسل',
    'purchaseOrders.received': 'مُستلم',

    // --- staff ---
    'staff.title': 'الموظفون والصلاحيات',
    'staff.loadFailed': 'تعذّر تحميل الموظفين.',
    'staff.none': 'لا يوجد موظفون بعد. ادعُ شخصًا للمساعدة في إدارة المتجر.',
    'staff.invite': 'دعوة',
    'staff.role': 'الدور',
    'staff.removed': 'تمت إزالة الموظف',

    // --- store profile ---
    'storeProfile.title': 'ملف المتجر',
    'storeProfile.loadFailed': 'تعذّر تحميل ملف المتجر.',
    'storeProfile.storeName': 'اسم المتجر',
    'storeProfile.description': 'الوصف',
    'storeProfile.phone': 'الهاتف',
    'storeProfile.whatsapp': 'رقم واتساب',
    'storeProfile.email': 'البريد الإلكتروني',
    'storeProfile.saved': 'تم حفظ ملف المتجر',
    'storeProfile.saveFailed': 'تعذّر حفظ ملف المتجر.',

    // --- store placeholder (coming soon) ---
    'placeholder.comingSoon': 'قريبًا',

    // --- bulk import result ---
    'import.title': 'نتائج الاستيراد',
    'import.someRowsFailed': 'تعذّر استيراد بعض الصفوف',
    'import.rowLabel': 'الصف',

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
    'auth.creatingStore': 'جارٍ إنشاء المتجر...',
    'auth.createStoreAccount': 'إنشاء حساب متجر',
    'auth.registerYourStore': 'سجّل متجرك',
    'auth.storeName': 'اسم المتجر',
    'auth.ownerName': 'اسم المالك',
    'auth.enterStoreName': 'أدخل اسم متجرك',
    'auth.enterOwnerName': 'أدخل اسم المالك',
    'auth.alreadyHaveStoreAccount': 'لديك حساب متجر بالفعل؟',
    'auth.signInShort': 'تسجيل الدخول',
    'auth.registerAsProvider': 'سجّل كمزوّد خدمة',
    'auth.acceptTermsToContinue': 'يرجى الموافقة على الشروط والأحكام للمتابعة.',
    'auth.couldNotCreateAccount': 'تعذّر إنشاء حسابك.',
    'auth.couldNotCreateStore': 'تعذّر إنشاء حساب المتجر.',
    'auth.couldNotSignIn': 'تعذّر تسجيل الدخول.',
    'auth.enterDataToContinue': 'يرجى إدخال بياناتك للمتابعة',
    'auth.confirmEmail': 'تأكيد البريد الإلكتروني',
    'auth.confirmCode': 'تأكيد الرمز',
    'auth.verificationCode': 'رمز التحقق',
    'auth.forgotPasswordTitle': 'نسيت كلمة المرور',
    'auth.newPasswordTitle': 'كلمة مرور جديدة',
    'auth.resetPassword': 'إعادة تعيين كلمة المرور',
    'auth.confirmPassword': 'تأكيد كلمة المرور',
    'auth.forgotPasswordHint':
        'يرجى كتابة بريدك الإلكتروني لتلقّي رمز تأكيد لتعيين كلمة مرور جديدة.',
    'auth.newPasswordHint': 'يرجى كتابة كلمة المرور الجديدة.',
    'auth.resendCode': ' إعادة إرسال رمز التأكيد.',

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
