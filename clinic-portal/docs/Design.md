clinic-portal/
│
├── src/
│   │
│   ├── __init__.py
│   ├── app.py                         ✅ [شخص 2] إنشاء وتشغيل Flask app
│   ├── config.py                      ✅ [شخص 2] إعدادات التطبيق والداتابيز
│   ├── extensions.py                  ✅ [شخص 2] DB, Login Manager, CSRF
│   ├── exceptions.py                  ✅ [شخص 2] الأخطاء المشتركة
│   │
│   ├── models/
│   │   ├── __init__.py
│   │   │
│   │   ├── entities/                  # SQLAlchemy Models
│   │   │   ├── __init__.py
│   │   │   ├── user.py                ✅ [شخص 2] المستخدمون والدكاترة والتخصصات
│   │   │   ├── appointment.py         ✅ [شخص 3] المواعيد وساعات العمل والإشعارات
│   │   │   ├── clinical.py            ✅ [شخص 4] التقارير وطلبات المتابعة
│   │   │   ├── pharmacy.py            ✅ [شخص 4] الأدوية والروشتات
│   │   │   └── support.py             ⏳ [شخص 4 لاحقاً] التحاليل والأجهزة
│   │   │
│   │   └── repositories/              # استعلامات وحفظ البيانات
│   │       ├── __init__.py
│   │       ├── base.py                ✅ [شخص 2] الأساس المشترك للـ repositories
│   │       ├── user_repository.py     ✅ [شخص 2] استعلامات المستخدمين والدكاترة
│   │       ├── appointment_repository.py
│   │       │                          ✅ [شخص 3] استعلامات المواعيد
│   │       ├── clinical_repository.py
│   │       │                          ✅ [شخص 4] التقارير والمتابعة والتاريخ
│   │       ├── medicine_repository.py ✅ [شخص 4] الأدوية والمخزون
│   │       ├── prescription_repository.py
│   │       │                          ✅ [شخص 4] الروشتات وسطورها
│   │       ├── lab_repository.py      ⏳ [شخص 4 لاحقاً] التحاليل والنتائج
│   │       └── equipment_repository.py ⏳ [شخص 4 لاحقاً] الأجهزة
│   │
│   ├── services/                      # قواعد العمل Business Logic
│   │   ├── __init__.py
│   │   ├── auth_service.py            ✅ [شخص 2] التسجيل والدخول
│   │   ├── access_guard.py            ✅ [شخص 2] صلاحيات الأدوار والتاريخ المرضي
│   │   ├── user_service.py            ✅ [شخص 2] إدارة الحسابات وبروفايل الدكتور
│   │   ├── scheduling_service.py      ✅ [شخص 3] الحجز والجدولة والتعارض
│   │   ├── clinical_service.py        ✅ [شخص 4] التقارير والمتابعة والتاريخ
│   │   ├── dispensing_service.py      ✅ [شخص 4] الروشتات والصرف والمخزون
│   │   ├── lab_service.py             ⏳ [شخص 4 لاحقاً] التحاليل
│   │   └── equipment_service.py       ⏳ [شخص 4 لاحقاً] الأجهزة
│   │
│   ├── controllers/                   # Flask Blueprints: HTTP فقط
│   │   ├── __init__.py
│   │   ├── auth_controller.py         ✅ [شخص 2] الدخول والتسجيل والخروج
│   │   ├── profile_controller.py      ✅ [شخص 2] بروفايل الدكتور
│   │   ├── appointment_controller.py  ✅ [شخص 3] الحجز والمواعيد والجدولة
│   │   ├── clinical_controller.py     ✅ [شخص 4] الكشف والتقرير والتاريخ
│   │   ├── pharmacy_controller.py     ✅ [شخص 4] الروشتات وطابور الصيدلية
│   │   ├── admin_controller.py        ✅ [شخص 2] إدارة المستخدمين
│   │   ├── lab_controller.py          ⏳ [شخص 4 لاحقاً] التحاليل
│   │   └── equipment_controller.py    ⏳ [شخص 4 لاحقاً] الأجهزة
│   │
│   ├── forms/                         # WTForms + CSRF
│   │   ├── __init__.py
│   │   ├── auth_forms.py              ✅ [شخص 2] Login / Register
│   │   ├── profile_forms.py           ✅ [شخص 2] بروفايل الدكتور
│   │   ├── appointment_forms.py       ✅ [شخص 3] طلب الحجز والجدولة
│   │   ├── clinical_forms.py          ✅ [شخص 4] التقرير والمتابعة
│   │   ├── pharmacy_forms.py          ✅ [شخص 4] الروشتة والصرف
│   │   ├── admin_forms.py             ✅ [شخص 2] إدارة المستخدمين
│   │   ├── lab_forms.py               ⏳ [شخص 4 لاحقاً] التحاليل
│   │   └── equipment_forms.py         ⏳ [شخص 4 لاحقاً] الأجهزة
│   │
│   ├── templates/                     # كل الواجهات: [شخص 1]
│   │   ├── base.html                  ✅ Layout والهيدر والقائمة
│   │   ├── components/
│   │   │   ├── _table.html            ✅ مكون جدول مشترك
│   │   │   ├── _badge.html            ✅ مكون عرض الحالة
│   │   │   └── _form.html             ✅ مكون الحقول والأخطاء
│   │   │
│   │   ├── auth/
│   │   │   ├── login.html             ✅ تسجيل الدخول
│   │   │   └── register.html          ✅ تسجيل مريض
│   │   │
│   │   ├── patient/
│   │   │   ├── doctor_list.html       ✅ التخصصات والدكاترة وطلب الحجز
│   │   │   ├── appointments.html      ✅ مواعيد المريض
│   │   │   └── my_records.html        ⏳ تقارير وروشتات ونتائج المريض
│   │   │
│   │   ├── admin/
│   │   │   ├── calendar.html          ✅ طلبات الحجز والجدولة والمتابعة
│   │   │   ├── user_form.html         ✅ إضافة وتعديل حساب
│   │   │   └── users.html             ✅ إدارة الحسابات
│   │   │
│   │   ├── doctor/
│   │   │   ├── appointments.html      ✅ مواعيد الدكتور
│   │   │   ├── patient_history.html   ✅ التاريخ المرضي
│   │   │   ├── report_form.html       ✅ تقرير الزيارة والمتابعة
│   │   │   ├── prescription_form.html ✅ إنشاء الروشتة
│   │   │   ├── profile.html           ✅ تعديل بيانات الدكتور
│   │   │   ├── lab_request.html       ⏳ طلب تحليل
│   │   │   └── equipment_request.html ⏳ طلب جهاز
│   │   │
│   │   ├── pharmacy/
│   │   │   ├── pharmacy_queue.html    ✅ الروشتات والصرف
│   │   │   └── inventory.html         ⏳ إدارة مخزون الأدوية
│   │   │
│   │   ├── lab/
│   │   │   └── lab_queue.html         ⏳ طلبات ونتائج التحاليل
│   │   │
│   │   ├── equipment/
│   │   │   └── equipment_list.html    ⏳ طلبات الأجهزة
│   │   │
│   │   └── errors/
│   │       ├── 403.html               ✅ غير مصرح
│   │       ├── 404.html               ✅ غير موجود
│   │       └── 500.html               ✅ خطأ في السيرفر
│   │
│   └── static/                        # [شخص 1]
│       ├── css/
│       │   └── style.css              ✅ التنسيقات المشتركة
│       └── js/
│           └── main.js                ✅ إضافة أدوية وفلترة بسيطة
│
├── migrations/                        ✅ [شخص 2]
│   ├── versions/                      # Alembic migrations
│   └── ...                            # ملفات Alembic المُنشأة عند الإعداد
│
├── tests/
│   ├── conftest.py                    ✅ [شخص 2] تطبيق وداتابيز تجريبية
│   │
│   ├── test_services/
│   │   ├── test_auth_service.py       ✅ [شخص 2]
│   │   ├── test_user_service.py       ✅ [شخص 2] إدارة الحسابات
│   │   ├── test_access_guard.py       ✅ [شخص 2]
│   │   ├── test_scheduling_service.py ✅ [شخص 3]
│   │   ├── test_clinical_service.py   ✅ [شخص 4]
│   │   ├── test_dispensing_service.py ✅ [شخص 4]
│   │   ├── test_lab_service.py        ⏳ [شخص 4 لاحقاً]
│   │   └── test_equipment_service.py  ⏳ [شخص 4 لاحقاً]
│   │
│   └── test_controllers/
│       ├── test_auth_routes.py        ✅ [شخص 2]
│       ├── test_admin_routes.py       ✅ [شخص 2]
│       ├── test_profile_routes.py     ✅ [شخص 2]
│       ├── test_appointment_routes.py ✅ [شخص 3]
│       ├── test_clinical_routes.py    ✅ [شخص 4]
│       └── test_pharmacy_routes.py    ✅ [شخص 4]
│
├── docs/
│   ├── SRS_Phase2.pdf                 ✅ نسخة Phase 2 الأصلية
│   ├── SDD_Phase3.pdf                 ✅ نسخة Phase 3 الأصلية
│   ├── implementation_scope.md        ✅ [شخص 2] المنفذ والمؤجل
│   ├── integration_contract.md        ✅ [شخص 2 يجمعه] Routes وTemplate data
│   ├── test_evidence.md               ✅ 🤝 نتائج الاختبارات والديمو
│   ├── design_changes.md              ✅ 🤝 أي تصحيحات معتمدة في التصميم
│   └── diagrams/
│       ├── source/                    # PlantUML إن كانت الملفات متاحة
│       └── images/                    # صور الدياجرامز
│
├── deployment/
│   ├── requirements.txt               ✅ [شخص 2] المكتبات
│   ├── .env.example                   ✅ [شخص 2] إعدادات بدون أسرار حقيقية
│   ├── seed.py                        ✅ [شخص 2] بيانات تجريبية
│   └── run_instructions.md            ✅ [شخص 2] خطوات التشغيل
│
├── uploads/                           ✅/⏳ مرفقات الحجز حسب نطاق المرحلة
│   └── .gitkeep                       # لا نرفع ملفات المرضى على Git
│
├── .gitignore                         ✅ [شخص 2]
└── README.md                          ✅ [شخص 2 يجمع مساهمات الجميع]