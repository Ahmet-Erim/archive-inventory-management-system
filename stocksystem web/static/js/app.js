// exportData fonksiyonunu global yap
// ...existing code...
// Çoklu ürün silme
function bulkDelete() {
    const selected = JSON.parse(localStorage.getItem('selectedItems') || '[]');
    if (!selected.length) {
        showNotification('Silmek için ürün seçin!', 'warning');
        return;
    }
    if (!confirm('Seçili ürünleri silmek istediğinize emin misiniz?')) return;
    fetch('/api/items_bulk_delete', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ids: selected})
    })
    .then(resp => resp.json())
    .then(data => {
        if (data.success) {
            showNotification('Seçili ürünler silindi', 'success');
            localStorage.removeItem('selectedItems');
            if (window.stockManager && typeof window.stockManager.performSearch === 'function') {
                window.stockManager.performSearch(document.getElementById('search')?.value || '');
            } else {
                window.location.reload();
            }
        } else {
            showNotification(data.message || 'Silme başarısız', 'error');
        }
    })
    .catch(() => showNotification('Silme sırasında hata oluştu', 'error'));

}


// Çoklu ürün Excel'e aktar
function bulkExport() {
    const selected = JSON.parse(localStorage.getItem('selectedItems') || '[]');
    if (!selected.length) {
        showNotification('Aktarmak için ürün seçin!', 'warning');
        return;
    }
    // Seçili id'lerle bir link oluşturup indirme başlat
    const url = '/api/items_bulk_export?ids=' + encodeURIComponent(JSON.stringify(selected));
    window.open(url, '_blank');
}

window.bulkDelete = bulkDelete;
window.bulkExport = bulkExport;
// Fonksiyonları kesinlikle global yapmak için dosya sonunda window'a ata
if (typeof userManagement === 'function') window.userManagement = userManagement;
if (typeof shelfManagement === 'function') window.shelfManagement = shelfManagement;
// Filtre formu submit edildiğinde sayfa yenilenmesini engelle ve tabloyu AJAX ile güncelle
document.addEventListener('DOMContentLoaded', function() {

// Form ve inputlar
const filterForm = document.getElementById('filterForm');
const searchInput = document.getElementById('search');
const shelfInput = document.getElementById('shelf');
const stockInput = document.getElementById('stock');
const addedByInput = document.getElementById('added_by');
const itemsTableContainer = document.getElementById('itemsTableContainer');

// AJAX ile tablo güncelleme (sadece arama için kullanılacak)
function updateTableAJAX() {
    if (!itemsTableContainer) return;
    const params = new URLSearchParams();
    params.set('search', searchInput?.value || '');
    params.set('shelf', shelfInput?.value || '');
    params.set('stock', stockInput?.value || '');
    params.set('added_by', addedByInput?.value || '');
    fetch('/api/items_table?' + params.toString(), {
        method: 'GET',
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
    })
    .then(resp => resp.text())
    .then(html => {
        itemsTableContainer.innerHTML = html;
    });
}

if (filterForm) {
    // Raf, stok veya ekleyen kişi değişince form submit ile sayfa yenilensin
    if (shelfInput) shelfInput.addEventListener('change', function() {
        filterForm.setAttribute('data-fullsubmit', '1');
        filterForm.submit();
    });
    if (stockInput) stockInput.addEventListener('change', function() {
        filterForm.setAttribute('data-fullsubmit', '1');
        filterForm.submit();
    });
    if (addedByInput) addedByInput.addEventListener('change', function() {
        filterForm.setAttribute('data-fullsubmit', '1');
        filterForm.submit();
    });

    // Submit olduğunda karar ver
    filterForm.addEventListener('submit', function(e) {
        if (filterForm.getAttribute('data-fullsubmit') === '1') {
            // Tam yenileme olacak, bayrağı temizle
            filterForm.removeAttribute('data-fullsubmit');
            return; // preventDefault çağırma
        }
        // Sadece arama için AJAX
        e.preventDefault();
        if (searchInput && searchInput.value.trim() !== '') {
            updateTableAJAX();
        }
    });
}

// Diğer formlarda validasyon (filtre formu hariç)
document.querySelectorAll('form').forEach(form => {
    if (form.id !== 'filterForm') {
        form.addEventListener('submit', function(e) {
            if (!window.stockManager.validateForm(this)) {
                e.preventDefault();
            }
        });
    }
});


// Veritabanı yedekleri modalı için sayfa geçişi (pagination)
function loadBackupPage(page) {
    if (page < 1) return;
    fetch(`/api/database_backups_modal?page=${page}`)
        .then(resp => resp.text())
        .then(html => {
            const temp = document.createElement('div');
            temp.innerHTML = html;
            const incomingBody = temp.querySelector('#databaseBackupsModal .modal-body');
            const currentModal = document.getElementById('databaseBackupsModal');
            const currentBody = currentModal ? currentModal.querySelector('.modal-body') : null;
            if (incomingBody && currentBody) {
                currentBody.innerHTML = incomingBody.innerHTML;
            } else if (currentModal) {
                // Fallback: tüm modalı değiştir (nadiren gerekli)
                currentModal.outerHTML = html;
                const newModal = document.getElementById('databaseBackupsModal');
                if (newModal) {
                    const bsModal = new bootstrap.Modal(newModal);
                    bsModal.show();
                }
            }
        });
}
// Veritabanı yedeğini geri yükle
function restoreDatabaseBackup(filename, btn) {
    if (!filename) return;
    if (!confirm('Seçili yedek ile veritabanı geri yüklenecek. Tüm mevcut veriler DEĞİŞECEK!\n\nDevam etmek istediğinize emin misiniz?')) return;
    if (btn) {
        btn.disabled = true;
        btn.innerHTML = '<i class="loading-spinner me-1"></i> Yükleniyor...';
    }
    fetch('/api/restore_backup', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({filename})
    })
    .then(resp => resp.json())
    .then(data => {
        if (data.success) {
            showNotification('Veritabanı başarıyla geri yüklendi', 'success');
            // Tabloyu güncelle (sayfa yenileme yok)
            if (typeof refreshCurrentView === 'function') refreshCurrentView();
        } else {
            showNotification('Geri yükleme hatası: ' + (data.error || 'Bilinmeyen hata'), 'error');
            if (btn) {
                btn.disabled = false;
                btn.innerHTML = '<i class="bi bi-arrow-counterclockwise"></i> Geri Yükle';
            }
        }
    })
    .catch(() => {
        showNotification('Geri yükleme sırasında ağ hatası oluştu', 'error');
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = '<i class="bi bi-arrow-counterclockwise"></i> Geri Yükle';
        }
    });
}
// Global'e ata
window.loadBackupPage = loadBackupPage;
window.restoreDatabaseBackup = restoreDatabaseBackup;
// Tablo sıralama: butona tıklanınca sayfayı ?sort=...&dir=... ile yeniden yükle
document.addEventListener('DOMContentLoaded', function() {
    const table = document.querySelector('table.table-dark');
    if (!table) return;
    const ths = table.querySelectorAll('th.sortable');

    ths.forEach((th) => {
        const btn = th.querySelector('.sort-btn');
        if (!btn) return;
        btn.addEventListener('click', function(e) {
            e.preventDefault();
            const sortKey = th.getAttribute('data-sort');
            if (!sortKey) return;

            // Mevcut URL'den mevcut sort ve dir parametrelerini al
            const url = new URL(window.location.href);
            const currentSort = url.searchParams.get('sort') || '';
            const currentDir = url.searchParams.get('dir') || 'asc';

            let dir = 'asc';
            if (currentSort === sortKey) {
                dir = currentDir === 'asc' ? 'desc' : 'asc';
            }
            // Sıralama değişince ilk sayfaya dön
            url.searchParams.set('sort', sortKey);
            url.searchParams.set('dir', dir);
            url.searchParams.set('page', '1');
            // Sıralama değişince tabloyu AJAX ile güncelle
            if (window.stockManager && typeof window.stockManager.performSearch === 'function') {
                window.stockManager.performSearch(document.querySelector('input[name="search"]').value || '');
            }
        });
    });
});
// Sütun genişliği sürükleme ve kaydetme (Excel tarzı çizgi)
document.addEventListener('DOMContentLoaded', function() {
    const table = document.querySelector('table.table-dark');
    if (!table) return;
    const username = window.currentUsername || localStorage.getItem('currentUsername') || 'default';
    const storageKey = 'columnWidths_' + username;
    const ths = table.querySelectorAll('th.resizable-col');
    let startX, startWidth, colIdx, dragging = false, ghostLine = null;

    // Yüklü genişlikleri uygula
    const saved = localStorage.getItem(storageKey);
    if (saved) {
        const widths = JSON.parse(saved);
        ths.forEach((th, i) => {
            if (widths[i]) th.style.width = widths[i];
        });
    }

    ths.forEach((th, i) => {
        const svgBar = th.querySelector('.resize-svg-bar');
        if (!svgBar) return;
        svgBar.addEventListener('mousedown', function(e) {
            startX = e.pageX;
            startWidth = th.offsetWidth;
            colIdx = i;
            dragging = true;
            document.body.style.cursor = 'col-resize';
            // Ghost çizgi oluştur
            ghostLine = document.createElement('div');
            ghostLine.style.position = 'fixed';
            ghostLine.style.top = table.getBoundingClientRect().top + 'px';
            ghostLine.style.left = e.clientX + 'px';
            ghostLine.style.width = '2px';
            ghostLine.style.height = table.offsetHeight + 'px';
            ghostLine.style.background = '#9b59b6';
            ghostLine.style.zIndex = 9999;
            ghostLine.style.pointerEvents = 'none';
            ghostLine.style.transition = 'none';
            document.body.appendChild(ghostLine);
            e.preventDefault();
            e.stopPropagation();
        });
    });

    document.addEventListener('mousemove', function(e) {
        if (!dragging) return;
        // Ghost çizgiyi mouse ile hareket ettir
        if (ghostLine) {
            ghostLine.style.left = e.clientX + 'px';
        }
    });

    document.addEventListener('mouseup', function(e) {
        if (!dragging) return;
        dragging = false;
        document.body.style.cursor = '';
        // Ghost çizgiyi kaldır ve genişliği uygula
        if (ghostLine) {
            const tableLeft = table.getBoundingClientRect().left;
            const newWidth = Math.max(40, e.clientX - tableLeft - ths[colIdx].offsetLeft) + 'px';
            ths[colIdx].style.width = newWidth;
            ghostLine.remove();
            ghostLine = null;
        }
        // Genişlikleri kaydet
        const widths = Array.from(ths).map(th => th.style.width || '');
        localStorage.setItem(storageKey, JSON.stringify(widths));
    });
});
// Pagination linklerine AJAX ile tablo güncelleme (çoklu seçim aktifse)
document.addEventListener('DOMContentLoaded', function() {
    document.body.addEventListener('click', function(e) {
        const target = e.target.closest('.page-link');
        if (target && window.stockManager && window.stockManager.bulkSelectMode) {
            e.preventDefault();
            const url = target.getAttribute('href');
            if (!url) return;
            fetch(url, {headers: {'X-Requested-With': 'XMLHttpRequest'}})
                .then(resp => resp.text())
                .then(html => {
                    // Sadece tabloyu güncelle
                    const tempDiv = document.createElement('div');
                    tempDiv.innerHTML = html;
                    const newTable = tempDiv.querySelector('#itemsTableContainer');
                    const tableDiv = document.getElementById('itemsTableContainer');
                    if (newTable && tableDiv) {
                        tableDiv.innerHTML = newTable.innerHTML;
                        // Checkbox seçimlerini geri yükle
                        const selected = new Set(JSON.parse(localStorage.getItem('selectedItems') || '[]'));
                        document.querySelectorAll('.item-checkbox').forEach(cb => {
                            cb.checked = selected.has(cb.value);
                        });
                        window.stockManager.updateSelectedCount();
                    } else {
                        showNotification('Tablo güncellenemedi', 'error');
                    }
                })
                .catch(() => showNotification('Tablo güncellenemedi', 'error'));
        }
    }, true);
});
// Ürün listesi sayfasındaki raf selectbox'ını güncelle
async function updateShelfSelectBox() {
    const shelfSelect = document.getElementById('shelf');
    if (!shelfSelect) return;
    try {
        const resp = await fetch('/api/shelves_json');
        const data = await resp.json();
        shelfSelect.innerHTML = '';
        // Tümü seçeneği
        const tumu = document.createElement('option');
        tumu.value = 'Tümü';
        tumu.textContent = 'Tümü';
        shelfSelect.appendChild(tumu);
        if (data.shelves && Array.isArray(data.shelves)) {
            data.shelves.forEach(code => {
                const opt = document.createElement('option');
                opt.value = code;
                opt.textContent = code;
                shelfSelect.appendChild(opt);
            });
        }
    } catch (e) {
        // Hata durumunda sessizce geç
    }
    // Raflar güncellendikten sonra tabloyu güncelle
    if (typeof refreshCurrentView === 'function') refreshCurrentView();
    // window.location.replace('/items'); // Kaldırıldı, tablo AJAX ile güncelleniyor
}
// Ürün listesini AJAX ile yenile (varsa
function refreshItemsTable() {
    // Ürün tablosu ve filtre formu id'leriyle uyumlu olmalı
    const tableDiv = document.getElementById('itemsTableContainer');
    const filterForm = document.getElementById('itemsFilterForm');
    if (!tableDiv || !filterForm) {
        showNotification('Tablo güncellenemedi', 'error');
        return;
    }
    const formData = new FormData(filterForm);
    const params = new URLSearchParams();
    for (const [key, val] of formData.entries()) {
        params.append(key, val);
    }
    fetch('/items?' + params.toString(), {headers: {'X-Requested-With': 'XMLHttpRequest'}})
        .then(resp => resp.text())
        .then(html => {
            // Sadece tabloyu güncelle
            const tempDiv = document.createElement('div');
            tempDiv.innerHTML = html;
            const newTable = tempDiv.querySelector('#itemsTableContainer');
            if (newTable) {
                tableDiv.innerHTML = newTable.innerHTML;
            } else {
                showNotification('Tablo güncellenemedi', 'error');
            }
        });
}
// Stok miktarı artır/azalt butonları için fonksiyonlar (edit_item.html ile uyumlu)
function increaseQuantity() {
    const qtyInput = document.querySelector('#editItemModal input[name="quantity"]');
    if (!qtyInput) return;
    let current = parseInt(qtyInput.value, 10) || 0;
    qtyInput.value = current + 1;
}

function decreaseQuantity() {
    const qtyInput = document.querySelector('#editItemModal input[name="quantity"]');
    if (!qtyInput) return;
    let current = parseInt(qtyInput.value, 10) || 0;
    qtyInput.value = Math.max(0, current - 1);
}
// Hızlı stok işlemleri için fonksiyonlar (edit_item.html ile uyumlu)
function setQuantity(val) {
    const qtyInput = document.querySelector('#editItemModal input[name="quantity"]');
    if (!qtyInput) return;
    qtyInput.value = Math.max(0, parseInt(val, 10));
}

function adjustQuantity(delta) {
    const qtyInput = document.querySelector('#editItemModal input[name="quantity"]');
    if (!qtyInput) return;
    let current = parseInt(qtyInput.value, 10) || 0;
    let newVal = current + delta;
    qtyInput.value = Math.max(0, newVal);
}
/**
 * Stok Takip Sistemi - Ana JavaScript Dosyası
 * Modern ES6+ JavaScript ile yazılmış fonksiyonlar
 */

class StockManager {

    constructor() {
        this.socket = null;
        // Çoklu seçimde sayfa geçişinde kaybolmaması için localStorage kullan
        this.selectedItems = new Set(JSON.parse(localStorage.getItem('selectedItems') || '[]'));
        this.bulkSelectMode = false;
        this.init();
    }

    init() {
        this.initSocket();
        this.bindEvents();
        this.startAutoRefresh();
    }

    // WebSocket bağlantısı
    initSocket() {
        if (typeof io !== 'undefined') {
            this.socket = io();
            
            this.socket.on('connect', () => {
                console.log('WebSocket bağlantısı kuruldu');
                this.socket.emit('join', {room: 'stock_updates'});
            });

            this.socket.on('item_changed', (data) => {
                this.handleItemChanged(data);
            });

            this.socket.on('disconnect', () => {
                console.log('WebSocket bağlantısı kesildi');
            });
        }
    }

    // Event listener'ları bağla
    bindEvents() {
        // Form submit olayları
        document.addEventListener('submit', (e) => {
            if (e.target.classList.contains('ajax-form')) {
                e.preventDefault();
                this.handleAjaxForm(e.target);
            }
        });

        // Klavye kısayolları
        document.addEventListener('keydown', (e) => {
            this.handleKeyboardShortcuts(e);
        });

        // Arama inputu için debounced event
        const searchInputs = document.querySelectorAll('input[name="search"]');
        searchInputs.forEach(input => {
            let timeout;
            input.addEventListener('input', (e) => {
                clearTimeout(timeout);
                timeout = setTimeout(() => {
                    this.performSearch(e.target.value);
                }, 300);
            });
        });
    }

    // Gerçek zamanlı değişiklikleri işle
    handleItemChanged(data) {
        this.showNotification(
            `Ürün ${data.operation} işlemi gerçekleştirildi (${data.changed_by})`,
            'info'
        );
        
        // Sayfa güncelleme
        if (typeof refreshCurrentView === 'function') {
            refreshCurrentView();
        } else {
            showNotification('Tablo güncellenemedi', 'error');
        }
    }

    // Klavye kısayolları
    handleKeyboardShortcuts(e) {
        // Ctrl+S: Hızlı kaydet
        if (e.ctrlKey && e.key === 's') {
            e.preventDefault();
            const activeModal = document.querySelector('.modal.show');
            if (activeModal) {
                const submitBtn = activeModal.querySelector('button[type="submit"]');
                if (submitBtn) submitBtn.click();
            }
        }

        // Escape: Modal kapat
        if (e.key === 'Escape') {
            const activeModal = document.querySelector('.modal.show');
            if (activeModal) {
                const closeBtn = activeModal.querySelector('[data-bs-dismiss="modal"]');
                if (closeBtn) closeBtn.click();
            }
        }

        // Ctrl+F: Arama kutusuna odaklan
        if (e.ctrlKey && e.key === 'f') {
            e.preventDefault();
            const searchInput = document.querySelector('input[name="search"]');
            if (searchInput) {
                searchInput.focus();
                searchInput.select();
            }
        }
    }

    // AJAX form gönderimi
    async handleAjaxForm(form) {
        const formData = new FormData(form);
        const submitBtn = form.querySelector('button[type="submit"]');
        const originalText = submitBtn.innerHTML;

        try {
            // Loading state
            submitBtn.innerHTML = '<i class="loading-spinner me-2"></i>Gönderiliyor...';
            submitBtn.disabled = true;

            const response = await fetch(form.action, {
                method: form.method,
                body: formData
            });

            const result = await response.json();

            if (result.success) {
                this.showNotification(result.message || 'İşlem başarılı', 'success');
                
                // Modal kapat
                const modal = form.closest('.modal');
                if (modal) {
                    const bsModal = bootstrap.Modal.getInstance(modal);
                    if (bsModal) bsModal.hide();
                }

                // Sayfayı yenile
                if (typeof refreshCurrentView === 'function') {
                    refreshCurrentView();
                }
            } else {
                this.showNotification(result.error || 'Bir hata oluştu.', 'error');
            }

        } catch (error) {
            this.showNotification('Bir hata oluştu: ' + error.message, 'error');
        } finally {
            // Button'u eski haline getir
            submitBtn.innerHTML = originalText;
            submitBtn.disabled = false;
        }
    }

    // Arama/filtre fonksiyonu: /items sayfasına yönlendir
    performSearch(query) {
        const params = new URLSearchParams();
        params.set('search', query);
        params.set('page', '1');
        const shelf = document.getElementById('shelf')?.value || '';
        const stock = document.getElementById('stock')?.value || '';
        const sort = document.getElementById('sort')?.value || '';
        const dir = document.getElementById('dir')?.value || '';
        const added_by = document.getElementById('added_by')?.value || '';
        if (shelf) params.set('shelf', shelf);
        if (stock) params.set('stock', stock);
        if (sort) params.set('sort', sort);
        if (dir) params.set('dir', dir);
        if (added_by) params.set('added_by', added_by);
        window.location.href = '/items?' + params.toString();
    }

    // Bildirim göster
    showNotification(message, type = 'info', duration = 5000) {
        const toastContainer = this.getToastContainer();
        const toastId = 'toast-' + Date.now();
        
        const iconMap = {
            success: 'bi-check-circle',
            error: 'bi-exclamation-triangle',
            warning: 'bi-exclamation-triangle',
            info: 'bi-info-circle'
        };

        const colorMap = {
            success: 'text-bg-success',
            error: 'text-bg-danger',
            warning: 'text-bg-warning',
            info: 'text-bg-info'
        };

        const toastHtml = `
            <div id="${toastId}" class="toast ${colorMap[type]}" role="alert">
                <div class="toast-header">
                    <i class="bi ${iconMap[type]} me-2"></i>
                    <strong class="me-auto">Bildirim</strong>
                    <small class="text-muted">şimdi</small>
                    <button type="button" class="btn-close btn-close-white" data-bs-dismiss="toast"></button>
                </div>
                <div class="toast-body">
                    ${message}
                </div>
            </div>
        `;

        toastContainer.insertAdjacentHTML('beforeend', toastHtml);
        
        const toastElement = document.getElementById(toastId);
        const toast = new bootstrap.Toast(toastElement, {
            autohide: true,
            delay: duration
        });
        
        toast.show();

        // Toast kaldırıldığında DOM'dan sil
        toastElement.addEventListener('hidden.bs.toast', () => {
            toastElement.remove();
        });
    }

    // Toast container'ı al veya oluştur
    getToastContainer() {
        let container = document.querySelector('.toast-container');
        if (!container) {
            container = document.createElement('div');
            container.className = 'toast-container position-fixed top-0 end-0 p-3';
            container.style.zIndex = '9999';
            document.body.appendChild(container);
        }
        return container;
    }

    // Otomatik yenileme
    startAutoRefresh() {
        // Her 30 saniyede bir istatistikleri güncelle
        setInterval(() => {
            this.updateDashboardStats();
        }, 30000);
    }

    // Dashboard istatistiklerini güncelle
    async updateDashboardStats() {
        if (!window.location.pathname.includes('dashboard')) return;

        try {
            const response = await fetch('/api/dashboard_stats');
            const stats = await response.json();

            // İstatistik kartlarını güncelle
            const statCards = document.querySelectorAll('.stats-card h3');
            if (statCards.length >= 4) {
                statCards[0].textContent = stats.total_items;
                statCards[1].textContent = stats.total_stock;
                statCards[2].textContent = stats.low_stock;
                statCards[3].textContent = stats.out_of_stock;
            }

        } catch (error) {
            console.log('İstatistik güncelleme hatası:', error);
        }
    }

    // Modal yükleyici
    async loadModal(url, modalId) {
        try {
            const response = await fetch(url);
            const html = await response.text();
            
            const modalContainer = document.getElementById('modalContainer');
            if (modalContainer) {
                modalContainer.innerHTML = html;
                
                const modal = new bootstrap.Modal(document.getElementById(modalId));
                modal.show();
            }
        } catch (error) {
            this.showNotification('Modal yüklenirken hata oluştu', 'error');
        }
    }

    // Form validasyonu
    validateForm(form) {
        const requiredFields = form.querySelectorAll('[required]');
        let isValid = true;
        let firstInvalidField = null;

        requiredFields.forEach(field => {
            const value = field.type === 'checkbox' ? field.checked : field.value.trim();
            
            if (!value) {
                isValid = false;
                field.classList.add('is-invalid');
                
                if (!firstInvalidField) {
                    firstInvalidField = field;
                }
            } else {
                field.classList.remove('is-invalid');
            }
        });

        if (!isValid && firstInvalidField) {
            firstInvalidField.focus();
            this.showNotification('Lütfen tüm gerekli alanları doldurun', 'warning');
        }

        return isValid;
    }

    // Excel export
    exportToExcel(data, filename = 'stok_listesi') {
        const ws = XLSX.utils.json_to_sheet(data);
        const wb = XLSX.utils.book_new();
        XLSX.utils.book_append_sheet(wb, ws, 'Stok Listesi');
        XLSX.writeFile(wb, `${filename}_${new Date().toISOString().split('T')[0]}.xlsx`);
    }

    // PDF export
    exportToPDF(elementId, filename = 'stok_raporu') {
        const element = document.getElementById(elementId);
        const opt = {
            margin: 1,
            filename: `${filename}_${new Date().toISOString().split('T')[0]}.pdf`,
            image: { type: 'jpeg', quality: 0.98 },
            html2canvas: { scale: 2 },
            jsPDF: { unit: 'in', format: 'letter', orientation: 'portrait' }
        };

        html2pdf().set(opt).from(element).save();
    }


    // Çoklu seçim işlemleri
    toggleBulkSelect() {
        this.bulkSelectMode = !this.bulkSelectMode;
        const bulkElements = document.querySelectorAll('.bulk-select-header, .bulk-select-cell');
        const bulkPanel = document.getElementById('bulkActionsPanel');
        
        bulkElements.forEach(el => {
            el.style.display = this.bulkSelectMode ? 'table-cell' : 'none';
        });
        
        if (bulkPanel) {
            bulkPanel.style.display = this.bulkSelectMode ? 'block' : 'none';
        }
        
        if (!this.bulkSelectMode) {
            this.clearSelection();
        }
    }

    selectAllItems() {
        const selectAll = document.getElementById('selectAll');
        const checkboxes = document.querySelectorAll('.item-checkbox');
        
        checkboxes.forEach(cb => {
            cb.checked = selectAll.checked;
            if (selectAll.checked) {
                this.selectedItems.add(cb.value);
            } else {
                this.selectedItems.delete(cb.value);
            }
        });
        
        this.updateSelectedCount();
    }


    updateSelectedCount() {
        // localStorage'a kaydet
        localStorage.setItem('selectedItems', JSON.stringify(Array.from(this.selectedItems)));
        const countElement = document.getElementById('selectedCount');
        if (countElement) {
            countElement.textContent = this.selectedItems.size;
        }
        const bulkPanel = document.getElementById('bulkActionsPanel');
        if (bulkPanel) {
            bulkPanel.style.display = this.selectedItems.size > 0 ? 'block' : 'none';
        }
    }


    clearSelection() {
        this.selectedItems.clear();
        localStorage.removeItem('selectedItems');
        document.querySelectorAll('.item-checkbox').forEach(cb => cb.checked = false);
        const selectAll = document.getElementById('selectAll');
        if (selectAll) selectAll.checked = false;
        this.updateSelectedCount();
    }

    // Stok işlemleri
    async updateStock(itemId, operation) {
        const endpoint = `/api/items/${itemId}/${operation}`;
        try {
            const response = await fetch(endpoint, { method: 'POST' });
            const result = await response.json();
            if (result.success) {
                // Sadece azaltma işlemi için bildirim göster
                if (operation === 'decrease') {
                    this.showNotification('Stok başarıyla azaltıldı', 'success');
                }
                // Tablo satırını güncelle
                const row = document.querySelector(`[data-item-id='${itemId}']`);
                if (row && result.new_quantity !== undefined) {
                    const qtyCell = row.querySelector('.item-quantity');
                    if (qtyCell) qtyCell.textContent = result.new_quantity;
                }
            } else {
                this.showNotification(result.error, 'error');
            }
        } catch (error) {
            this.showNotification('İşlem sırasında hata oluştu', 'error');
        }
    }

    // Ürün silme
    async deleteItem(itemId, itemName) {
        if (!confirm(`"${itemName}" ürününü silmek istediğinizden emin misiniz?\n\nBu işlem geri alınamaz!`)) {
            return;
        }

        try {
            const response = await fetch(`/api/items/${itemId}`, { method: 'DELETE' });
            const result = await response.json();
            
            if (result.success) {
                this.showNotification('Ürün başarıyla silindi', 'success');
                
                // Sayfayı yenile
                if (typeof refreshCurrentView === 'function') {
                    refreshCurrentView();
                } else {
                    showNotification('Tablo güncellenemedi', 'error');
                }
            } else {
                this.showNotification(result.error, 'error');
            }
        } catch (error) {
            this.showNotification('Silme işlemi sırasında hata oluştu', 'error');
        }
    }
}

// Global fonksiyonlar (backward compatibility için)
window.stockManager = new StockManager();

// Kısayol fonksiyonlar
function showNotification(message, type = 'info') {
    window.stockManager.showNotification(message, type);
}

function addItemModal() {
    window.stockManager.loadModal('/api/add_item_modal', 'addItemModal');
}

function editItem(itemId) {
    window.stockManager.loadModal(`/api/edit_item_modal/${itemId}`, 'editItemModal');
}

function increaseStock(itemId) {
    window.stockManager.updateStock(itemId, 'increase');
}

function decreaseStock(itemId) {
    window.stockManager.updateStock(itemId, 'decrease');
}

function deleteItem(itemId, itemName) {
    window.stockManager.deleteItem(itemId, itemName);
}

function showLogs() {
    window.stockManager.loadModal('/api/logs_modal', 'logsModal');
}

// Event delegation handler for user management pagination
function handleUserPaginationClick(e) {
    const target = e.target.closest('.page-link');
    if (!target) return;
    
    e.preventDefault();
    const page = target.getAttribute('data-page');
    console.log('User pagination clicked, page:', page);
    
    if (!page || target.parentElement.classList.contains('disabled') || target.parentElement.classList.contains('active')) {
        console.log('User pagination link disabled or active');
        return;
    }
    
    loadUserManagementContent(parseInt(page));
}

window.userManagement = function userManagement() {
    // Modalı aç
    const modalEl = document.getElementById('userManagementModal');
    if (modalEl) {
        const bsModal = new bootstrap.Modal(modalEl);
        bsModal.show();
        // İçeriği yükle
        loadUserManagementContent();
    } else {
        console.error('userManagementModal bulunamadı!');
    }
}

// AJAX: Load user management content into modal
async function loadUserManagementContent(page = 1) {
    console.log('Loading user management content for page:', page);
    // Modern modalda sadece <tbody> içeriği AJAX ile yükleniyor
    const tbody = document.getElementById('userManagementTableBody');
    if (!tbody) {
        console.error('[DEBUG] userManagementTableBody bulunamadı!');
        return;
    }
    try {
        const response = await fetch(`/api/user_management_content?page=${page}`);
        console.log('User management response status:', response.status);
        if (!response.ok) {
            showNotification('Kullanıcı yönetimi yüklenemedi (HTTP ' + response.status + ')', 'error');
            return;
        }
        const html = await response.text();
        console.log('User management HTML length:', html.length);
        tbody.innerHTML = html;
        bindUserManagementEvents();
        console.log('User management content loaded and events bound');
    } catch (e) {
        console.error('Error loading user management:', e);
        showNotification('Kullanıcı yönetimi yüklenemedi', 'error');
    }
}

// Global erişim için
window.loadUserManagementContent = loadUserManagementContent;

// Bind add/delete user events
function bindUserManagementEvents() {
    // Sayfalama butonları - button elementleri için
    const paginationButtons = document.querySelectorAll('#userManagementTableBody .user-page-btn');
    console.log('Found user pagination buttons:', paginationButtons.length);
    
    // Her pagination button için ayrı ayrı event ekle
    paginationButtons.forEach((btn, index) => {
        // Önceki event'leri temizle
        btn.onclick = null;
        btn.removeEventListener('click', btn._handleClick);
        
        // Yeni click handler
        const handleClick = function(e) {
            e.preventDefault();
            e.stopPropagation();
            
            const page = this.getAttribute('data-page');
            console.log(`User pagination button ${index} clicked, page: ${page}`);
            
            // Disabled veya active kontrolü
            const listItem = this.parentElement;
            if (listItem.classList.contains('disabled') || listItem.classList.contains('active')) {
                console.log('User pagination button is disabled or active');
                return false;
            }
            
            if (page && !isNaN(parseInt(page))) {
                console.log('Loading user page:', parseInt(page));
                loadUserManagementContent(parseInt(page));
            }
            
            return false;
        };
        
        // Event'i kaydet ve bağla
        btn._handleClick = handleClick;
        btn.addEventListener('click', handleClick);
        
        // Fallback olarak onclick da ata
        btn.onclick = handleClick;
    });
    // Add user form
    const addUserForm = document.getElementById('addUserForm');
    if (addUserForm) {
        addUserForm.onsubmit = async function(e) {
            e.preventDefault();
            const formData = new FormData(addUserForm);
            const btn = addUserForm.querySelector('button[type="submit"]');
            btn.disabled = true;
            try {
                const resp = await fetch('/api/add_user', {method: 'POST', body: formData});
                const result = await resp.json();
                if (result.success) {
                    showNotification(result.message || 'Kullanıcı başarıyla eklendi.', 'success');
                    loadUserManagementContent();
                } else {
                    showNotification(result.error || 'Bir hata oluştu.', 'error');
                }
            } catch (err) {
                showNotification('Kullanıcı eklenemedi', 'error');
            } finally {
                btn.disabled = false;
            }
        };
    }

    // Bulk delete button
    const bulkDeleteBtn = document.getElementById('bulkDeleteUsersBtn');
    if (bulkDeleteBtn) {
        bulkDeleteBtn.onclick = async function() {
            const checkboxes = document.querySelectorAll('.user-select-checkbox:checked');
            if (checkboxes.length === 0) {
                showNotification('Silmek için en az bir kullanıcı seçin', 'warning');
                return;
            }
            if (!confirm('Seçili kullanıcılar silinsin mi?')) return;
            const userIds = Array.from(checkboxes).map(cb => cb.value);
            try {
                const resp = await fetch('/api/delete_users_bulk', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({user_ids: userIds})
                });
                const result = await resp.json();
                if (result.success) {
                    showNotification(result.message || 'İşlem başarılı.', 'success');
                    loadUserManagementContent();
                } else {
                    showNotification(result.error || 'Bir hata oluştu.', 'error');
                }
            } catch (err) {
                showNotification('Kullanıcılar silinemedi', 'error');
            }
        };
    }
}

window.shelfManagement = function shelfManagement() {
    // Modalı aç
    const modalEl = document.getElementById('shelfManagementModal');
    if (modalEl) {
        const bsModal = new bootstrap.Modal(modalEl);
        bsModal.show();
        // İçeriği yükle
        loadShelfManagementContent();
    } else {
        console.error('shelfManagementModal bulunamadı!');
    }
}

// AJAX: Load shelf management content into modal
async function loadShelfManagementContent() {
    const contentDiv = document.getElementById('shelfManagementContent');
    if (!contentDiv) return;
    try {
        const response = await fetch('/api/shelf_management_content');
        const html = await response.text();
        contentDiv.innerHTML = html;
        bindShelfManagementEvents();
    } catch (e) {
        showNotification('Raf yönetimi yüklenemedi', 'error');
    }
}

// Bind add/delete shelf events
function bindShelfManagementEvents() {
    // Add shelf form
    const addShelfForm = document.getElementById('addShelfForm');
    if (addShelfForm) {
        addShelfForm.onsubmit = async function(e) {
            e.preventDefault();
            const formData = new FormData(addShelfForm);
            const btn = addShelfForm.querySelector('button[type="submit"]');
            btn.disabled = true;
            try {
                const resp = await fetch('/api/add_shelf', {method: 'POST', body: formData});
                const result = await resp.json();
                if (result.success) {
                    showNotification(result.message || 'Raf başarıyla eklendi.', 'success');
                    updateShelfSelectBox();
                    loadShelfManagementContent();
                } else {
                    showNotification(result.error || 'Bir hata oluştu.', 'error');
                }
            } catch (err) {
                showNotification('Raf eklenemedi', 'error');
            } finally {
                btn.disabled = false;
            }
        };
    }

    // Select all shelves
    const selectAll = document.getElementById('selectAllShelves');
    if (selectAll) {
        selectAll.onclick = function() {
            const checkboxes = document.querySelectorAll('.shelf-select-checkbox');
            checkboxes.forEach(cb => { cb.checked = selectAll.checked; });
        };
    }

    // Bulk delete shelves
    const bulkDeleteBtn = document.getElementById('bulkDeleteShelvesBtn');
    if (bulkDeleteBtn) {
        bulkDeleteBtn.onclick = async function() {
            const checkboxes = document.querySelectorAll('.shelf-select-checkbox:checked');
            if (checkboxes.length === 0) {
                showNotification('Silmek için en az bir raf seçin', 'warning');
                return;
            }
            if (!confirm('Seçili raflar silinsin mi?')) return;
            const shelfCodes = Array.from(checkboxes).map(cb => cb.value);
            try {
                const resp = await fetch('/api/delete_shelves_bulk', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({shelf_codes: shelfCodes})
                });
                const result = await resp.json();
                if (result.success) {
                    showNotification(result.message || 'Raf(lar) başarıyla silindi.', 'success');
                    updateShelfSelectBox();
                    loadShelfManagementContent();
                } else {
                    showNotification(result.error || 'Bir hata oluştu.', 'error');
                }
            } catch (err) {
                showNotification('Raflar silinemedi', 'error');
            }
        };
    }
}

function createBackup() {
    if (confirm('Veritabanı yedeği oluşturulsun mu?')) {
        fetch('/api/create_backup', {method: 'POST'})
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    showNotification('Yedek başarıyla oluşturuldu', 'success');
                } else {
                    showNotification('Yedek oluşturulurken hata: ' + data.error, 'error');
                }
            });
    }
}

function databaseSettings() {
    showDatabaseBackups();
}



function exportData() {
    // Burada export mantığını yaz
    console.log("Export işlemi başladı...");
    // Örneğin:
    const data = []; // veriler buraya eklenecek
    if (window.stockManager && typeof window.stockManager.exportToExcel === 'function') {
        window.stockManager.exportToExcel(data, 'stok_listesi');
    } else {
        alert('Export fonksiyonu tanımlı değil!');
    }
}
// Global olarak erişilebilir yap
window.exportData = exportData;

// Kullanıcı ve raf yönetimi fonksiyonlarını global yap
if (typeof userManagement === 'function') window.userManagement = userManagement;
if (typeof shelfManagement === 'function') window.shelfManagement = shelfManagement;

function refreshCurrentView() {
    // Arama kutusundaki değeri al
    const searchInput = document.querySelector('input[name="search"]');
    const query = searchInput ? searchInput.value : '';
    if (window.stockManager && typeof window.stockManager.performSearch === 'function') {
        window.stockManager.performSearch(query);
    }
}

function toggleBulkSelect() {
    window.stockManager.toggleBulkSelect();
}

function selectAllItems() {
    window.stockManager.selectAllItems();
}

function clearSelection() {
    window.stockManager.clearSelection();
}

// DOM yüklendiğinde çalıştır
document.addEventListener('DOMContentLoaded', function() {
    // Bootstrap tooltip'lerini etkinleştir
    const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
    tooltipTriggerList.map(function (tooltipTriggerEl) {
        return new bootstrap.Tooltip(tooltipTriggerEl);
    });

    // Alert'leri otomatik kapat
    setTimeout(() => {
        const alerts = document.querySelectorAll('.alert:not(.position-fixed)');
        alerts.forEach(alert => {
            if (alert.classList.contains('show')) {
                const bsAlert = new bootstrap.Alert(alert);
                bsAlert.close();
            }
        });
    }, 5000);

    // Form validasyonu
    document.querySelectorAll('form').forEach(form => {
        form.addEventListener('submit', function(e) {
            if (!window.stockManager.validateForm(this)) {
                e.preventDefault();
            }
        });
    });


    // Checkbox change handler için bulk selection
    document.addEventListener('change', function(e) {
        if (e.target.classList.contains('item-checkbox')) {
            if (e.target.checked) {
                window.stockManager.selectedItems.add(e.target.value);
            } else {
                window.stockManager.selectedItems.delete(e.target.value);
            }
            window.stockManager.updateSelectedCount();
        }
    });

    // Sayfa yüklendiğinde localStorage'daki seçimleri uygula ve Çoklu Seçim modunu otomatik aç
    document.addEventListener('DOMContentLoaded', function() {
        const selected = new Set(JSON.parse(localStorage.getItem('selectedItems') || '[]'));
        document.querySelectorAll('.item-checkbox').forEach(cb => {
            cb.checked = selected.has(cb.value);
        });
        window.stockManager.updateSelectedCount();

        // Eğer seçili ürün varsa Çoklu Seçim modunu otomatik aç
        if (selected.size > 0) {
            // Checkbox sütunlarını ve paneli göster
            document.getElementById('bulkSelect')?.click();
        }
    });
});


function showDatabaseBackups() {
    const modalEl = document.getElementById('databaseBackupsModal');
    if (modalEl) {
        const bsModal = new bootstrap.Modal(modalEl);
        bsModal.show();
    } else {
        // Modal yoksa AJAX ile yükle
        window.stockManager.loadModal('/api/database_backups_modal', 'databaseBackupsModal');
    }
}
