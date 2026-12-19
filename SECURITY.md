# الأمان — حرارة (Harara)

## حدود مهمة يجب معرفتها
لا يوجد برنامج يضمن الحماية من **جميع** الفيروسات والهجمات الإلكترونية، ولا يستطيع أي مطور أن يعد بذلك. ما يلي هو ما طبقناه فعلاً لتقليل المخاطر، وهو قابل للتحقق من الشيفرة.

## إجراءات مطبقة
1. **لا اتصال شبكي لإرسال البيانات.** الشيفرة لا تحتوي على أي طلب HTTP أو اتصال مقابس (sockets) لإرسال بياناتك. فلا يوجد مسار تسريب من التطبيق نفسه.
2. **لا تنفيذ لشيفرة خارجية.** التطبيق لا يحمّل ملفات برمجية من الإنترنت، ولا يستخدم `eval` أو `exec`.
3. **أوامر النظام ثابتة.** استدعاءات `subprocess` تستخدم قيمًا ثابتة في الشيفرة فقط (مثل `taskmgr` وروابط `ms-settings:`)، ولا تقبل أي مدخلات من المستخدم.
4. **تشفير النسخ الاحتياطية.** AES-256-GCM مع مفتاح مشتق عبر scrypt، وأي تعديل على الملف المشفر يُكتشف ويُرفض.
5. **لا أسرار مكتوبة في الشيفرة.** فُحص المستودع بحثًا عن مفاتيح أو كلمات مرور مكتوبة، ولم يُعثر على شيء.
6. **اختبارات آلية.** يعمل 100 اختبار تلقائيًا في GitHub Actions قبل كل بناء.
7. **بناء من مصدر معروف.** ملفات APK وWindows تُبنى من GitHub Actions من نفس الشيفرة المنشورة.

## تحذيرات للمستخدم
- حمّل التطبيق **من مصدره الرسمي فقط** (صفحة الإصدارات في مستودع المشروع). لا تحمّله من روابط مجهولة أو من أطراف تطلب منك دفع مال.
- على أندرويد، التثبيت من خارج متجر Google Play يحتاج إذنًا يدويًا؛ فعّله فقط للتطبيق الذي تثق به.
- على آيفون، التثبيت عبر Sideloadly بحساب Apple مجاني يحتاج إعادة توقيع كل 7 أيام، وهو أمر متوقع وليس خللاً.
- على ويندوز، استخرج الملف المضغوط **كاملاً** قبل التشغيل، ولا تشغّل ملف exe وحده.
- احمِ النسخ الاحتياطية المشفرة بكلمة سر قوية، واحتفظ بالملف في مكان تتحكم فيه.
- حدّث نظام تشغيل جهازك وحدّث التطبيق عند صدور إصدار جديد.

## الإبلاغ عن ثغرة
إذا وجدت ثغرة أمنية، **لا تفتح Issue عامًا**. أرسل وصفًا للمشكلة وخطوات إعادة إنتاجها بطريقة خاصة عبر GitHub Security Advisories في تبويب Security من المستودع. سأرد عليك وأصلح الثغرة قبل النشر.

## الإصدارات المدعومة
الإصدار الأحدث فقط (حاليًا 0.6.0).

---

# Security — Harara

No software can guarantee protection against all viruses and attacks. The measures above reduce risk and can be checked in the source: the app makes no network calls that send data, loads no remote code, passes fixed values to system commands, encrypts backups with AES-256-GCM, contains no hardcoded secrets, and runs its test suite in CI before each build. Download the app only from the official releases page. Report vulnerabilities privately through GitHub Security Advisories, not public issues. Only the latest version (0.6.0) is supported.
