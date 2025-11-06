# Stok Takip Sistemi (Flask)

Modern, web tabanlı stok takip uygulaması. MySQL veritabanı ile çalışır ve Bootstrap tabanlı, karanlık temalı bir arayüz sunar.

## Özellikler

- Kimlik doğrulama ve rol bazlı yetkilendirme (Admin, Görevli, Sadece Görüntüleyici)
- Ürün yönetimi: ekle, düzenle, sil, stok artır/azalt, toplu silme/aktarma
- Arama, filtreleme (raf, stok durumu, ekleyen kişi), sıralama ve sayfalama
- Excel dışa aktarma (tüm ürünler ve seçili ürünler)
- İşlem kayıtları (log) ve kullanıcı adıyla (display_name) filtreleme
- Raf yönetimi: raf ekleme, toplu silme, alfabetik listeleme
- Kullanıcı yönetimi: ekleme, düzenleme, toplu silme, rol atama
- Veritabanı yedekleme/geri yükleme: yedek oluştur, yedekleri listele, tek tıkla geri yükle

## Gereksinimler

- Python 3.10+ (önerilir)
- MySQL Sunucusu (8.x önerilir)
- Windows PowerShell (komut örnekleri PowerShell uyumludur)

Bağımlılıklar `requirements.txt` dosyasındadır:

- Flask, mysql-connector-python, bcrypt, XlsxWriter, vb.

## Kurulum (Windows / PowerShell)

1) Depoyu klasöre çıkarın veya kopyalayın (ör. `C:\Users\\<kullanıcı>\\Desktop\\stocksystem web`).

2) Sanal ortam oluşturun ve etkinleştirin:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate
```

3) Bağımlılıkları kurun:

```powershell
pip install -r requirements.txt
```

4) MySQL bağlantısını yapılandırın: `db_config.json` dosyasını düzenleyin.

```json
{
  "host": "127.0.0.1",
  "port": "3306",
  "user": "root",
  "password": "parola",
  "database": "stokdb"
}
```

- Veritabanını (ör. `stokdb`) MySQL tarafında oluşturun.
- Uygulamada belirtilen kullanıcıya gerekli yetkileri verin (CREATE, SELECT, INSERT, UPDATE, DELETE, ALTER vb.).

5) Uygulamayı başlatın:

```powershell
python app_flask.py
```

- Uygulama varsayılan olarak `http://127.0.0.1:5000` adresinde çalışır.

## İlk Giriş ve Roller

- Uygulama ilk açılışta veritabanında tabloları oluşturur ve varsayılan bir Admin kullanıcı ekler:
  - Kullanıcı adı: `admin`
  - Şifre: `admin`
- Admin kullanıcıyla giriş yapıp yeni kullanıcılar ekleyebilir ve rolleri yönetebilirsiniz.

Roller ve yetkiler (özet):
- Admin: Tüm işlemler (kullanıcı/raf yönetimi, yedekleme, ürün işlemleri)
- Görevli: Ürün işlemleri (kullanıcı/rol ayarları yok)
- Sadece Görüntüleyici: Salt okunur

## Önemli Sayfalar ve İş Akışları

- Dashboard ve Ürünler sayfası (items): Ürün listeleme, arama/filtre/sıralama, stok işlemleri
- Yönetim menüsü (yalnızca Admin):
  - Kullanıcı Yönetimi: Kullanıcı ekleme/düzenleme/silme, toplu silme
  - Raf Yönetimi: Raf ekleme, seçili rafları silme (rafında ürün varsa silinmez)
  - Veritabanı Ayarları: Yedekleri listeleyen modal
  - Yedek Oluştur: Anlık SQL yedeği alır
- Loglar: İşlem geçmişi; kullanıcı (display_name), işlem, tarih aralığı filtreleme

## Yedekleme ve Geri Yükleme

- Yedekler `backups/` klasörüne `.sql` dosyası olarak alınır.
- Geri yükleme iki yöntemden biriyle yapılır:
  1) Sisteminizde `mysql` CLI bulunuyorsa doğrudan komutla (en hızlı/yaygın yol)
  2) CLI yoksa Python ile çoklu komut çalıştırma (fallback)

Notlar (Windows):
- `mysql.exe` PATH değişkeninde değilse, PATH’e ekleyin veya sisteminize uygun kurun.
- Geri yükleme yetkileri için MySQL kullanıcı yetkilerini kontrol edin.

## Excel Aktarımları

- Tüm ürünler filtre/kriterlere göre: “Excel’e Aktar”
- Seçili ürünler: Çoklu seçim → “Seçilenleri Aktar”
- Dışa aktarımlar `.xlsx` olarak indirilir.

## Toplu İşlemler (Ürünler)

- Çoklu seçim modunu açıp ürünleri işaretleyin:
  - Seçilenleri Sil
  - Seçilenleri Aktar (Excel)

Seçimler sayfalar arası geçişte kaybolmasın diye localStorage ile tutulur.

## Yapı ve Dosyalar (özet)

- `app_flask.py`: Flask uygulaması, API uçları, veritabanı işlemleri, yedekleme/geri yükleme
- `templates/`: Jinja2 şablonları (sayfalar ve modallar)
- `static/js/app.js`: Ön yüz mantığı (modallar, formlar, seçimler, bildirimler)
- `static/js/logs.js`: Loglar için ön yüz mantığı
- `static/css/style.css`: Stil dosyası
- `db_config.json`: MySQL bağlantı ayarları
- `backups/`: SQL yedek dosyaları

## Sorun Giderme

- Bağlantı hatası (MySQL): `db_config.json` değerlerini ve MySQL servisinin/up olduğunu doğrulayın.
- Yedek geri yükleme başarısız:
  - CLI yolunu (mysql.exe) kontrol edin.
  - Kullanıcı yetkilerini kontrol edin.
  - Fallback yöntemi çalışsa bile DELIMITER içeren karmaşık dump’larda sorun yaşanabilir; mümkünse CLI kullanın.
- Statik dosya/JS hataları: Tarayıcı konsolunu açıp hatayı kontrol edin. `static/js/app.js` yüklenemese bile temel işlemler için global fallback’ler `base.html` içinde tanımlıdır.

## Üretim (Production) Notları

- `app_flask.py` geliştirme modunda (`debug=True`) çalışır. Üretimde bir WSGI sunucusu (gunicorn, waitress) ve ters proxy (nginx/IIS) önerilir.
- `SECRET_KEY` ve DB kimlik bilgilerini ortam değişkenlerine taşımanız önerilir.
- MySQL kullanıcı yetkilerini en aza indirin.

## Lisans

Bu proje kurum içi kullanım amaçlıdır. Dışa açılmadan önce lisans ve telif gereksinimlerinizi gözden geçirin.
