
let currentLogs = [];
let filteredLogs = [];
let currentPage = 1;
let totalPages = 1;
let logsPerPage = 10;

// Modal açıldığında logları yükle ve filtre eventlerini bağla
document.addEventListener('DOMContentLoaded', function() {
    // Modal event listener'ı ekle
    document.body.addEventListener('shown.bs.modal', function (e) {
        if (e.target && e.target.id === 'logsModal') {
            console.log('Logs modal açıldı, loglar yükleniyor...');
            loadLogs();
            setTimeout(bindLogFilterEvents, 100); // Modal içeriği yüklendikten sonra eventleri bağla
        }
    });
    
    // Eğer modal zaten DOM'da varsa event listener ekle
    const logsModal = document.getElementById('logsModal');
    if (logsModal) {
        logsModal.addEventListener('shown.bs.modal', function() {
            console.log('Logs modal açıldı (DOM event), loglar yükleniyor...');
            loadLogs();
            setTimeout(bindLogFilterEvents, 100);
        });
    }
});


function bindLogFilterEvents() {
    const userFilter = document.getElementById('userFilter');
    const operationFilter = document.getElementById('operationFilter');
    const dateFilter = document.getElementById('dateFilter');

    if (userFilter) {
        userFilter.oninput = function() {
            clearTimeout(this.filterTimeout);
            this.filterTimeout = setTimeout(filterLogs, 200);
        };
        userFilter.onchange = function() { filterLogs(); };
    }
    if (operationFilter) {
        operationFilter.oninput = function() { filterLogs(); };
        operationFilter.onchange = function() { filterLogs(); };
    }
    if (dateFilter) {
        dateFilter.oninput = function() { filterLogs(); };
        dateFilter.onchange = function() { filterLogs(); };
    }
}
// (Sadece sayfalama destekli loadLogs fonksiyonu kullanılacak)
// Logları yükle (sayfalama destekli)
async function loadLogs(page = currentPage) {
    console.log("loadLogs çağrıldı, sayfa:", page);
    try {
        console.log("fetch başlıyor");
        // Filtre parametrelerini al
        const operation = document.getElementById('operationFilter')?.value || '';
        const user = document.getElementById('userFilter')?.value || '';
        const date = document.getElementById('dateFilter')?.value || '';
        const params = new URLSearchParams({
            limit: logsPerPage,
            page: page,
            operation: operation,
            user: user,
            date: date
        });
        
        const url = `/api/logs?${params.toString()}`;
        console.log("API URL:", url);
        
        const response = await fetch(url);
        console.log("Response status:", response.status);
        
        if (!response.ok) {
            throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }
        
        const data = await response.json();
        console.log("API response:", data);
        
        currentLogs = data.logs || [];
        filteredLogs = [...currentLogs];
        totalPages = Math.max(1, Math.ceil((data.total || 1) / logsPerPage));
        currentPage = page;
        
        console.log("Logs loaded:", currentLogs.length, "Total:", data.total);
        
        displayLogs(filteredLogs);
        updateLogStats(data.total, filteredLogs, page);
        renderLogPagination();

    } catch (error) {
        console.error('Logs yükleme hatası:', error);
        showLogError('Loglar yüklenirken hata oluştu: ' + error.message);
    }
}
// Logları tabloda göster
function displayLogs(logs) {
    const tbody = document.getElementById('logsTableBody');
    if (!logs || logs.length === 0) {
        tbody.innerHTML = `
            <tr>
                <td colspan="6" class="text-center py-4">
                    <i class="bi bi-inbox display-6 text-muted mb-3"></i>
                    <p class="text-muted">Gösterilecek log kaydı bulunamadı</p>
                </td>
            </tr>
        `;
        return;
    }
    const rows = logs.map(log => {
        const operationBadge = getOperationBadge(log.operation);
        const changeInfo = formatChangeInfo(log);
        return `
            <tr>
                <td>
                    <span class="badge bg-secondary">${log.id}</span>
                </td>
                <td>
                    <strong>${log.item_name || 'Bilinmeyen'}</strong>
                </td>
                <td>
                    ${operationBadge}
                </td>
                <td>
                    <strong class="log-change-info">${changeInfo}</strong>
                </td>
                <td>
                    <small>${log.performed_by || 'Sistem'}</small>
                </td>
                <td>
                    <small>${log.timestamp_readable || log.timestamp}</small>
                </td>
            </tr>
        `;
    }).join('');
    tbody.innerHTML = rows;
}
// İşlem türüne göre badge
function getOperationBadge(operation) {
    const badges = {
        'Ekleme': '<span class="badge bg-success">Ekleme</span>',
        'Güncelleme': '<span class="badge bg-primary">Güncelleme</span>',
        'Silme': '<span class="badge bg-danger">Silme</span>',
        'Stok Artırma': '<span class="badge bg-info">Stok +</span>',
        'Stok Azaltma': '<span class="badge bg-warning">Stok -</span>',
        'Toplu Silme': '<span class="badge bg-danger">Toplu Silme</span>'
    };
    return badges[operation] || `<span class="badge bg-secondary">${operation}</span>`;
}
// Değişiklik bilgilerini formatla
function formatChangeInfo(log) {
    if (log.details) {
        return log.details;
    }
    if (log.old_value && log.new_value) {
        return `${log.old_value} → ${log.new_value}`;
    }
    if (log.new_value) {
        return `Yeni: ${log.new_value}`;
    }
    return 'Detay yok';
}
// (Sadece sayfalama destekli filterLogs fonksiyonu kullanılacak)
// Log filtreleme (sayfa 1'e dön ve logları yeniden çek)
function filterLogs() {
    currentPage = 1;
    loadLogs(1);
}
// (Sadece sayfalama destekli clearLogFilters fonksiyonu kullanılacak)
// Filtreleri temizle (sayfa 1'e dön ve logları yeniden çek)
function clearLogFilters() {
    document.getElementById('operationFilter').value = '';
    document.getElementById('userFilter').value = '';
    document.getElementById('dateFilter').value = '';
    currentPage = 1;
    loadLogs(1);
}
// Sayfalama butonlarını oluştur
function renderLogPagination() {
    let container = document.getElementById('logsPagination');
    if (!container) {
        // Eğer pagination alanı yoksa tablo altına ekle
        const table = document.getElementById('logsTableBody')?.parentElement;
        if (table) {
            container = document.createElement('div');
            container.id = 'logsPagination';
            container.className = 'd-flex justify-content-center align-items-center my-2';
            table.parentElement.appendChild(container);
        } else {
            return;
        }
    }
    container.innerHTML = '';
    if (totalPages <= 1) return;

    // Geri butonu
    const prevBtn = document.createElement('button');
    prevBtn.className = 'btn btn-sm btn-secondary mx-1';
    prevBtn.textContent = '<';
    prevBtn.disabled = currentPage === 1;
    prevBtn.onclick = () => { if (currentPage > 1) loadLogs(currentPage - 1); };
    container.appendChild(prevBtn);

    // Sayfa numaraları (maksimum 5 göster)
    let start = Math.max(1, currentPage - 2);
    let end = Math.min(totalPages, start + 4);
    if (end - start < 4) start = Math.max(1, end - 4);
    for (let i = start; i <= end; i++) {
        const btn = document.createElement('button');
        btn.className = 'btn btn-sm ' + (i === currentPage ? 'btn-primary' : 'btn-outline-primary') + ' mx-1';
        btn.textContent = i;
        btn.disabled = i === currentPage;
        btn.onclick = () => loadLogs(i);
        container.appendChild(btn);
    }

    // İleri butonu
    const nextBtn = document.createElement('button');
    nextBtn.className = 'btn btn-sm btn-secondary mx-1';
    nextBtn.textContent = '>';
    nextBtn.disabled = currentPage === totalPages;
    nextBtn.onclick = () => { if (currentPage < totalPages) loadLogs(currentPage + 1); };
    container.appendChild(nextBtn);
}
// Log istatistiklerini güncelle
function updateLogStats(totalLogCount, logs, page) {
    // Toplam log sayısı (tüm sayfalardaki toplam)
    document.getElementById('totalLogsCount').textContent = totalLogCount;

    // Bugünkü loglar ve istatistikler için tüm sayfalardan bugünkü logları çek
    fetch(`/api/logs?limit=1000&page=1&date=24h`)
        .then(res => res.json())
        .then(data => {
            const todayLogs = data.logs || [];
            document.getElementById('todayLogsCount').textContent = todayLogs.length;
            // En aktif kullanıcı
            const userCounts = {};
            todayLogs.forEach(log => {
                const user = log.performed_by || 'Sistem';
                userCounts[user] = (userCounts[user] || 0) + 1;
            });
            const mostActiveUser = Object.keys(userCounts).reduce((a, b) =>
                userCounts[a] > userCounts[b] ? a : b, 'Yok'
            );
            document.getElementById('mostActiveUser').textContent = mostActiveUser;
            // En sık işlem
            const operationCounts = {};
            todayLogs.forEach(log => {
                operationCounts[log.operation] = (operationCounts[log.operation] || 0) + 1;
            });
            const mostCommonOperation = Object.keys(operationCounts).reduce((a, b) =>
                operationCounts[a] > operationCounts[b] ? a : b, 'Yok'
            );
            document.getElementById('mostCommonOperation').textContent = mostCommonOperation;
        });
}
// Hata gösterimi
function showLogError(message) {
    const tbody = document.getElementById('logsTableBody');
    tbody.innerHTML = `
        <tr>
            <td colspan="6" class="text-center py-4 text-danger">
                <i class="bi bi-exclamation-triangle display-6 mb-3"></i>
                <p>${message}</p>
                <button class="btn btn-outline-light btn-sm" onclick="loadLogs()">
                    <i class="bi bi-arrow-clockwise me-1"></i>
                    Tekrar Dene
                </button>
            </td>
        </tr>
    `;
}
// Logları Excel'e aktar
function exportLogs() {
    // Basit CSV export (gerçek uygulamada server-side yapılmalı)
    const csvContent = [
        ['ID', 'Ürün', 'İşlem', 'Eski Değer', 'Yeni Değer', 'Detaylar', 'Kullanıcı', 'Tarih'].join(','),
        ...filteredLogs.map(log => [
            log.id,
            `"${log.item_name || ''}"`,
            `"${log.operation}"`,
            `"${log.old_value || ''}"`,
            `"${log.new_value || ''}"`,
            `"${log.details || ''}"`,
            `"${log.performed_by || ''}"`,
            `"${log.timestamp}"`
        ].join(','))
    ].join('\n');
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = `islem_gecmisi_${new Date().toISOString().split('T')[0]}.csv`;
    link.click();
}
