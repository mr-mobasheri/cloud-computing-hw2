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

`compose.yaml` دو سرویس دارد: `app` (همان سرویس صف) و `proxy` (nginx). فقط `proxy` به port
میزبان وصل می‌شود و درخواست‌ها را بین نسخه‌های `app` پخش می‌کند؛ تنظیماتش در `nginx.conf`
است. سرویس روی `http://localhost:<APP_PORT>` جواب می‌دهد و `queue-data` روی `/data` mount
می‌شود، پس با حذف container داده‌ها از بین نمی‌روند. برای متوقف کردن سرویس `Ctrl+C` را بزنید
و برای حذف containerها این دستور را اجرا کنید (volume باقی می‌ماند):

```
docker compose down
```

## سه نسخه پشت proxy و آزمایش همزمانی

```
cd part2
docker compose up -d --build --scale app=3
docker compose ps
python tools/concurrent_join.py --url http://localhost:8000 --drain
```

آزمایش را روی صف خالی اجرا کنید. اگر صف داده دارد، اول containerها را حذف و volume را پاک
کنید تا دوباره خالی ساخته شود:

```
docker compose down
docker volume rm queue-data
```

اینکه درخواست‌ها به کدام نسخه رفته‌اند در log هر نسخه و در log پروکسی (`upstream=`) دیده می‌شود:

```
docker compose logs --tail 3 app
docker compose logs proxy
```

## قفل فایل صف

چند نسخۀ `app` یک فایل `queue.txt` مشترک دارند. هر بار `join` یا `take` فایل قفل جدا `queue.lock`
را در همان پوشه باز می‌کند، قفل انحصاری می‌گیرد و کل کار (خواندن، تغییر دادن و نوشتن) زیر همین
قفل انجام می‌شود. نوشتن اتمیک است: نتیجه اول در یک فایل موقت یکتا در همان پوشه نوشته می‌شود و بعد
با `os.replace` جایگزین فایل صف می‌شود.

قفل با `fcntl.flock` گرفته می‌شود. این ماژول در ویندوز نیست، بنابراین روی ویندوز همان قفل با
`msvcrt` گرفته می‌شود تا تست‌ها بدون Docker هم اجرا شوند.

## آزمایش دستی با Postman

در Postman فایل `postman/lab-queue.postman_collection.json` را import کنید.
متغیر `baseUrl` همان `http://localhost:<APP_PORT>` است و درخواست‌ها را از بالا به پایین بفرستید.

## نسخۀ امتیازی (Redis و Prometheus)

در فایل `compose.bonus.yaml` صف به جای فایل متنی داخل `Redis` (با AOF و `appendfsync everysec`)
نگهداری می‌شود و متریک‌های `app` (مسیر `/metrics`) و `redis_exporter` توسط `Prometheus`
جمع‌آوری می‌شوند. مقدار `REDIS_PASSWORD` را در فایل `.env` قرار دهید و سپس اجرا کنید:

```
cd part2
docker compose -f compose.bonus.yaml up -d --build --scale app=3
docker compose -f compose.bonus.yaml ps
```

رابط وب Prometheus روی `http://localhost:9090` در دسترس است. برای متوقف کردن و حذف containerها:

```
docker compose -f compose.bonus.yaml down
```

