
"""
Flask Web Tabanlı Stok Takip Sistemi
Tkinter uygulamasından dönüştürülmüş modern web arayüzü
"""

from flask import Flask, render_template, request, jsonify, redirect, url_for, session, flash, Response , send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector
from werkzeug.utils import secure_filename
import pandas as pd
from mysql.connector import Error
from mysql.connector.pooling import MySQLConnectionPool
from datetime import datetime, timedelta
import os
import json
import threading
import time
import subprocess
import glob
from functools import wraps
import bcrypt
from io import BytesIO

# Authentication decorators (YETKİ KONTROL FONKSİYONLARI)
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'role' not in session or session['role'] != 'Admin':
            flash('Bu işlem için admin yetkisi gereklidir.', 'error')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

def staff_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'role' not in session or session['role'] == 'Sadece Görüntüleyici':
            flash('Bu işlem için yetkiniz bulunmamaktadır.', 'error')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

app = Flask(__name__)
app.config['SECRET_KEY'] = 'stok_takip_secret_key_2024'

@app.route('/api/user_management_content')
@admin_required
def user_management_content():
    page = int(request.args.get('page', 1))
    page_size = 10
    offset = (page - 1) * page_size
    total_users = db_manager.execute_query("SELECT COUNT(*) FROM users", fetch=True)[0][0]
    total_pages = (total_users + page_size - 1) // page_size
    
    print(f"[DEBUG] User management - Page: {page}, Total users: {total_users}, Total pages: {total_pages}, Offset: {offset}")
    
    users = db_manager.execute_query(
        "SELECT id, username, role, display_name FROM users ORDER BY id LIMIT %s OFFSET %s",
        (page_size, offset), fetch=True)
    
    print(f"[DEBUG] Found {len(users)} users for page {page}")
    
    return render_template(
        'modals/user_management_content.html',
        users=users,
        page=page,
        total_pages=total_pages,
        total_users=total_users
    )

@app.route('/api/items_table')
@login_required
def api_items_table():
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '')
    shelf_filter = request.args.get('shelf', '')
    stock_filter = request.args.get('stock', '')
    added_by_filter = request.args.get('added_by', 'Tümü')
    sort = request.args.get('sort', 'name')
    dir_ = request.args.get('dir', 'asc').lower()
    page_size = 10
    offset = (page - 1) * page_size

    valid_columns = ['id', 'name', 'shelf', 'description', 'quantity', 'added_by', 'created_at']
    valid_dirs = ['asc', 'desc']
    if sort not in valid_columns:
        sort = 'name'
    if dir_ not in valid_dirs:
        dir_ = 'asc'

    where_conditions = []
    params = []
    if search:
        where_conditions.append('(name LIKE %s OR description LIKE %s)')
        params.extend([f"%{search}%", f"%{search}%"])
    if shelf_filter and shelf_filter != 'Tümü':
        where_conditions.append('shelf = %s')
        params.append(shelf_filter)
    if stock_filter and stock_filter != 'Tümü':
        if stock_filter == 'Stokta Var':
            where_conditions.append('quantity > 5')
        elif stock_filter == 'Az Stok':
            where_conditions.append('quantity BETWEEN 1 AND 5')
        elif stock_filter == 'Tükendi':
            where_conditions.append('quantity = 0')
    if added_by_filter and added_by_filter != 'Tümü':
        where_conditions.append('added_by = %s')
        params.append(added_by_filter)
    where_clause = ''
    if where_conditions:
        where_clause = 'WHERE ' + ' AND '.join(where_conditions)

    items_query = f'''
    SELECT id, name, shelf, description, quantity, added_by, created_at
    FROM items {where_clause}
    ORDER BY {sort} {dir_.upper()}
    LIMIT %s OFFSET %s
    '''
    items = db_manager.execute_query(items_query, params + [page_size, offset], fetch=True)

    # Sadece tablo kısmını render et
    return render_template('partials/items_table.html', items=items or [], role=session.get('role'))


# SQL yedeğinden geri yükleme (restore) endpointi
@app.route('/api/restore_backup', methods=['POST'])
@admin_required
def restore_backup():
    """Seçili .sql yedeğini veritabanına geri yükler.
    Önce sistemde mysql istemcisi varsa onu kullanır; yoksa Python ile çoklu komut çalıştırarak dener.
    """
    import os
    import subprocess
    from mysql.connector import errorcode

    # Yedek dosya adı POST ile alınır
    data = request.get_json() or {}
    filename = data.get('filename')
    if not filename or not filename.endswith('.sql'):
        return jsonify({'success': False, 'error': 'Geçersiz dosya adı.'}), 400

    # Sadece backups klasörü içindeki dosyalara izin ver (path traversal güvenliği)
    backup_dir = os.path.join(os.getcwd(), 'backups')
    backup_path = os.path.normpath(os.path.join(backup_dir, filename))
    if not backup_path.startswith(os.path.abspath(backup_dir)):
        return jsonify({'success': False, 'error': 'İzin verilmeyen dosya yolu.'}), 400
    if not os.path.exists(backup_path):
        return jsonify({'success': False, 'error': 'Yedek dosyası bulunamadı.'}), 404

    # Veritabanı bilgileri
    with open('db_config.json', 'r', encoding='utf-8') as f:
        dbconf = json.load(f)
    host = dbconf.get('host')
    port = dbconf.get('port', '3306')
    user = dbconf.get('user')
    password = dbconf.get('password')
    database = dbconf.get('database')
    if not all([host, user, password is not None, database]):
        return jsonify({'success': False, 'error': 'Veritabanı yapılandırması eksik.'}), 500

    # 1) Dış komut ile geri yükleme (varsa en hızlı ve uyumlu yöntem)
    restore_cmd = f"mysql -h {host} -P {port} -u {user} -p{password} {database} < \"{backup_path}\""
    try:
        result = subprocess.run(restore_cmd, shell=True, capture_output=True, text=True)
        if result.returncode == 0:
            return jsonify({'success': True, 'message': 'Yedek başarıyla geri yüklendi.'})
        else:
            # mysql yoksa veya hata varsa stderr'i sakla ve Python ile dene
            cli_error = (result.stderr or '').strip()
    except Exception as e:
        cli_error = str(e)

    # 2) Python ile geri yükleme (fallback)
    try:
        # Not: mysqldump çıktılarında DELIMITER kullanımı olabilir. Basit senaryolar için
        # DELIMITER satırlarını kaldırıp tek bir büyük scripti multi=True ile çalıştırıyoruz.
        with open(backup_path, 'r', encoding='utf-8') as f:
            sql_script = f.read()

        # DELIMITER satırlarını kaldır (rutin/triggers yoksa sorun olmaz; varsa yine çoğunlukla çalışır)
        lines = []
        for line in sql_script.splitlines():
            if line.strip().upper().startswith('DELIMITER '):
                # Bu satırı atla, delimiter işaretlerini de normalize etmeye çalış
                continue
            lines.append(line)
        normalized_sql = '\n'.join(lines)

        # Bağlan ve çoklu komut çalıştır
        temp_config = DB_CONFIG.copy()
        conn = mysql.connector.connect(**temp_config)
        cursor = conn.cursor()
        for _ in cursor.execute(normalized_sql, multi=True):
            pass
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({'success': True, 'message': 'Yedek başarıyla geri yüklendi (Python ile).', 'note': cli_error})
    except mysql.connector.Error as err:
        if err.errno == errorcode.ER_ACCESS_DENIED_ERROR:
            msg = 'Veritabanı erişim hatası (kullanıcı/şifre).'
        elif err.errno == errorcode.ER_BAD_DB_ERROR:
            msg = 'Veritabanı bulunamadı.'
        else:
            msg = str(err)
        return jsonify({'success': False, 'error': f'CLI başarısız: {cli_error or "unknown"}. Python restore hatası: {msg}'}), 500
    except Exception as e:
        return jsonify({'success': False, 'error': f'CLI başarısız: {cli_error or "unknown"}. Python restore hatası: {str(e)}'}), 500

# Kullanıcı rolü güncelleme (AJAX)
@app.route('/api/change_user_role', methods=['POST'])
@admin_required
def change_user_role():
    data = request.get_json()
    user_id = data.get('user_id')
    new_role = data.get('role')
    if not user_id or not new_role:
        return jsonify({'success': False, 'error': 'Eksik parametre.'})
    # admin kullanıcısının rolü değiştirilemez
    user = db_manager.execute_query("SELECT username FROM users WHERE id=%s", (user_id,), fetch=True)
    if user and user[0][0] == 'admin':
        return jsonify({'success': False, 'error': 'Varsayılan admin rolü değiştirilemez.'})
    db_manager.execute_query("UPDATE users SET role=%s WHERE id=%s", (new_role, user_id))
    return jsonify({'success': True})

# Veritabanı yedekleri modalı endpointi

# Excel'den ürün yükleme endpointi
@app.route('/import_items_excel', methods=['POST'])
@staff_required
def import_items_excel():
    if 'file' not in request.files:
        return jsonify({'success': False, 'message': 'Dosya bulunamadı.'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'success': False, 'message': 'Dosya seçilmedi.'}), 400
    filename = secure_filename(file.filename)
    if not (filename.endswith('.xlsx') or filename.endswith('.xls')):
        return jsonify({'success': False, 'message': 'Sadece Excel dosyası yükleyebilirsiniz.'}), 400
    try:
        df = pd.read_excel(file)
    except Exception as e:
        return jsonify({'success': False, 'message': f'Excel okunamadı: {str(e)}'}), 400

    # Beklenen kolonlar: Ürün Adı, Raf, Açıklama, Stok Miktarı, Ekleyen
    required_columns = ['Ürün Adı', 'Raf', 'Açıklama', 'Stok Miktarı', 'Ekleyen']
    for col in required_columns:
        if col not in df.columns:
            return jsonify({'success': False, 'message': f'Excelde "{col}" kolonu yok.'}), 400

    eklenen = 0
    guncellenen = 0
    for _, row in df.iterrows():
        try:
            name = str(row['Ürün Adı']).strip()
            shelf = str(row['Raf']).strip()
            desc = str(row['Açıklama']).strip()
            stock = int(row['Stok Miktarı'])
            added_by = str(row['Ekleyen']).strip()
            # Aynı isimde ürün var mı kontrol et
            result = db_manager.execute_query(
                "SELECT id, quantity FROM items WHERE name=%s LIMIT 1", (name,), fetch=True
            )
            if result:
                # Varsa stoğu güncelle
                item_id, mevcut_stok = result[0]
                yeni_stok = mevcut_stok + stock
                db_manager.execute_query(
                    "UPDATE items SET quantity=%s WHERE id=%s", (yeni_stok, item_id)
                )
                guncellenen += 1
            else:
                # Yoksa yeni ürün ekle
                db_manager.execute_query(
                    "INSERT INTO items (name, shelf, description, quantity, added_by) VALUES (%s, %s, %s, %s, %s)",
                    (name, shelf, desc, stock, added_by)
                )
                eklenen += 1
        except Exception as e:
            continue  # Hatalı satırı atla
    return jsonify({'success': True, 'message': f'{eklenen} ürün eklendi, {guncellenen} ürünün stoğu güncellendi.'})

# Çoklu ürün silme API
@app.route('/api/items_bulk_delete', methods=['POST'])
@staff_required
def items_bulk_delete():
    data = request.get_json()
    ids = data.get('ids', [])
    if not ids or not isinstance(ids, list):
        return jsonify({'success': False, 'message': 'Silinecek ürün seçilmedi.'}), 400
    try:
        format_strings = ','.join(['%s'] * len(ids))
        db_manager.execute_query(f"DELETE FROM items WHERE id IN ({format_strings})", tuple(ids))
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

# Çoklu ürün excel aktarım API
@app.route('/api/items_bulk_export')
@login_required
def items_bulk_export():
    ids_json = request.args.get('ids')
    import json
    try:
        ids = json.loads(ids_json)
        if not ids or not isinstance(ids, list):
            return 'Ürün seçilmedi', 400
    except Exception:
        return 'Geçersiz istek', 400
    # Ürünleri çek
    items = db_manager.execute_query(
        f"SELECT id, name, shelf, description, quantity, added_by, created_at FROM items WHERE id IN ({','.join(['%s']*len(ids))})",
        tuple(ids), fetch=True
    )
    # Excel dosyası oluştur (aynı formatta)
    from io import BytesIO
    import xlsxwriter
    output = BytesIO()
    workbook = xlsxwriter.Workbook(output)
    worksheet = workbook.add_worksheet('Stok Listesi')
    # Başlık formatı
    header_format = workbook.add_format({
        'bold': True,
        'bg_color': '#2c3e50',
        'font_color': 'white',
        'border': 1
    })
    # Başlıklar
    headers = ['ID', 'Ürün Adı', 'Raf', 'Açıklama', 'Stok Miktarı', 'Ekleyen', 'Ekleme Tarihi']
    for col, header in enumerate(headers):
        worksheet.write(0, col, header, header_format)
    # Veriler
    for row, item in enumerate(items or [], 1):
        worksheet.write(row, 0, item[0])  # ID
        worksheet.write(row, 1, item[1])  # Name
        worksheet.write(row, 2, item[2])  # Shelf
        worksheet.write(row, 3, item[3] or '')  # Description
        worksheet.write(row, 4, item[4])  # Quantity
        worksheet.write(row, 5, item[5] or 'Bilinmeyen')  # Added by
        worksheet.write(row, 6, item[6].strftime('%d.%m.%Y %H:%M') if item[6] else '')  # Created at
    # Sütun genişlikleri
    worksheet.set_column('A:A', 8)   # ID
    worksheet.set_column('B:B', 25)  # Name
    worksheet.set_column('C:C', 10)  # Shelf
    worksheet.set_column('D:D', 40)  # Description
    worksheet.set_column('E:E', 12)  # Quantity
    worksheet.set_column('F:F', 15)  # Added by
    worksheet.set_column('G:G', 18)  # Created at
    workbook.close()
    output.seek(0)
    from flask import Response
    filename = f"secili_urunler_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return Response(
        output.getvalue(),
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={
            'Content-Disposition': f'attachment; filename={filename}'
        }
    )

@app.route('/api/database_backups_modal')
@admin_required
def database_backups_modal():
    backup_dir = os.path.join(os.getcwd(), 'backups')
    backups = []
    page = int(request.args.get('page', 1))
    page_size = 10
    all_files = []
    if os.path.exists(backup_dir):
        for fname in sorted(os.listdir(backup_dir), reverse=True):
            if fname.endswith('.sql'):
                all_files.append(fname)
    total_backups = len(all_files)
    total_pages = (total_backups + page_size - 1) // page_size
    start = (page - 1) * page_size
    end = start + page_size
    for fname in all_files[start:end]:
        date_str = ''
        time_str = ''
        size_bytes = None
        try:
            parts = fname.split('_')
            if len(parts) >= 4:
                date_raw = parts[-2]  # 20250813
                time_raw = parts[-1].replace('.sql','')  # 135320
                if len(date_raw) == 8:
                    date_str = f"{date_raw[:4]}-{date_raw[4:6]}-{date_raw[6:]}"
                if len(time_raw) == 6:
                    time_str = f"{time_raw[:2]}:{time_raw[2:4]}:{time_raw[4:]}"
            fpath = os.path.join(backup_dir, fname)
            if os.path.isfile(fpath):
                size_bytes = os.path.getsize(fpath)
        except Exception:
            pass
        backups.append({
            'filename': fname,
            'date': date_str,
            'time': time_str,
            'size': size_bytes
        })
    return render_template('modals/database_backups.html', backups=backups, page=page, total_pages=total_pages, total_backups=total_backups)

# Yedek dosyalarını güvenli şekilde indirme
@app.route('/backups/<path:filename>')
@admin_required
def download_backup(filename):
    import os
    backup_dir = os.path.join(os.getcwd(), 'backups')
    return send_from_directory(backup_dir, filename, as_attachment=True)

@app.route('/api/add_user', methods=['POST'])
@admin_required
def add_user():
    data = request.form
    username = data.get('username', '').strip()
    display_name = data.get('display_name', '').strip()
    password = data.get('password', '')
    role = data.get('role', '')
    if not username or not password or not role or not display_name:
        return jsonify({'success': False, 'error': 'Tüm alanlar zorunludur.'})
    if db_manager.execute_query("SELECT id FROM users WHERE username=%s", (username,), fetch=True):
        return jsonify({'success': False, 'error': 'Bu kullanıcı adı zaten var.'})
    hashed = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
    db_manager.execute_query("INSERT INTO users (username, display_name, password_hash, role) VALUES (%s,%s,%s,%s)", (username, display_name, hashed.decode('utf-8'), role))
    return jsonify({'success': True, 'message': 'Kullanıcı başarıyla eklendi.'})

@app.route('/api/delete_user', methods=['POST'])
@admin_required
def delete_user():
    user_id = request.form.get('user_id')
    username = request.form.get('username')
    # Kendi hesabını silmeyi engelle
    if str(user_id) == str(session.get('user_id')):
        return jsonify({'success': False, 'error': 'Kendi hesabınızı silemezsiniz.'})
    if username == 'admin':
        return jsonify({'success': False, 'error': 'Varsayılan admin silinemez.'})
    db_manager.execute_query("DELETE FROM users WHERE id=%s", (user_id,))
    return jsonify({'success': True, 'message': 'Kullanıcı başarıyla silindi.'})

# --- SHELF MANAGEMENT API ---
@app.route('/api/shelf_management_content')
@admin_required
def shelf_management_content():
    # Alfabetik sıralama
    shelves = [row[0] for row in db_manager.execute_query("SELECT code FROM shelves ORDER BY code ASC", fetch=True)]
    return render_template('modals/shelf_management_content.html', shelves=shelves)


# Bulk shelf delete API
@app.route('/api/delete_shelves_bulk', methods=['POST'])
@admin_required
def delete_shelves_bulk():
    data = request.get_json()
    shelf_codes = data.get('shelf_codes', [])
    if not shelf_codes or not isinstance(shelf_codes, list):
        return jsonify({'success': False, 'error': 'Silinecek raf seçilmedi.'})
    deleted_count = 0
    blocked = []
    for code in shelf_codes:
        # Rafta ürün var mı kontrol et
        cnt_row = db_manager.execute_query("SELECT COUNT(*) FROM items WHERE shelf=%s", (code,), fetch=True)
        count = cnt_row[0][0] if cnt_row else 0
        if count > 0:
            blocked.append(code)
            continue
        db_manager.execute_query("DELETE FROM shelves WHERE code=%s", (code,))
        deleted_count += 1
    if blocked and deleted_count == 0:
        return jsonify({'success': False, 'error': f"Bazı raflar silinemedi, önce ürünleri taşıyın: {', '.join(blocked)}"})
    elif blocked:
        return jsonify({'success': True, 'message': f"{deleted_count} raf silindi. Bazı raflar silinemedi: {', '.join(blocked)}"})
    else:
        return jsonify({'success': True, 'message': f"{deleted_count} raf silindi."})

@app.route('/api/add_shelf', methods=['POST'])
@admin_required
def add_shelf():
    code = request.form.get('code', '').strip().upper()
    if not code:
        return jsonify({'success': False, 'error': 'Raf kodu boş olamaz.'})
    if len(code) > 10:
        return jsonify({'success': False, 'error': 'Raf kodu en fazla 10 karakter.'})
    if db_manager.execute_query("SELECT 1 FROM shelves WHERE code=%s", (code,), fetch=True):
        return jsonify({'success': False, 'error': 'Bu raf kodu zaten mevcut.'})
    max_order_row = db_manager.execute_query("SELECT COALESCE(MAX(display_order), -1) FROM shelves", fetch=True)
    next_order = (max_order_row[0][0] + 1) if max_order_row else 0
    db_manager.execute_query("INSERT INTO shelves (code, display_order) VALUES (%s, %s)", (code, next_order))
    return jsonify({'success': True})

@app.route('/api/delete_shelf', methods=['POST'])
@admin_required
def delete_shelf():
    code = request.form.get('code')
    cnt_row = db_manager.execute_query("SELECT COUNT(*) FROM items WHERE shelf=%s", (code,), fetch=True)
    count = cnt_row[0][0] if cnt_row else 0
    if count > 0:
        return jsonify({'success': False, 'error': 'Bu rafa bağlı ürünler var. Önce ürünleri taşıyın.'})
    db_manager.execute_query("DELETE FROM shelves WHERE code=%s", (code,))
    return jsonify({'success': True})

# --- MODAL ROUTES: User & Shelf Management ---

@app.route('/api/user_management_modal')
@admin_required
def user_management_modal():
    return render_template('modals/user_management.html')

@app.route('/api/shelf_management_modal')
@admin_required
def shelf_management_modal():
    return render_template('modals/shelf_management.html')

@app.route('/api/export_logs')
@login_required
def api_export_logs():
    """İşlem loglarını Excel formatında dışa aktar"""
    global db_manager
    if db_manager is None:
        return "Veritabanı bağlantısı yok", 500

    try:
        from io import BytesIO
        import xlsxwriter
        # Logları al
        logs = db_manager.execute_query(
            "SELECT id, item_name, operation, old_value, new_value, details, performed_by, timestamp FROM logs ORDER BY timestamp DESC",
            fetch=True
        )
        # Excel dosyası oluştur
        output = BytesIO()
        workbook = xlsxwriter.Workbook(output)
        worksheet = workbook.add_worksheet('İşlem Logları')
        # Başlık formatı
        header_format = workbook.add_format({
            'bold': True,
            'bg_color': '#2c3e50',
            'font_color': 'white',
            'border': 1
        })
        # Başlıklar
        headers = ['ID', 'Ürün', 'İşlem', 'Eski Değer', 'Yeni Değer', 'Detaylar', 'Kullanıcı', 'Tarih']
        for col, header in enumerate(headers):
            worksheet.write(0, col, header, header_format)
        # Veriler
        for row, log in enumerate(logs or [], 1):
            worksheet.write(row, 0, log[0])  # ID
            worksheet.write(row, 1, log[1] or '')  # Ürün
            worksheet.write(row, 2, log[2] or '')  # İşlem
            worksheet.write(row, 3, log[3] or '')  # Eski Değer
            worksheet.write(row, 4, log[4] or '')  # Yeni Değer
            worksheet.write(row, 5, log[5] or '')  # Detaylar
            worksheet.write(row, 6, log[6] or 'Bilinmeyen')  # Kullanıcı
            worksheet.write(row, 7, log[7].strftime('%d.%m.%Y %H:%M:%S') if log[7] else '')  # Tarih
        # Sütun genişlikleri
        worksheet.set_column('A:A', 8)
        worksheet.set_column('B:B', 25)
        worksheet.set_column('C:C', 15)
        worksheet.set_column('D:E', 25)
        worksheet.set_column('F:F', 40)
        worksheet.set_column('G:G', 15)
        worksheet.set_column('H:H', 20)
        workbook.close()
        output.seek(0)
        from flask import Response
        filename = f"islem_loglari_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        return Response(
            output.getvalue(),
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            headers={'Content-Disposition': f'attachment; filename={filename}'}
        )
    except ImportError:
        return jsonify({'success': False, 'error': 'Excel export modülü yüklenmemiş'}), 500
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# Global değişkenler
db_manager = None
backup_manager = None

# Veritabanı konfigürasyonu
def load_db_config():
    """Veritabanı konfigürasyonunu JSON dosyasından yükle"""
    config_file = "db_config.json"
    default_config = {
        'host': 'localhost',
        'port': '3306',
        'user': 'root',
        'password': '',
        'database': 'stok_takip'
    }
    
    try:
        if os.path.exists(config_file):
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
                # Port'u string'den int'e çevir
                if 'port' in config:
                    config['port'] = int(config['port'])
                return config
        else:
            # Varsayılan config'i kaydet
            save_db_config(default_config)
            return default_config
    except Exception as e:
        print(f"⚠️ Veritabanı konfigürasyonu yüklenirken hata: {e}")
        return default_config

def save_db_config(config):
    """Veritabanı konfigürasyonunu JSON dosyasına kaydet"""
    try:
        with open("db_config.json", 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=4, ensure_ascii=False)
        return True
    except Exception as e:
        print(f"❌ Veritabanı konfigürasyonu kaydedilirken hata: {e}")


DB_CONFIG = load_db_config()

# Otomatik migration: display_name kolonu yoksa ekle

def ensure_display_name_column():
    global db_manager
    if db_manager is None:
        db_manager = init_database_manager()
    try:
        # Kolon var mı kontrol et
        result = db_manager.execute_query("SHOW COLUMNS FROM users LIKE 'display_name'", fetch=True)
        if not result:
            db_manager.execute_query("ALTER TABLE users ADD COLUMN display_name VARCHAR(50) NOT NULL DEFAULT ''")
            print("[MIGRATION] 'display_name' kolonu eklendi.")
    except Exception as e:
        print(f"[MIGRATION] display_name kolonu eklenemedi: {e}")

# Veritabanı bağlantı yöneticisi
class DatabaseManager:
    """Veritabanı bağlantı havuzu yöneticisi"""
    def __init__(self):
        self.pool = None
        self.init_connection_pool()

    def init_connection_pool(self):
        """Bağlantı havuzunu başlat"""
        try:
            self.pool = MySQLConnectionPool(
                pool_name="stok_takip_pool",
                pool_size=10,
                pool_reset_session=True,
                **DB_CONFIG
            )
            print("✅ Veritabanı bağlantı havuzu başarıyla oluşturuldu")
        except Error as e:
            print(f"❌ Veritabanı bağlantı havuzu hatası: {e}")
            self.pool = None
    
    def get_connection(self):
        """Havuzdan bağlantı al"""
        try:
            if self.pool:
                return self.pool.get_connection()
            else:
                # Fallback: Direct connection
                return mysql.connector.connect(**DB_CONFIG)
        except Error as e:
            print(f"❌ Bağlantı alma hatası: {e}")
            return None
    
    def close_connection(self, conn):
        """Bağlantıyı havuza geri ver"""
        try:
            if conn and conn.is_connected():
                conn.close()
        except Error as e:
            print(f"❌ Bağlantı kapatma hatası: {e}")
    
    def execute_query(self, query, params=None, fetch=False):
        """Havuzlu bağlantı ile sorgu çalıştır"""
        conn = None
        try:
            conn = self.get_connection()
            if not conn:
                return None
                
            cursor = conn.cursor()
            cursor.execute(query, params or ())
            
            if fetch:
                result = cursor.fetchall()
                cursor.close()
                return result
            else:
                conn.commit()
                cursor.close()
                return True
                
        except Error as e:
            print(f"❌ Sorgu hatası: {e}")
            if conn:
                conn.rollback()
            return None
        finally:
            if conn:
                self.close_connection(conn)

def init_database_manager():
    """Global veritabanı yöneticisini başlat"""
    global db_manager
    if db_manager is None:
        db_manager = DatabaseManager()
    return db_manager

def create_database_if_not_exists():
    """Veritabanı yoksa oluşturur"""
    try:
        # Veritabanı adı olmadan ilk bağlantı
        temp_config = DB_CONFIG.copy()
        temp_config.pop('database', None)
        
        conn = mysql.connector.connect(**temp_config)
        cursor = conn.cursor()
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {DB_CONFIG['database']} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        cursor.close()
        conn.close()
        print("✅ Veritabanı kontrol edildi/oluşturuldu")
    except Error as e:
        raise Error(f"Veritabanı oluşturulamadı: {e}")

def create_tables():
    """Veritabanı tablolarını oluşturur"""
    global db_manager
    if db_manager is None:
        db_manager = init_database_manager()
    
    # Items tablosu
    items_query = """
    CREATE TABLE IF NOT EXISTS items (
        id INT AUTO_INCREMENT PRIMARY KEY,
        name VARCHAR(255) NOT NULL,
        shelf VARCHAR(10) NOT NULL,
        description TEXT,
        quantity INT DEFAULT 0,
        added_by VARCHAR(50),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_name (name),
        INDEX idx_shelf (shelf),
        INDEX idx_quantity (quantity),
        INDEX idx_added_by (added_by),
        INDEX idx_created_at (created_at),
        INDEX idx_name_shelf (name, shelf),
        FULLTEXT idx_fulltext_search (name, description)
    )
    """
    db_manager.execute_query(items_query)
    
    # Logs tablosu
    log_query = """
    CREATE TABLE IF NOT EXISTS logs (
        id INT AUTO_INCREMENT PRIMARY KEY,
        item_id INT,
        item_name VARCHAR(255),
        operation VARCHAR(50) NOT NULL,
        old_value TEXT,
        new_value TEXT,
        details TEXT,
        performed_by VARCHAR(50),
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_item_id (item_id),
        INDEX idx_item_name (item_name),
        INDEX idx_operation (operation),
        INDEX idx_performed_by (performed_by),
        INDEX idx_timestamp (timestamp)
    )
    """
    db_manager.execute_query(log_query)
    
    # Shelves tablosu
    shelves_query = """
    CREATE TABLE IF NOT EXISTS shelves (
        id INT AUTO_INCREMENT PRIMARY KEY,
        code VARCHAR(10) UNIQUE NOT NULL,
        display_order INT DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_code (code),
        INDEX idx_display (display_order)
    )
    """
    db_manager.execute_query(shelves_query)

    # Varsayılan rafları ekle
    try:
        count = db_manager.execute_query("SELECT COUNT(*) FROM shelves", fetch=True)
        if count and count[0][0] == 0:
            default_shelves = [
                ("A1", 1), ("A2", 2), ("A3", 3), ("A4", 4), ("A5", 5),
                ("B1", 6), ("B2", 7), ("B3", 8), ("B4", 9), ("B5", 10),
                ("C1", 11), ("C2", 12), ("C3", 13), ("C4", 14), ("C5", 15)
            ]
            for shelf_code, order in default_shelves:
                db_manager.execute_query(
                    "INSERT INTO shelves (code, display_order) VALUES (%s, %s)",
                    (shelf_code, order)
                )
    except Error:
        pass

    # Users tablosu
    users_query = """
    CREATE TABLE IF NOT EXISTS users (
        id INT AUTO_INCREMENT PRIMARY KEY,
        username VARCHAR(50) UNIQUE NOT NULL,
        display_name VARCHAR(50) NOT NULL,
        password_hash VARCHAR(255) NOT NULL,
        role ENUM('Admin', 'Görevli', 'Sadece Görüntüleyici') NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_username (username),
        INDEX idx_role (role)
    )
    """
    db_manager.execute_query(users_query)
    
    # Varsayılan admin kullanıcısını ekle
    existing_users = db_manager.execute_query("SELECT id FROM users LIMIT 1", fetch=True)
    if not existing_users:
        hashed_password = bcrypt.hashpw("admin".encode('utf-8'), bcrypt.gensalt())
        db_manager.execute_query(
            "INSERT INTO users (username, display_name, password_hash, role) VALUES (%s, %s, %s, %s)",
            ("admin", "Yönetici", hashed_password.decode('utf-8'), "Admin")
        )

    # Change tracking tablosu
    change_tracking_query = """
    CREATE TABLE IF NOT EXISTS change_tracking (
        id INT AUTO_INCREMENT PRIMARY KEY,
        table_name VARCHAR(50) NOT NULL,
        operation VARCHAR(20) NOT NULL,
        record_id INT,
        changed_by VARCHAR(50),
        change_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_timestamp (change_timestamp),
        INDEX idx_table (table_name)
    )
    """
    db_manager.execute_query(change_tracking_query)

class BackupManager:
    """Veritabanı yedekleme yöneticisi"""
    
    def __init__(self, backup_dir="backups"):
        self.backup_dir = backup_dir
        self.ensure_backup_directory()
        self.backup_thread = None
        self.running = False
        
    def ensure_backup_directory(self):
        """Yedekleme klasörünü oluştur"""
        if not os.path.exists(self.backup_dir):
            os.makedirs(self.backup_dir)
    
    def create_backup(self, backup_type="manual"):
        """Veritabanı yedeği oluştur"""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_filename = f"stok_backup_{backup_type}_{timestamp}.sql"
            backup_path = os.path.join(self.backup_dir, backup_filename)
            
            # mysqldump komutu
            cmd = [
                "mysqldump",
                f"--host={DB_CONFIG['host']}",
                f"--port={DB_CONFIG['port']}",
                f"--user={DB_CONFIG['user']}",
                f"--password={DB_CONFIG['password']}",
                "--single-transaction",
                "--routines",
                "--triggers",
                DB_CONFIG['database']
            ]
            
            with open(backup_path, 'w', encoding='utf-8') as f:
                result = subprocess.run(cmd, stdout=f, stderr=subprocess.PIPE, text=True)
                
            if result.returncode == 0:
                print(f"✅ Yedek oluşturuldu: {backup_filename}")
                return backup_path
            else:
                print(f"❌ Yedek hatası: {result.stderr}")
                return None
                
        except Exception as e:
            print(f"❌ Yedek oluşturma hatası: {e}")
            return None
    
    # cleanup_old_backups fonksiyonu kaldırıldı, eski yedekler artık silinmez.

def init_backup_manager():
    """Global yedekleme yöneticisini başlat"""
    global backup_manager
    if backup_manager is None:
        backup_manager = BackupManager()
    return backup_manager


# Authentication decorators (YETKİ KONTROL FONKSİYONLARI)
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'role' not in session or session['role'] != 'Admin':
            flash('Bu işlem için admin yetkisi gereklidir.', 'error')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

def staff_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'role' not in session or session['role'] == 'Sadece Görüntüleyici':
            flash('Bu işlem için yetkiniz bulunmamaktadır.', 'error')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function
# Sadece tabloyu döndüren endpoint

# Utility functions
def log_operation(item_id, item_name, operation, old_value=None, new_value=None, details=None):
    """İşlemleri log tablosuna kaydet"""
    global db_manager
    if db_manager is None:
        return
    
    query = """
    INSERT INTO logs (item_id, item_name, operation, old_value, new_value, details, performed_by)
    VALUES (%s, %s, %s, %s, %s, %s, %s)
    """
    db_manager.execute_query(query, (
        item_id, item_name, operation, old_value, new_value, details, 
        session.get('username', 'Bilinmeyen')
    ))
    
    # Change tracking
    track_change("items", operation, item_id, session.get('username'))

def track_change(table_name, operation, record_id=None, changed_by=None):
    """Değişiklikleri takip et"""
    global db_manager
    if db_manager is None:
        return
    
    try:
        db_manager.execute_query(
            "INSERT INTO change_tracking (table_name, operation, record_id, changed_by) VALUES (%s, %s, %s, %s)",
            (table_name, operation, record_id, changed_by)
        )
        
        # Real-time güncellemeler için WebSocket (gelecekte eklenebilir)
        # Şimdilik değişiklik logları veritabanında saklanıyor
        pass
        
    except Error as e:
        print(f"❌ Change tracking hatası: {e}")

def get_shelves():
    """Raf kodlarını doğal sıralama ile döndürür"""
    global db_manager
    if db_manager is None:
        return []
    
    rows = db_manager.execute_query("SELECT code FROM shelves ORDER BY code ASC", fetch=True)
    if not rows:
        return []
    
    return [r[0] for r in rows if r and r[0] is not None]

# Routes
@app.route('/')
def index():
    # Her zaman login ekranına yönlendir (güvenlik için)
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    global db_manager
    # admin/admin kullanıcısını otomatik sil: kullanıcı sayısı 2'den fazlaysa ve başka admin varsa
    try:
        if db_manager is None:
            db_manager = init_database_manager()
        user_count = db_manager.execute_query("SELECT COUNT(*) FROM users", fetch=True)[0][0]
        if user_count > 2:
            # admin dışında başka admin var mı?
            other_admins = db_manager.execute_query("SELECT id FROM users WHERE username != 'admin' AND role = 'Admin' LIMIT 1", fetch=True)
            if other_admins:
                db_manager.execute_query("DELETE FROM users WHERE username = 'admin'")
    except Exception:
        pass
    # Her login ekranı açıldığında session'ı temizle (güvenlik için)
    session.clear()
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        if not username or not password:
            flash('Kullanıcı adı ve şifre gereklidir.', 'error')
            return render_template('login.html')
        
        if db_manager is None:
            db_manager = init_database_manager()
        
        # Kullanıcı doğrulama
        query = "SELECT id, username, display_name, password_hash, role FROM users WHERE username = %s"
        result = db_manager.execute_query(query, (username,), fetch=True)
        
        if result:
            user_id, username, display_name, password_hash, role = result[0]
            
            # Şifre kontrolü
            if bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8')):
                session['user_id'] = user_id
                session['username'] = username
                session['display_name'] = display_name
                session['role'] = role
                
                flash(f'Hoş geldiniz, {display_name}!', 'success')
                return redirect(url_for('dashboard'))
            else:
                flash('Geçersiz şifre.', 'error')
        else:
            flash('Kullanıcı bulunamadı.', 'error')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Başarıyla çıkış yaptınız.', 'info')
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    global db_manager
    if db_manager is None:
        db_manager = init_database_manager()
    
    # İstatistikler
    stats = {}
    
    # Toplam ürün sayısı
    result = db_manager.execute_query("SELECT COUNT(*) FROM items", fetch=True)
    stats['total_items'] = result[0][0] if result else 0
    
    # Toplam stok
    result = db_manager.execute_query("SELECT SUM(quantity) FROM items", fetch=True)
    stats['total_stock'] = result[0][0] if result and result[0][0] else 0
    
    # Az stok (1-5 arası)
    result = db_manager.execute_query("SELECT COUNT(*) FROM items WHERE quantity BETWEEN 1 AND 5", fetch=True)
    stats['low_stock'] = result[0][0] if result else 0
    
    # Tükenen ürünler
    result = db_manager.execute_query("SELECT COUNT(*) FROM items WHERE quantity = 0", fetch=True)
    stats['out_of_stock'] = result[0][0] if result else 0
    
    # Son eklenen ürünler (5 adet)
    recent_items = db_manager.execute_query(
        "SELECT name, shelf, quantity, added_by, created_at FROM items ORDER BY created_at DESC LIMIT 5",
        fetch=True
    )
    
    from datetime import datetime
    current_time = datetime.now().strftime('%d.%m.%Y %H:%M')
    return render_template('dashboard.html', 
                         stats=stats, 
                         recent_items=recent_items or [],
                         username=session.get('username'),
                         display_name=session.get('display_name'),
                         role=session.get('role'),
                         current_time=current_time)

@app.route('/items')
@login_required
def items_list():
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '')
    shelf_filter = request.args.get('shelf', '')
    stock_filter = request.args.get('stock', '')
    
    page_size = 10
    offset = (page - 1) * page_size

    # Ekleyen kişi filtresi
    added_by_filter = request.args.get('added_by', 'Tümü')
    # Benzersiz ekleyen kişi listesi
    added_by_list_result = db_manager.execute_query("SELECT DISTINCT added_by FROM items WHERE added_by IS NOT NULL AND added_by != ''", fetch=True)
    added_by_list = sorted([row[0] for row in added_by_list_result if row[0]])

    # Sıralama parametreleri
    sort = request.args.get('sort', 'name')
    dir_ = request.args.get('dir', 'asc').lower()
    # Güvenli sütun ve yön listesi
    valid_columns = ['id', 'name', 'shelf', 'description', 'quantity', 'added_by', 'created_at']
    valid_dirs = ['asc', 'desc']
    if sort not in valid_columns:
        sort = 'name'
    if dir_ not in valid_dirs:
        dir_ = 'asc'

    # Base query
    where_conditions = []
    params = []

    if search:
        where_conditions.append("(name LIKE %s OR description LIKE %s)")
        params.extend([f"%{search}%", f"%{search}%"])

    if shelf_filter and shelf_filter != 'Tümü':
        where_conditions.append("shelf = %s")
        params.append(shelf_filter)

    if stock_filter and stock_filter != 'Tümü':
        if stock_filter == 'Stokta Var':
            where_conditions.append("quantity > 5")
        elif stock_filter == 'Az Stok':
            where_conditions.append("quantity BETWEEN 1 AND 5")
        elif stock_filter == 'Tükendi':
            where_conditions.append("quantity = 0")

    if added_by_filter and added_by_filter != 'Tümü':
        where_conditions.append("added_by = %s")
        params.append(added_by_filter)

    where_clause = ""
    if where_conditions:
        where_clause = "WHERE " + " AND ".join(where_conditions)

    # Count total items
    count_query = f"SELECT COUNT(*) FROM items {where_clause}"
    total_result = db_manager.execute_query(count_query, params, fetch=True)
    total_items = total_result[0][0] if total_result else 0

    # Get items for current page
    items_query = f"""
    SELECT id, name, shelf, description, quantity, added_by, created_at 
    FROM items {where_clause} 
    ORDER BY {sort} {dir_.upper()} 
    LIMIT %s OFFSET %s
    """
    items = db_manager.execute_query(items_query, params + [page_size, offset], fetch=True)

    # Calculate pagination
    total_pages = (total_items + page_size - 1) // page_size

    return render_template('items.html',
                         items=items or [],
                         page=page,
                         total_pages=total_pages,
                         total_items=total_items,
                         search=search,
                         shelf_filter=shelf_filter,
                         stock_filter=stock_filter,
                         added_by_filter=added_by_filter,
                         added_by_list=added_by_list,
                         shelves=get_shelves(),
                         username=session.get('username'),
                         role=session.get('role'),
                         sort=sort,
                         dir=dir_)

# API Routes
@app.route('/api/dashboard_stats')
@login_required
def api_dashboard_stats():
    """Dashboard istatistiklerini JSON olarak döndür"""
    global db_manager
    if db_manager is None:
        db_manager = init_database_manager()
    
    stats = {}
    
    # Toplam ürün sayısı
    result = db_manager.execute_query("SELECT COUNT(*) FROM items", fetch=True)
    stats['total_items'] = result[0][0] if result else 0
    
    # Toplam stok
    result = db_manager.execute_query("SELECT SUM(quantity) FROM items", fetch=True)
    stats['total_stock'] = result[0][0] if result and result[0][0] else 0
    
    # Az stok (1-5 arası)
    result = db_manager.execute_query("SELECT COUNT(*) FROM items WHERE quantity BETWEEN 1 AND 5", fetch=True)
    stats['low_stock'] = result[0][0] if result else 0
    
    # Tükenen ürünler
    result = db_manager.execute_query("SELECT COUNT(*) FROM items WHERE quantity = 0", fetch=True)
    stats['out_of_stock'] = result[0][0] if result else 0
    
    return jsonify(stats)

@app.route('/api/items/<int:item_id>/increase', methods=['POST'])
@staff_required
def api_increase_stock(item_id):
    """Ürün stokunu 1 artır"""
    global db_manager
    if db_manager is None:
        return jsonify({'success': False, 'error': 'Veritabanı bağlantısı yok'})
    
    try:
        # Mevcut ürün bilgisini al
        item_result = db_manager.execute_query(
            "SELECT name, quantity FROM items WHERE id = %s", 
            (item_id,), fetch=True
        )
        
        if not item_result:
            return jsonify({'success': False, 'error': 'Ürün bulunamadı'})
        
        item_name, old_quantity = item_result[0]
        new_quantity = old_quantity + 1
        
        # Stok güncelle
        update_result = db_manager.execute_query(
            "UPDATE items SET quantity = %s WHERE id = %s",
            (new_quantity, item_id)
        )
        
        if update_result:
            # Log kaydı
            log_operation(item_id, item_name, "Stok Artırma", 
                         str(old_quantity), str(new_quantity), 
                         "Stok miktarı 1 artırıldı")
            
            return jsonify({'success': True, 'new_quantity': new_quantity})
        else:
            return jsonify({'success': False, 'error': 'Stok güncellenemedi'})
            
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/items/<int:item_id>/decrease', methods=['POST'])
@staff_required
def api_decrease_stock(item_id):
    """Ürün stokunu 1 azalt"""
    global db_manager
    if db_manager is None:
        return jsonify({'success': False, 'error': 'Veritabanı bağlantısı yok'})
    
    try:
        # Mevcut ürün bilgisini al
        item_result = db_manager.execute_query(
            "SELECT name, quantity FROM items WHERE id = %s", 
            (item_id,), fetch=True
        )
        
        if not item_result:
            return jsonify({'success': False, 'error': 'Ürün bulunamadı'})
        
        item_name, old_quantity = item_result[0]
        
        if old_quantity <= 0:
            return jsonify({'success': False, 'error': 'Stok zaten sıfır'})
        
        new_quantity = old_quantity - 1
        
        # Stok güncelle
        update_result = db_manager.execute_query(
            "UPDATE items SET quantity = %s WHERE id = %s",
            (new_quantity, item_id)
        )
        
        if update_result:
            # Log kaydı
            log_operation(item_id, item_name, "Stok Azaltma", 
                         str(old_quantity), str(new_quantity), 
                         "Stok miktarı 1 azaltıldı")
            
            return jsonify({'success': True, 'new_quantity': new_quantity})
        else:
            return jsonify({'success': False, 'error': 'Stok güncellenemedi'})
            
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/items/<int:item_id>', methods=['DELETE'])
@staff_required
def api_delete_item(item_id):
    """Ürün sil"""
    global db_manager
    if db_manager is None:
        return jsonify({'success': False, 'error': 'Veritabanı bağlantısı yok'})
    
    try:
        # Ürün bilgisini al (log için)
        item_result = db_manager.execute_query(
            "SELECT name, shelf, description, quantity FROM items WHERE id = %s", 
            (item_id,), fetch=True
        )
        
        if not item_result:
            return jsonify({'success': False, 'error': 'Ürün bulunamadı'})
        
        item_name, shelf, description, quantity = item_result[0]
        
        # Ürünü sil
        delete_result = db_manager.execute_query(
            "DELETE FROM items WHERE id = %s", (item_id,)
        )
        
        if delete_result:
            # Log kaydı
            log_operation(item_id, item_name, "Silme", 
                         f"Raf: {shelf}, Stok: {quantity}", None, 
                         f"Ürün sistemden silindi: {description}")
            
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'error': 'Ürün silinemedi'})
            
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/items/bulk_delete', methods=['POST'])
@staff_required
def api_bulk_delete():
    """Çoklu ürün silme"""
    global db_manager
    if db_manager is None:
        return jsonify({'success': False, 'error': 'Veritabanı bağlantısı yok'})
    
    try:
        data = request.get_json()
        item_ids = data.get('items', [])
        
        if not item_ids:
            return jsonify({'success': False, 'error': 'Silinecek ürün seçilmedi'})
        
        deleted_count = 0
        
        for item_id in item_ids:
            # Ürün bilgisini al
            item_result = db_manager.execute_query(
                "SELECT name FROM items WHERE id = %s", 
                (item_id,), fetch=True
            )
            
            if item_result:
                item_name = item_result[0][0]
                
                # Ürünü sil
                delete_result = db_manager.execute_query(
                    "DELETE FROM items WHERE id = %s", (item_id,)
                )
                
                if delete_result:
                    deleted_count += 1
                    # Log kaydı
                    log_operation(item_id, item_name, "Toplu Silme", 
                                 None, None, "Çoklu seçim ile silindi")
        
        return jsonify({'success': True, 'deleted_count': deleted_count})
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/create_backup', methods=['POST'])
@admin_required
def api_create_backup():
    """Manuel yedek oluştur"""
    global backup_manager
    if backup_manager is None:
        backup_manager = init_backup_manager()
    
    try:
        backup_path = backup_manager.create_backup("manual")
        if backup_path:
            return jsonify({'success': True, 'backup_path': backup_path})
        else:
            return jsonify({'success': False, 'error': 'Yedek oluşturulamadı'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/add_item_modal')
@staff_required
def api_add_item_modal():
    """Yeni ürün ekleme modal'ını döndür"""
    shelves = get_shelves()
    return render_template('modals/add_item.html', shelves=shelves)

@app.route('/api/add_item', methods=['POST'])
@staff_required
def api_add_item():
    """Yeni ürün ekle"""
    global db_manager
    if db_manager is None:
        return jsonify({'success': False, 'error': 'Veritabanı bağlantısı yok'})
    
    try:
        name = request.form.get('name', '').strip()
        shelf = request.form.get('shelf', '').strip()
        description = request.form.get('description', '').strip()
        quantity = int(request.form.get('quantity', 0))
        
        if not name or not shelf:
            return jsonify({'success': False, 'error': 'Ürün adı ve raf bilgisi zorunludur'})
        
        # Aynı isimde ürün var mı kontrol et (aynı rafta mükerrer olmasın)
        existing = db_manager.execute_query(
            "SELECT id FROM items WHERE name = %s AND shelf = %s", 
            (name, shelf), fetch=True
        )
        
        if existing:
            return jsonify({'success': False, 'error': 'Bu ürün bu rafta zaten mevcut'})
        
        # Ürünü ekle
        insert_result = db_manager.execute_query(
            """INSERT INTO items (name, shelf, description, quantity, added_by) 
               VALUES (%s, %s, %s, %s, %s)""",
            (name, shelf, description, quantity, session.get('display_name') or session.get('username'))
        )
        
        if insert_result:
            # Log kaydı
            log_operation(None, name, "Ekleme", None, 
                         f"Raf: {shelf}, Stok: {quantity}", 
                         f"Yeni ürün eklendi: {name}")
            
            return jsonify({'success': True, 'message': 'Ürün başarıyla eklendi'})
        else:
            return jsonify({'success': False, 'error': 'Ürün eklenemedi'})
            
    except ValueError:
        return jsonify({'success': False, 'error': 'Geçersiz stok miktarı'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/edit_item_modal/<int:item_id>')
@staff_required
def api_edit_item_modal(item_id):
    """Ürün düzenleme modal'ını döndür"""
    global db_manager
    if db_manager is None:
        return "Veritabanı bağlantısı yok", 500
    
    # Ürün bilgilerini al
    item_result = db_manager.execute_query(
        "SELECT id, name, shelf, description, quantity FROM items WHERE id = %s",
        (item_id,), fetch=True
    )
    
    if not item_result:
        return "Ürün bulunamadı", 404
    
    item = item_result[0]
    shelves = get_shelves()
    
    return render_template('modals/edit_item.html', item=item, shelves=shelves)

@app.route('/api/edit_item/<int:item_id>', methods=['POST'])
@staff_required
def api_edit_item(item_id):
    """Ürün bilgilerini güncelle"""
    global db_manager
    if db_manager is None:
        return jsonify({'success': False, 'error': 'Veritabanı bağlantısı yok'})
    
    try:
        # Mevcut ürün bilgilerini al
        item_result = db_manager.execute_query(
            "SELECT name, shelf, description, quantity FROM items WHERE id = %s",
            (item_id,), fetch=True
        )
        
        if not item_result:
            return jsonify({'success': False, 'error': 'Ürün bulunamadı'})
        
        old_name, old_shelf, old_description, old_quantity = item_result[0]
        
        # Yeni bilgileri al
        name = request.form.get('name', '').strip()
        shelf = request.form.get('shelf', '').strip()
        description = request.form.get('description', '').strip()
        quantity = int(request.form.get('quantity', 0))
        
        if not name or not shelf:
            return jsonify({'success': False, 'error': 'Ürün adı ve raf bilgisi zorunludur'})
        
        # Güncelle
        update_result = db_manager.execute_query(
            """UPDATE items SET name = %s, shelf = %s, description = %s, quantity = %s 
               WHERE id = %s""",
            (name, shelf, description, quantity, item_id)
        )
        
        if update_result:
            # Değişiklikleri log'la
            changes = []
            if old_name != name:
                changes.append(f"İsim: {old_name} → {name}")
            if old_shelf != shelf:
                changes.append(f"Raf: {old_shelf} → {shelf}")
            if old_description != description:
                changes.append(f"Açıklama: {old_description} → {description}")
            if old_quantity != quantity:
                changes.append(f"Stok: {old_quantity} → {quantity}")
            
            if changes:
                log_operation(item_id, name, "Güncelleme", 
                             "; ".join([f"{old_name}, {old_shelf}, {old_quantity}"]), 
                             "; ".join([f"{name}, {shelf}, {quantity}"]),
                             "; ".join(changes))
            
            return jsonify({'success': True, 'message': 'Ürün başarıyla güncellendi'})
        else:
            return jsonify({'success': False, 'error': 'Ürün güncellenemedi'})
            
    except ValueError:
        return jsonify({'success': False, 'error': 'Geçersiz stok miktarı'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/logs_modal')
@login_required
def api_logs_modal():
    """İşlem geçmişi modal'ını döndür"""
    return render_template('modals/logs.html')


@app.route('/api/logs')
@login_required
def api_logs():
    """İşlem geçmişini JSON olarak döndür (sayfalama destekli)"""
    print("[DEBUG] /api/logs endpoint çağrıldı")
    global db_manager
    if db_manager is None:
        print("[DEBUG] db_manager yok, boş log listesi dönülüyor")
        return jsonify({'logs': [], 'total': 0})

    # Filtreleme parametreleri
    operation_filter = request.args.get('operation', '')
    user_filter = request.args.get('user', '')
    date_filter = request.args.get('date', '')
    limit = int(request.args.get('limit', 10))
    page = int(request.args.get('page', 1))
    offset = (page - 1) * limit

    # Base query
    where_conditions = []
    params = []

    if operation_filter:
        where_conditions.append("l.operation = %s")
        params.append(operation_filter)

    # Kullanıcı filtresi: display_name üzerinden (kısmi eşleşme), yoksa performed_by ile de eşleştir
    if user_filter:
        where_conditions.append("(u.display_name LIKE %s OR l.performed_by LIKE %s)")
        like_val = f"%{user_filter}%"
        params.extend([like_val, like_val])

    if date_filter:
        if date_filter == '24h':
            where_conditions.append("l.timestamp >= DATE_SUB(NOW(), INTERVAL 1 DAY)")
        elif date_filter == '7d':
            where_conditions.append("l.timestamp >= DATE_SUB(NOW(), INTERVAL 7 DAY)")
        elif date_filter == '30d':
            where_conditions.append("l.timestamp >= DATE_SUB(NOW(), INTERVAL 30 DAY)")

    where_clause = ""
    if where_conditions:
        where_clause = "WHERE " + " AND ".join(where_conditions)

    # Toplam log sayısı
    # Sayım için de users tablosuna join yap (display_name filtresi için gerekli)
    count_query = f"SELECT COUNT(*) FROM logs l LEFT JOIN users u ON l.performed_by = u.username {where_clause}"
    total_result = db_manager.execute_query(count_query, params, fetch=True)
    total_logs = total_result[0][0] if total_result else 0

    # Logs'ları al (sayfalı)
    logs_query = f"""
    SELECT l.id, l.item_name, l.operation, l.old_value, l.new_value, l.details, 
        COALESCE(u.display_name, l.performed_by) as display_name, l.timestamp
    FROM logs l
    LEFT JOIN users u ON l.performed_by = u.username
    {where_clause}
    ORDER BY l.timestamp DESC
    LIMIT %s OFFSET %s
    """
    logs = db_manager.execute_query(logs_query, params + [limit, offset], fetch=True)
    print(f"[DEBUG] Veritabanından dönen log sayısı: {len(logs) if logs else 0}")

    # JSON formatına çevir
    logs_list = []
    for log in logs or []:
        # Ekleme işlemi için değişiklik alanına ürün adı gelsin
        if log[2] == 'Ekleme':
            change = log[1]
        else:
            change = log[3]
        logs_list.append({
            'id': log[0],
            'item_name': log[1],
            'operation': log[2],
            'change': change,
            'old_value': log[3],
            'new_value': log[4],
            'details': log[5],
            'performed_by': log[6],
            'timestamp': log[7].isoformat(sep='T', timespec='seconds') if log[7] else '',
            'timestamp_readable': log[7].strftime('%d.%m.%Y %H:%M:%S') if log[7] else ''
        })
    print(f"[DEBUG] JSON'a çevrilen log sayısı: {len(logs_list)}")
    return jsonify({'logs': logs_list, 'total': total_logs})

@app.route('/api/export_items')
@login_required
def api_export_items():
    """Ürünleri Excel formatında dışa aktar"""
    global db_manager
    if db_manager is None:
        return "Veritabanı bağlantısı yok", 500
    
    try:
        from io import BytesIO
        import xlsxwriter
        
        # Filtreleme parametreleri
        search = request.args.get('search', '')
        shelf_filter = request.args.get('shelf', '')
        stock_filter = request.args.get('stock', '')
        selected_items = request.args.get('items', '')
        
        # Query oluştur
        where_conditions = []
        params = []
        
        if selected_items:
            # Seçili ürünler
            item_ids = selected_items.split(',')
            placeholders = ','.join(['%s'] * len(item_ids))
            where_conditions.append(f"id IN ({placeholders})")
            params.extend(item_ids)
        else:
            # Filtreleme
            if search:
                where_conditions.append("(name LIKE %s OR description LIKE %s)")
                params.extend([f"%{search}%", f"%{search}%"])
            
            if shelf_filter and shelf_filter != 'Tümü':
                where_conditions.append("shelf = %s")
                params.append(shelf_filter)
            
            if stock_filter and stock_filter != 'Tümü':
                if stock_filter == 'Stokta Var':
                    where_conditions.append("quantity > 5")
                elif stock_filter == 'Az Stok':
                    where_conditions.append("quantity BETWEEN 1 AND 5")
                elif stock_filter == 'Tükendi':
                    where_conditions.append("quantity = 0")
        
        where_clause = ""
        if where_conditions:
            where_clause = "WHERE " + " AND ".join(where_conditions)
        
        # Verileri al
        query = f"""
        SELECT id, name, shelf, description, quantity, added_by, created_at
        FROM items {where_clause}
        ORDER BY name
        """
        
        items = db_manager.execute_query(query, params, fetch=True)
        
        # Excel dosyası oluştur
        output = BytesIO()
        workbook = xlsxwriter.Workbook(output)
        worksheet = workbook.add_worksheet('Stok Listesi')
        
        # Başlık formatı
        header_format = workbook.add_format({
            'bold': True,
            'bg_color': '#2c3e50',
            'font_color': 'white',
            'border': 1
        })
        
        # Başlıklar
        headers = ['ID', 'Ürün Adı', 'Raf', 'Açıklama', 'Stok Miktarı', 'Ekleyen', 'Ekleme Tarihi']
        for col, header in enumerate(headers):
            worksheet.write(0, col, header, header_format)
        
        # Veriler
        for row, item in enumerate(items or [], 1):
            worksheet.write(row, 0, item[0])  # ID
            worksheet.write(row, 1, item[1])  # Name
            worksheet.write(row, 2, item[2])  # Shelf
            worksheet.write(row, 3, item[3] or '')  # Description
            worksheet.write(row, 4, item[4])  # Quantity
            worksheet.write(row, 5, item[5] or 'Bilinmeyen')  # Added by
            worksheet.write(row, 6, item[6].strftime('%d.%m.%Y %H:%M') if item[6] else '')  # Created at
        
        # Sütun genişliklerini ayarla
        worksheet.set_column('A:A', 8)   # ID
        worksheet.set_column('B:B', 25)  # Name
        worksheet.set_column('C:C', 10)  # Shelf
        worksheet.set_column('D:D', 40)  # Description
        worksheet.set_column('E:E', 12)  # Quantity
        worksheet.set_column('F:F', 15)  # Added by
        worksheet.set_column('G:G', 18)  # Created at
        
        workbook.close()
        output.seek(0)
        
        # Response oluştur
        from flask import Response
        filename = f"stok_listesi_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        
        return Response(
            output.getvalue(),
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            headers={'Content-Disposition': f'attachment; filename={filename}'}
        )
        
    except ImportError:
        return jsonify({'success': False, 'error': 'Excel export modülü yüklenmemiş'}), 500
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# Toplu kullanıcı silme API
def delete_users_bulk():
    data = request.get_json()
    user_ids = data.get('user_ids', [])
    if not user_ids or not isinstance(user_ids, list):
        return jsonify({'success': False, 'error': 'Silinecek kullanıcı seçilmedi.'})
    deleted_count = 0
    blocked = []
    for user_id in user_ids:
        # Kendi hesabını ve admin'i silmeyi engelle
        user_row = db_manager.execute_query("SELECT username FROM users WHERE id=%s", (user_id,), fetch=True)
        username = user_row[0][0] if user_row else None
        if not username or username == 'admin' or str(user_id) == str(session.get('user_id')):
            blocked.append(username or user_id)
            continue
        db_manager.execute_query("DELETE FROM users WHERE id=%s", (user_id,))
        deleted_count += 1
    if blocked and deleted_count == 0:
        return jsonify({'success': False, 'error': f"Bazı kullanıcılar silinemedi: {', '.join(str(b) for b in blocked)}"})
    elif blocked:
        return jsonify({'success': True, 'message': f"{deleted_count} kullanıcı silindi. Bazı kullanıcılar silinemedi: {', '.join(str(b) for b in blocked)}"})
    else:
        return jsonify({'success': True, 'message': f"{deleted_count} kullanıcı silindi."})

app.add_url_rule('/api/delete_users_bulk', 'delete_users_bulk', admin_required(delete_users_bulk), methods=['POST'])

if __name__ == '__main__':
    print("🚀 Flask Stok Takip Sistemi başlatılıyor...")
    try:
        # Veritabanı oluştur
        create_database_if_not_exists()
        # Database manager'ı başlat
        init_database_manager()
        # Tabloları oluştur
        create_tables()
        # Otomatik migration: display_name kolonu ekle
        ensure_display_name_column()
        # Backup manager'ı başlat
        init_backup_manager()
        print("✅ Sistem başarıyla başlatıldı")
        # Flask uygulamasını başlat
        app.run(debug=True, host='0.0.0.0', port=5000)
    except Exception as e:
        print(f"❌ Sistem başlatma hatası: {e}")
