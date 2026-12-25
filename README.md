# STG Dashboard

Dashboard รถ/เครื่องจักร (ค่าซ่อม น้ำมัน ชั่วโมงทำงาน MTBF/MTTR) เขียนใหม่จากโปรเจกต์ `djangodashboard`
(Django + Bootstrap 5) เป็น **Django REST Framework + React (TypeScript)**

```
backend/    Python 3.9.5 + Django 4.2.29 + DRF 3.14  (ใช้ฐานข้อมูล djangodashboarddb ตัวเดิม)
frontend/   React 19 + TypeScript + Vite + Tailwind v4 + shadcn/ui
```

## เริ่มใช้งาน (dev)

เปิด MySQL ใน XAMPP ก่อน แล้วรัน 2 terminal:

```bash
cd backend && uv run python manage.py runserver 8003
```

```bash
cd frontend && npm install && npm run dev
```

เปิด http://localhost:5173 — Vite ส่ง `/api`, `/admin`, `/static` ต่อไปที่ Django (8003)
จึงอยู่ origin เดียวกัน ใช้ session cookie ได้โดยไม่ต้องตั้ง CORS

## Frontend

| เรื่อง | ใช้ |
|---|---|
| UI | Tailwind v4 + shadcn/ui (Radix), ฟอนต์ Geist + Noto Sans Thai |
| ข้อมูลจาก API | TanStack Query + openapi-fetch (type สร้างจาก schema ของ DRF) |
| Routing | React Router — ตัวกรอง dashboard เก็บใน URL (`?company=&car_dep=&car_type=&car_id=`) |
| ฟอร์ม | React Hook Form + Zod |
| กราฟ | react-apexcharts (ชุดสีเดิมที่ตรวจสำหรับคนตาบอดสีแล้ว) |
| Excel | SheetJS 0.20.3 จาก cdn.sheetjs.com (เวอร์ชันบน npm เก่าและมีช่องโหว่) |

API เปลี่ยนเมื่อไร ให้สร้าง type ใหม่:

```bash
cd frontend && npm run gen:api   # backend/schema.yml -> src/api/schema.d.ts
```

ตรวจโค้ด: `npm run typecheck`, `npm run lint`, `npm run build`

```
src/api/          client (CSRF อัตโนมัติ), hooks ของ TanStack Query, schema.d.ts (generated)
src/layout/       RequireAuth, AppLayout (sidebar), CompanySwitcher
src/pages/auth/   login, ลืมรหัสผ่าน, ตั้งรหัสผ่านใหม่ (/reset-password/:uid/:token)
src/pages/dashboard/  KPI, ตารางรถ, ความถี่การเสีย (MTBF/MTTR), กราฟ 9 ตัว
src/lib/          ตัวกรองใน URL, format ตัวเลข, export Excel
```

## Backend

ต้องมี Python 3.9.5, [uv](https://docs.astral.sh/uv/) และ MariaDB/MySQL (XAMPP) ที่มีฐาน `djangodashboarddb`

เวอร์ชันของ Python และแพ็กเกจล็อกให้ตรงกับ `djangostock` / `djangoweight`
(Django 4.2.29, DRF 3.14.0, django-filter 2.4.0, django-import-export 2.6.1, mysqlclient 2.0.3,
whitenoise 5.3.0 ฯลฯ) ยกเว้น gunicorn 23.0.0 (20.1.0 มีช่องโหว่ HTTP request smuggling) — ดู `backend/pyproject.toml`
ถ้าจะใช้ pip แทน uv: `py -3.9 -m venv .venv` แล้ว `.venv\Scripts\pip install -r requirements.txt`
(อัปเดต `requirements.txt` ทุกครั้งที่แก้ dependency ด้วยคำสั่งในบรรทัดแรกของไฟล์)

```bash
cd backend
cp .env.example .env
uv sync
uv run python manage.py migrate      # ฐานเดิม: แค่สร้างตารางของ app ใหม่ (ถ้ามี)
uv run python manage.py runserver 8003
```

- Swagger: http://localhost:8003/api/docs/
- Admin:   http://localhost:8003/admin/

> ใช้พอร์ต 8003 เพราะ `MAINTENANCE_API_BASE` (webstock บนเครื่อง) ใช้ 8000 อยู่

ทดสอบและ lint:

```bash
uv run pytest
uv run ruff check . && uv run ruff format .
```

### รายงานสรุปทางอีเมล (PDF)

ส่งรายงานรายสัปดาห์ (จันทร์–อาทิตย์ที่แล้ว) และรายเดือน (เดือนที่แล้ว) พร้อมไฟล์ PDF
ใช้ข้อมูลชุดเดียวกับหน้า Machine Maintenance: ในเมลเทียบค่าซ่อมบำรุงและน้ำมันรายแห่งกับช่วงก่อน
ไฟล์แนบ = รายงานผู้บริหาร PDF (สำหรับนำเสนอ) แบบเดียวกับปุ่มส่งออกบนหน้านั้น แสดงยอดของช่วงที่รายงาน
วาดฝั่ง backend ใน `dbapp/reports/pdf.py` ถ้าแก้รูปแบบใน `exec-pdf.ts` ต้องแก้ที่นี่ด้วย

- รายสัปดาห์เทียบกับสัปดาห์ก่อนหน้า · รายเดือนเทียบกับเดือนก่อนหน้าทั้งเดือน
- ปุ่ม "ส่งรายงานเดือนนี้" (เดือนยังไม่จบ) เทียบกับจำนวนวันเท่ากันของเดือนก่อน
- บาท/ตันมีเฉพาะรายงานเต็มเดือน เพราะยอดตันเก็บเป็นรายเดือน

1. ตั้งค่าอีเมลใน `.env` (`EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`)
2. เพิ่มผู้รับที่ Admin > **ผู้รับรายงานทางอีเมล** (เลือกรายสัปดาห์/รายเดือน และบริษัท ไม่เลือก = ทุกบริษัท)
   ในหน้ารายชื่อมีคำสั่ง "ส่งรายงาน…ตอนนี้" ไว้ส่งทดสอบให้คนที่เลือก
3. ดูหน้าตารายงานโดยไม่ส่งอีเมล:

   ```bash
   uv run python manage.py send_fleet_reports weekly --output reports/
   ```

4. ตั้งให้ส่งอัตโนมัติด้วย Windows Task Scheduler (สร้าง 2 งาน, Start in = โฟลเดอร์ `backend`):

   | งาน | Trigger | Program | Arguments |
   |---|---|---|---|
   | รายสัปดาห์ | Weekly, Monday 07:00 | `uv` | `run python manage.py send_fleet_reports weekly --sync` |
   | รายเดือน | Monthly, day 1, 07:00 | `uv` | `run python manage.py send_fleet_reports monthly --sync` |

   `--sync` ดึงข้อมูลล่าสุดจาก webstock ก่อน (ดึงไม่ได้ก็ยังส่งจากข้อมูลเดิม)
   รันซ้ำในช่วงเดียวกันจะไม่ส่งซ้ำ (ใช้ `--force` เพื่อส่งซ้ำ)
   วันจันทร์ที่ตรงกับวันที่ 1 คนที่รับทั้งสองแบบจะได้แค่รายเดือน (คนที่รับเฉพาะรายสัปดาห์ยังได้ตามปกติ)

### อัปเดตข้อมูลอัตโนมัติทุกวัน

คำสั่ง `sync_webstock` ดึงข้อมูลหลัก (รถ ชนิด แผนก ประเภทซ่อม) แล้วดึงข้อมูลสรุปย้อนหลัง 3 เดือน
(ใบแจ้งซ่อมดึงตั้งแต่ต้นปีก่อนเสมอ) รันตรงผ่าน Django บนเครื่อง server:
ไม่ต้องใช้ `SYNC_TOKEN` และไม่ต้องเปิด `runserver` ค้างไว้

```powershell
cd backend
uv run python manage.py sync_webstock              # ย้อนหลัง 3 เดือน (ใช้ตั้งเวลา)
uv run python manage.py sync_webstock --months 6   # ย้อนหลัง 6 เดือน
uv run python manage.py sync_webstock --full       # ตั้งแต่ 1 ม.ค. 2026 เหมือนปุ่ม "อัปเดต webstock"
```

ข้อมูลที่งานรายวันอัปเดต แยกตามหน้า (ตั้ง 2 งานคือ `sync_webstock` 06:00 และ `sync_webweight` 06:10 ก็ครบทุกหน้า):

| หน้า | ข้อมูล | คำสั่ง / ขั้น |
|---|---|---|
| Dashboard, Maintenance | ค่าซ่อม น้ำมัน ชั่วโมงทำงาน ใบแจ้งซ่อม ใบจ่ายอะไหล่ | `sync_webstock` (`repair`, `oil`, `work`, `maintenance`, `repair_docs` ...) |
| Mine PO Spend | ยอด PO | `sync_webstock` (`po_spend`) |
| Machine Maintenance | ยอดเบิกพัสดุแยกหมวด, บรรทัดใบเบิก, กลุ่มเครื่องจักร | `sync_webstock` (`issue`, `issue_lines`, `machine_group`) |
| Machine Maintenance | ตันโรงโม่ / ตันรายรถ (บาทต่อตัน) | `sync_webweight` |
| Mills | ชั่วโมงแผน/เดินเครื่อง เวลาสูญเสีย ตันตาชั่ง | `sync_webweight` |

พิมพ์ผลทีละขั้น (ผ่าน/ล้ม) ขั้นที่ดึงไม่ได้จะข้ามไปและเก็บข้อมูลเดิมไว้
แต่คำสั่งจะจบด้วย exit code 1 ให้ Task Scheduler แสดงว่ารอบนั้นไม่สำเร็จ (ดูสาเหตุใน output: `webstock API error ...`)

Windows Task Scheduler บนเครื่อง server (Create Task):

| ช่อง | ค่า |
|---|---|
| General | Run whether user is logged on or not |
| Trigger | Daily 06:00 (ก่อนรายงานอีเมล 07:00) |
| Program/script | `uv` (ถ้า Task Scheduler หาไม่เจอ ใส่ path เต็ม ดูได้จาก `(Get-Command uv).Source`) |
| Add arguments | `run python manage.py sync_webstock` |
| Start in | โฟลเดอร์ `backend` เช่น `C:\...leet-dashboardackend` (ต้องมี `.env` อยู่ในนี้) |

เก็บ log ไว้ดูย้อนหลัง: Program `cmd.exe`, Arguments
`/c uv run python manage.py sync_webstock >> logs\sync_webstock.log 2>&1` (สร้างโฟลเดอร์ `backend\logs` ก่อน)

ทดสอบงานที่ตั้งไว้: คลิกขวา > Run แล้วดูคอลัมน์ Last Run Result (`0x0` = สำเร็จทุกขั้น, `0x1` = มีขั้นที่ล้ม)

#### ข้อมูลการผลิตของโรงโม่ (webweight)

คำสั่ง `sync_webweight` ดึงบันทึกปฏิบัติงานการผลิต (ชั่วโมงแผน/เดินเครื่อง, เวลาสูญเสียแยกสาเหตุและเครื่องจักร,
เลขชั่วโมงเครื่อง, ตันจากตาชั่งโรงโม่) จาก API `/production/api/between/<start>/<end>/` ของ webweight
แยกจาก `sync_webstock` (webweight ล่ม งาน webstock ยังผ่าน)

1. Admin > Base API เพิ่มแถว `apiname` = `webweight` (URL, ชื่อผู้ใช้, รหัสผ่านของ webweight)
2. ครั้งแรกรัน `uv run python manage.py sync_webweight --full` (ตั้งแต่ 01/01/2026)
3. Admin > **จับคู่โรงโม่ webweight กับรถ/เครื่องจักร** เลือก **บริษัทใน dashboard** ก่อน
   (SLC = S1 ศิลาชัย และ JOB = J1 เจ.โอ.บี sync เติมให้เอง) เพราะรหัสรถใช้ร่วมกันหลายบริษัท
   (SM1 มีทั้งศิลาชัยและเจ.โอ.บี) ช่องรถจะมีเฉพาะเครื่องจักรโรงโม่ของบริษัทนั้น แล้วเลือกรถให้แต่ละโรงโม่
   (เช่น 009PL โรงโม่ 1 SLC = ศิลาชัย SM1 โรงโม่1) และในหน้าโรงโม่นั้นเลือกรถให้เครื่องจักรแต่ละประเภท
   (เช่น Jaw Crusher ของโรงโม่ JOB = เจ.โอ.บี FM1 Jaw Crusher#1) หรือทำทีละหลายแถวที่
   Admin > **จับคู่เครื่องจักรในโรงโม่ webweight กับรถ/เครื่องจักร** — จับคู่ต่อโรงโม่ เพราะ Jaw Crusher มีทุกโรงโม่
   หมวดสาเหตุ (กระบวนการผลิต, คนผลิต, Uncontrol, ระบบมีปัญหา, บำรุงรักษา, ปัญหาอื่นๆ) ไม่ต้องจับคู่
   ช่องรถเลือกได้เฉพาะรถในแผนก "เครื่องจักรโรงโม่" คำสั่งจะพิมพ์รายชื่อโรงโม่และเครื่องจักรที่ยังไม่ได้จับคู่ทุกครั้ง
4. ตั้ง Task Scheduler อีกงาน Daily 06:10 Arguments `run python manage.py sync_webweight` (ย้อนหลัง 3 เดือน)
   รวมตันโรงโม่/ตันรายรถที่หน้า Machine Maintenance ใช้คำนวณบาทต่อตัน

ตัวเลขระดับโรงโม่ (ชั่วโมง/ตัน) ให้นับเฉพาะ `line = 1` โรงโม่ที่มีหลาย line บันทึกเวลาซ้ำกันทุก line
และตาชั่งไม่แยก line (`scale_tons` เท่ากันทุก line) — ช่อง `production_volume` ใน webweight ไม่มีใครกรอก

แท็บ **เครื่องจักรโรงโม่** ในหน้า Maintenance ใช้ชั่วโมงเดินเครื่องจาก webweight แทนบันทึกการใช้รถของ webstock
(ซึ่งไม่มีเลย) ตาราง `sum_production_work` สร้างใหม่ทั้งตารางหลัง sync และหลังแก้การจับคู่ใน Admin
รถระดับโรงโม่ได้ชั่วโมงของโรงโม่ เครื่องที่จับคู่ได้เลขชั่วโมงเครื่อง (ถ้าไม่มี ใช้ชั่วโมงของโรงโม่) วันที่เกิน 24 ชม. ไม่นับ
รถที่ยังไม่ได้จับคู่จะไม่มีชั่วโมง

#### เรียกผ่าน URL (แบบระบบเดิม)

`GET /update_summary_from_api/` (หรือ `/api/update_summary_from_api/`) ทำงานเหมือนคำสั่ง `sync_webstock`
ตามด้วย `sync_webweight` ย้อนหลัง 3 เดือน (ครบทุกหน้ารวม Machine Maintenance ในการเรียกครั้งเดียว)
ใช้ path เดียวกับระบบเดิม (djangodashboard) ต้องเปิด Django ค้างไว้

- **บนเครื่อง server เอง** เปิด URL ได้โดยไม่ต้องใส่รหัส เมื่อตั้ง `ALLOW_LOCAL_SYNC_WITHOUT_TOKEN=true`
  ใน `backend/.env` แล้ว restart Django (ค่าเริ่มต้นปิด = ต้องใส่รหัสทุกเครื่อง):
  `curl.exe -fsS http://127.0.0.1:8003/update_summary_from_api/`
- **จากเครื่องอื่น** ต้องตั้ง `SYNC_TOKEN` ใน `backend/.env` แล้วส่งใน header `X-Sync-Token` เท่านั้น (ไม่รับใน URL):
  `curl.exe -fsS -H "X-Sync-Token: <SYNC_TOKEN>" http://<server>:8003/update_summary_from_api/`

คำขอที่ผ่าน reverse proxy (มี header `X-Forwarded-For`/`Forwarded`) ไม่นับเป็นเครื่อง server แม้ proxy อยู่เครื่องเดียวกัน
ถ้าเปิดเว็บผ่าน IIS/nginx ให้ตรวจว่า proxy ส่ง `X-Forwarded-For` ทุกคำขอก่อนเปิดสวิตช์ ไม่อย่างนั้นใครก็สั่งดึงข้อมูลผ่าน proxy ได้โดยไม่ต้องมีรหัส

ตอบ 403 = รหัสไม่ถูก (และไม่ได้เปิดสวิตช์/ไม่ได้เรียกจากเครื่อง server) · 503 = ยังไม่ได้ตั้งค่า webstock · 502 = ดึงไม่ได้เลยสักขั้น
(ดึงไม่ได้บางขั้นยังตอบ 200 แต่ต่อท้ายข้อความด้วยชื่อขั้นที่ล้ม เช่น `update summary from api success; webstock failed: last_mile`)

รายงานทางอีเมลรวมยอดจากบรรทัดใบเบิก (`issue_line`) ตามวันที่จริง · ฟอนต์ PDF ใช้ Angsana New ของ Windows ถ้าไม่มีใช้ IBM Plex Sans Thai (OFL) ใน `dbapp/reports/fonts`

### ทำไม Django 4.2

MariaDB 10.4 ใน XAMPP ไม่รองรับ Django 5.x — อัปเกรดเป็น MariaDB 10.5+ / MySQL 8 แล้วค่อยขยับไป Django 5.2 LTS

## API

ทุก endpoint ต้อง login (session cookie) ยกเว้นกลุ่ม `auth/`
คำขอที่ไม่ใช่ GET ต้องส่ง header `X-CSRFToken` จาก cookie `fleet_csrftoken`

| Method | Path | ใช้แทนของเดิม |
|---|---|---|
| GET | `/api/auth/csrf/` | — (ตั้ง cookie CSRF) |
| POST | `/api/auth/login/` | `login/` |
| POST | `/api/auth/logout/` | `logout/` |
| POST | `/api/auth/password-reset/` | `reset_password/` |
| POST | `/api/auth/password-reset/confirm/` | `reset/<uid>/<token>` |
| GET | `/api/me/` | context processor `companyVisibleTab`, `userVisibleTab` |
| GET | `/api/dashboard/?company=ALL&year=2026&car_dep=1&car_type=&car_id=&branch_company_id=` | `home` + `setSessionCompany` + `getApiDataToDashbord` |
| GET | `/api/car-departments/`, `/api/car-types/`, `/api/cars/?car_dep=&car_type=` | ตัวเลือกใน filter |
| POST | `/api/sync/` | `updateValueAPI/` |
| POST | `/api/sync/summary/` | `update_summary_from_api/` |
| POST | `/api/sync/base/` | `update_base_from_api/` |
| GET | `/api/update_summary_from_api/` (header `X-Sync-Token`) | งานอัปเดตอัตโนมัติทุกวัน |

ตัวกรอง (บริษัท แผนก ฯลฯ) ส่งเป็น query param แทนการเก็บใน session
และ API ตรวจว่า user มีสิทธิ์เห็นบริษัทที่ขอ

## โครงสร้าง backend

```
config/                 settings (อ่านค่าจาก .env), urls
dbapp/models.py         คัดลอกจากโปรเจกต์เดิม (app label เดิม เพื่อใช้ migrations/ตารางเดิม)
dbapp/migrations/       คัดลอกจากโปรเจกต์เดิม 0001–0019
dbapp/services/
  external_api.py       เรียก webstock ด้วย JWT
  sync.py               ดึงข้อมูล webstock -> base_* / sum_*
  dashboard.py          คำนวณกราฟ ตารางรถ MTBF/MTTR
dbapp/reports/          รายงาน PDF ทางอีเมล (period, data, pdf, send)
dbapp/management/       คำสั่ง send_fleet_reports
dbapp/api/              serializers, views, urls ของ DRF
dbapp/tests/            pytest (ใช้ SQLite ในหน่วยความจำ)
```
