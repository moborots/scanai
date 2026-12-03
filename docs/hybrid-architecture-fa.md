# معماری ترکیبی MoboScanAI

## اجزا
- `desktop/MoboScanAI.Wpf`: رابط دسکتاپ C# WPF روی .NET 8.
- `engine/scanai_engine`: سرویس محلی Python/FastAPI روی `127.0.0.1:8765`.
- SQLite: ذخیره پروژه‌ها، اسناد، فیلدهای استخراج‌شده و وضعیت بازبینی (مرحله بعد).
- Excel: خروجی XLSX از داده‌های تأییدشده (API اولیه آماده).

## اجرای توسعه

ترمینال اول:
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r engine/requirements.txt
python -m uvicorn engine.scanai_engine.main:app --host 127.0.0.1 --port 8765
```

ترمینال دوم:
```powershell
dotnet run --project desktop/MoboScanAI.Wpf/MoboScanAI.Wpf.csproj
```

## API
- `GET /health`: سلامت سرویس.
- `POST /v1/preprocess`: دریافت تصویر و برگرداندن PNG اصلاح‌شده.
- `POST /v1/ocr`: فعلاً پاسخ 501 می‌دهد تا موتور OCR واقعی اضافه شود؛ متن ساختگی تولید نمی‌کند.
- `POST /v1/export/xlsx`: ساخت فایل Excel از ردیف‌های داده.

## حریم خصوصی و محدودیت‌ها
سرویس فقط روی loopback اجرا می‌شود و تصویر را به سرویس بیرونی ارسال نمی‌کند. نسخه فعلی OCR فارسی، تشخیص دست‌خط و احراز اصالت امضا را پیاده‌سازی نکرده است. تشخیص/مقایسه امضا در آینده صرفاً شباهت تصویری را گزارش می‌کند و اثبات هویت یا اصالت حقوقی نیست.
