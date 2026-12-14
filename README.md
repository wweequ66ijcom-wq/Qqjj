# SCORPION Mossmoon Bot

يدعم عرض خدمات Mossmoon والرصيد وخطوط واتساب واستهلاك Enrichment والبحث عن Username عبر واجهة API الرسمية.

متغيرات الاستضافة:
- TELEGRAM_BOT_TOKEN
- MOSSMOON_API_KEY (مفتاح جديد، لا تضعه داخل الكود)
- MOSSMOON_LINE_ID (معرّف خطك من لوحة Mossmoon)
- OWNER_ID

ملف التشغيل: bot.py
التبعيات: requirements.txt

الأوامر: /start /services /balance /lines /enrichment /lookup @username [PIN]

تظهر phone_e164 فقط إذا أتاح واتساب الرقم؛ قد تكون null. لا يحوّل البرنامج WhatsApp ID أو LID إلى رقم بالتخمين. الإصدار للاستعلام فقط ولا ينشئ خطوطاً مدفوعة ولا يرسل رسائل ولا ينفذ مدفوعات.
