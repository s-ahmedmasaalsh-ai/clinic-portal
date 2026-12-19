# Clinic Portal — دليل Phase 5 للمشروع النهائي

## مشروع Doctor Appointment & Patient Portal

**اللغة:** العربية، مع إبقاء أسماء الملفات والـ routes والمعرفات كما هي في الكود.

**المرحلة:** Phase 5 — التكامل والاختبار والتوثيق وعرض المشروع النهائي.

**تاريخ المراجعة:** 2026-12-17.

**النطاق الرسمي:** FR1–FR20 وNFR1–NFR5.

**Bonus:** BR-01–BR-05، وهي إضافات اختيارية خارج الـ official SRS.

> **ملاحظة للعرض:** هذا الدليل يصف الشجرة الحالية، ولا يغيّر ملفات SRS/SDD الأصلية. لا يُحسب Bonus ضمن FR15–FR20 أو FR22. اقتراح الحساسية FR23 غير معتمد وغير مُنفذ. نتائج الاختبار الموضحة هي نتائج SQLite المحلية، وليست ادعاءً بأن كل شيء «100%».

---

## المحتويات

1. مقدمة المشروع وأدواره.
2. إنجازات Phase 5 ومطابقة FR1–FR20.
3. شرح Person 3: المواعيد والمرفقات والمتابعة.
4. شرح Bonus BR-01–BR-05.
5. معمارية MVC وقاعدة البيانات والهجرات.
6. المتطلبات غير الوظيفية NFR1–NFR5.
7. أدلة الاختبار والنتائج المقاسة.
8. سيناريو Demo كامل.
9. أسئلة متوقعة من الـ TA وأجوبتها.
10. هيكل عرض المشروع النهائي وقائمة التسليم.

---

## 1. مقدمة المشروع وأدواره

Clinic Portal هو نظام ويب لإدارة مواعيد العيادة والملفات الطبية المرتبطة بها. يربط النظام بين المريض والطبيب والإدارة والصيدلية والتحاليل والأجهزة في تدفق واحد يمكن مراجعته من طلب الموعد حتى تسجيل النتائج.

### الأدوار الرئيسية

| الدور | المهمة الأساسية |
|---|---|
| Patient | التسجيل، اختيار التخصص والطبيب، طلب موعد، متابعة المواعيد، والاطلاع على السجل الطبي. |
| Doctor | إدارة الملف المهني، عرض المواعيد، كتابة التقرير، طلب المتابعة والتحاليل والأجهزة، وإصدار الوصفة. |
| Admin | إدارة الحسابات، جدولة الطلبات، إلغاء أو إعادة جدولة المواعيد، ومراجعة سجل التدقيق. |
| Pharmacist | معالجة الوصفات وإدارة مخزون الأدوية. |
| Lab Technician | معالجة طلبات التحاليل وإدخال النتائج. |
| Equipment Manager | معالجة طلبات الأجهزة وإدارة الصيانة والمعايرة. |

### تدفق المشروع باختصار

```text
Patient request
  → Admin scheduling
  → Doctor consultation/report
  → Prescription / Lab / Equipment workflows
  → Pharmacist / Lab Technician / Equipment Manager processing
  → Patient records and notifications
```

### المصادر الرسمية

- [Phase 2 SRS](phases/Phase-2%20SRS.pdf)
- [Phase 3 SDD](phases/phase%203.pdf)
- [مطابقة المتطلبات الحالية](SRS.md)
- [معمارية MVC](Design.md)

> تبقى الـ PDFs هي المرجع الرسمي للنطاق. الجداول التالية هي مطابقة تنفيذية للشجرة الحالية، وليست تعديلاً للمتطلبات الأصلية.

### اقتراح FR23 — الحساسية (غير معتمد)

كان الاقتراح يمنح المريض النشط إدارة سجل الحساسية الخاص به فقط، مع قراءة الطبيب المرتبط بموعد للمريض باستخدام صلاحية التاريخ المرضي، ورفض بقية المستخدمين. كان من المطلوب التحقق من الملكية والقيم على الخادم واستخدام CSRF والاختبارات. قبل أي تنفيذ مستقبل يحتاج الفريق إلى اعتماد الحقول ودلالة التاريخ والحذف ومصدر البيانات، ولا تُعرض الحساسية المبلغة كتشخيص مؤكد. لم يُعتمد هذا التعديل ولم تُنفذ جداول أو مسارات له؛ لذلك لا يُحسب ضمن FR1–FR20.

---

## 2. إنجازات Phase 5 ومطابقة FR1–FR20

Phase 5 جمعت وحدات الفريق في تطبيق واحد، وأضافت الفجوات المتبقية، ثم اختبرت التدفقات والصلاحيات والهجرات قبل العرض. تشمل الإضافات الرئيسية:

- إدارة حسابات الأطباء والمرضى والموظفين وتعديل ملف الدكتور (FR2/FR3).
- إلغاء المواعيد وإعادة جدولتها بواسطة الإدارة (FR8).
- مرفقات خاصة لطلبات المواعيد مع فحص الصلاحية عند التنزيل.
- ربط نتائج التحاليل المنشورة بتاريخ الطبيب وسجل المريض (FR11/FR20).
- إضافات Bonus المنفصلة عن النطاق الرسمي.

### مطابقة FR1–FR20

| ID | المتطلب | التنفيذ الرئيسي | أمثلة الاختبارات |
|---|---|---|---|
| FR1 | التسجيل وتسجيل الدخول حسب الدور | `AuthService`، تسجيل المريض فقط، `bcrypt`، وقفل الحساب بعد المحاولات الفاشلة | `tests/test_services/test_auth_service.py`, `tests/test_controllers/test_auth_routes.py` |
| FR2 | إدارة حسابات الأطباء والمرضى والموظفين | `UserService` و`admin_controller.py` مع الإضافة والعرض والتعديل والحذف أو إلغاء التفعيل الآمن | `tests/test_services/test_user_service.py`, `tests/test_controllers/test_admin_and_profile_routes.py` |
| FR3 | ملف الدكتور والتخصص | `UserService.update_doctor_profile` و`doctor_controller.py` ونموذج `doctor/profile.html` | `tests/test_services/test_user_service.py`, `tests/test_controllers/test_admin_and_profile_routes.py` |
| FR4 | اختيار التخصص وعرض الأطباء | `SchedulingService.get_directory` وقائمة الأطباء النشطين | `tests/test_services/test_scheduling_service.py`, `tests/test_controllers/test_appointment_routes.py` |
| FR5 | طلب موعد ورفض الطلب المكرر | `SchedulingService.create_request`، حالة `Requested`، الإشعارات، والمرفقات الخاصة | `tests/test_services/test_scheduling_service.py`, `tests/test_controllers/test_appointment_attachments.py` |
| FR6 | تعيين الوقت ومنع التعارض | `SchedulingService.schedule` مع ساعات العمل وفحص التعارض وقفل الصفوف | `tests/test_services/test_scheduling_service.py`, `tests/test_controllers/test_appointment_routes.py` |
| FR7 | عرض المواعيد للمريض والطبيب | `get_patient_appointments` و`get_doctor_appointments` مع عزل البيانات حسب المستخدم | `tests/test_services/test_scheduling_service.py`, `tests/test_controllers/test_appointment_routes.py` |
| FR8 | إلغاء أو إعادة جدولة بواسطة الإدارة | `cancel_appointment` و`reschedule_appointment` وإشعار الطرفين | `tests/test_services/test_appointment_management.py`, `tests/test_controllers/test_appointment_management_routes.py` |
| FR9 | تقرير زيارة للمريض | `ClinicalService.save_report` مع الشدة والتشخيص والملاحظات وتحويل الموعد إلى `Completed` | `tests/test_services/test_clinical_service.py`, `tests/test_controllers/test_clinical_routes.py` |
| FR10 | طلب موعد متابعة | `FollowUpRequest` وإظهار الطلبات المفتوحة في تقويم الإدارة | `tests/test_services/test_clinical_service.py`, `tests/test_controllers/test_clinical_routes.py` |
| FR11 | تاريخ المريض للطبيب | `ClinicalService.doctor_history` مع `AccessGuard` والتقارير والوصفات ونتائج التحاليل المنشورة | `tests/test_services/test_clinical_service.py`, `tests/test_services/test_lab_service.py` |
| FR12 | إصدار وصفة | `DispensingService.issue_prescription` مع الأدوية والجرعة والمدة والكمية | `tests/test_services/test_dispensing_service.py`, `tests/test_controllers/test_clinical_routes.py` |
| FR13 | معالجة الوصفة وحالة الصرف | `DispensingService.process_prescription` مع `Dispensed` و`Partially Dispensed` و`Unavailable` | `tests/test_services/test_dispensing_service.py`, `tests/test_controllers/test_pharmacy_routes.py` |
| FR14 | إدارة مخزون الأدوية | إضافة الأدوية وتحديث الكمية وإلغاء التفعيل مع فحص الإصدارات | `tests/test_services/test_dispensing_service.py`, `tests/test_controllers/test_pharmacy_routes.py` |
| FR15 | طلب تحليل | `LabService.request_test` للطبيب المرتبط بالمريض | `tests/test_services/test_lab_service.py`, `tests/test_controllers/test_support_routes.py` |
| FR16 | تحديث حالة التحليل | `Requested` → `Sample Collected` → `In Progress` → `Completed` | `tests/test_services/test_lab_service.py`, `tests/test_controllers/test_support_routes.py` |
| FR17 | إدخال النتيجة وإشعار الأطراف | `LabService.publish_result` مع إشعار الطبيب والمريض وعرض النتيجة للمريض | `tests/test_services/test_lab_service.py`, `tests/test_services/test_patient_records_service.py` |
| FR18 | طلب جهاز | `EquipmentService.create_request` مع الكمية ودرجة العاجلة والمريض الاختياري | `tests/test_services/test_equipment_service.py`, `tests/test_controllers/test_support_routes.py` |
| FR19 | إدارة طلبات الأجهزة | `EquipmentService.update_status` مع `Pending` و`Prepared` و`Unavailable` | `tests/test_services/test_equipment_service.py`, `tests/test_controllers/test_support_routes.py` |
| FR20 | سجل المريض الخاص | `PatientRecordsService` مع التقارير والوصفات ونتائج التحاليل فقط للمستخدم المسجل | `tests/test_services/test_patient_records_service.py`, `tests/test_controllers/test_support_routes.py` |

---

## 3. Person 3 — المواعيد والمرفقات والمتابعة

### 3.1 نطاق Person 3

شملت مساهمة Person 3 الأساسية جدولة المواعيد وFR4–FR7، وعرض طلبات المتابعة للإدارة ضمن FR10. في التكامل النهائي أُضيفت أيضًا FR8 والمرفقات الخاصة واختبارات التزامن والصلاحيات.

### 3.2 FR4 — التخصصات والأطباء

- تعرض النظام فقط التخصصات النشطة والأطباء النشطين.
- يمكن للمريض تصفية القائمة حسب `specialty_id`.
- تعرض البطاقة الاسم والتخصص والسيرة والغرفة ومدة الزيارة وأقرب يوم متاح.
- عند عدم وجود أطباء تظهر حالة فراغ بدل خطأ.

**الملفات:** `SchedulingService.get_directory`، `AppointmentRepository.list_doctors`، و`patient/doctor_list.html`.

### 3.3 FR5 — طلب الموعد

1. يختار المريض الطبيب ويكتب سبب الزيارة اختياريًا.
2. تُحفظ `Appointment` بحالة `Requested` بدون وقت.
3. يرفض النظام طلبًا مفتوحًا مكررًا لنفس المريض والطبيب بـ `409` ويعرض رقم الطلب الموجود.
4. تنشأ إشعارات للمديرين النشطين وللطبيب.
5. يمكن إرفاق ملفات خاصة مع الطلب.

**قاعدة المكرر:** فقط صف `Requested` مفتوح لنفس `(patient_id, doctor_id)` هو الذي يمنع الطلب الجديد. بعد التأكيد أو الإلغاء أو الاكتمال لا يعتبر الطلب مفتوحًا.

### 3.4 FR6 — جدولة الموعد

تقوم الإدارة باختيار الوقت مباشرة دون موافقة الطبيب. قبل الحفظ:

- يجب أن يكون الوقت في المستقبل.
- يجب أن تقع الزيارة كاملة داخل ساعات عمل الطبيب.
- لا يسمح بأي تعارض مع موعد مشغول آخر للطبيب نفسه.
- تتم الفحوص والتحديث داخل معاملة قاعدة بيانات واحدة.

**قاعدة التعارض:** `start < existing.end_at AND existing.scheduled_at < end`.

لذلك المواعيد المتتالية مثل 10:00–10:30 و10:30–11:00 مسموحة، بينما المواعيد المتداخلة مرفوضة. المواعيد الملغاة لا تحجز الوقت.

**التزامن:** على MySQL يتم قفل صف الطبيب مع `FOR UPDATE` قبل فحص التعارض. على SQLite يستخدم النظام قفل كتابة لأنه لا يدعم قفل الصفوف بالطريقة نفسها. إذا فشل أي جزء يتم التراجع عن المعاملة ولا يُحفظ موعد متعارض.

### 3.5 FR7 — عرض المواعيد

- المريض يرى مواعيده فقط.
- الطبيب يرى مواعيده فقط مع تقويم للقراءة فقط.
- تُقسم النتائج إلى الطلبات المعلقة والقادمة والسابقة، مع الترتيب بحسب التاريخ والحالة.
- لا تسمح أي نقطة نهاية بعرض مواعيد مستخدم آخر.

### 3.6 FR8 — الإلغاء / إعادة الجدولة

- المتاح للإدارة هو الموعد `Confirmed` أو `Rescheduled`.
- الإلغاء يغير الحالة إلى `Cancelled`.
- إعادة الجدولة تعيد فحص ساعات العمل والتعارض والوقت المستقبلي قبل حفظ الوقت الجديد.
- في حالة `Conflict` أو `ValidationError` تبقى البيانات القديمة سليمة بسبب التراجع عن المعاملة.
- بعد النجاح ينشأ إشعار للطبيب وللمريض معًا.

**المسارات:**

| Method | Path | الدور |
|---|---|---|
| GET | `/admin/appointments` | الإدارة |
| POST | `/admin/appointments/<id>/cancel` | الإدارة |
| GET/POST | `/admin/appointments/<id>/reschedule` | الإدارة |

### 3.7 FR10 — متابعة الإدارة

عند كتابة تقرير ويختار الطبيب `Follow-up needed` مع `Interval Days`، ينشأ `FollowUpRequest`. تظهر الطلبات المفتوحة في تقويم الإدارة مع المريض والطبيب والفترة والحالة. لا يُعرض محتوى التقرير الطبي في هذه القائمة.

### 3.8 المرفقات الخاصة

ينص تصميم SDD على تخزين attachments في `uploads/` مع معرف في قاعدة البيانات وعدم تقديمها من مسار عام.

- الأنواع المسموحة: PDF وPNG وJPG/JPEG وDOC وDOCX.
- الحد الافتراضي: 5 MiB لكل ملف، و6 MiB كحد أقصى لحجم طلب HTTP.
- الاسم المخزن هو UUID مولّد، بينما يُحفظ الاسم الأصلي كبيانات وصفية فقط.
- يمر التحميل عبر `AttachmentService.get_download`:
  - المريض صاحب الطلب.
  - الطبيب المعيّن للموعد.
  - الإدارة النشطة.
- أي مستخدم نشط غير مصرح له يحصل على `403`، وملفات المستخدمين لا تُضاف إلى Git.

**مسار التنزيل:** `GET /appointments/attachments/<attachment_id>/download`.

### 3.9 مسارات Person 3

| Method | Path | الدور |
|---|---|---|
| GET | `/appointments/book` | المريض |
| POST | `/appointments/request` | المريض |
| GET | `/patient/appointments` | المريض |
| GET | `/doctor/appointments` | الطبيب |
| GET | `/admin/schedule` | الإدارة |
| POST | `/appointments/schedule` | الإدارة |
| GET | `/appointments/api/slots` | الإدارة أو الطبيب لنفس المعرّف |
| GET | `/notifications` | كل مستخدم مسجل |
| POST | `/notifications/<id>/read` | صاحب الإشعار فقط |
| POST | `/notifications/read-all` | كل مستخدم مسجل |
| GET | `/appointments/attachments/<id>/download` | المالك أو الطبيب المعيّن أو الإدارة المصرحة |

### 3.10 قرارات تصميم مهمة

- الخاصية `.id` في Python مرتبطة بعمود قاعدة البيانات `appointment_id` أو `notification_id` للحفاظ على توافق `AccessGuard`.
- تُحفظ `duration_minutes` عند تأكيد الموعد حتى لا تتغير المواعيد السابقة عندما يعدل الطبيب مدة زيارته؛ و`end_at` يحسب من `scheduled_at + duration_minutes`.
- إلغاء الموعد لا يحجزه.
- `PortalEmail` يسمح بنطاقات الاختبار المحجوزة، ومنها `@clinic.test`، عندما `ALLOW_RESERVED_TLD_EMAILS=true` للتجربة المحلية، ويجب تعطيله في بيئة الإنتاج.

**الاختبارات الرئيسية:** `tests/test_services/test_scheduling_service.py`، `tests/test_services/test_appointment_management.py`، `tests/test_controllers/test_appointment_routes.py`، `tests/test_controllers/test_appointment_management_routes.py`، و`tests/test_controllers/test_appointment_attachments.py`.

---

## 4. Bonus BR-01–BR-05

> Bonus اختياري بالكامل لإضافة قيمة للمشروع، وليس جزءًا من متطلبات Phase 2 الرسمية. لا يُحسب ضمن FR15–FR20 أو FR22.

| Bonus | الوظيفة | معايير القبول والأمان |
|---|---|---|
| BR-01 | تصدير سجلات المريض بصيغة CSV | المسار للمريض فقط، ويستخدم `current_user.id` دائمًا، ويصدر السجلات المتاحة فقط، مع escaping صحيح وCSV attachment بدون patient ID في اسم الملف. |
| BR-02 | تصدير سجل التدقيق مع Filters | الإدارة فقط، مطابقة Filters لصفحة Audit، حد أقصى للصفوف، وحماية CSV cells من spreadsheet formulas. |
| BR-03 | تصعيد نتيجة التحليل الحرجة | فني التحاليل فقط، تسجيل Critical في Result وAudit، إشعار عاجل للطبيب والمريض، وعدم تغيير النتيجة بعد النشر بشكل صامت. |
| BR-04 | سلسلة حيازة عينة التحليل | Specimen ID وتاريخ الأحداث للجمع والاستلام والبدء والنشر مع Actor، ورفض الانتقالات غير الصحيحة، وعرض milestones آمنة للمريض فقط. |
| BR-05 | تذكيرات معايرة الأجهزة والصيانة | مدير الأجهزة فقط لتعديل البيانات، سجل Maintenance كامل، وحساب Due/Overdue من التواريخ، مع عدم إظهار manager notes الداخلية للأطباء. |

### تفاصيل التنفيذ

- **BR-01:** المسار `GET /patient/records/export`، والاسم الثابت `my-medical-records.csv`. يتضمن Reports والوصفات ونتائج التحاليل المنشورة، مع تشفير CSV وUTF-8 BOM.
- **BR-02:** المسار `GET /admin/audit-log/export`، يدعم `action` و`entity` و`actor` و`start_date` و`end_date`، والحد الأقصى `10,000` صف؛ عند تجاوز الحد تعاد `400` مع رسالة توضح إضافة Filters.
- **BR-03:** يمرّر `LabService.publish_result(..., is_critical=True)`، وتُنشأ إشعارات urgent وحدث تدقيق. إعادة نشر النتيجة نفسها ترفع `Conflict`، ولا يوجد مسار صامت لتغيير حالتها.
- **BR-04:** تستخدم `LabSpecimenEvent` لجمع أحداث الاستلام والجمع وبدء الفحص ونشر النتيجة، مع `specimen_id` فريد. المريض يرى التسميات والتواريخ الآمنة فقط، دون ملاحظات الموظفين الداخلية.
- **BR-05:** تستخدم `EquipmentAsset` و`EquipmentMaintenance`؛ يحسب النظام `Overdue` و`Due today` و`Due soon` و`Scheduled` من التواريخ. واجهة الطبيب تعرض حالة الاستحقاق فقط، ولا تعرض ملاحظات المدير الداخلية.

**الهجرة:** `7fa2c91d5e30_person3_bonus_workflows.py` لإضافات Critical flags وSpecimen events وEquipment maintenance.

**الاختبارات:** `tests/test_controllers/test_bonus_exports.py` و`tests/test_controllers/test_bonus_workflows.py` والخدمات المرتبطة بها.

---

## 5. معمارية MVC وقاعدة البيانات والهجرات

### 5.1 سبب اختيار MVC

MVC مطلوب في متطلبات المقرر ويجعل كل طبقة قابلة للفهم والاختبار:

| الطبقة | المسار | المسؤولية |
|---|---|---|
| Model | `src/models/entities/`, `src/models/repositories/`, `src/models/services/` | النماذج وقواعدها، queries قاعدة البيانات، قواعد العمل، الصلاحيات، والمعاملات. |
| View | `src/view/templates/`, `src/view/static/` | صفحات Jinja والمكونات وCSS/JS، دون قواعد عمل. |
| Controller | `src/controllers/`, `src/controllers/forms/` | Blueprints وHTTP وWTForms/CSRF وحراس الأدوار واستدعاء Services. |

### 5.2 مثال طلب الموعد

```text
appointment_controller.py
  → AppointmentRequestForm
  → SchedulingService.create_request
  → AppointmentRepository / AttachmentService
  → DB transaction
  → patient/doctor_list.html or patient/appointments.html
```

### 5.3 بنية أساسية

```text
clinic-portal/
├── src/
│   ├── controllers/       # HTTP + Forms + Guards
│   ├── models/
│   │   ├── entities/      # Domain models
│   │   ├── repositories/  # Queries
│   │   └── services/      # Business rules + transactions
│   └── view/
│       ├── templates/     # Jinja views
│       └── static/        # CSS + JS
├── migrations/versions/   # Schema history
├── tests/                 # Service + Controller + Regression tests
├── deployment/            # Requirements + Seed + Env example
├── uploads/               # Private attachments, ignored by Git
└── README.md
```

### 5.4 قاعدة البيانات والهجرات

- MySQL 8 للإنتاج وSQLite للتطوير والاختبارات المحلية.
- ملفات الهجرة مضمّنة في Git وتُطبّق بـ `flask --app src.app:app db upgrade`.
- لا تُنشأ migration ابتدائية ثانية لقاعدة موجودة.
- `7fa2c91d5e30` ل Bonus workflows، و`a1b2c3d4e5f6` لمرفقات المواعيد.
- عند تغيير النماذج يجب مراجعة migration جديد واختبار `Upgrade/Check`.

**سلسلة الهجرات الحالية:**

```text
9228e5c0818d → c8b1b9eeea4e → 6c4fe8b05319 → 4f21a7c9b63d
→ 7fa2c91d5e30 → b7d4e2a91c60 → a1b2c3d4e5f6
```

**البيانات الأساسية:** `User` و`Doctor` و`Specialty` للمستخدمين والملف المهني؛ `Appointment` و`WorkingHours` و`Notification` للمواعيد؛ `VisitReport` و`FollowUpRequest` للتقارير والمتابعة؛ `Prescription` و`Medicine` و`StockMovement` للصيدلية؛ `LabRequest` و`LabResult` و`LabSpecimenEvent` للتحاليل؛ و`EquipmentRequest` و`EquipmentAsset` و`EquipmentMaintenance` للأجهزة.

---

## 6. المتطلبات غير الوظيفية NFR1–NFR5

| ID | التنفيذ | حالة التحقق |
|---|---|---|
| NFR1 — الأمن | bcrypt، حراس الأدوار، فحص المالك/العلاقة، CSRF، والمرفقات الخاصة | مغطى باختبارات الأدوار والخصوصية وCSRF. |
| NFR2 — سهولة الاستخدام | لوحات تحكم وأوامر وواجهات واضحة وحالات فراغ | يحتاج Demo/Usability check بشريًا لقياس الوقت تحت خمس دقائق. |
| NFR3 — الأداء | Indexes وEager loading وحدود الاستعلامات | لم يُجرِ load test لـ 100 مستخدم خلال 3 ثوانٍ محليًا، ولا يُدّعى تحقيقه. |
| NFR4 — الموثوقية | المعاملات وConstraints وLocks والتحديثات الشرطية | اختبارات تزامن SQLite ناجحة؛ اختبار MySQL smoke اختياري عند توفر خدمة. |
| NFR5 — القابلية للصيانة | MVC وOOP modular والاختبارات | **88% total coverage** في آخر تشغيل، أعلى من الحد 70%. |

---

## 7. أدلة الاختبار والنتائج المقاسة

### الأمر المستخدم

```bash
cd clinic-portal
PYTHONPATH=. pytest -q -p no:cacheprovider \
  --cov=src --cov-report=term-missing
```

### آخر نتيجة كاملة — SQLite

```text
146 passed, 1 skipped, 41 warnings
TOTAL coverage: 88%
```

### تشغيل Bonus المستهدف

```text
17 passed, 3 warnings
```

### ماذا تغطي الاختبارات؟

- المصادقة والأدوار وقفل الحساب وإدارة المستخدمين وملف الطبيب.
- الدليل والطلبات والجدولة والإلغاء وإعادة الجدولة والمرفقات.
- حدود التعارض وسباقات الجدولة وطلبات مكررة بين threadين.
- التقارير والمتابعة وخصوصية التاريخ والوصفات والمخزون.
- حالات التحاليل والنتائج وسلسلة العينة والأجهزة.
- سجلات المريض الخاصة وتصدير CSV وفilters التدقيق وCSRF وno-store headers.
- ترقيات الهجرات وcheck وdowngrade/re-upgrade وإعادة استخدام seed.

### حدود النتيجة

- الاختبار `skipped` هو MySQL smoke test الاختياري، ولم يتوفر MySQL محليًا في هذا التشغيل.
- workflow GitHub Actions مُهيأ لـ SQLite وMySQL 8، لكن لا يُدّعى نتيجة MySQL للشجرة الحالية.
- **88% ليست 100%**، ولا توجد guarantee أن كل سيناريو الإنتاج مخبر به.

التفاصيل الكاملة في [Test Evidence](test_evidence_scheduling.md).

---

## 8. سيناريو Demo كامل

### 8.1 التشغيل المحلي

من داخل `clinic-portal/`:

```bash
cp deployment/.env.example .env
# ضع SECRET_KEY قويًا في .env
flask --app src.app:app db upgrade
ALLOW_DEMO_SEED=true python -m deployment.seed
flask --app src.app:app run --debug
```

> بيانات Demo فقط لقاعدة محلية أو تجريبية، ولا تُنشأ credentials معروفة في الإنتاج. يجهّز سيناريو seed ساعات عمل للأطباء التجريبيين الثلاثة من 09:00 إلى 17:00 لجميع أيام الأسبوع، ويضيف موعد كشف تدريبيًا سابقًا.

### 8.2 الحسابات التجريبية

| الدور | Email |
|---|---|
| Patient | `patient@clinic.test` |
| Admin | `admin@clinic.test` |
| Doctor — Cardiology | `doctor1@clinic.test` |
| Doctor — Dermatology | `doctor2@clinic.test` |
| Doctor — Pediatrics | `doctor3@clinic.test` |
| Pharmacist | `pharmacist@clinic.test` |
| Lab Technician | `lab-technician@clinic.test` |
| Equipment Manager | `equipment-manager@clinic.test` |

**كلمة المرور للجميع محليًا:** `DemoPassword123!`

### 8.3 عرض Person 3

1. **المريض:** سجل الدخول → `Book a visit` → اختر Cardiology → اطلب Dr. Ahmed مع Reason واختياريًا PDF.
2. أعد نفس الطلب: يجب أن تظهر رسالة الطلب المكرر بـ `409` مع رقم الطلب الموجود.
3. **الإدارة:** افتح `Manage users` لإضافة أو تعديل حساب، ثم `Schedule queue` واختر وقتًا متاحًا و`Confirm`.
4. من حساب مريض آخر، جرّب نفس الوقت: يجب أن تظهر رسالة «الوقت محجوز» بـ `409` دون حفظ موعد متعارض.
5. جرّب وقتًا خارج ساعات العمل: يجب أن تظهر رسالة التحقق بـ `422`.
6. افتح `Manage appointments`: جرّب `Reschedule` لوقت متاح، ثم `Cancel` لآخر موعد؛ يجب أن يصل Notification للطبيب والمريض.
7. افتح `/patient/appointments` و`/doctor/appointments` وتأكد أن كل دور يرى مواعيده فقط.
8. افتح `/notifications` وتأكد من الإشعارات وعدّاد غير المقروء، ثم جرّب تحديد الإشعار كمقروء.

### 8.4 عرض نهاية إلى نهاية

1. **الطبيب:** افتح `My profile` وعدّل `Specialty/Bio`، ثم `My schedule` و`Patient history`.
2. لكتابة Report استخدم زيارة حان وقتها أو زيارة Demo سابقة؛ أدخل `Severity/Diagnosis/Notes` و`Follow-up` إن أراد.
3. **الطبيب:** اصدر `Prescription`، ثم **الصيدلي** عالجها بكمية فعلية وشاهد `Status` و`Stock Movement`.
4. **الطبيب:** اطلب `Lab test`؛ **فني التحاليل** تقدم `Sample Collected` و`In Progress` ثم `publish Result`.
5. جرّب BR-03 باختيار `Critical Result` وراجع `Notification` و`Patient records`.
6. **الطبيب:** اطلب Equipment؛ **مدير الأجهزة** حدّث `Prepared/Unavailable`، ثم أضف `Asset` و`Maintenance/Calibration` وراجع Due/Overdue queue.
7. **المريض:** افتح `My records` وتأكد من `Reports/Prescription Status/Published Labs`، وجرّب BR-01 CSV export.
8. **الإدارة:** افتح `Audit log` وجرّب BR-02 Audit CSV export مع Filters.

التفصيل الكامل في [Run Instructions](../deployment/run_instructions.md).

---

## 9. أسئلة متوقعة من الـ TA وأجوبتها

### لماذا MVC إلزامي وكيف ظهر في الكود؟
لأن Model يحتوي البيانات وقواعد العمل، وRepository يحتوي الاستعلامات، وService يحتوي المعاملات والصلاحيات، وController يحتوي HTTP فقط، وView يحتوي Jinja. هذا موثق في [Design.md](Design.md) ومطبق في المجلدات.

### كيف تمنعون Double Booking؟
بمعاملة واحدة، وقفل صف الطبيب قبل فحص overlaps، ثم Confirmation. MySQL يستخدم `FOR UPDATE`، وSQLite يستخدم قفل كتابة. اختبارات Threads تثبت أن طلبين متزامنين لا ينتجان موعدين متداخلين.

### كيف ترفضون Duplicate Request؟
بوجود صف `Requested` مفتوح لنفس Patient وDoctor. النظام يعيد `409` مع existing request ID، ولا يمنع طلبًا جديدًا بعد انتهاء الطلب القديم.

### ماذا يحدث عند Reschedule conflict؟
ترفض العملية قبل تغيير الحالة أو الوقت، وتتم Rollback، ويبقى الموعد الأصلي سليمًا. لا تُرسل notifications نجاح إلا بعد Commit.

### كيف تحمون المرفقات؟
الملفات خارج `static`، بأسماء مولّدة، مع Metadata في قاعدة البيانات وpermission check في كل download. لا يُسمح بالوصول المباشر عبر public.

### كيف يثبت أن الطبيب يرى patient history فقط لمريض مرتبط؟
عبر `AccessGuard` الذي يتحقق من وجود Appointment بين Doctor وPatient نفسيهما، ويسجل Audit event قبل القراءة.

### كيف يرتبط Lab Result بتاريخ الطبيب وسجل المريض؟
`ClinicalService.doctor_history` يستدعي `LabService.list_published_results` بعد فحص العلاقة، و`PatientRecordsService` يقرأ النتائج المنشورة فقط لنطاق `current_user.id`.

### كيف تمنعون تكرار Debit في الصيدلية؟
باستخدام Conditional UPDATE على Prescription status والتحديث الشرطي للمخزون داخل نفس transaction، مع Rollback عند الفشل.

### لماذا Bonus منفصل عن SRS؟
لأنه optional addition وليس requirement رسميًا. BR-01–BR-05 موثقون ومختبرون بشكل مستقل ولا يغيرون FR1–FR20.

### لماذا التغطية 88% وليست 100%؟
لأنها نتيجة `coverage.py` فعلية على الكود الحالي، وليست ادعاءً. الأسطر المتبقية غالبًا شعب قاعدة بيانات خاصة أو معالجات أخطاء نادرة.

### ماذا عن MySQL؟
نتيجة SQLite المحلية ناجحة، أما MySQL smoke test فهو opt-in ويحتاج disposable MySQL 8 database وCI service.

### ماذا عن NFR2 وNFR3؟
لم يُجرِ قياس بشري لسهولة الاستخدام أو load test لـ 100 مستخدم؛ لذلك لا نعلن تحقيقهما كنتائج مُقاسة.

### ماذا يحدث عند حذف حساب له تاريخ طبي؟
الحساب غير المستخدم يمكن حذفه فعليًا، أما الحساب المرتبط بسجلات فيُمنع physical delete ويُمنع من الدخول مع `deleted` status لحفظ Referential integrity.

---

## 10. هيكل عرض المشروع النهائي وقائمة التسليم

### هيكل مقترح للعرض

1. **المشكلة والحل:** لماذا تحتاج العيادة إلى نظام مواعيد وسجلات مترابط.
2. **النطاق:** FR1–FR20 وNFR1–NFR5، مع فصل Bonus بوضوح.
3. **الأدوار والتدفق:** عرض Workflow من المريض إلى الطبيب والإدارة ثم الصيدلية والتحاليل والأجهزة.
4. **معمارية MVC:** شرح Model/View/Controller مع مثال طلب موعد.
5. **Person 3:** عرض FR4–FR8 والمرفقات والمتابعة وقرارات التعارض والتزامن.
6. **Bonus:** عرض BR-01–BR-05 باعتباره قيمة إضافية اختياريًا.
7. **الاختبار:** عرض النتائج الفعلية وحدود MySQL وNFR2/NFR3.
8. **الDemo:** تنفيذ سيناريو قصير وإظهار الشاشة والنتيجة المتوقعة.

### قبل تسليم المشروع للكلية

- [ ] مراجعة README وهذا الدليل وDesign وSRS والتطابق مع الكود.
- [ ] التأكد أن package التسليم يحتوي Source code وSchema/Migrations وSeed وConfiguration.
- [ ] إضافة أسماء المقرر والفريق والمعرّفات في غلاف العرض حسب تعليمات المقرر.
- [ ] التأكد من مطابقة package التسليم لمستودع GitHub والحفاظ على سجل Branches وCommits المطلوب.
- [ ] تجهيز PDF الغلاف وتسمية الملفات وفق تعليمات المقرر.
- [ ] جاهزية Live Demo النهائي ما لم يُلغِ instructor متطلب العرض.
- [ ] أن يفهم كل عضو كل أجزاء العرض لأن الأسئلة قد تكون فردية.
- [ ] الالتزام بالأمانة الأكاديمية وتوثيق مصادر أي مساعدة تقنية.

### حدود صريحة يجب ذكرها عند السؤال

- لم يُجرِ تشغيل MySQL محليًا في آخر تحقق.
- لم يُجرِ اختبار تحميل لـ 100 مستخدم.
- قياس سهولة الاستخدام تحت خمس دقائق يحتاج إلى تقييم بشري.
- التغطية المقاسة **88%** وليس 100%.
- اقتراح FR23 للحساسية غير معتمد ولا مُنفذ.

---

## مراجع سريعة

- [README](../README.md)
- [مطابقة SRS](SRS.md)
- [معمارية MVC](Design.md)
- [Integration Contract](integration_contract.md)
- [Test Evidence](test_evidence_scheduling.md)
- تفاصيل Bonus وأنواع BR-01–BR-05: القسم 4 في هذا الدليل.
- [Phase 2 SRS PDF](phases/Phase-2%20SRS.pdf)
- [Phase 3 SDD PDF](phases/phase%203.pdf)

**نهاية الدليل — Clinic Portal Phase 5**
