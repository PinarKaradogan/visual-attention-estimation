# Faz 2.8 — Kayıt Protokolü (v1.2, #56)

Proje: Masa Başında Kâğıt Tabanlı Çalışmada Görsel Dikkat Durumunun ve Odak Süresinin Bilgisayarlı Görü ile Kestirimi
Ekip: Pınar (proje yürütücüsü, kayıt sorumlusu) ve Bahar
Tarih: 27 Kasım 2026 (v1.2: 4 Aralık 2026, #56)
İlgili iş paketi: v5 İP1 (kayıt kurulumu) ve İP3 (veri toplama); ders planı Faz 2 ve Faz 6 (bkz. project-charter.md §5)
Kaynak: TÜBİTAK 2209-A önerisi v5 §2.1–2.2, §2.8, Ek-1, Ek-3 ve risk tablosu; docs/ethics-checklist.md; docs/labeling-protocol.md; docs/data-schema.md §3.1; 26–27 Kasım kamera denemeleri (#13).

> **Bu protokol etik kurul onayı değildir.** Etik kurul kararı ve onaylı onam formu olmadan hiçbir gönüllü kaydı yapılmaz (§2).

| Sürüm | Durum |
| --- | --- |
| **v1.1** (29 Kasım) | Kayıtlarda (P00 pilotu ve P01–P10) kullanılan sürüm. |
| **v1.2** (4 Aralık) | Kayıtlar bittikten sonra yazıldı: uygulamadaki sapmalar (§13), netleşen kararlar ve Bahar'ın #51 inceleme notları. Kayıtlar v1.1 ile yapıldığından v1.2'deki kurallar geriye dönük uygulanmış sayılmaz; farklar §13'te açıkça yazılıdır. |

## 1. Amaç ve kapsam

Bu belge 2–5 Aralık 2026 kayıtlarının adım adım uygulama kılavuzudur. Amacı, her oturumun aynı koşullarda, etik kurallara uygun ve sonradan işlenebilir biçimde kaydedilmesidir.

- **Katılımcı:** 18 yaş ve üzeri 8–10 gönüllü üniversite öğrencisi (v5 §2.1). Katılım ders notunu veya değerlendirmeyi etkilemez.
- **Oturumlar:** Kişi başına **20 dakika senaryolu** (1200 sn) ve **10 dakika serbest** oturum; toplam yaklaşık 30 dakika kayıt (v5 §2.2, Ek-3).
- **Sınıflar:** MATERYAL, TELEFON, DIŞ_YÖN; BELİRSİZ ayrı bir çıktıdır (v5 §2; labeling-protocol.md §4).
- **Kayıt:** Yalnızca görüntü. **Ses kaydı alınmaz** (v5 §2.8).
- **Davranış sınırları:** Komut zamanından değil, etiketleme sırasında görsel incelemeyle belirlenir (v5 §2.2). Komut çizelgesi yalnızca oturumu yönlendirir.

## 2. Etik ön koşullar (kayıttan önce hepsi işaretlenir)

- [ ] Etik kurul onay belgesi alındı (ethics-checklist.md §9). **Yoksa kayıt yapılmaz.**
- [ ] Onaylı aydınlatma metni ve ayrı yazılı açık rıza formu basıldı (v5 Ek-3).
- [ ] Katılımcının 18 yaş ve üzeri olduğu sözlü beyanla doğrulanır; kimlik fotokopisi alınmaz.
- [ ] Şifreli harici depolama hazır, en az üç ayrı cihaz (v5 §2.8; ethics-checklist.md §5.1):
  - **USB-1 / harici disk:** ham videoların birincil kopyası (≥ 32 GB; 640×480'de 30 dk ≈ 0,5–1 GB)
  - **USB-2 / ikinci disk:** videoların yedeği (≥ 32 GB)
  - **USB-3:** yalnızca kimlik eşleme listesi
  
  Şifreleme için BitLocker To Go ya da ücretsiz VeraCrypt kullanılır. v5 bütçesi şifrelenebilir harici SSD öngörür; şifreli USB bellek kullanımı depolama ortamı sapması olarak oturum kaydına ve rapora yazılır, şifreleme ve ayrı yedek koşulları değişmez.
- [ ] Test telefonu hazır: kişisel içerik görünmeyen ayrı/boş kullanıcı profili ya da sıfırlanmış yedek cihaz, bildirimler kapalı (v5 §2.2; ethics-checklist.md §5.1). Katılımcının kendi telefonu kullanılmaz.
- [ ] Bahar'ın video erişimi için danışman/kurul kararı alındı. Karar gelene kadar Bahar kayıt odasında kadraj dışında kalır, videoları görmez ve etiketleme yapmaz (ethics-checklist.md §5.1; R20).

## 3. Ekipman ve kurulum

### 3.1 Ekipman

| Öğe | Değer | Not |
| --- | --- | --- |
| Kamera | Logitech C310, harici USB | v5'teki asgari özelliklerden sapma: 720p, sabit odak, tripod bağlantısı yok (R22) |
| Kayıt çözünürlüğü ve hızı | **640×480, 30 kare/sn** | 27.11 denemesi: 640×480'de 29,1 FPS, 1280×720'de 6,2 FPS (kamera MJPG'yi kabul etmiyor). v5 §2.2'ye göre değer teknik pilotta belirlenir; v5 B planı "çözünürlüğü kontrollü düşürme" ile uyumludur. |
| Bilgisayar | Pınar'ın dizüstü bilgisayarı (i7-12650H, 16 GB) | v5 §3.3 |
| Kayıt yazılımı | **OBS Studio** (ücretsiz, açık kaynak) | §8 |
| Test telefonu | Proje yürütücüsünün sağladığı kişisel içeriksiz cihaz | §2 |
| Çalışma materyali | Kitap veya basılı metin, defter, kalem, kısa soru kâğıdı | Her katılımcıya aynı materyal; kişisel bilgi yazdırılmaz |
| DIŞ_YÖN hedefi | Duvarda renkli bir etiket (yaklaşık 5 cm) | §3.3 |
| Diğer | Kronometre gerekmez (OBS kayıt süresini gösterir); basılı senaryo çizelgesi; maskeleme bandı | — |

### 3.2 Kamera konumu ve ışık

Kesin konum **2 Aralık'ta kayıt ortamında, ilk kayıttan önce teknik pilotla** belirlenir (v5 §2.2; §4). 27.11 ev denemelerinden çıkan başlangıç önerisi:

- Kamera katılımcının **tam karşısında**, yaklaşık **70 cm** uzakta, **çene–ağız hizasında**, yüze doğru hafif yukarı bakar. Alçak konumda yazarken, sol göz hizasının üstünde ise okurken ve sağa dönüşte yüz kayboldu.
  - Not (v1.2): 26–27 Kasım denemeleri yurt odasında, kamera çoğunlukla sol yandayken yapıldı (karşıdan çekim mümkün değildi); bu yüzden yukarıdaki yüz kaybı gözlemleri karşıdan kurulumu temsil etmez. Kesin düzen 2 Aralık teknik pilotunda belirlendi ve bütün kayıtlarda kullanıldı: **önden ve ortadan, ~70 cm, çene hizası**, bantla işaretli (§13 madde 7).
- Kadrajda **yüz, masadaki eller ve kâğıt birlikte** görünür. Masadaki eller denemede %98–100 bulundu.
- Arka planda kişi, ekran, ayna veya kişisel eşya bulunmaz (v5 §2.8; ethics-checklist.md §3).
- Işık önden ya da yandan, sabit ve yeterli olmalı; kamera pencereye karşı konmaz. Tavan ışığı açık tutulur. Uygulamada **önden bir masa lambası** eklendi; C310 640×480'de ancak bu ışıkla ~29 FPS verdi (§13 madde 6).
- **Katılımcılar arası boy farkı (v1.2):** Kamera bant işaretinde sabit kalır; "çene hizası" için kamera değil **sandalye yüksekliği** ayarlanır. Her oturumdan önce OBS önizlemesinde (kayıt başlatmadan) yüz, eller ve kâğıdın birlikte göründüğü kontrol edilir (§12).
- Belirlenen konum masada ve kamerada **bantla işaretlenir** ve tüm oturumlarda değiştirilmez. Değişirse oturum kaydına sapma olarak yazılır (§10).

### 3.3 DIŞ_YÖN hedefi

- Rapor açı vermez; yalnızca "çalışma alanı dışındaki sabit hedef" der (v5 Ek-1). Bu protokolde hedef **göz hizasında ve yaklaşık 30–35° yanda** olur: çalışma alanının açıkça dışında ama yüz tam profile dönmeden.
- Hedef pencere, ekran veya kişi değildir. Konumu teknik pilotta, yüz tespiti ≥ %90 kalacak biçimde sabitlenir ve bantla işaretlenir.

## 4. Gün başı teknik kontrol

Her kayıt gününün başında, **gönüllü gelmeden önce**, kurulumu yapan kişi (Pınar) kendisi üzerinde aşağıdaki kontrolü yapar. Görüntü kaydedilmez; yalnızca sayısal özet üretilir.

cmd:

```
.venv\Scripts\activate
git checkout test/camera-checks
git pull
set PYTHONPATH=src
python scripts\camera_checks.py --camera 1 --only info framing --width 640 --height 480 --fourcc YUY2 --fps 30
git checkout main
```

PowerShell (`set PYTHONPATH=src` PowerShell'de ortam değişkenini ayarlamaz; `set` orada `Set-Variable` takma adıdır):

```powershell
.\.venv\Scripts\Activate.ps1
git checkout test/camera-checks
git pull
$env:PYTHONPATH = "src"
python scripts\camera_checks.py --camera 1 --only info framing --width 640 --height 480 --fourcc YUY2 --fps 30
git checkout main
```

- `git pull`: betiğin son sürümü gelir (DIŞ_YÖN talimatı 30–35° ile protokole uyumlu).
- `--fourcc YUY2`: C310 MJPG'yi kabul etmediği için betiğin her gün verdiği "MJPG kabul edilmedi" uyarısını kaldırır.

**Geçme ölçütü (kontrol 640×480'de yapılır; `day_check_fps` OBS profiliyle aynı ayarı gösterir):** Ölçülen kamera hızı ≥ 25 FPS; framing satırlarının her birinde (okuma, yazma, telefon, duvardaki işaret) **yüz ≥ %90** (v5 H5) ve el ≥ %90. Tutmazsa kamera veya ışık düzeltilir ve kontrol tekrarlanır. Geçilmeden kayıt yapılmaz. Sonuç oturum kaydına yazılır (§10). `test/camera-checks` dalında commit yapılmaz.

## 5. Roller

| Rol | Kim | Görev |
| --- | --- | --- |
| Kayıt sorumlusu (operatör) | Pınar | Onam, kurulum kontrolü, OBS'yi başlatma/durdurma, komutları okuma, oturum kaydı, dosya güvenliği |
| Teknik destek | Bahar | Gün başı kontrolüne ve kod tarafına destek. Video erişim kararı gelene kadar kayıt sırasında **kadraj dışında** kalır ve kayıtları izlemez (§2). |

**Video erişimi ve odada bulunma (v1.2, Bahar'ın #51 notu):** Kayıt sırasında OBS önizlemesi katılımcıyı canlı gösterir; canlı önizleme de video erişimi sayılır. Video erişim kararı gelene kadar Bahar ekranı göremeyeceği bir yerde, oturumlar sırasında **odanın dışında** bekler; gün başı kontrolüne ve teknik sorunlara oturum aralarında yardım eder. Danışman **30 Kasım'da** Bahar'ın videolara erişimini onayladı (ethics-checklist.md §9); bu tarihten sonra kısıt kalktı.

**Operatörün yeri:** Kameranın görüş alanının dışında olmalı; OBS önizlemesinde görünmediği doğrulanır. Katılımcının DIŞ_YÖN hedefi yönünde de durmaz. Katılımcının arkasında durmak **uygun değildir**, çünkü kamera karşıdan baktığı için arka plana girer. Uygun yer, katılımcının yan-arkasında ve kadraj dışında bir noktadır; teknik pilotta belirlenir. Operatör komutlar dışında konuşmaz.

## 6. Senaryolu oturum (20 dakika)

### 6.1 Hazırlık

1. Senaryolar bir kez üretilir ve basılır (yalnızca katılımcı kodu içerir, kişisel veri içermez):
   ```
   python -m visual_attention.scenario --participants P01-P10 --seed 2026
   ```
   Çıktı `local_data/scenarios/` altındadır (Git dışı). Her kişi için iki dosya yazılır (#55): `Pxx_scenario.csv` (makinece okunan, Excel'de Türkçe karakterler için UTF-8 BOM'lu) ve `Pxx_komutlar.txt` (operatörün okuyacağı çizelge: mm:ss komut zamanı, bitiş, süre, durum, söylenecek komut ve not sütunu). Aynı tohumla (2026) üretilen çizelgeler kayıtta kullanılanlarla aynıdır. Gönüllü sayısı 1 Aralık'ta ≤ 8 ise B planı uygulanır ve senaryolar `--events-per-class 8` ile yeniden üretilir; v5 süre aralıkları korunur. **Uygulama:** 10 gönüllü olduğu için B planı gerekmedi.
2. Operatör **yalnız o katılımcının** çizelgesini kullanır (P01'deki karışma için §13 madde 3).
3. Katılımcı kodları kayıt sırasına göre verilir: ilk gelen P01, sonraki P02 ve böyle devam eder. Ad ile kod arasındaki eşleme yalnızca şifreli USB'deki listeye yazılır.
4. Test telefonu masada, katılımcının rahat uzanabileceği bir yerde ve ekranı aşağı dönük durur.

### 6.2 Katılımcıya açıklama (kayıttan önce, okunacak metin)

> "Yaklaşık 20 dakika kitap ve defter üzerinde çalışacaksınız. Okuyabilir, not alabilir ya da sorulara bakabilirsiniz. Ara sıra size kısa komutlar vereceğim: telefonu alıp ekranı kaydırmanızı ya da duvardaki işarete bakmanızı isteyeceğim. 'Kâğıda dön' dediğimde çalışmaya devam edin. Telefon bir test telefonudur ve kişisel içerik yoktur. Kamera yalnızca görüntü kaydeder, ses kaydedilmez. İstediğiniz an durdurabilirsiniz."

### 6.3 Akış

1. OBS'de kaydı başlat. Kayıt süresi OBS'nin alt çubuğunda görünür.
2. **00:00'da** ilk komutu oku: **"Çalışmaya başla."**
3. Basılı çizelgedeki her bloğun **başlangıç saniyesinde** o bloğun komutunu oku. Komut cümleleri sabittir ve kelimesi kelimesine okunur:

   | Blok | Komut |
   | --- | --- |
   | TELEFON | "Telefonu al ve ekranı kaydır." |
   | DIŞ_YÖN | "Duvardaki işarete bak." |
   | MATERYAL (kesinti sonrası) | "Kâğıda dön." |

4. Komutun geciktiği ya da katılımcının farklı davrandığı yerler çizelgenin `actual_note` sütununa elle not edilir (ör. "05:53 komut 2 sn geç").
5. 20:00'de (1200 sn) kaydı durdur. Kesinti yoksa toplam kayıt süresi 1200 sn ile birkaç saniye fazlası arasındadır.

## 7. Serbest oturum (10 dakika)

1. Senaryolu oturumdan sonra 2–3 dakika ara verilir.
2. Katılımcıya: "Şimdi 10 dakika serbestçe çalışın, size komut vermeyeceğim. Telefon masada; dilediğiniz gibi davranabilirsiniz."
3. Test telefonu masada kalır (v5 §2.2). Operatör konuşmaz ve kadraj dışında kalır.
4. 10:00'da kaydı durdur.

**Serbest oturum kararı (v1.2):** v5 her katılımcı için 10 dk serbest oturum öngörür ve bu kural geçerlidir. Uygulamada serbest oturum yalnız **4 katılımcıda** (P01, P08, P09, P10) kaydedildi; toplam geçerli video süresi hedefi (H1, ≥ 240 dk) 241,3 dk ile yine karşılandı (§13 madde 8). Analizde hipotez kararları senaryolu oturumlarda verilir; serbest oturumlar betimsel raporlanır.

## 8. Kayıt yazılımı (OBS Studio) ve dosyalar

### 8.1 Sesin kaynağında kapatılması (iki kilit)

1. **Windows:** Ayarlar → Gizlilik ve güvenlik → Mikrofon → "Mikrofon erişimi" **kapalı**. Kayıt günleri boyunca kapalı kalır. C310'un dahili mikrofonu da bu ayarla kapanır.
2. **OBS:** Ayarlar → Ses → bütün "Masaüstü ses" ve "Mikrofon/Yardımcı ses" aygıtları **Devre dışı**. Kaynaklar listesinde ses kaynağı bulunmaz.
3. **Her kayıttan sonra kontrol:** Video dosyasına sağ tıkla → Özellikler → Ayrıntılar. OBS, ses kaynağı olmasa da dosyaya **boş bir ses parçası** ekler; bu parçanın bit hızı **≈ 2 kb/sn** olmalıdır (sessizlik; 29.11 denemesinde doğrulandı). Dosya oynatıldığında hiç ses duyulmamalıdır. Bit hızı belirgin biçimde yüksekse (ör. ≥ 32 kb/sn) ya da ses duyuluyorsa dosya bir sonraki oturumdan önce güvenli biçimde silinir, ayar düzeltilir ve oturum kaydına yazılır.

Sesin sonradan silinmesi yeterli değildir; ses hiç toplanmaz (v5 §2.8, veri minimizasyonu).

### 8.2 Bir kerelik OBS kurulumu (yaklaşık 15 dakika)

1. OBS Studio'yu resmi siteden (obsproject.com) indirip kur.
2. Ayarlar → Video: Temel (tuval) çözünürlüğü **640×480**, Çıkış çözünürlüğü **640×480**, FPS **30**.
3. Kaynaklar → + → **Video Yakalama Aygıtı** → aygıt: C310 → Çözünürlük/FPS türü: Özel → **640×480**, FPS **30**.
4. Ayarlar → Çıkış → Kayıt: kayıt yolu **şifreli USB-1'deki** (ya da şifreli harici diskteki) proje klasörü; kayıt biçimi **mkv** (çökme durumunda dosya bozulmaz); kodlayıcı donanım (NVENC) ya da x264; kalite "Yüksek kalite, orta dosya boyutu".
5. Ayarlar → Gelişmiş → Kayıt: **"Otomatik olarak mp4'e dönüştür"** açık (ELAN ve işlem hattı mp4 okur). "Dosya varsa üzerine yaz" **kapalı**.
6. Bu ayarlar "Kayıt-640x480" adlı bir **Profil** olarak saklanır ve her oturumda aynı profil kullanılır.

### 8.3 Dosya adları

- Biçim: `P01_SCENARIO.mp4` ve `P01_FREE.mp4`. Dosya adında ad, öğrenci numarası, tarih veya saat **bulunmaz** (labeling-protocol.md §9).
- OBS'de oturumdan önce Ayarlar → Gelişmiş → Kayıt → Dosya adı biçimi doğrudan `P01_SCENARIO` yapılır. Ya da dosya kayıt biter bitmez bu adla yeniden adlandırılır.

## 9. Veri güvenliği

- Ham videolar **yalnızca şifreli harici depolamada** tutulur. Dizüstü bilgisayarın diskinde, `local_data/` içinde, GitHub'da, bulutta veya mesajlaşma uygulamalarında **bulunmaz** (v5 §2.8; R13).
- Aynı gün içinde ikinci şifreli cihaza (USB-2) yedek alınır; dosya boyutları karşılaştırılır.
- Kimlik eşleme listesi (ad ↔ P kodu) ve imzalı onam formları videolardan ayrı tutulur: liste şifreli USB'de, formlar kilitli bir dosyada.
- Videolara yalnızca proje yürütücüsü ve akademik danışman erişir. Bahar'ın erişimi danışman/kurul kararına bağlıdır (§2).
- Öznitelik çıkarma videoyu doğrudan şifreli diskten okur. Yalnızca yüz görüntüsü içermeyen türetilmiş öznitelikler `local_data/derived_features/` altına yazılır (Git dışı).
- Ham videolar etik kurulun onayladığı süre içinde ve en geç proje bitiminden 6 ay sonra güvenli biçimde silinir (v5 §2.8).
- Her PR'dan önce `git status` ile video, etiket veya oturum kaydı dosyası eklenmediği kontrol edilir.

## 10. Oturum kaydı ve sapmalar

Her oturum için bir satır, `local_data/sessions/session_log.csv` dosyasına yazılır (Git dışı). Alanlar data-schema.md §3.1 `SessionRecord` ile uyumludur:

| Alan | Örnek | Not |
| --- | --- | --- |
| `session_id` | P01_SCENARIO | |
| `participant_id` | P01 | Gerçek ad yazılmaz |
| `session_type` | SCENARIO / FREE | |
| `recording_day` | 1 | Gün numarası (1–4); tarih yazılmaz |
| `camera_setup_id` | CAM-A | Teknik pilotta belirlenen kurulum; değişirse CAM-B |
| `camera_position`, `camera_angle_note` | "karşıda, 70 cm, çene hizası" | |
| `width_px`, `height_px`, `nominal_fps` | 640, 480, 30 | OBS profili |
| `day_check_face_min_pct`, `day_check_fps` | 95.2, 29.1 | §4 gün başı kontrolü |
| `light_note` | "tavan + masa lambası" | |
| `glasses` | evet / hayır | v5'te kaydedilen ama alt grup analizine alınmayan unsur |
| `scenario_version`, `seed` | scn-0.2.0, 2026 | Senaryolu oturumda |
| `consent_recorded` | evet | Form ayrıca saklanır |
| `audio_track_absent` | evet | §8.1 kontrolü |
| `backup_done` | evet | §9 |
| `deviations` | "07:15'te katılımcı öksürdü" | Kamera kayması, kesinti, yeniden başlatma |

**Sapma durumları:**

- **Katılımcı durdurmak isterse:** Kayıt hemen durdurulur. Kayıt, katılımcının çekilme hakkı ve onam formundaki koşula göre silinir ya da saklanır. Durum oturum kaydına yazılır.
- **Teknik arıza (kamera kopması, OBS çökmesi):** Kayıt yeniden başlatılır ve kesinti oturum kaydına yazılır. İlk 2 dakika içindeyse oturum aynı senaryoyla baştan alınır. Daha sonra olduysa kalan kısım için not düşülür; davranış sınırları zaten etiketlemede belirlenir.
- **Kamera yerinden oynarsa:** Bant işaretine geri konur, §4 kontrolü tekrarlanır ve sapma yazılır.
- **Kamera arızası:** v5 B planına göre dizüstü bilgisayarın dahili kamerası yedek olarak kullanılır. Yeni bir `camera_setup_id` verilir ve gün başı kontrolü bu kamerayla tekrarlanır.

## 11. Günlük plan ve kayıt sonrası

**Günlük plan:** 2–5 Aralık arasında günde 2–3 gönüllü. Kişi başı yaklaşık 50 dakika: onam 10 dk, açıklama 3 dk, senaryolu oturum 20 dk, ara 3 dk, serbest oturum 10 dk, dosya kontrolü ve yedek 4 dk.

**Kayıt sonrası:**

1. Dosya adı, ses kontrolü ve yedek (§8–9) tamamlanır.
2. Öznitelik çıkarma (P4-05, Bahar'ın aracı; video şifreli diskten okunur):
   ```
   set PYTHONPATH=src
   python -m visual_attention.features --video <şifreli-disk>\P01_SCENARIO.mp4 --session-id P01_SCENARIO
   ```
   PowerShell'de `set PYTHONPATH=src` yerine `$env:PYTHONPATH = "src"` yazılır.
   - **Süre:** İşlem kapasitesi ~12 FPS olduğundan 30 FPS'lik 20 dk'lık video (36.000 kare) ~45–50 dk sürer; 8–10 kişi × 30 dk kayıt ~20–25 saat işlem demektir. Çıkarma geceleri veya kayıt günleri arasında toplu çalıştırılır.
   - **Bilgisayar ayarları (uzun işlemler için, v1.2):** enerji tasarrufu kapalı (güç modu "En iyi performans"), şarj takılı; uyku ve ekran kapanması "Hiçbir zaman"; Windows güncellemesi işlem süresince duraklatılır; CPU sıcaklığı 90 °C'nin altında tutulur (gerekirse soğutucu altlık). Enerji tasarrufu açıkken P06'nın çıkarımı yavaşladı (§13 madde 13; risk-register.md R27).
3. ELAN etiketlemesi labeling-protocol.md'ye göre yapılır. Test–tekrar test setindeki videolar ilk etiketlenir. Tekrar seçimi tohum 2209 ile yapılır, ≥ 4 hafta sonra kör tekrar (labeling-protocol.md §7).

## 12. Kontrol listesi (oturum başına, basılı)

- [ ] Etik onay var; onam formu imzalandı; 18+ sözlü beyan
- [ ] Gün başı kontrolü geçti (yüz ≥ %90, ≥ 25 FPS)
- [ ] Windows mikrofonu kapalı; OBS'de ses aygıtı yok; profil "Kayıt-640x480"
- [ ] Kayıt yolu şifreli USB-1; dosya adı `Pxx_SCENARIO`
- [ ] Kamera bant işaretinde; arka planda kişi veya ekran yok; operatör kadraj dışında
- [ ] Önizlemede yüz, eller ve kâğıt birlikte görünüyor; sandalye ayarlandı
- [ ] Operatör yalnız bu katılımcının `Pxx_komutlar.txt` çizelgesini kullanıyor
- [ ] Test telefonu: bildirimler kapalı, ekranda kişisel içerik yok
- [ ] Senaryolu oturum kaydedildi; `actual_note` dolduruldu
- [ ] Serbest oturum kaydedildi (`Pxx_FREE`)
- [ ] İki dosyada da ses parçası ≈ 2 kb/sn (sessizlik) ve oynatınca ses yok; yedek alındı; oturum kaydı satırı yazıldı

## 13. Uygulamada sapmalar (v1.2)

Kayıtlar 29 Kasım – 2 Aralık arasında v1.1 ile yapıldı. Aşağıdaki sapmalar oturum kayıtlarından ve ekip notlarından derlendi (numaralar sonuç raporunda da aynıdır).

1. **P00 teknik pilot:** İki ekip üyesiyle birlikte yapıldı; telefon kısmında senaryo karıştı. P00 veri setinde yoktur (analize girmez).
2. **Ekip üyesi katılımcılar:** P01 ve P02 ekip üyeleridir (P01 Pınar, P02 Bahar).
3. **P01 yanlış çizelge:** P01, P02'nin komut çizelgesiyle çekildi. Etiketleme komut zamanına değil videoya göre yapıldığı için sonucu etkilemez (§1, labeling-protocol.md §4.2).
4. **P03 kamera:** P03'te kamera açılmadı, kayıt yeniden başlatıldı; 25 KB'lık hatalı denemeler silindi.
5. **Dosya adı:** P01_SCENARIO dosya adındaki boşluk düzeltildi (§8.3).
6. **Çözünürlük ve ışık:** Kayıtlar 640×480'de yapıldı (C310 720p'de ~6 FPS). Önden masa lambası eklenince 640×480'de ~29 FPS elde edildi (§3.1–3.2; R22).
7. **Kayıt günleri:** Kayıtlar farklı günlerde yapıldı (P05–P07 30 Kasım); kamera düzeni (önden ve ortadan, ~70 cm, çene hizası) bant işaretiyle korundu.
8. **Serbest oturum:** Yalnız 4 kişide (P01, P08, P09, P10). Toplam süre hedefi yine karşılandı (241 dk; §7).
9. **Tek etiketleyici:** Her video tek kişi tarafından etiketlendi — A1 Pınar: P01, P09, P10 senaryolu ve 4 serbest oturum; A2 Bahar: P02–P08 senaryolu. Etiket güvenirliği (κ) Ocak'ta tekrar etiketlemeyle ölçülecek (#66; labeling-protocol.md §7).
10. **Etiketsiz kısımlar:** P10_SCENARIO 12:49–12:50 (1 sn) ve P09_FREE'nin ilk 29 sn'si; analizde "bilinmiyor" sayılır.
11. **Etik onay:** Etik kurul onayı 29 Kasım'da geldi; danışman 30 Kasım'da Bahar'ın videolara erişimini onayladı (ethics-checklist.md §9).
12. **Ses:** Ses kaydı yok. OBS dosyaya ~2 kb/sn'lik boş (sessiz) bir ses izi ekler; her dosyada kontrol edildi (§8.1).
13. **Öznitelik çıkarma süresi:** Enerji tasarrufu P06'nın çıkarımını yavaşlattı (yalnız süre; çıktı etkilenmedi). Bilgisayar ayarları §11'e eklendi.
14. **Yüz bulma:** P06 ve P08'de yüz bulma oranı %23–29'a düştü; etiketlerde BELİRSİZ yok. Tanı analizinde (#61) yüz kaybının en çok MATERYAL pencerelerinde (baş kâğıda eğilirken) olduğu görüldü.
15. **H5 canlı test kamerası:** Canlı prototip testi (#63) kayıt kamerası C310 ile değil, Bahar'ın dizüstü kamerasıyla (ekranın üstünde, daha yüksek ve daha yakın, yukarıdan aşağı bakan) yapıldı; görüntü kaydedilmedi.

## Revizyon kaydı

| Sürüm | Tarih | Değişiklik | Kaynak |
| --- | --- | --- | --- |
| v1.0 | 2026-11-27 | İlk sürüm: 640×480/30 FPS, OBS ile iki kilitli ses kapatma, kamera ve DIŞ_YÖN hedefi için başlangıç önerisi, gün başı kontrolü, oturum kaydı | #31; 26–27 Kasım kamera denemeleri |
| v1.1 | 2026-11-29 | Depolama şifreli USB bellekle uyumlu (USB-1 birincil, USB-2 yedek); OBS'nin boş ses parçası için kontrol ölçütü (≈ 2 kb/sn, oynatınca ses yok) | OBS deneme kaydı 29.11 (640×480, 30,01 FPS) |
| v1.2 | 2026-12-04 | Kayıt sonrası belgeleme: sürüm tablosu; uygulamada sapmalar (§13, 15 madde); PowerShell komutları, `--fourcc YUY2`, `git pull`; canlı önizleme erişimi ve oda dışında bekleme; sandalye yüksekliği ve önizleme kontrolü; kesin kamera düzeni; serbest oturum kararı; öznitelik çıkarma süresi ve bilgisayar ayarları; komut çizelgesi üretimi (#55) | #56; Bahar'ın #51 incelemesi; Pınar'ın sapma notları |
