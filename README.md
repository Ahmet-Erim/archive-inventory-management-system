# 📦 Archive & Inventory Management System

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-2.3-000000?logo=flask&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-8.x-4479A1?logo=mysql&logoColor=white)
![Bootstrap](https://img.shields.io/badge/UI-Bootstrap-7952B3?logo=bootstrap&logoColor=white)

**[English](#english) · [Türkçe](#türkçe)**

---

## English

A web-based archive and stock tracking application built with Flask and MySQL. It manages items on shelves, tracks every stock change, supports role-based access and can back up and restore its own database. The interface is a dark-themed Bootstrap dashboard.

### Features

- **Authentication and roles**: Admin, Staff (*Görevli*) and View-only users, with `bcrypt`-hashed passwords.
- **Item management**: add, edit, delete, increase/decrease stock, bulk delete and bulk export.
- **Search, filter, sort and paginate** by shelf, stock status or the user who added the item.
- **Shelf management**: add shelves and bulk delete (shelves that still hold items are protected).
- **Activity log**: every operation is recorded and can be filtered by user, action and date range.
- **Excel export** (`.xlsx`) for all items or only the selected ones.
- **Database backup and restore**: one-click SQL backups, a list of backups and restore via the `mysql` CLI or a Python fallback.
- Tables and a default admin account are created automatically on first run.

### Tech Stack

| Layer | Technology |
|-------|------------|
| Backend | Python, Flask |
| Database | MySQL (`mysql-connector-python`) |
| Auth | Session-based login, `bcrypt` |
| Frontend | Jinja2 templates, Bootstrap, vanilla JavaScript |
| Export | `XlsxWriter` |

### Getting Started

```bash
cd "stocksystem web"
python -m venv .venv
# Windows: .venv\Scripts\activate   ·   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

1. Create a MySQL database (for example `stokdb`).
2. Put your connection details in `db_config.json`.
3. Start the app:

```bash
python app_flask.py   # http://127.0.0.1:5000
```

Full setup guide, default login and troubleshooting: [stocksystem web/README.md](stocksystem%20web/README.md) (Turkish).

---

## Türkçe

Flask ve MySQL ile geliştirilmiş, web tabanlı bir arşiv ve stok takip uygulaması. Raflardaki ürünleri yönetir, her stok hareketini kaydeder, rol bazlı erişim sunar ve kendi veritabanını yedekleyip geri yükleyebilir. Arayüz, karanlık temalı bir Bootstrap panelidir.

### Özellikler

- **Kimlik doğrulama ve roller**: Admin, Görevli ve Sadece Görüntüleyici kullanıcılar; şifreler `bcrypt` ile hash'lenir.
- **Ürün yönetimi**: Ekleme, düzenleme, silme, stok artırma/azaltma, toplu silme ve toplu aktarma.
- **Arama, filtreleme, sıralama ve sayfalama**: Raf, stok durumu veya ürünü ekleyen kişiye göre.
- **Raf yönetimi**: Raf ekleme ve toplu silme (içinde ürün olan raflar silinmez).
- **İşlem kayıtları (log)**: Her işlem kaydedilir; kullanıcı, işlem türü ve tarih aralığına göre filtrelenebilir.
- **Excel'e aktarma** (`.xlsx`): Tüm ürünler veya yalnızca seçilenler.
- **Veritabanı yedekleme ve geri yükleme**: Tek tıkla SQL yedeği, yedek listesi ve `mysql` CLI ya da Python yedek yöntemiyle geri yükleme.
- İlk çalıştırmada tablolar ve varsayılan admin hesabı otomatik oluşturulur.

### Kullanılan Teknolojiler

| Katman | Teknoloji |
|--------|-----------|
| Backend | Python, Flask |
| Veritabanı | MySQL (`mysql-connector-python`) |
| Kimlik doğrulama | Oturum bazlı giriş, `bcrypt` |
| Frontend | Jinja2 şablonları, Bootstrap, JavaScript |
| Dışa aktarma | `XlsxWriter` |

### Kurulum ve Çalıştırma

```bash
cd "stocksystem web"
python -m venv .venv
# Windows: .venv\Scripts\activate   ·   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

1. MySQL'de bir veritabanı oluştur (ör. `stokdb`).
2. Bağlantı bilgilerini `db_config.json` dosyasına yaz.
3. Uygulamayı başlat:

```bash
python app_flask.py   # http://127.0.0.1:5000
```

Ayrıntılı kurulum, varsayılan giriş bilgileri ve sorun giderme: [stocksystem web/README.md](stocksystem%20web/README.md)
