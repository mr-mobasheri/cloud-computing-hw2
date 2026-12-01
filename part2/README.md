# صف نوبت آزمایشگاه

یک سرویس ساده با Python که صف نوبت آزمایشگاه را در یک فایل متنی نگه می‌دارد.
فایل صف `DATA_DIR/queue.txt` است و در هر خط آن یک اسم قرار دارد.

## مسیرها

| مسیر | روش | بدنه درخواست | پاسخ |
|---|---|---|---|
| `/health` | GET | ندارد | `200` و متن `ok` |
| `/join` | POST | `{"name": "Ali"}` | `200` و شماره نوبت، یا `400` اگر اسم قبول نشود |
| `/next` | POST | ندارد | `200` و اسم نفر بعدی، یا `404` و متن `empty` |

پاسخ‌ها متن ساده هستند، نه JSON. شماره نوبت یعنی تعداد اسم‌های داخل فایل بعد از اضافه شدن.

## اجرای تست‌ها

```
cd part2
python -m pip install -r requirements-dev.txt
pytest
```

تست‌ها به Docker نیاز ندارند و `pytest` نباید داخل image نصب شود.

## اجرا با Docker Compose

`port` میزبان در فایل `.env` و با متغیر `APP_PORT` تعیین می‌شود. این فایل در مخزن نیست؛
یک بار آن را از روی نمونه بسازید و بعد سرویس را بالا بیاورید:

```
cd part2
Copy-Item .env.example .env
docker compose up --build
```

سرویس روی `http://localhost:<APP_PORT>` بالا می‌آید و `queue-data` روی `/data` mount می‌شود،
پس با حذف container داده‌ها از بین نمی‌روند. برای متوقف کردن سرویس `Ctrl+C` را بزنید و برای
حذف containerها این دستور را اجرا کنید (volume باقی می‌ماند):

```
docker compose down
```

## آزمایش دستی با Postman

در Postman فایل `postman/lab-queue.postman_collection.json` را import کنید.
متغیر `baseUrl` همان `http://localhost:<APP_PORT>` است و درخواست‌ها را از بالا به پایین بفرستید.
