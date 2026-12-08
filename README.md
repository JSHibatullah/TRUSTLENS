# TrustLens

Salinan pengembangan dan deployment mandiri dari [ValenYanto/TRUSTLENS](https://github.com/ValenYanto/TRUSTLENS), berdasarkan commit `342cd53b0718b6785c6b0cd3da2bd894be6c40cb`. Kredit kode awal tetap kepada kontributor sumber. Repository ini dikelola di [JSHibatullah/TRUSTLENS](https://github.com/JSHibatullah/TRUSTLENS); seluruh push hanya menuju repository ini.

## Demo publik dan deployment

- Web: https://trustlens-black-one.vercel.app
- API: https://trustlens-api-alpha.vercel.app/api/v1/health
- Frontend Next.js di proyek Vercel `trustlens`; backend FastAPI di proyek Vercel `trustlens-api`.
- Database Supabase PostgreSQL khusus `trustlens-demo`, region Singapore. Proyek dan secret terpisah dari Bassniff.
- Paket Vercel Hobby dan Supabase Free; tidak memerlukan layanan berbayar.

Klik **Daftar**, buat akun Analyst atau Institusi, lalu masuk. Admin tidak dapat dibuat melalui pendaftaran publik. Data transaksi contoh dibagikan antar pengguna demo yang sudah masuk. Gunakan data sintetis saja; ini bukan penyimpanan data keuangan pribadi atau layanan fraud untuk keputusan finansial nyata.

Alur demo: **Ringkasan → Simulasi → pilih pengirim/penerima, nominal dan negara → kirim → Peringatan → Pelabelan → Relasi / Lintas Negara → Log Audit**. Label legitimate menutup peringatan dan menyetujui transaksi; fraud memblokirnya. Relasi membaca data PostgreSQL yang sama secara langsung (`GRAPH_BACKEND=postgres`) tanpa layanan Neo4j tambahan.

**Status ML:** repository sumber tidak menyertakan model terlatih atau dataset. Demo publik memakai rule-based risk scoring; API melaporkan `scoring_mode=rule_based` dan tidak mengarang skor ML. Pipeline PaySim, model internal dan GraphSAGE tetap tersedia di kode untuk pelatihan offline. `ML_TRAINING_ENABLED=false` pada Vercel karena filesystem serverless tidak menyimpan hasil pelatihan secara permanen. Tombol pelatihan dinonaktifkan; label tetap tersimpan di PostgreSQL.

### Menyiapkan ulang deployment

1. Buat proyek Supabase Free khusus aplikasi. Ambil connection string di **Connect → Transaction pooler** dan **Session pooler**. Gunakan `postgresql+psycopg2://postgres.PROJECT_REF:PASSWORD@POOLER_HOST:6543/postgres?sslmode=require` untuk `DATABASE_URL`; URL session port `5432` untuk `DIRECT_DATABASE_URL` saat migrasi. URL-encode password. Jangan mengganti database aplikasi lain.
2. Di `backend/`, buat virtualenv Python 3.12, instal `pip install -r requirements.txt`, lalu isi `backend/.env` dari `backend/.env.example`. Isi dua URL database di atas, `GRAPH_BACKEND=postgres`, secret JWT acak minimal 32 byte, dan `DEMO_PASSWORD` acak minimal 12 karakter.
3. Jalankan `alembic upgrade head`, lalu `python -m app.db.seeds.seed`. Seed melewati database yang sudah berisi data; tidak menjalankan reset. Migrasi mengaktifkan RLS dan mencabut akses tabel dari role Supabase `anon`/`authenticated`; koneksi backend memakai role database server.
4. Buat proyek Vercel backend dengan root directory **backend**, framework **FastAPI**, Python **3.12** (dari `.python-version`). Isi Production Environment Variables: `DATABASE_URL`, `JWT_SECRET_KEY`, `GRAPH_BACKEND=postgres`, `ML_TRAINING_ENABLED=false`, `AUTO_MIGRATE=false`, `AUTO_SEED=false`, dan `BACKEND_CORS_ORIGINS` berisi origin HTTPS frontend yang persis. Jangan masukkan `DIRECT_DATABASE_URL` atau password seed ke frontend.
5. Buat proyek Vercel frontend dengan root directory **frontend**, framework **Next.js**, Node.js **24.x**, install `npm ci`, build `npm run build`. Isi `NEXT_PUBLIC_API_URL=https://DOMAIN_API/api/v1`. Gunakan domain production publik, bukan localhost. Matikan Deployment Protection untuk production demo agar dapat dibuka umum.
6. Setiap proyek terhubung hanya ke `JSHibatullah/TRUSTLENS`, branch `main`. Perubahan skema harus dimigrasikan terpisah sebelum memakai kode baru; build/request tidak menjalankan migrasi atau seed otomatis.

`backend/requirements.txt` berisi runtime API ringan; `requirements-ml.txt` hanya untuk lingkungan pelatihan Python 3.11/3.12 dengan penyimpanan permanen. Instal file ML sebelum mengaktifkan `ML_TRAINING_ENABLED=true` secara lokal. Semua endpoint data membutuhkan Bearer token login; endpoint pelatihan juga membutuhkan peran Admin. `company/` adalah situs company/investor terpisah dari sumber, bukan aplikasi dashboard yang dideploy di atas.

### Verifikasi

```bash
cd frontend
npm ci
npm run lint
npm run typecheck
npm run build
npm audit
```

```bash
cd backend
python -m pip install -r requirements-dev.txt
alembic upgrade head
pytest -q
ruff check app tests --select E9,F63,F7,F82
pip-audit
```

Tes integrasi membutuhkan database PostgreSQL demo yang sudah dimigrasikan dan di-seed dengan `GRAPH_BACKEND=postgres`. Setiap tes memakai transaksi yang di-rollback, termasuk saat endpoint melakukan commit. Tes mencakup pendaftaran/login, larangan eskalasi Admin, akses tanpa login, transaksi→alert→label→relasi, input tidak valid, status ML, dan RLS tabel.

## Dokumentasi aplikasi dan lokal

TrustLens adalah platform deteksi fraud transaksi keuangan berbasis AI untuk membantu institusi keuangan memantau transaksi, menganalisis relasi entitas, membuat peringatan risiko, dan mempercepat investigasi fraud.

Project ini dibuat untuk konteks hackathon Bank Indonesia dengan fokus pada alur MVP end-to-end: transaksi -> scoring -> alert -> label -> adaptive learning -> graph intelligence.

## Fitur Utama

- Deteksi fraud transaksi real-time.
- Risk-aware scoring berbasis rule, model tabular, dan sinyal risiko entitas.
- PaySim XGBoost untuk fraud scoring tabular.
- Model adaptif TrustLens dari label analyst.
- Prototype Elliptic GraphSAGE untuk eksperimen graph ML.
- Graph intelligence berbasis Neo4j.
- Cross-border intelligence untuk transaksi lintas negara.
- Labeling analyst untuk feedback loop model.
- Audit log untuk aktivitas penting.
- Dashboard Bahasa Indonesia.
- Light/dark mode.

## Arsitektur Singkat

```text
Browser
  -> Frontend Next.js
  -> Backend FastAPI
  -> PostgreSQL / Neo4j
  -> ML Scoring dan Model Artifacts
```

Komponen utama:

- `frontend/`: aplikasi Next.js App Router.
- `backend/`: API FastAPI, Alembic migration, seeding, dan pipeline ML.
- `postgres`: database utama transaksi, alert, label, user, dan audit log.
- `neo4j`: graph database untuk eksplorasi relasi.
- `docker-compose.yml`: orkestrasi service lokal.

## Menjalankan Dengan Docker

Prasyarat:

- Docker
- Docker Compose

Setup pertama:

```bash
cp .env.example .env
# Isi DEMO_PASSWORD unik dan ganti JWT_SECRET_KEY terlebih dahulu.
docker compose up --build
```

Akses aplikasi:

- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- Swagger/OpenAPI: http://localhost:8000/docs
- Neo4j Browser: http://localhost:7474

Backend container akan otomatis menunggu PostgreSQL dan Neo4j, menjalankan Alembic migration, menjalankan seed demo jika `AUTO_SEED=true`, lalu start Uvicorn.

## Akun Demo

Jika `AUTO_SEED=true`, seed demo membuat akun berikut:

- Admin: `admin@trustlens.demo` / nilai `DEMO_PASSWORD`
- Analyst: `analyst@trustlens.dev` / nilai `DEMO_PASSWORD`
- Operator: `operator@trustlens.dev` / nilai `DEMO_PASSWORD`

Credential ini hanya untuk demo lokal. Untuk production, buat akun baru dan ganti semua secret/password.

## Command Penting

```bash
docker compose up --build
docker compose down
docker compose down -v
docker compose logs -f backend
docker compose logs -f frontend
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.db.seeds.seed
docker compose exec backend python -m app.ml.training.train_paysim
docker compose exec backend python -m app.ml.training.train_trustlens
docker compose exec backend python -m app.ml.training.train_elliptic_graphsage
```

Gunakan `docker compose down -v` hanya jika ingin menghapus volume PostgreSQL, Neo4j, dan artifact model lokal.

## ML Training

Setelah menginstal `backend/requirements-ml.txt` dan mengaktifkan `ML_TRAINING_ENABLED=true` pada lingkungan lokal permanen, training dapat dipanggil dengan Bearer token Admin (tidak tersedia di demo Vercel):

```bash
curl -X POST -H "Authorization: Bearer $ADMIN_TOKEN" "http://localhost:8000/api/v1/ml/train/paysim?model=xgboost&limit_rows=200000"
curl -X POST -H "Authorization: Bearer $ADMIN_TOKEN" "http://localhost:8000/api/v1/ml/train/trustlens?min_samples=5"
curl -X POST -H "Authorization: Bearer $ADMIN_TOKEN" "http://localhost:8000/api/v1/ml/train/elliptic-graphsage?limit_nodes=20000&epochs=5"
```

Dataset besar tidak disertakan di repository. Jika ingin training ulang dari dataset lokal, letakkan file pada path berikut:

- PaySim: `backend/data/raw/paysim/PS_20174392719_1491204439457_log.csv`
- Elliptic: `backend/data/raw/elliptic/elliptic_txs_classes.csv`
- Elliptic: `backend/data/raw/elliptic/elliptic_txs_edgelist.csv`
- Elliptic: `backend/data/raw/elliptic/elliptic_txs_features.csv`

Model artifact hasil training disimpan di `backend/app/ml/artifacts/` saat berjalan lokal, atau di volume `backend_ml_artifacts` saat berjalan via Docker. Artifact `.joblib`, `.pkl`, dan metrics tidak boleh di-commit.

## Demo Flow

1. Buka landing page di http://localhost:3000.
2. Login dengan akun demo atau register akun baru.
3. Buka Dasbor.
4. Buka Monitor AI untuk melihat status model.
5. Jalankan Simulasi transaksi.
6. Lihat Peringatan fraud yang dibuat.
7. Buka Eksplorasi Relasi untuk graph intelligence.
8. Beri Label pada transaksi/alert.
9. Cek Adaptive Learning setelah label tersedia.
10. Cek Log Audit.

Endpoint demo options untuk halaman simulasi:

```bash
curl -H "Authorization: Bearer $ACCESS_TOKEN" http://localhost:8000/api/v1/transactions/demo/options
```

## Struktur Folder

```text
.
├── backend/
├── frontend/
├── docker-compose.yml
├── .env.example
└── README.md
```

## Environment

Gunakan `.env.example` sebagai template:

```bash
cp .env.example .env
```

Jangan gunakan nilai demo untuk production. Minimal ganti:

- `JWT_SECRET_KEY`
- `POSTGRES_PASSWORD`
- `NEO4J_PASSWORD`
- semua credential yang dipakai deployment

Frontend membaca API dari `NEXT_PUBLIC_API_URL` atau `NEXT_PUBLIC_API_BASE_URL`. Default Docker memakai `http://localhost:8000/api/v1` agar browser di host bisa mengakses backend.

## Catatan Keamanan

- Jangan commit `.env`, `.env.local`, dataset, atau model artifact.
- Jangan gunakan `.env.example` untuk production tanpa mengganti secret.
- Jangan commit file di `backend/data/`.
- Jangan commit file `.joblib`, `.pkl`, `.pt`, `.pth`, `.onnx`, atau `*_metrics.json`.
- Federated learning dan GraphSAGE pada MVP masih prototype/eksperimental.

Jika artifact sudah terlanjur tracked oleh Git, untrack tanpa menghapus file lokal:

```bash
git rm --cached <path>
```

## Troubleshooting

Port sudah dipakai:

- Ubah `HOST_FRONTEND_PORT`, `HOST_BACKEND_PORT`, `HOST_POSTGRES_PORT`, `HOST_NEO4J_HTTP_PORT`, atau `HOST_NEO4J_BOLT_PORT` di `.env`.

Database belum siap:

- Cek log: `docker compose logs -f postgres`
- Restart backend: `docker compose restart backend`

Migration gagal:

- Cek koneksi database dan log backend: `docker compose logs -f backend`
- Jalankan manual: `docker compose exec backend alembic upgrade head`

Frontend tidak bisa akses API:

- Pastikan backend berjalan di http://localhost:8000.
- Pastikan `.env` berisi `NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1`.
- Rebuild frontend setelah mengubah env publik: `docker compose up --build frontend`.

Model artifact belum tersedia:

- Endpoint scoring tetap memakai rule-based guard jika model belum ada.
- Jalankan training lewat API atau command Docker setelah dataset tersedia.

Dataset tidak ditemukan:

- Pastikan dataset lokal berada di `backend/data/raw/...`.
- Dataset besar sengaja tidak disertakan di repository.

Neo4j belum siap:

- Cek log: `docker compose logs -f neo4j`
- Pastikan password di `.env` sama dengan volume Neo4j yang sedang dipakai. Jika mengganti password setelah volume dibuat, hapus volume dengan `docker compose down -v`.

## Status MVP

MVP ini memvalidasi workflow end-to-end:

```text
transaksi -> scoring -> alert -> label -> adaptive learning -> graph intelligence
```

Fokus project adalah demo fungsional dan eksperimen AI yang bisa dijalankan lokal dengan Docker Compose.
