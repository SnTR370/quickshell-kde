## ab.0.2 — Günlük Deneyim Güncellemesi (Alpha-Beta Geliştirme Ön Sürümü)

Masaüstün, düzenin.

> **Geliştirme ön sürümü bildirimi:** `ab.0.2`, `ab.0.1` üzerine inşa edilen ve KDE Plasma 6 / KWin Wayland ortamında doğrulanan bir `alpha-beta` geliştirme ön sürümüdür. Evrensel olarak sertifikalanmış kararlı sürüm değildir.

`ab.0.2`, günlük masaüstü kullanımından doğrudan çıkan iyileştirmelere odaklanır: yerel klavye ve pano bütünleşmesi, modül bazlı Üst Bar görünürlüğü, özelleştirilebilir Başlatıcı, birleşik yüzey opaklığı, Türkçe ve İngilizce yerelleştirme, yerel öncelikli medya kaynağı politikası, kesintisiz kaydırıcı sürükleme ve salt okunur Arena Manager önizleme planı.

---

### Yenilikler

- **Yerel Super (Meta) Başlatıcı Kısayolu ve Super+V Pano Geçmişi**
  - İsteğe bağlı tek başına **Super** tuşuna basıp bırakma hareketi, KDE'nin yerel `KGlobalAccel` (`Qt::Key_Meta`) servisi üzerinden Üst Bar görünürlüğünden bağımsız olarak etkin monitörde Başlatıcıyı açıp kapatır; `Meta+1..9` ve `Meta+V` gibi kısayolları korur. Çakışan önceki Meta ataması yedeklenir ve kapatıldığında temizce geri yüklenir.
  - **Super+V** pano geçmişi, Plasma paneli veya görünür Üst Bar olmadan yeniden çalışır: `org.kde.klipper` D-Bus üzerinde sahipsizse KDE'nin kendi `libklipper.so.6` (`org.kde.plasma.private.clipboard`) kitaplığı yüklenir. İkinci bir pano servisi çalıştırılmaz; pano içeriği hiçbir zaman okunmaz veya günlüğe kaydedilmez.
- **Bağımsız Üst Bar Modül Görünürlüğü**
  - **Ayarlar → Üst Bar → Üst Bar Modülleri** altından tüm Üst Bar modülleri (`Uygulama Başlatıcı`, `Çalışma Alanları`, `Saat ve Takvim`, `Medya Oynatıcı`, `Sistem Tepsisi`, `Ağ`, `Pil ve Güç`, `Ses`, `Parlaklık`, `Kontrol Merkezi`, `Güç Menüsü`) bağımsız olarak açılıp kapatılabilir.
  - Gizlenen modüller boşluk bırakmaz ve arka plandaki sistem servislerini ya da Kontrol Merkezindeki karşılıklarını devre dışı bırakmaz.
- **Başlatıcı Deneyimi ve Ayar Kategorisi**
  - Yeni **Ayarlar → Başlatıcı** kategorisi: **Ekran Ortası** ve **Dock'a Bağlı** yerleşim (dock yönüne, monitöre, ekran profiline ve kenar boşluklarına uyar; dock yoksa ekran ortasına düşer), bağımsız ölçek (`%80–%130`), bağımsız cam opaklığı ve Super tuşu ayarı.
  - Koyu, açık ve saydam cam temalarında iyileştirilmiş aralıklar, arama alanı, dengeli uygulama ızgarası, uzun uygulama adları için 2 satır sarmalama ve araç ipuçları.
- **Birleşik Yüzey Görünümü (Genel Opaklık)**
  - **Ayarlar → Görünüm** altındaki **Genel Yüzey Opaklığı**; Üst Bar, Dock, Başlatıcı, Kontrol Merkezi, açılır pencereler, Takvim, Medya penceresi, bağlam menüleri, Dock önizlemeleri, OSD, bildirimler, ipuçları ve Kabuk Ayarları dahil tüm kabuk yüzeylerini etkiler.
  - Yüzey başına özel opaklık geçersiz kılma, tek tıkla **Tüm Yüzeylere Uygula** ve **Geneli İzle** sıfırlama eylemleri ile bağımsız Kabuk Ayarları ölçeği. Mevcut `ab.0.1` opaklık ve boyut tercihleri sessizce sıfırlanmadan korunur.
- **Türkçe ve İngilizce Yerelleştirme Altyapısı**
  - Varsayılan olarak etkin KDE/Qt sistem dilini izler (`tr` / `en`, diğer dillerde İngilizce yedek) ve **Ayarlar → Görünüm** üzerinden manuel dil seçimi sunar.
  - Başlatıcı, Ayarlar, Üst Bar, modül pencereleri, Kontrol Merkezi, bağlam menüleri, ipuçları ve durum metinlerini çevirir; yerelleştirilmiş `.desktop` alanlarını (`Name`, `GenericName`, `Comment`, `Keywords`) ve yerel tarih/saat biçimini kullanır.
- **Yerel Öncelikli Medya Kaynağı Politikası (MPRIS ve KDE Connect)**
  - Varsayılan olarak yerel MPRIS oynatıcılarını tercih eder ve yerel oynatma duraklatıldığında beklenmedik biçimde KDE Connect telefon oynatıcısına geçmez.
  - Üst Bar, Medya açılır penceresi ve Kontrol Merkezi aynı seçili oynatıcıyı paylaşır; elle kaynak seçimi (`Yerel` / `Uzak` / `Otomatik`) ve isteğe bağlı uzak oynatıcı katılımı desteklenir.
- **Ortak Kaydırıcı Etkileşimi Düzeltmesi**
  - `components/Slider.qml` bileşenindeki işaretçi yakalama kaybı giderildi (`preventStealing: true`, sürükleme sırasında asenkron PipeWire/Parlaklık güncellemelerinden yalıtım, temiz bırakma/iptal işleme, sınırlandırma ve klavye/tekerlek desteği). Fare düğmesi basılıyken imleç kaydırıcı sınırının dışına çıksa bile sürükleme kesintisiz sürer.
- **Arena Manager v0.1.2 Güvenlik ve Sürüm Keşfi İyileştirmeleri**
  - **Preview Plan (Dry-Run)** artık kesinlikle salt okunurdur (yalnızca `Close` düğmesi bulunur; kurulum durumunu değiştirmez, çalışan kabuğu durdurmaz veya otomatik başlatmayı etkinleştirmez).
  - Kanal farkındalıklı kabuk sürüm seçimi, GitHub'ın `prerelease` bayrağından veya depo geneli Latest sürümünün Arena Manager olmasından bağımsız olarak `ab.0.2` geliştirme ön sürümünü `ab.0.1` üzerinde önerilen güncelleme olarak algılar ve geliştirme ön sürümü ile gelecekteki kararlı sürüm kanallarını dürüstçe ayırır.

---

### Bilinen Sınırlamalar

- **Quickshell / Qt sürüm uyuşmazlığı uyarısı:** Arena Manager, sistemdeki Quickshell/Qt yama sürümü farklarını gizlemeden göstermeye devam eder ve sistem paketlerine otomatik müdahale etmez.
- **Yerelleştirme altyapısı:** Quickshell 0.3.2 `.qm` çevirilerini otomatik yüklemediği için merkezi JS/QML çeviri kataloğu (`services/i18n/`), `Qt.locale()` biçimlendirmesi ve yerelleştirilmiş `.desktop` ayrıştırması kullanılır.
- **Super+V kullanılabilirliği:** Sistemde KDE Plasma 6'nın `org.kde.plasma.private.clipboard` (`plasma-workspace`) QML modülünü gerektirir; mevcut değilse sorunsuz biçimde devre dışı kalır.
- **Çalışma zamanı kapsamı:** Arch Linux / KDE Plasma 6 / KWin Wayland ortamında doğrulanmıştır; tüm dağıtımlar ve ekran kartları için evrensel uyumluluk iddia edilmez.

**Kullanıcı alanını bozmuyoruz.**
