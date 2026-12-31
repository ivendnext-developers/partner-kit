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
    # a goods receipt
    "Row {i}: the app could not read item {code}.": "الصف {i}: تعذّرت على التطبيق قراءة الصنف {code}.",
    "Row {i}: name the lot of {code} in Batch No.": "الصف {i}: حدّد تشغيلة {code} في حقل رقم التشغيلة (Batch No).",
    "Row {i}: lot {lot} has no expiry date. Enter the date printed on the pack on the lot.":
        "الصف {i}: التشغيلة {lot} بلا تاريخ انتهاء صلاحية. أدخل في سجلها التاريخ المطبوع على العبوة.",
    "Row {i}: lot {lot} expires {exp}, the pack says {pack}. Correct the lot.":
        "الصف {i}: تنتهي صلاحية التشغيلة {lot} في {exp}، وعلى العبوة {pack}. صحّح التشغيلة.",
    "Row {i}: lot {lot} expired on {exp}.": "الصف {i}: انتهت صلاحية التشغيلة {lot} في {exp}.",
    "Row {i}: lot {lot} has 1 day left; the Letter of Undertaking accepts {lou}.":
        "الصف {i}: بقي للتشغيلة {lot} يوم واحد، وخطاب التعهد يقبل {lou} على الأقل.",
    "Row {i}: lot {lot} has {left} days left; the Letter of Undertaking accepts {lou}.":
        "الصف {i}: الأيام المتبقية للتشغيلة {lot}: {left}، وخطاب التعهد يقبل {lou} على الأقل.",
    "Row {i}: lot {lot} has 1 day left, under {least}: fill Letter of Undertaking (days), or reject.":
        "الصف {i}: بقي للتشغيلة {lot} يوم واحد، أقل من {least}: املأ «خطاب التعهد (بالأيام)» أو ارفضها.",
    "Row {i}: lot {lot} has {left} days left, under {least}: fill Letter of Undertaking (days), or reject.":
        "الصف {i}: الأيام المتبقية للتشغيلة {lot}: {left}، أقل من {least}: املأ «خطاب التعهد (بالأيام)» أو ارفضها.",
    "Type the supplier's invoice number in Supplier Delivery Note.": "اكتب رقم فاتورة المورّد في حقل إشعار تسليم المورّد (Supplier Delivery Note).",
    " (+{n} more)": " (+{n} أخرى)",
    # a disposal, and a stock count
    " (Its template has the schedule.)": " (الجدول في قالبه.)",
    " (Its group {group} has the schedule.)": " (الجدول في مجموعته {group}.)",
    "Row {i}: the app cannot read {code}'s schedules (no field {field}). Install the schedules or change the witness rule.":
        "الصف {i}: لا يستطيع التطبيق قراءة جداول {code} (لا يوجد الحقل {field}). ثبّت الجداول أو غيّر قاعدة الزيارة.",
    "Expiry and recall names no quarantine store: list them in its settings.":
        "لا يوجد مخزن حجر في إعدادات انتهاء الصلاحية والسحب: أدرج مخازن الحجر فيها.",
    "Row {i}: {code} is disposed of only with the regulator's visit. Name its Disposal Record.":
        "الصف {i}: لا يُتلف {code} إلا بزيارة الجهة الرقابية. حدّد سجل إتلافه.",
    "Row {i}: Disposal Record {record} is at {stage}: stock leaves only at Visit recorded.":
        "الصف {i}: سجل الإتلاف {record} في حالة {stage}: لا يخرج المخزون إلا في حالة «سُجّلت الزيارة».",
    "Row {i}: Disposal Record {record} has no regulator's visit recorded yet.": "الصف {i}: لم تُسجَّل بعد زيارة الجهة الرقابية في سجل الإتلاف {record}.",
    "Disposal records are not locked: switch on the save rule Disposal locked once the visit is recorded.":
        "سجلات الإتلاف غير مُقفلة: فعّل قاعدة الحفظ «يُقفل الإتلاف بعد تسجيل الزيارة».",
    "Row {i}: Disposal Record {record} is for {store}, not {other}.": "الصف {i}: سجل الإتلاف {record} خاص بـ {store}، لا بـ {other}.",
    "Row {i}: the regulator's visit on {visit} is after this disposal's date.": "الصف {i}: زيارة الجهة الرقابية في {visit} لاحقة لتاريخ هذا الإتلاف.",
    "Row {i}: Disposal Record {record} does not cover {code} lot {lot} x {qty} (what earlier issues drew on it counted).":
        "الصف {i}: سجل الإتلاف {record} لا يغطي {code} التشغيلة {lot} × {qty} (بعد احتساب ما صُرف منه سابقًا).",
    "(none)": "(لا يوجد)",
    "Row {i}: a count may not dispose of {code}: issue it naming its Disposal Record.":
        "الصف {i}: لا يجوز إتلاف {code} عن طريق الجرد: أخرجه بحركة صرف مخزني تذكر سجل إتلافه.",
    # the worklist
    "Expiry and recall": "انتهاء الصلاحية والسحب",
    "Jan": "يناير", "Feb": "فبراير", "Mar": "مارس", "Apr": "أبريل", "May": "مايو", "Jun": "يونيو", "Jul": "يوليو",
    "Aug": "أغسطس", "Sep": "سبتمبر", "Oct": "أكتوبر", "Nov": "نوفمبر", "Dec": "ديسمبر",
    " per {unit}": " لكل {unit}",
    " until {date}": " حتى {date}",
    "Past its date ({date})": "انتهت صلاحيتها ({date})",
    "Past its date": "انتهت صلاحيتها",
    "Today": "اليوم",
    "Tomorrow": "غدًا",
    "In {n} days": "الأيام المتبقية: {n}",
    "{when}, {date}": "{when}، {date}",
    "Refreshed: 1 lot near expiry{where}": "تم التحديث: تشغيلة واحدة قريبة الانتهاء{where}",
    "Refreshed: {n} lots near expiry{where}": "تم التحديث. التشغيلات القريبة الانتهاء{where}: {n}",
    " in {store}": " في {store}",
    "1 past its date": "منها واحدة انتهت صلاحيتها",
    "{n} past their date": "منها منتهية الصلاحية: {n}",
    "{n} due today": "تنتهي اليوم: {n}",
    ", ": "، ",
    # Block these batches
    "Recall": "السحب",
    "Add the lots the regulator names (1 to 100) to the notice, save it, then press again.":
        "أضف إلى الإشعار التشغيلات التي تذكرها الجهة الرقابية (من 1 إلى 100)، واحفظه، ثم اضغط مرة أخرى.",
    "blocked": "أُوقفت",
    "already blocked": "موقوفة مسبقًا",
    "not found": "غير موجودة",
    "not blocked: no expiry date (enter the pack's, then press again)": "لم تُوقف: بلا تاريخ انتهاء (أدخل المطبوع على العبوة، ثم اضغط مرة أخرى)",
    "not blocked: the shop refused the change": "لم تُوقف: رفض iVendNext التغيير",
    "not blocked: changed meanwhile, press again": "لم تُوقف: تغيّرت في هذه الأثناء، اضغط مرة أخرى",
    "{n} {outcome}": "{outcome}: {n}",
    "Blocked 1 lot": "أُوقفت تشغيلة واحدة",
    "Blocked {n} lots": "التشغيلات التي أُوقفت: {n}",
    "Stock found in 1 store": "وُجد مخزون في مستودع واحد",
    "Stock found in {n} stores": "المستودعات التي وُجد فيها مخزون: {n}",
    "No stock found": "لم يُعثر على مخزون",
    "{sales} sales to {people} customers": "عمليات البيع: {sales}، العملاء: {people}",
    "{sales} sales to 1 customer": "عمليات البيع: {sales}، لعميل واحد",
    "1 sale to {people} customers": "عملية بيع واحدة، العملاء: {people}",
    "1 sale to 1 customer": "عملية بيع واحدة لعميل واحد",
    "customers not traced at {depth} depth": "لا يُتتبَّع العملاء على مستوى {depth}",
    "Consumer": "المستهلك",
    "Retail": "التجزئة",
    "Wholesale": "الجملة",
    ". {found}; {who}.": ". {found}؛ {who}.",
    # Move to quarantine
    "Move to quarantine": "النقل إلى الحجر",
    "List your quarantine stores in Expiry and recall settings, then press again.":
        "أدرج مخازن الحجر في إعدادات انتهاء الصلاحية والسحب، ثم اضغط مرة أخرى.",
    "list {store} as a quarantine store in the settings": "أدرج {store} كمخزن حجر في الإعدادات",
    "name a quarantine store on Recall store progress": "حدّد مخزن حجر في سجل تقدّم السحب في المستودع",
    "Recall {notice}: moved to quarantine by Expiry and recall.": "السحب {notice}: نقله إلى الحجر تطبيق انتهاء الصلاحية والسحب.",
    "the transfer was refused or not answered; press Move to quarantine again": "رُفض التحويل أو لم يصل رد؛ اضغط «النقل إلى الحجر» مرة أخرى",
    " and 1 more store": " ومستودع آخر",
    " and {n} more stores": " ومستودعات أخرى ({n})",
    " and 1 more lot": " وتشغيلة أخرى",
    " and {n} more lots": " وتشغيلات أخرى ({n})",
    "Moved ": "نُقل ",
    "{n} from {store}": "{n} من {store}",
    " into {store}": " إلى {store}",
    ", and 1 more store": "، ومستودع آخر",
    ", and {n} more stores": "، ومستودعات أخرى ({n})",
    "{n} in {stores} stores": "{n} (عدد المستودعات: {stores})",
    "Moved {n} from {stores} stores into {store}": "نُقل {n} إلى {store} (عدد المستودعات: {stores})",
    "their quarantine stores": "مخازن الحجر الخاصة بها",
    "Lot {lots} is not blocked again: press Block these batches now.": "لم يُعَد إيقاف التشغيلة {lots}: اضغط «إيقاف هذه التشغيلات» الآن.",
    "Not moved: {stores}.": "لم يُنقل: {stores}.",
    "Reserved by a sale to be collected later, so carry them to quarantine by hand: {stores}.":
        "محجوز لبيع سيُستلم لاحقًا، فانقله إلى الحجر يدويًا: {stores}.",
    "Sold on a till day still open, so left in place": "بيع في يوم عمل ما زال مفتوحًا، فبقي مكانه",
    "Given back on a till day still open": "أُرجع في يوم عمل ما زال مفتوحًا",
    "Press again after the day's close.": "اضغط مرة أخرى بعد إغلاق يوم العمل.",
    "Each store is on Recall store progress.": "تجد كل مستودع في سجل تقدّم السحب في المستودع.",
    "No stock of these lots is left outside quarantine.": "لم يبقَ مخزون من هذه التشغيلات خارج الحجر.",
    # Prepare the disposal
    "Prepare the disposal": "تجهيز الإتلاف",
    "None of these lots is in a quarantine store yet: press Move to quarantine first.":
        "لا توجد أي من هذه التشغيلات في مخزن حجر بعد: اضغط «النقل إلى الحجر» أولًا.",
    "Given back on a till day still open: {stores}. After the day's close press Move to quarantine, then Prepare the disposal.":
        "أُرجع في يوم عمل ما زال مفتوحًا: {stores}. بعد إغلاق يوم العمل اضغط «النقل إلى الحجر»، ثم «تجهيز الإتلاف».",
    "No stock of these lots is left, so there is nothing to destroy.": "لم يبقَ مخزون من هذه التشغيلات، فلا شيء لإتلافه.",
    " Taken off the stock by {entries}.": " أُخرج من المخزون بالقيد: {entries}.",
    "{record} is open: its visit is recorded, so press Make stock entry.": "السجل {record} مفتوح أمامك: سُجّلت زيارته، فاضغط «إنشاء قيد المخزون».",
    "{record} is open, at {stage}: Make stock entry shows only at Visit recorded.":
        "السجل {record} مفتوح أمامك في حالة {stage}: لا يظهر «إنشاء قيد المخزون» إلا في حالة «سُجّلت الزيارة».",
    "{record} is open: set each line's count to what was destroyed (the counts lock at Record the visit), record the regulator's visit, "
    "then press Make stock entry.":
        "السجل {record} مفتوح أمامك: اجعل كمية كل سطر ما أُتلف فعلًا (تُقفل الكميات عند «تسجيل الزيارة»)، وسجّل الزيارة، ثم اضغط «إنشاء قيد المخزون».",
    "{n} of lot {lot}": "{n} من التشغيلة {lot}",
    "{n} of {lots} lots": "{n} (عدد التشغيلات: {lots})",
    "{n} on 1 line": "{n} في سطر واحد",
    "{n} on {lines} lines": "{n} (عدد الأسطر: {lines})",
    ": lists {listed}, the store now holds {held}": ": في السجل {listed}، وفي المستودع الآن {held}",
    "; visit recorded": "؛ سُجّلت الزيارة",
    "; at {stage}": "؛ في حالة {stage}",
    "Prepared {records}.": "جُهّز: {records}.",
    "Already prepared, its stock entry not yet made: {records}.": "جُهّز من قبل ولم يُنشأ قيد مخزونه بعد: {records}.",
    # Make stock entry
    "Make stock entry": "إنشاء قيد المخزون",
    "Already taken off the stock by {entry}.": "سبق إخراجه من المخزون بالقيد {entry}.",
    "{record} cannot be issued: {why}.": "لا يمكن صرف {record} من المخزون: {why}.",
    "A wrong line after the visit: your administrator deletes this record, then press Prepare the disposal again.":
        "إذا كان سطر خاطئًا بعد الزيارة: يحذف مسؤول النظام هذا السجل، ثم اضغط «تجهيز الإتلاف» مرة أخرى.",
    "Disposal {record}: issued by Expiry and recall.": "الإتلاف {record}: صرفه من المخزون تطبيق انتهاء الصلاحية والسحب.",
    "line {i} has no item or no count": "السطر {i} بلا صنف أو بلا كمية",
    "line {i} names no lot of {item}": "السطر {i} لا يحدد تشغيلة {item}",
    "no line has a count above 0": "لا يوجد سطر كميته أكبر من 0",
    "{store} holds {held} of lot {lot}, not {qty}": "في {store} من التشغيلة {lot} مقدار {held}، لا {qty}",
    "Lot {lots} is not blocked again: press Block these batches on its notice now.":
        "لم يُعَد إيقاف التشغيلة {lots}: اضغط «إيقاف هذه التشغيلات» في إشعارها الآن.",
    "iVendNext did not answer in time, so it may not have been taken off the stock. Press Make stock entry again to check.":
        "لم يردّ iVendNext في الوقت المحدد، وربما لم يُخرَج من المخزون. اضغط «إنشاء قيد المخزون» مرة أخرى للتحقق.",
    "iVendNext refused to take it off the stock. Check that {store} still holds each line's lot and count, then press again.":
        "رفض iVendNext إخراجه من المخزون. تأكد أن {store} ما زال يحتوي تشغيلة كل سطر وكميته، ثم اضغط مرة أخرى.",
    "Took {lots} off the stock of {store} ({entry}).": "أُخرج من مخزون {store}: {lots} ({entry}).",
    # any button
    "Expiry and recall is not set up yet: no key from this shop has reached it. Ask your manager to check that the app's user has its key and, "
    "if the site could not reach the app, or a key was lost or changed, to press Connect again on the app.":
        "تطبيق انتهاء الصلاحية والسحب غير مُعدّ بعد: لم يصله مفتاح من هذا الموقع. اطلب من مديرك التأكد من أن لمستخدم التطبيق مفتاحه، "
        "وأن يضغط Connect مرة أخرى في التطبيق إذا تعذّر الوصول إليه أو فُقد المفتاح أو تغيّر.",
    "Expiry and recall may not read or change what it needs. Ask your manager to check the app's user and its role.":
        "لا يُسمح لتطبيق انتهاء الصلاحية والسحب بقراءة ما يحتاج إليه أو تغييره. اطلب من مديرك مراجعة مستخدم التطبيق ودوره.",
    " Then press Connect again on the app.": " ثم اضغط Connect مرة أخرى في التطبيق.",
    "The record was changed while the app worked. Reload it and press again.": "تغيّر السجل أثناء عمل التطبيق. أعد تحميله واضغط مرة أخرى.",
}


WORDS = {"ar": AR}
