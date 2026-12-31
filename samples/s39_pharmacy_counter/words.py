"""What the app says, in the language of the person who reads it (standard library only).

The till and Desk send the reader's language with each call (``lang`` in its ``context``). ``listen`` takes it from the call, ``say``
gives a sentence in it: the English is the sentence itself, and is what is said where a language has no words for it. To add a
language, add its map to ``WORDS``; ``tests/test_words.py`` holds each map to every sentence the app says. The same few lines are in
S39, S40 and S43.
"""
from __future__ import annotations

import threading

_now = threading.local()        # a call is answered on its own thread; a pool's thread is given the language by ``speak``


def speak(lang) -> None:
    """From here on this thread says everything in ``lang`` (*ar-EG* is *ar*)."""
    _now.lang = str(lang or "").replace("_", "-").split("-")[0].lower()


def spoken() -> str:
    return getattr(_now, "lang", "")


def listen(body) -> None:
    """Speak the language a call's body names, or English."""
    ctx = body.get("context") if isinstance(body, dict) else None
    speak(ctx.get("lang") if isinstance(ctx, dict) else "")


def say(text: str, **values) -> str:
    said = WORDS.get(spoken(), {}).get(text, text)
    return said.format(**values) if values else said


def every(text: str) -> set:
    """The text in each language: for a word the app wrote on a record, which it reads again whoever pressed."""
    return {text, *(words[text] for words in WORDS.values() if text in words)}


AR = {
    # at the till and at Submit on the Desk: a refusal is "Line 2: Codeine: " and one of these
    "Line {n}: {item}: ": "السطر {n}: {item}: ",
    "its unit {uom} has no conversion to the stock unit.": "وحدته {uom} ليس لها تحويل إلى وحدة المخزون.",
    "Dispensed medicine cannot be taken back.": "لا يمكن إرجاع الدواء بعد صرفه.",
    "Sell this at the dispensary.": "بِع هذا في قسم الصرف.",
    "a date not set": "تاريخ غير محدد",
    "Only a pharmacist may sell this: your licence ran out on {until}.": "لا يبيع هذا إلا صيدلي: انتهى ترخيصك في {until}.",
    "Only a pharmacist may sell this: the one who sent it can't today. Void it; ask a pharmacist to ring it up.":
        "لا يبيع هذا إلا صيدلي، ومن أرسله لا يحق له البيع اليوم. ألغِ البيع واطلب من صيدلي تسجيله.",
    "Only a pharmacist may sell this: it is more than the pharmacist sent. Take the extra off, or ask a pharmacist.":
        "لا يبيع هذا إلا صيدلي: الكمية أكبر مما أرسله الصيدلي. أزِل الزيادة أو اطلب من صيدلي.",
    "Only a pharmacist may sell this. Ask a pharmacist to submit it.": "لا يبيع هذا إلا صيدلي. اطلب من صيدلي اعتماده.",
    "Only a pharmacist may sell this. Ask a pharmacist to ring it up; they can send it to this till.":
        "لا يبيع هذا إلا صيدلي. اطلب من صيدلي تسجيل البيع، ويمكنه إرساله إلى نقطة البيع هذه.",
    "needs a named customer, not a walk-in sale.": "يتطلب اختيار عميل باسمه، لا عميلًا عابرًا.",
    "needs the customer's {words}. Add it on their patient record on the Desk.":
        "يتطلب من بيانات العميل: {words}. أضف ذلك في سجل المريض على Desk.",
    "national or residence ID": "رقم الهوية الوطنية أو الإقامة",
    "date of birth": "تاريخ الميلاد",
    "authority to possess": "إذن الحيازة",
    "consent to keep their records": "الموافقة على حفظ السجلات",
    "No more than {qty} may be sold at once.": "لا يجوز بيع أكثر من {qty} في المرة الواحدة.",
    "needs a prescription. Add a prescription number field.": "يتطلب وصفة طبية. أدخل رقمها في حقل رقم الوصفة.",
    "needs a prescription. Add the prescription number in Sale details.": "يتطلب وصفة طبية. أضف رقم الوصفة في «تفاصيل البيع».",
    "is not the one prescribed, and its drug schedule allows no other maker's.":
        "ليس الدواء الموصوف، وجدوله الدوائي لا يسمح ببديل من شركة أخرى.",
    "is not on the prescription this sale names.": "ليس في الوصفة المذكورة في هذا البيع.",
    "Only a pharmacist may sell this in place of {item}.": "لا يبيع هذا بدلًا من {item} إلا صيدلي.",
    "Prescription {ref} is on more than one record. Use the record's number.": "رقم الوصفة {ref} موجود في أكثر من سجل. استخدم رقم السجل.",
    "No prescription {ref} was found.": "لم يُعثر على الوصفة {ref}.",
    "Prescription {rx} is for another patient.": "الوصفة {rx} لمريض آخر.",
    "Prescription {rx} is cancelled.": "الوصفة {rx} ملغاة.",
    "Prescription {rx} has no date written.": "الوصفة {rx} بلا تاريخ تحرير.",
    "Prescription {rx} is dated {date}, after today.": "الوصفة {rx} مؤرخة في {date}، أي بعد اليوم.",
    "Prescription {rx} was valid until {date}.": "انتهى سريان الوصفة {rx} في {date}.",
    "Prescription {rx} was changed after it was dispensed. Enter a new one.": "عُدّلت الوصفة {rx} بعد صرفها. أدخل وصفة جديدة.",
    "Prescription {rx} is held by an unpaid sale. If voided, the pharmacist in charge frees it on the Desk.":
        "الوصفة {rx} محجوزة لبيع لم يُدفع. إذا أُلغي ذلك البيع، يفكّ حجزها الصيدلي المسؤول على Desk.",
    "Prescription {rx} is on order {order}: hand that over, or cancel it.": "الوصفة {rx} مرتبطة بالطلبية {order}: سلّم الطلبية أو ألغِها.",
    "Prescription {rx} has nothing left to dispense.": "لم يتبقَّ في الوصفة {rx} شيء للصرف.",
    "Prescription {rx} names more than one drug; this class allows one per prescription.":
        "في الوصفة {rx} أكثر من دواء، وهذه الفئة تسمح بدواء واحد لكل وصفة.",
    "Prescription {rx} has only {qty} of this left.": "المتبقي من هذا في الوصفة {rx} هو {qty} فقط.",
    "Sell this in a sale of its own: it is not on the prescription this sale names.":
        "بِع هذا في بيع مستقل: فهو ليس في الوصفة المذكورة في هذا البيع.",
    "Prescriptions {rxs} were written on different days. Sell each in a sale of its own.":
        "حُرّرت الوصفات {rxs} في أيام مختلفة. بِع كلًّا منها في بيع مستقل.",
    "needs the prescription's date in Sale details: {date}.": "يتطلب تاريخ الوصفة في «تفاصيل البيع»: {date}.",
    "Prescription {rx} was written on {date}. Correct the date in Sale details.":
        "حُرّرت الوصفة {rx} في {date}. صحّح التاريخ في «تفاصيل البيع».",
    "needs the doctor's name in Sale details.": "يتطلب اسم الطبيب في «تفاصيل البيع».",
    "needs the prescriber's name.": "يتطلب اسم الطبيب الواصف.",
    "needs directions for use in Sale details.": "يتطلب تعليمات الاستعمال في «تفاصيل البيع».",
    "needs directions for use.": "يتطلب تعليمات الاستعمال.",
    "The patient's order {order} uses up the limit: hand that over instead, or cancel it. ({schedule})":
        "طلبية المريض {order} تستنفد الحد المسموح: سلّمها بدلًا من هذا، أو ألغِها. ({schedule})",
    "The patient has reached the limit for {schedule} until {date}.": "بلغ المريض الحد المسموح لـ {schedule}. يمكنه الشراء مجددًا من {date}.",
    # the dose, at the scan
    "{rx} of {day} {month} {year}": "{rx} بتاريخ {day} {month} {year}",
    "Jan": "يناير", "Feb": "فبراير", "Mar": "مارس", "Apr": "أبريل", "May": "مايو", "Jun": "يونيو", "Jul": "يوليو",
    "Aug": "أغسطس", "Sep": "سبتمبر", "Oct": "أكتوبر", "Nov": "نوفمبر", "Dec": "ديسمبر",
    "In place of {item}. ": "بدلًا من {item}. ",
    "Directions from prescription {rx}, {who}.": "التعليمات من الوصفة {rx}، {who}.",
    "Directions from prescription {rx}.": "التعليمات من الوصفة {rx}.",
    "The directions on {rx} do not fit the line's Dose. Type them on the line.":
        "التعليمات في الوصفة {rx} أطول من حقل «الجرعة». اكتبها في تفاصيل الصنف.",
    # the Records Officer's two buttons
    "Pharmacy counter": "كاونتر الصيدلية",
    "This erasure cannot be read. Reload the page.": "تعذّرت قراءة سجل المحو هذا. أعد تحميل الصفحة.",
    "This erasure is done. Make a new one for the patients due now.": "اكتمل هذا المحو. أنشئ سجلًا جديدًا للمرضى المستحقين للمحو الآن.",
    "This erasure has begun: press Erase these patients to finish it, or make a new one.":
        "بدأ هذا المحو: اضغط «محو بيانات هؤلاء المرضى» لإكماله، أو أنشئ سجلًا جديدًا.",
    "Set Keep a patient's records for (years) in Pharmacy counter settings first: the longest period your pharmacy law sets.":
        "حدّد أولًا «مدة حفظ سجلات المريض (بالسنوات)» في إعدادات كاونتر الصيدلية: أطول مدة يحددها قانون الصيدلة لديك.",
    "None of the {n} oldest patients is due: each has a record dated on or after {date}.":
        "لا أحد مستحق للمحو من أقدم المرضى ({n}): لكل منهم سجل بتاريخ {date} أو بعده.",
    "No patient is due: everyone has a record dated on or after {date}.": "لا يوجد مرضى مستحقون للمحو: لكل مريض سجل بتاريخ {date} أو بعده.",
    "1 patient with no record since {date}, listed here. ": "أُدرج هنا مريض واحد بلا أي سجل منذ {date}. ",
    "{n} patients with no record since {date}, listed here. ": "أُدرج هنا المرضى الذين ليس لهم سجل منذ {date}، وعددهم {n}. ",
    "Erase them, then make a new erasure for the rest. ": "امحُ بياناتهم، ثم أنشئ سجل محو جديدًا للباقين. ",
    "Check the list, then press Erase these patients.": "راجع القائمة، ثم اضغط «محو بيانات هؤلاء المرضى».",
    "List the patients due first.": "اضغط «إدراج المرضى المستحقين للمحو» أولًا.",
    "This erasure is done.": "اكتمل هذا المحو.",
    "Type your destruction record (the minutes, the inspector present).": "اكتب بيانات محضر الإتلاف لديك (المحضر، والمفتش الحاضر).",
    "Erased 1 patient, but the erasure record could not be saved: press Erase these patients again.":
        "مُحيت بيانات مريض واحد، لكن تعذّر حفظ سجل المحو: اضغط «محو بيانات هؤلاء المرضى» مرة أخرى.",
    "Erased {n} patients, but the erasure record could not be saved: press Erase these patients again.":
        "عدد المرضى الذين مُحيت بياناتهم: {n}، لكن تعذّر حفظ سجل المحو: اضغط «محو بيانات هؤلاء المرضى» مرة أخرى.",
    "Erased 1 patient.": "مُحيت بيانات مريض واحد.",
    "Erased {n} patients.": "عدد المرضى الذين مُحيت بياناتهم: {n}.",
    "{n} kept: each row says why.": "عدد المرضى الذين لم تُمحَ بياناتهم: {n}. السبب في كل صف.",
    "iVendNext refused a read or a delete, so {n} wait: press Erase again.":
        "رفض iVendNext قراءة أو حذفًا، والمتبقي {n}: اضغط زر المحو مرة أخرى.",
    "{n} still to do: press Erase these patients again.": "المتبقي {n}: اضغط «محو بيانات هؤلاء المرضى» مرة أخرى.",
    "A copy of each stays in Deleted Documents until your System Manager deletes it.":
        "تبقى نسخة من كل سجل في المستندات المحذوفة إلى أن يحذفها مدير النظام.",
    # read back from a record: keep the old words in ``every`` if you ever change these
    "Erased": "مُحي",
    "Kept: a record dated {day} is inside the period": "لم يُمحَ: له سجل بتاريخ {day} ضمن مدة الحفظ",
    "Kept: a record with no date is inside the period": "لم يُمحَ: له سجل بلا تاريخ، ويُعدّ ضمن مدة الحفظ",
    "Kept: clear the five (moved) fields on the customer, then list them on a new erasure":
        "لم يُمحَ: أفرغ الحقول الخمسة المعلّمة (نُقل) في سجل العميل، ثم أدرجه في سجل محو جديد",
    "The app has not been given its user's key yet: press Connect again on its installed version.":
        "لم يتسلّم التطبيق مفتاح مستخدمه بعد: اضغط Connect مرة أخرى في نسخته المثبّتة.",
    "iVendNext could not be read, so nothing was changed. Try again.": "تعذّرت القراءة من iVendNext، فلم يتغير شيء. حاول مرة أخرى.",
}


WORDS = {"ar": AR}
