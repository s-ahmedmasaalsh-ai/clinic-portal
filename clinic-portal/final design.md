clinic-portal/
│
├── src/
│   │
│   ├── __init__.py
│   │   └── [ش2 | P4] Application factory وربط إعدادات التطبيق
│   │
│   ├── app.py
│   │   └── [ش2 | P4] نقطة تشغيل Flask وتسجيل الـ blueprints
│   │
│   ├── config.py
│   │   └── [ش2 | P4] إعدادات الداتابيز والجلسات وبيئة الاختبار
│   │
│   ├── extensions.py
│   │   └── [ش2 | P4] SQLAlchemy وFlask-Login وCSRF
│   │
│   ├── exceptions.py
│   │   └── [ش2 | P4] أخطاء مشتركة: AccessDenied, Conflict, ValidationError
│   │
│   ├── models/
│   │   ├── __init__.py
│   │   │
│   │   ├── entities/                       # Model: الجداول والـ entities
│   │   │   ├── __init__.py
│   │   │   ├── user.py                     [ش2 | P4]
│   │   │   │   └── User, Doctor, Specialty, AuditLog
│   │   │   ├── appointment.py              [ش3 | P4]
│   │   │   │   └── Appointment, WorkingHours, Notification
│   │   │   ├── clinical.py                 [ش4 | P4]
│   │   │   │   └── VisitReport, FollowUpRequest
│   │   │   ├── pharmacy.py                 [ش4 | P4]
│   │   │   │   └── Medicine, Prescription, PrescriptionItem
│   │   │   └── support.py                  [ش1/ش4 | P5]
│   │   │       └── LabRequest, LabResult, EquipmentRequest
│   │   │
│   │   └── repositories/                   # استعلامات وحفظ البيانات
│   │       ├── __init__.py
│   │       ├── base.py                     [ش2 | P4] العمليات الأساسية المشتركة
│   │       ├── user_repository.py          [ش2 | P4] حسابات المستخدمين
│   │       ├── appointment_repository.py   [ش3 | P4] المواعيد والتعارض
│   │       ├── clinical_repository.py      [ش4 | P4] التقارير والتاريخ والمتابعة
│   │       ├── medicine_repository.py      [ش4 | P4] الأدوية والمخزون
│   │       ├── prescription_repository.py  [ش4 | P4] الروشتات وسطورها
│   │       ├── lab_repository.py           [ش1/ش4 | P5] التحاليل والنتائج
│   │       └── equipment_repository.py     [ش1/ش4 | P5] طلبات الأجهزة
│   │
│   ├── services/                           # قواعد العمل داخل Model
│   │   ├── __init__.py
│   │   ├── auth_service.py                 [ش2 | P4] التسجيل والدخول
│   │   ├── access_guard.py                 [ش2 | P4] الأدوار وصلاحية تاريخ المريض
│   │   ├── scheduling_service.py           [ش3 | P4] الطلبات والجدولة والتعارض
│   │   ├── clinical_service.py             [ش4 | P4] التقرير والمتابعة والتاريخ
│   │   ├── dispensing_service.py           [ش4 | P4] الروشتات والصرف
│   │   ├── lab_service.py                  [ش1/ش4 | P5] التحاليل والنتائج
│   │   └── equipment_service.py            [ش1/ش4 | P5] طلبات الأجهزة
│   │
│   ├── controllers/                        # Controllers: Flask blueprints
│   │   ├── __init__.py
│   │   ├── auth_controller.py             [ش2 | P4] تسجيل ودخول وخروج
│   │   ├── appointment_controller.py      [ش3 | P4] الحجز والجدولة
│   │   ├── clinical_controller.py          [ش4 | P4] الكشف والتقرير والتاريخ
│   │   ├── pharmacy_controller.py          [ش4 | P4] إصدار وصرف الروشتات
│   │   ├── admin_controller.py             [ش2 | P5] إدارة حسابات المستخدمين
│   │   ├── lab_controller.py               [ش1/ش4 | P5] التحاليل
│   │   └── equipment_controller.py         [ش1/ش4 | P5] الأجهزة
│   │
│   ├── forms/                              # WTForms وCSRF
│   │   ├── __init__.py
│   │   ├── auth_forms.py                   [ش2 | P4]
│   │   ├── appointment_forms.py            [ش3 | P4]
│   │   ├── clinical_forms.py               [ش4 | P4]
│   │   ├── pharmacy_forms.py               [ش4 | P4]
│   │   ├── admin_forms.py                  [ش2 | P5]
│   │   ├── lab_forms.py                    [ش1/ش4 | P5]
│   │   └── equipment_forms.py              [ش1/ش4 | P5]
│   │
│   ├── templates/                          # View: Jinja2
│   │   ├── base.html                       [ش2 | P4] Layout مشترك وقائمة ورسائل
│   │   │
│   │   ├── components/
│   │   │   ├── _form.html                  [ش2 | P4] الحقول والأخطاء المشتركة
│   │   │   ├── _table.html                 [ش3 | P4] جدول مشترك
│   │   │   └── _badge.html                 [ش4 | P4] حالة ولون ونص
│   │   │
│   │   ├── auth/
│   │   │   ├── login.html                  [ش2 | P4] شاشة الدخول
│   │   │   └── register.html               [ش2 | P4] تسجيل المريض
│   │   │
│   │   ├── patient/
│   │   │   ├── doctor_list.html            [ش3 | P4] التخصصات وطلب الحجز
│   │   │   ├── appointments.html           [ش3 | P4] مواعيد المريض
│   │   │   └── my_records.html             [ش2 | P5] سجل المريض الخاص
│   │   │
│   │   ├── admin/
│   │   │   ├── calendar.html               [ش3 | P4] الطلبات والجدولة
│   │   │   └── users.html                  [ش2 | P5] إدارة المستخدمين
│   │   │
│   │   ├── doctor/
│   │   │   ├── appointments.html           [ش3 | P4] مواعيد الدكتور
│   │   │   ├── patient_history.html        [ش4 | P4] التاريخ المرضي
│   │   │   ├── report_form.html            [ش4 | P4] التقرير والمتابعة
│   │   │   ├── prescription_form.html      [ش4 | P4] إصدار الروشتة
│   │   │   ├── profile.html                [ش2 | P5] بيانات الدكتور وتخصصه
│   │   │   ├── lab_request.html            [ش1/ش4 | P5] طلب تحليل
│   │   │   └── equipment_request.html      [ش1/ش4 | P5] طلب جهاز
│   │   │
│   │   ├── pharmacy/
│   │   │   ├── pharmacy_queue.html         [ش4 | P4] طابور الروشتات والصرف
│   │   │   └── inventory.html              [ش4 | P5] إدارة المخزون
│   │   │
│   │   ├── lab/
│   │   │   ├── lab_queue.html              [ش1/ش4 | P5] قائمة طلبات التحاليل
│   │   │   └── result_form.html            [ش1/ش4 | P5] إدخال النتيجة
│   │   │
│   │   ├── equipment/
│   │   │   └── equipment_list.html         [ش1/ش4 | P5] قائمة الأجهزة المطلوبة
│   │   │
│   │   └── errors/
│   │       ├── 403.html                    [ش2 | P4] غير مصرح
│   │       ├── 404.html                    [ش2 | P4] غير موجود
│   │       └── 500.html                    [ش2 | P4] خطأ عام
│   │
│   └── static/
│       ├── css/
│       │   ├── base.css                    [ش2 | P4] الألوان والـ layout المشترك
│       │   ├── appointments.css            [ش3 | P4] صفحات المواعيد
│       │   ├── clinical.css                [ش4 | P4] الكشف والصيدلية
│       │   └── support.css                 [ش1/ش4 | P5] المعمل والأجهزة
│       └── js/
│           ├── appointments.js             [ش3 | P4] اختيار الموعد والفلترة
│           ├── pharmacy.js                 [ش4 | P4] إضافة سطور الروشتة
│           └── support.js                  [ش1/ش4 | P5] تفاعلات الدعم إن احتاجت
│
├── migrations/
│   ├── versions/                           [ش2 | P4 ثم P5] ملفات Alembic
│   └── ...                                 [ش2] إعدادات migrations
│
├── tests/
│   ├── conftest.py                         [ش2 | P4] إعداد التطبيق وfixtures
│   ├── fixtures/                           [🤝 | P4/P5] بيانات وهمية للاختبارات
│   │
│   ├── test_services/
│   │   ├── test_auth_service.py            [ش2 | P4]
│   │   ├── test_access_guard.py            [ش2 | P4]
│   │   ├── test_scheduling_service.py      [ش3 | P4]
│   │   ├── test_clinical_service.py        [ش4 | P4]
│   │   ├── test_dispensing_service.py      [ش4 | P4]
│   │   ├── test_lab_service.py             [ش1/ش4 | P5]
│   │   └── test_equipment_service.py       [ش1/ش4 | P5]
│   │
│   ├── test_controllers/
│   │   ├── test_auth_routes.py             [ش2 | P4]
│   │   ├── test_appointment_routes.py      [ش3 | P4]
│   │   ├── test_clinical_routes.py         [ش4 | P4]
│   │   ├── test_pharmacy_routes.py         [ش4 | P4]
│   │   ├── test_lab_routes.py              [ش1/ش4 | P5]
│   │   └── test_equipment_routes.py        [ش1/ش4 | P5]
│   │
│   └── manual/
│       └── test_results.md                 [🤝 | P4/P5] نتائج الاختبار اليدوي
│
├── docs/
│   ├── SRS_Phase2.pdf                      [🤝] ملف المتطلبات الأصلي
│   ├── SDD_Phase3.pdf                      [🤝] ملف التصميم الأصلي
│   ├── phase4_traceability.pdf              [ش2 يجمع | P4] تقرير المكتمل والمؤجل
│   ├── design_changes.md                   [ش2 يجمع | P4/P5] تصحيحات التصميم
│   ├── integration_contract.md             [ش3 يجمع | P4] الـ routes والـ data
│   ├── FinalReport.pdf                     [ش1 يجمع | P5] التقرير النهائي
│   ├── test_evidence/                      [🤝 | P4/P5] نتائج حقيقية للاختبارات
│   └── diagrams/                           [🤝] مصادر وصور الدياجرامز المتاحة
│
├── deployment/
│   ├── requirements.txt                    [ش2 | P4] المكتبات
│   ├── .env.example                        [ش2 | P4] إعدادات بلا أسرار
│   ├── seed.py                             [ش2 يجمع | P4/P5] بيانات وهمية
│   └── run_instructions.md                 [ش2 | P4/P5] خطوات التشغيل
│
├── .github/
│   └── workflows/
│       └── ci.yml                          [ش1 أو ش2 | P5] Tests + Docker build
│
├── uploads/
│   └── .gitkeep                            [ش3 | حسب النطاق] مرفقات محمية
│
├── Dockerfile                              [ش1 أو ش2 | P5] صورة تشغيل التطبيق
├── .dockerignore                           [ش1 أو ش2 | P5]
├── .gitignore                              [ش2 | P4]
└── README.md                               [ش2 يجمع | P4/P5] تشغيل وروابط الوثائق
