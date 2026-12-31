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
    """From here on this thread says everything in ``lang`` (*ar-EG* is *ar*); a function is asked for it at the first sentence."""
    _now.lang = lang if callable(lang) else str(lang or "").replace("_", "-").split("-")[0].lower()


def spoken() -> str:
    if callable(getattr(_now, "lang", "")):
        speak(_now.lang())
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
    # at the till
    "{customer} cannot buy on {payer}.": "لا يمكن للعميل {customer} الشراء على حساب {payer}.",
    "{customer} has no cover with {payer} today.": "ليس للعميل {customer} تغطية من {payer} اليوم.",
    "{plan} is not active today.": "الخطة {plan} غير سارية اليوم.",
    "{plan} is priced in another currency than this sale.": "عملة الخطة {plan} غير عملة هذا البيع.",
    "{plan} prices its sales on {plan_list}: pick the cover again, or put the invoice on that list.":
        "تُسعَّر مبيعات الخطة {plan} بقائمة {plan_list}: اختر التغطية مرة أخرى، أو ضع الفاتورة على تلك القائمة.",
    "{item} is not on {payer}'s list: the customer pays it.": "الصنف {item} ليس في قائمة {payer}: يدفعه العميل.",
    "{item} has no price on {payer}'s list: the customer pays it.": "الصنف {item} بلا سعر في قائمة {payer}: يدفعه العميل.",
    "{item} is not covered by {plan}: the customer pays it.": "الصنف {item} لا تغطيه الخطة {plan}: يدفعه العميل.",
    "{plan} covers {limit} of {item} on one sale: the customer pays the rest.":
        "تغطي الخطة {plan} من {item} في البيع الواحد: {limit}. ويدفع العميل الباقي.",
    "A sale {payer} paid part of is returned whole: return every line it paid for.":
        "البيع الذي دفعت {payer} جزءًا منه يُرجَع كاملًا: أرجِع كل سطر دفعت فيه.",
    "{plan} pays nothing on this sale: the customer pays it all.": "لا تدفع الخطة {plan} شيئًا من هذا البيع: يدفعه العميل كله.",
    "{plan} covers {limit} of {item} for one customer{days}: the customer pays the rest.":
        "تغطي الخطة {plan} من {item} للعميل الواحد{days}: {limit}. ويدفع العميل الباقي.",
    " in {n} days": " (المدة بالأيام: {n})",
    "{more} more of {item} to buy on {plan} before one is free: the customer pays it.":
        "المتبقي شراؤه من {item} على الخطة {plan} قبل المجاني: {more}. يدفع العميل هذا.",
    "The next {item} is free on {plan}: the customer pays this one.": "عبوة {item} التالية مجانية على الخطة {plan}: يدفع العميل هذه.",
    "{plan} has no allowance left for this customer this month: they pay it all.": "لم يبقَ للعميل رصيد هذا الشهر على الخطة {plan}: يدفع البيع كله.",
    "{left} {currency} left this month on {plan}: the customer pays the rest.": "المتبقي هذا الشهر على الخطة {plan} هو {left} {currency}: يدفع العميل الباقي.",
    "{payer} did not approve: {sentence}.": "لم توافق {payer}: {sentence}.",
    "Waiting for {payer} to decide. Hold the sale, or press Payer again in a few minutes.":
        "بانتظار قرار {payer}. علّق البيع، أو اضغط «جهة دافعة» مرة أخرى بعد دقائق.",
    "{payer} did not approve it: {sentence}.": "لم توافق {payer} عليه: {sentence}.",
    "{payer} did not approve it.": "لم توافق {payer} عليه.",
    "{payer} approved: {approval}.": "وافقت {payer}: {approval}.",
    "a payer": "جهة دافعة",
    "the payer": "الجهة الدافعة",
    "The customer": "العميل",
    "The plan": "الخطة",
    "A returned line is not on the sale.": "السطر المُرجع ليس في هذا البيع.",
    "More is returned than the sale still holds.": "الكمية المُرجعة أكبر مما بقي في البيع.",
    # the practice insurer
    "the cover of this member has ended": "انتهت تغطية هذا المستفيد",
    "it needs a letter from the doctor": "يحتاج إلى خطاب من الطبيب",
    "half of it is approved": "تمت الموافقة على نصفه",
    "it gave no reason": "بلا ذكر سبب",
    # a claim
    "Ready": "جاهزة", "Incomplete": "غير مكتملة", "Submitted": "مُرسَلة", "Accepted": "مقبولة", "Rejected": "مرفوضة",
    "Resubmitted": "أُعيد إرسالها", "Paid": "مدفوعة", "Short paid": "مدفوعة دون المستحق", "Billed to patient": "محمَّلة على المريض",
    "Returned": "مُرتجَعة",
    # read back from a record: keep the old words in ``every`` if you ever change this
    "Unmatched": "غير مُطابَق",
    "no plan member when the claim was made (its number ended in {label})": "لم يوجد مستفيد عند إنشاء المطالبة (كان رقمه ينتهي بـ {label})",
    "the member number": "رقم العضوية",
    "the card serial number": "الرقم التسلسلي للبطاقة",
    "the prescription": "الوصفة الطبية",
    "the GTIN of line {line} ({item})": "رمز GTIN للسطر {line} ({item})",
    "the dose and frequency of line {line} ({item})": "الجرعة وعدد مرات الاستعمال للسطر {line} ({item})",
    "a line the payer pays part of": "سطر تدفع الجهة الدافعة جزءًا منه",
    "A claim that is {status} cannot become {to}.": "حالة المطالبة {status}، ولا يمكن أن تصبح {to}.",
    "A rejected claim keeps the payer's reason.": "يجب ذكر سبب الجهة الدافعة في المطالبة المرفوضة.",
    "Nothing is left to claim: all of it came back.": "لم يبقَ ما يُطالَب به: أُرجع كله.",
    "The claim still lacks: {missing}.": "ما زال ينقص المطالبة: {missing}.",
    "Nothing is left to bill back to the patient.": "لم يبقَ شيء لتحميله على المريض.",
    " Press Settle as it stands to close the claim.": " اضغط «تسويتها على حالها» لإقفال المطالبة.",
    "{status} (still {due} due)": "{status} (المتبقي {due})",
    "{to} recorded on a claim that is {status}: check it": "سُجّل «{to}» على مطالبة حالتها «{status}»: راجعها",
    " (paid more than was due)": " (دُفع أكثر من المستحق)",
    "rejected by the payer": "رفضتها الجهة الدافعة",
    "claim not paid": "مطالبة غير مدفوعة",
    # Build claims
    "Third-party payer": "الجهة الدافعة الخارجية",
    " and {n} more": " وغيرها ({n})",
    "{made} claims made, {reduced} reduced by returns, {failed} failed.": "المطالبات المُنشأة: {made}، المخفَّضة بالمرتجعات: {reduced}، المتعذّرة: {failed}.",
    " More sales are waiting: press again.": " هناك مبيعات أخرى تنتظر: اضغط مرة أخرى.",
    " Will be tried again: {sales}.": " ستُعاد المحاولة: {sales}.",
    " Plan member gone, so no member number on the claim of {sales}.": " حُذف المستفيد، فلا رقم عضوية في مطالبة {sales}.",
    # Make the claims file
    "{batch} is complete: its last {n} claims are marked sent. If you have not sent it, download {batch}.csv from its attachments, "
    "or copy The file (CSV), and send it.":
        "اكتمل {batch}: عُلّمت آخر مطالباته ({n}) مُرسَلة. إن لم ترسله بعد، فنزّل {batch}.csv من مرفقاته أو انسخ «الملف (CSV)»، وأرسله.",
    " More claims are ready: press again.": " هناك مطالبات أخرى جاهزة: اضغط مرة أخرى.",
    "No file yet: {n} returns were put on their claims and {left} are left. Press again.":
        "لا ملف بعد: المرتجعات التي سُجّلت على مطالباتها {n}، والمتبقي {left}. اضغط مرة أخرى.",
    " {n} taken out: their sale was cancelled.": " استُبعد لإلغاء البيع: {n}.",
    " {n} left out: the payer has paid them.": " استُبعد لأن الجهة الدافعة دفعته: {n}.",
    " Returns put on their claims first: {n}.": " المرتجعات التي سُجّلت أولًا على مطالباتها: {n}.",
    "No claim of {payer} is ready.": "لا توجد مطالبة جاهزة للجهة {payer}.",
    "{n} claims in {batch}, {total} to claim. ": "عدد المطالبات في {batch}: {n}، والمبلغ المطالَب به {total}. ",
    "Download {batch}.csv from its attachments and send it to the payer.": "نزّل {batch}.csv من مرفقاته وأرسله إلى الجهة الدافعة.",
    "Copy its file from The file (CSV) and send it to the payer.": "انسخ محتواه من «الملف (CSV)» وأرسله إلى الجهة الدافعة.",
    " More claims are ready: press again for the next file.": " هناك مطالبات أخرى جاهزة: اضغط مرة أخرى للملف التالي.",
    "{n} claims of {batch} are not marked sent yet: press Make the claims file again before you send it.":
        "مطالبات في {batch} لم تُعلَّم مُرسَلة بعد: {n}. اضغط «إنشاء ملف المطالبات» مرة أخرى قبل إرساله.",
    # Make a sponsor report
    "No claim of {plan} in the last {n} months. Press Build claims first.": "لا توجد مطالبة للخطة {plan} في آخر {n} شهرًا. اضغط «إنشاء المطالبات» أولًا.",
    "{report} is made: {n} months of {plan}. ": "أُنشئ التقرير {report}: آخر {n} شهرًا للخطة {plan}. ",
    "Open it under Sponsor reports to download its file.": "افتحه في تقارير الراعي لتنزيل ملفه.",
    "Copy its file from The report (CSV).": "انسخ محتواه من «التقرير (CSV)».",
    " A sale counts once Build claims has made its claim.": " يُحتسب البيع بعد أن ينشئ «إنشاء المطالبات» مطالبته.",
    # Match
    "{matched} of {n} lines matched.": "الأسطر المطابَقة: {matched} من {n}.",
    " 1 claim left: press Match again.": " بقيت مطالبة واحدة: اضغط «مطابقة» مرة أخرى.",
    " {n} claims left: press Match again.": " المطالبات المتبقية: {n}. اضغط «مطابقة» مرة أخرى.",
    " 1 line names no claim of this payer: correct, save and press Match again.":
        " سطر واحد لا يذكر مطالبة لهذه الجهة الدافعة: صحّحه واحفظ واضغط «مطابقة» مرة أخرى.",
    " {n} lines name no claim of this payer: correct, save and press Match again.":
        " أسطر لا تذكر مطالبة لهذه الجهة الدافعة: {n}. صحّحها واحفظ واضغط «مطابقة» مرة أخرى.",
    " {n} more claims changed.": " مطالبات أخرى تغيّرت: {n}.",
    "the payer's share": "حصة الجهة الدافعة",
    "Received": "المبلغ المستلم",
    "{what} was {had}, now {now}": "{what}: كان {had} وأصبح {now}",
    " and ": " و",
    "{claim} is {status}": "حالة المطالبة {claim}: {status}",
    ", already billed to the customer: check it": "، وقد حُمّلت على العميل من قبل: راجعها",
    # Settle as it stands, Bill to the customer
    "Nothing was billed: {why}. Check the claim, then press again if it is still to bill.":
        "لم يُحمَّل شيء: {why}. راجع المطالبة، ثم اضغط مرة أخرى إذا كان تحميلها ما زال مطلوبًا.",
    "Nothing was settled: {why}. Check the claim, then press again if it is still to settle.":
        "لم تُسوَّ المطالبة: {why}. راجعها، ثم اضغط مرة أخرى إذا كانت تسويتها ما زالت مطلوبة.",
    "Nothing was billed: {remittance} has a line for this claim that is not matched as it stands now. Open {remittance}, press Match, "
    "then press again if it is still to bill.":
        "لم يُحمَّل شيء: في {remittance} سطر لهذه المطالبة لم يُطابَق بوضعه الحالي. افتح {remittance} واضغط «مطابقة»، ثم اضغط مرة أخرى إذا كان تحميلها ما زال مطلوبًا.",
    "Nothing was settled: {remittance} has a line for this claim that is not matched as it stands now. Open {remittance}, press Match, "
    "then press again if it is still to settle.":
        "لم تُسوَّ المطالبة: في {remittance} سطر لها لم يُطابَق بوضعه الحالي. افتح {remittance} واضغط «مطابقة»، ثم اضغط مرة أخرى إذا كانت تسويتها ما زالت مطلوبة.",
    "Only a short-paid claim is settled as it stands.": "لا تُسوّى على حالها إلا المطالبة المدفوعة دون المستحق.",
    "Your POS app has no payer door yet: nothing was billed.": "إصدار نقطة البيع لديك لا يدعم الجهة الدافعة بعد: لم يُحمَّل شيء.",
    "Nothing was billed: {why}": "لم يُحمَّل شيء: {why}",
    "The payer door refused it.": "رفضته نقطة البيع.",
    "The payer door booked nothing: the claim is unchanged.": "لم يُرحَّل شيء في نقطة البيع: المطالبة لم تتغير.",
    "{amount} is owed by the customer again, on their own sale.": "أصبح {amount} مستحقًا على العميل من جديد، على البيع الخاص به.",
    "No key from this shop has reached this app yet. Check that the app's user has its key and, if the site could not reach the app, or a key was "
    "lost or changed, press Connect again.":
        "لم يصل إلى هذا التطبيق مفتاح من هذا الموقع بعد. تأكد من أن لمستخدم التطبيق مفتاحه، واضغط Connect مرة أخرى إذا تعذّر الوصول إلى التطبيق أو فُقد المفتاح أو تغيّر.",
}


WORDS = {"ar": AR}
