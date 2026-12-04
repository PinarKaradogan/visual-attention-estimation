# Sonuç Raporu — Görsel Dikkat Durumu ve Odak Süresi Kestirimi

**Proje:** Masa Başında Kâğıt Tabanlı Çalışmada Görsel Dikkat Durumunun ve Odak Süresinin Bilgisayarlı Görü ile Kestirimi
**Ekip:** Pınar Karadoğan, Bahar · **Danışman:** Prof. Dr. Bilal Alataş (Fırat Üniversitesi, Yazılım Mühendisliği)
**Bağlam:** Proje Yönetimi dersi; kapsamın kaynağı TÜBİTAK 2209-A önerisi v5
**Tarih:** 4 Aralık 2026 · **İlgili iş:** #65 · **Sunum:** [`docs/presentation/gorsel-dikkat-sunum.pptx`](presentation/gorsel-dikkat-sunum.pptx)

> Bu rapor yalnız toplu sonuçları içerir. Video, kare, etiket, öznitelik ve model dosyaları depoda yoktur (bkz. §2.4). Bütün sayılar §9'daki yerel sonuç klasörlerinden alınmıştır.

## Özet

- **Model:** Tek bir web kamerasından, yerel bilgisayarda, her saniye için bir görsel dikkat kararı (MATERYAL, TELEFON, DIŞ_YÖN ya da BELİRSİZ) veren ve oturum sonunda odak süresini hesaplayan bir sistem geliştirildi.
- **Veri:** 10 gönüllüden 14 oturum, toplam 241 dk etiketli veri toplandı.
- **Doğruluk:** Model, hiç görmediği kişide (LOSO) senaryolu oturumlarda **0,970 makro-F1** aldı. Kural tabanlı yöntemden **0,452 daha iyi**; fark 10 kişinin 10'unda pozitif, Wilcoxon p = 0,002.
- **Kesinti olayları:** Olay F1 0,755 ile hedefin üstünde.
- **Odak süresi:** Hatası ortalama 105 sn ile 60 sn hedefini karşılamadı. Bu büyük ölçüde tek bir katılımcıdan (P02) kaynaklanıyor; medyan 38,5 sn.
- **Canlı prototip, karşılananlar:** GPU'suz 20 FPS, medyan 46 ms gecikme, karelerin %97,5'inde yüz bulundu, 20 dk çökmesiz çalıştı.
- **Canlı prototip, karşılanmayan:** Dizüstü kamerasıyla yapılan canlı testte BELİRSİZ %74,7 çıktı. Aynı canlı kod kayıtlı videoyla çalıştırıldığında LOSO analiziyle saniyesi saniyesine aynı kararları verdi (BELİRSİZ %2,0). Canlıdaki fark koddan değil, kamera düzeninden ve yeni kişiden kaynaklanıyor.
- **Etiket güvenirliği (H2):** Kılavuzdaki ≥ 4 hafta kuralı gereği Ocak 2027'de ölçülecek.

## 1. Amaç ve iddia sınırı

**Amaç:** Kâğıt tabanlı bireysel çalışma sırasında kişinin görsel yönelimini tek kameradan, kişiden bağımsız olarak sınıflandırmak ve oturum metriklerini çıkarmak. Oturum metrikleri: odak süresi, kesinti sayısı, BELİRSİZ oranı.

**Sınıflar:**
- **MATERYAL:** Kâğıda ya da kitaba bakma, yazma. Odak süresine sayılır.
- **TELEFON:** Telefona uzanma, telefonu tutma ya da ekrana bakma.
- **DIŞ_YÖN:** Başı materyalden başka bir yöne çevirme.
- **BELİRSİZ:** Modelin emin olmadığı ya da kanıtın olmadığı saniyeler. Bir dikkat sınıfı değildir, güvenli bir çıktıdır.

**İddia sınırı:** Sistem bilişsel dikkati, anlama düzeyini ya da öğrenme başarısını ölçmez; göz bakış noktasını hassas ölçmez. Yalnız görsel yönelimi sınıflandırır.

## 2. Veri

### 2.1 Kayıt düzeni

| Öğe | Değer |
| --- | --- |
| Kamera | Logitech C310, harici USB. v5 asgari özelliklerinden sapma, risk R22 |
| Çözünürlük / hız | 640×480 / 30 FPS. 720p'de kamera yalnız ≈ 6 FPS verdi |
| Konum | Katılımcının tam karşısında, ≈ 70 cm, çene hizasında; yeri bantla sabit |
| Işık | Önden masa lambası; lambayla ≈ 29 FPS |
| Ses | Kaydedilmedi; mikrofon kapalı, dosyalarda ses kanalı olmadığı kontrol edildi |
| Kadraj | Yalnız katılımcı; operatör ve ekran kadraj dışında |

Ayrıntılar ve uygulamadaki 15 sapma: [`recording-protocol.md`](recording-protocol.md) v1.2 §13.

### 2.2 Oturumlar

- **Senaryolu oturum (20 dk):** Her katılımcıya kişiye özel, tohumlu (seed 2026) rastgele bir çizelge verildi.
  - 6 TELEFON kesintisi, her biri 5–30 sn.
  - 6 DIŞ_YÖN kesintisi, her biri 2–20 sn.
  - Kesintilerin arasında en az 60 sn çalışma.
- **Serbest oturum (10 dk):** Çizelgesiz, doğal çalışma.

| | Değer |
| --- | --- |
| Katılımcı | 10 yetişkin gönüllü (P01–P10); P00 teknik pilot, veri setine girmez |
| Oturum | 14: 10 senaryolu + 4 serbest (P01, P08, P09, P10) |
| Etiketli süre | ≈ 241 dk |
| Olay sayısı | TELEFON 69 · DIŞ_YÖN 60 |

### 2.3 Etiketleme

- **Araç:** ELAN; milisaniye düzeyinde, boşluksuz aralıklar.
- **Etiketleyiciler:** A1 Pınar (P01, P09, P10 senaryolu; P01, P08, P09, P10 serbest) ve A2 Bahar (P02–P08 senaryolu). Her video tek kişi tarafından etiketlendi.
- **Kontrol:** Dosyalar `scripts/check_labels.py` ile denetlendi.
- **Etiketsiz kısımlar:** P10_SCENARIO'da 1 sn, P09_FREE'de 29 sn. Bu kısımlar değerlendirmede "bilinmiyor" sayıldı.

Kılavuz: [`labeling-protocol.md`](labeling-protocol.md) v0.4.

### 2.4 Etik ve gizlilik

- Etik kurul onayı 29 Kasım 2026'da alındı; kayıtlar onaydan sonra yapıldı. Danışman 30 Kasım'da Bahar'ın etiketleme erişimini onayladı.
- Ham videolar yalnız BitLocker'la şifrelenmiş USB bellekte duruyor ve bilgisayara kopyalanmıyor. İkinci bir şifreli USB'de yedeği var.
- Ad ile kod eşleştirmesi yalnız kâğıtta tutuluyor.
- Depoda yalnız kod ve sentetik test verisi var.
- Canlı sistem kareleri yalnız bellekte işler, diske yazmaz.

Ayrıntılar: [`ethics-checklist.md`](ethics-checklist.md) §9.

## 3. Yöntem

### 3.1 Akış

1. Video ya da kameradan kareler okunur; her kareye kaynağın zaman damgası verilir.
2. Her karede MediaPipe modelleriyle göstergeler çıkarılır:
   - **Yüz** (Face Landmarker, 478 nokta): baş yaw, pitch ve roll açıları (yüz dönüşüm matrisinden), sol ve sağ göz açıklık oranı.
   - **El** (Hand Landmarker, el başına 21 nokta): el sayısı, kişinin sol ve sağ bilek konumu.
   - **Telefon** (EfficientDet-Lite0, COCO "cell phone"): güven puanı ve kutu konumu/boyutu; ayrıca el–telefon uzaklığı ve elin telefon kutusunda olup olmadığı.
3. Kareler 2 sn'lik pencerelerde özetlenir; pencere her saniye 1 sn kaydırılır.
   - 16 sayısal göstergenin her biri için ortalama, standart sapma ve değişim alınır.
   - Bunlara örtüşme oranı, telefon görünme oranı, el bulunma oranı, yüz bulunma oranı ve |yaw| eklenir.
   - Sonuç: pencere başına **53 öznitelik**.
4. Pencereler sınıflandırılır (§3.2).
5. Zaman çizelgesi çözücü her pencerenin kararını yalnız son saniyesine yazar; böylece her saniye tam bir kez sayılır.
6. Oturum özeti çıkarılır:
   - odak süresi = MATERYAL saniyeleri;
   - kesinti = en az 3 sn süren TELEFON ya da DIŞ_YÖN;
   - BELİRSİZ oranı.

Eğitimdeki ve canlı prototipteki akış aynı kodu kullanır; yalnız giriş farklıdır (kayıtlı video ya da kamera). Mimari: [`architecture.md`](architecture.md); veri şeması: [`data-schema.md`](data-schema.md).

### 3.2 Yöntemler

| Yöntem | Açıklama |
| --- | --- |
| Çoğunluk tabanı | Her pencereye eğitimdeki en sık sınıfı verir; alt sınır. |
| M0 · kural tabanı | Kurallar şunlardır: yüz oranı < 0,5 ise BELİRSİZ; telefon puanı ≥ τ ve el–telefon örtüşmesi ≥ τ ise TELEFON; \|yaw\| ≥ τ ise DIŞ_YÖN; iki kural birden tutarsa BELİRSİZ; hiçbiri tutmazsa MATERYAL. Eşikler yalnız eğitim kişilerinden, iç GroupKFold ile seçilir. |
| M1 · Random Forest | 200 ağaç, 53 öznitelik. Eksik değerler doldurulmaz, ölçekleme yapılmaz. Sınıf ağırlığı × en büyük derinlik × en küçük yaprak boyutundan oluşan 8 aday iç GroupKFold ile seçilir. En yüksek sınıf olasılığı θ'nın altındaysa çıktı BELİRSİZ olur. θ, katlama dışı olasılıklarda kapsamı ≥ %85 tutan adaylar arasından seçilir. |

**Neden Random Forest:**
- 10 kişilik veride derin ağlara göre daha az aşırı öğrenir.
- Eksik değeri (yüz bulunamayan kareler) doğrudan işler.
- Öznitelik gruplarının etkisi ölçülebilir (§5).
- GPU'suz gerçek zamanlı çalışacak kadar hızlıdır.

### 3.3 Değerlendirme

- **LOSO (Leave-One-Subject-Out):** 10 katlamanın her birinde bir kişinin bütün verisi teste ayrılır. Model ayarları, M0 eşikleri ve θ yalnız diğer 9 kişiyle seçilir; test kişisi hiçbir aşamada görülmez.
- **Makro-F1:** Üç sınıfın F1 ortalaması, modelin karar verdiği saniyelerde hesaplanır. "Katı" makro-F1'de BELİRSİZ kararlar hata sayılır.
- **Kapsam:** Karar verilen saniyelerin oranı (1 − BELİRSİZ).
- **Odak süresi MAE:** Gerçek ve tahmini odak süresi arasındaki mutlak fark (sn).
- **Kesinti olay F1:** En az 3 sn süren kesintilerin ±2 sn toleransla eşleşmesi.
- **İstatistik:** Birim kişidir. Güven aralıkları kişiler üzerinden %95 bootstrap ile hesaplanır (10 000 yeniden örnekleme, seed 20261203). M1 − M0 farkı iki yönlü kesin Wilcoxon işaretli sıra testiyle sınanır. Hipotez kararları senaryolu oturumlarda verilir; serbest oturumlar keşif düzeyindedir.

## 4. Sonuçlar

### 4.1 Hipotezler

| Hedef | Ölçüt | Sonuç | Durum |
| --- | --- | --- | --- |
| H1 · Veri seti | ≥ 8 kişi · ≥ 240 dk · sınıf başına ≥ 40 olay | 10 kişi · 241 dk · 69 TELEFON / 60 DIŞ_YÖN | Karşılandı |
| H2 · Etiket güvenirliği | Cohen κ ≥ 0,70 (sınıf bazlı ≥ 0,60); videoların ≥ %25'i ≥ 4 hafta sonra yeniden etiketlenir | Kural gereği Ocak 2027'de (#66) | Bekliyor |
| H3a · Sınıflandırma | M1 makro-F1 ≥ 0,70 | 0,970 [0,933–0,991]; medyan 0,986 | Karşılandı |
| H3b · M1 − M0 | ≥ 0,05 ve kişilerin ≥ 2/3'ünde pozitif | 0,452 [0,402–0,503]; 10/10 kişi; Wilcoxon p = 0,002 | Karşılandı |
| H4a · Odak süresi | MAE ≤ 60 sn | 105,3 sn [25,4–249,8]; medyan 38,5; P02 hariç 35,7 | Karşılanmadı |
| H4b · Kesinti olayı | Olay F1 ≥ 0,60 | 0,755 [0,661–0,847] | Karşılandı |
| H5 · Canlı prototip | ≥ 10 FPS · gecikme ≤ 3 sn · yüz ≥ %90 · BELİRSİZ ≤ %15 · 20 dk çökmesiz | 20,0 FPS · 46 ms · %97,5 · çökme yok · BELİRSİZ %74,7 (çevrimdışı %11,3) | Kısmen |

**Tek kişi çıkarma (sağlamlık):** Kişiler tek tek çıkarıldığında ortalamalar şu aralıklarda kalıyor.
- M1 makro-F1: 0,967–0,987
- M1 − M0: 0,439–0,466
- Olay F1: 0,733–0,781
- Odak MAE: 35,7–116,8 sn; P02 çıkarılınca hedefin içine giriyor.

### 4.2 Model ve oturum türüne göre (ortalama ± SS, kişi bazında)

| Model / tür | Makro-F1 | Katı makro-F1 | Kapsam | BELİRSİZ | Odak MAE (sn) | Olay F1 |
| --- | --- | --- | --- | --- | --- | --- |
| Çoğunluk / senaryo | 0,307 ± 0,004 | 0,307 | 1,000 | 0,001 | 176,5 | 0,000 |
| M0 / senaryo | 0,518 ± 0,112 | 0,466 | 0,768 | 0,233 | 291,4 | 0,294 |
| **M1 / senaryo** | **0,970 ± 0,056** | **0,861** | **0,887** | **0,113** | **105,3** | **0,755** |
| Çoğunluk / serbest | 0,262 ± 0,026 | 0,262 | 1,000 | 0,002 | 214,5 | 0,000 |
| M0 / serbest | 0,439 ± 0,174 | 0,407 | 0,601 | 0,397 | 148,0 | 0,299 |
| M1 / serbest | 0,994 ± 0,005 | 0,852 | 0,819 | 0,185 | 22,8 | 0,528 |

**Yorum:**
- Senaryolu oturumlarda M1 hem kural tabanını hem çoğunluk tabanını açık farkla geçiyor.
- Serbest oturumlarda yalnız 4 kişi ve 17 kesinti olduğu için sonuçlar keşif düzeyindedir. M1'in makro-F1'i yüksek, ama kesinti sayısını fazla tahmin ediyor (olay F1 0,53).

### 4.3 Kişi bazında (M1, senaryolu oturum)

| Kişi | Makro-F1 | Katı | Kapsam | BELİRSİZ | Odak hatası (sn) | Olay F1 | M0 makro-F1 | M1 − M0 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| P01 | 0,983 | 0,944 | 0,954 | 0,046 | 50 | 0,957 | 0,545 | +0,438 |
| P02 | 1,000 | 0,641 | 0,364 | 0,636 | 732 | 0,727 | 0,427 | +0,573 |
| P03 | 0,976 | 0,930 | 0,980 | 0,021 | 2 | 0,815 | 0,440 | +0,536 |
| P04 | 0,976 | 0,837 | 0,919 | 0,081 | 50 | 0,636 | 0,550 | +0,427 |
| P05 | 0,813 | 0,691 | 0,930 | 0,070 | 53 | 0,526 | 0,304 | +0,510 |
| P06 | 0,981 | 0,972 | 0,982 | 0,019 | 21 | 0,909 | 0,622 | +0,359 |
| P07 | 0,990 | 0,950 | 0,966 | 0,035 | 24 | 0,720 | 0,662 | +0,328 |
| P08 | 0,999 | 0,964 | 0,974 | 0,026 | 14 | 0,957 | 0,618 | +0,381 |
| P09 | 0,989 | 0,821 | 0,872 | 0,129 | 80 | 0,786 | 0,573 | +0,416 |
| P10 | 0,993 | 0,858 | 0,933 | 0,068 | 27 | 0,522 | 0,437 | +0,556 |

- **P02 ayrıksı.** Karar verilen saniyelerde hata yok, ama saniyelerin yalnız %36'sında karar veriliyor. Odak süresi hatası (732 sn) bu yüzden büyük.
- **P02 tanısı (#61), keşif amaçlıdır, nedensellik iddia etmez.**
  - P02'nin MATERYAL saniyelerinin %68'i BELİRSİZ; diğer kişilerde bu oran ≤ %8.
  - Robust z puanlarına göre P02'yi ayıran tek bir öznitelik yok. En büyük sapma tek elle çalışma (el sayısı ≈ 1), ama aynı durum düşük BELİRSİZ'li P01 ve P08'de de var.
  - En olası açıklama kişiye özgü duruş birleşimi: yana dönük baş ile tek el kullanımı.
- **P05:** Makro-F1 en düşük kişi (0,813), ama kapsamı yüksek.

### 4.4 Karışıklık matrisi (senaryolu oturumlar, tüm kişiler birleşik; saniye)

| Gerçek \ tahmin | MATERYAL | TELEFON | DIŞ_YÖN | BELİRSİZ |
| --- | --- | --- | --- | --- |
| **M1** MATERYAL | 9248 (%90,0) | 15 | 10 | 1002 (%9,8) |
| **M1** TELEFON | 74 (%6,3) | 914 (%77,5) | 0 | 192 (%16,3) |
| **M1** DIŞ_YÖN | 10 | 0 | 418 (%71,0) | 161 (%27,3) |
| **M0** MATERYAL | 7192 (%70,0) | 48 | 446 | 2589 (%25,2) |
| **M0** TELEFON | 529 (%44,8) | 328 (%27,8) | 118 | 205 |
| **M0** DIŞ_YÖN | 308 (%52,3) | 13 | 264 (%44,8) | 4 |

**Sınıf bazında F1** (karar verilen saniyeler, birleşik):

| Model | MATERYAL | TELEFON | DIŞ_YÖN |
| --- | --- | --- | --- |
| M1 | 0,994 | 0,954 | 0,977 |
| M0 | 0,915 | 0,481 | 0,374 |

- M1'de sınıflar birbirine çok az karışıyor; en sık karışma TELEFON → MATERYAL (%6,3).
- Hataların çoğu BELİRSİZ sütununa düşüyor: model yanlış sınıf vermek yerine karar vermiyor.
- M0'nun zayıflığı TELEFON ve DIŞ_YÖN'ü MATERYAL'den ayıramaması.

## 5. Duyarlılık ve grup çıkarma analizleri (#61)

Bu analizler ana sonucu değiştirmez; ek bilgi verir. Farklar aynı oturumlarda "varyant − ana" olarak hesaplandı. Wilcoxon testleri keşif amaçlıdır; çoklu karşılaştırma düzeltmesi yapılmadı.

| Varyant (M1, senaryo) | Makro-F1 | Fark [%95 GA] | Wilcoxon p |
| --- | --- | --- | --- |
| Ana (53 öznitelik, 2 sn pencere) | 0,970 | — | — |
| Baş/göz grubu çıkarıldı (17 sütun) | 0,640 | −0,330 [−0,365; −0,295] | 0,002 |
| Telefon grubu çıkarıldı (20 sütun) | 0,895 | −0,074 [−0,132; −0,029] | 0,004 |
| El grubu çıkarıldı (20 sütun) | 0,975 | +0,005 [0,001; 0,009] | 0,078 |
| Pencere 3 sn | 0,956 | −0,014 [−0,020; −0,008] | 0,002 |

- **Baş yönelimi en önemli bilgi.** Telefon dedektörü özellikle TELEFON sınıfına ek kanıt sağlıyor. El bilgisi, baş ve telefon bilgisiyle örtüşüyor.
- **3 sn pencere:** M1 − M0 farkı 0,440 [0,385–0,495], p = 0,002. Sonuç pencere uzunluğuna duyarlı değil.
- **Kesinti eşiği 2 / 3 / 5 sn:** M1 olay F1 sırasıyla 0,768 / 0,755 / 0,748. Seçilen 3 sn'lik eşik sonucu belirlemiyor.

## 6. Canlı prototip (H5, #62, #63)

### 6.1 Canlı kamera testi

Test 20 dk sürdü ve Bahar'ın dizüstü kamerasıyla, kendisiyle yapıldı. Görüntü kaydedilmedi; yalnız sayısal özet tutuldu.

| Ölçüm | Değer | Hedef |
| --- | --- | --- |
| İşlenen FPS | 20,0 (kamera 29,7 FPS; işlenemeyen kareler atlanır) | ≥ 10 |
| Kare işlem süresi | medyan 47 ms, p95 63 ms | — |
| Karar gecikmesi (pencere sonu → karar) | medyan 46 ms, p95 77 ms, en çok 155 ms; olay → karar en çok +1 sn | ≤ 3 sn |
| Yüz bulunma oranı | %97,5 | ≥ %90 |
| Çökme | yok (1200 sn) | 20 dk |
| BELİRSİZ | %74,7 | ≤ %15 |

### 6.2 Kayıtlı videoyla doğrulama

Canlıdaki yüksek BELİRSİZ'in kaynağını ayırmak için aynı canlı akış kodu (`FileVideoSource` → `FeatureExtractor` → `LivePipeline`) P03_SCENARIO videosuyla çalıştırıldı.
- Model P03 hariç 9 kişiyle eğitildi; yöntem LOSO'daki P03 katlamasıyla aynı.
- Video şifreli USB'den okundu ve kopyalanmadı; hiçbir kare kaydedilmedi.

| Ölçüm | Canlı kod + kayıtlı video | LOSO analizi (P03) |
| --- | --- | --- |
| BELİRSİZ | %2,0 | %2,08 |
| Makro-F1 (kapsanan 1179 sn) | 0,976 | 0,976 |
| Saniye saniye uyum | %100 (1203 / 1203) | — |
| Yüz bulunma oranı | %100 | — |

Bu testte gecikme ölçülmez, çünkü kareler gerçek zamanlı değil, sırayla işlendi.

**Sonuç:** Canlı akış kodu, kayıt düzeninden gelen görüntüde çevrimdışı analizle birebir aynı kararları veriyor. Canlı testteki yüksek BELİRSİZ'in iki olası nedeni var:
- **Kamera düzeni farkı:** Dizüstü kamerası daha yüksek ve yakın, aşağı bakıyor; kayıtlarda kamera tam karşıda, ≈ 70 cm'de ve çene hizasındaydı.
- **Yeni kişi:** Model bu kişiyi eğitimde hiç görmedi.

**Öneri:** Canlı kullanımda kamera kayıt düzenine getirilmeli; bu yapılamıyorsa canlı düzende kısa bir kalibrasyon ya da yeniden eğitim yapılmalı (risk R25).

## 7. Kısıtlar

1. **Küçük örneklem:** 10 kişiden oluşuyor; yaş, gözlük ve oturuş çeşitliliği sınırlı. Güven aralıkları geniş; örneğin odak MAE için 25–250 sn.
2. **Kişiler arası fark:** P02'de saniyelerin %64'ü BELİRSİZ. Tek bir öznitelik bunu açıklamıyor (R24).
3. **Kamera düzeni:** Model tek bir kamera düzeniyle eğitildi; farklı düzende canlı sonuç bozuluyor (R25).
4. **Yüz kaybı:** Baş öne eğilince P06 ve P08'de yüz bulunma oranı oturum genelinde %24–29'a düştü. Yüz oranı M1'de öznitelik olarak kullanıldığı için bu iki kişide M1 etkilenmedi (R23).
5. **Tek etiketleyici:** Her videoyu tek kişi etiketledi; etiket güvenirliği (H2) henüz ölçülmedi.
6. **Senaryolu veri:** Kesintiler çizelgeyle yaptırıldı. Doğal çalışmadaki davranış yalnız 4 serbest oturumla sınandı.
7. **Kamera:** v5'teki asgari kamera özelliklerinden sapma var: 720p, sabit odak, tripod bağlantısı yok (R22).

Risklerin olasılık, etki ve önlemleri: [`risk-register.md`](risk-register.md).

## 8. Sonraki adımlar

- **Etiket güvenirliği (H2, #66, Ocak 2027):** Videoların ≥ %25'i, ilk etiketlemeden ≥ 4 hafta sonra kör olarak yeniden etiketlenir; Cohen κ hesaplanır.
- **Daha fazla ve daha çeşitli katılımcı.**
- **Kişiye özel kısa kalibrasyon:** Oturum başında kısa bir örnekle uyarlama.
- **Canlı düzende kayıt ve yeniden eğitim:** Dizüstü kamerası düzeniyle veri toplanır, model yeniden eğitilir; canlı H5 testi bu düzende tekrarlanır.

## 9. Yeniden üretim

Komutlar depo kökünde, `.venv` etkinken çalıştırılır. Gerçek veri yalnız yerelde, `local_data/` altında durur. Verisiz doğrulama için README'deki sentetik veri adımlarına bakın.

| Adım | Komut | Çıktı |
| --- | --- | --- |
| Öznitelik çıkarma | `python -m visual_attention.features --video <video> --session-id <oturum>` | `local_data/derived_features/` |
| LOSO deneyi (+ canlı için son model) | `python -m visual_attention.experiments.run --save-model` | `local_data/results/<zaman>/`, `local_data/models/` |
| Hipotez raporu ve istatistik | `python -m visual_attention.analysis.report local_data/results/<zaman>` | `<run>/report/summary.md`, `hypotheses.json` |
| Duyarlılık / grup çıkarma | `python -m visual_attention.experiments.sensitivity local_data/results/<zaman>` | `local_data/results/sensitivity_<zaman>/` |
| P02 / yüz kaybı tanısı | `python -m visual_attention.experiments.diagnostics local_data/results/<zaman> --focus P02` | `<run>/report/diagnostics*.csv`, `diagnostics.md` |
| Canlı prototip | `python -m visual_attention.live --model-path local_data/models/<model>.pkl --minutes 20` | `local_data/live/<oturum>.csv`, `.summary.json` |

Bu rapordaki sayıların kaynağı:
- ana çalıştırma: `20261203-093522` (git e4d9b2e, runner exp-0.1.0, öznitelik sürümü `feat-0.1.0+face-0.1.0+phone-0.1.0+hand-0.1.0`);
- duyarlılık analizleri: `sensitivity_20261204-190500`;
- canlı test: `LIVE_20261204_140723`;
- kayıtlı video doğrulaması: `local_data/h5_video/` (#63).

Ana sonuç ikinci bir bilgisayarda yeniden çalıştırıldı ve aynı M1 makro-F1 değeri (0,970) elde edildi (#63).

## 10. Proje yönetimi

- **İş takibi:** GitHub Issues ve proje panosu (Backlog → Ready → In Progress → In Review → Done). 42 issue açıldı, 40'ı kapandı.
- **Kod akışı:** main'e doğrudan commit yapılmadı. Her iş ayrı bir dalda yapıldı, Pull Request açıldı ve karşılıklı incelemeden sonra birleştirildi: 35 PR, 33 inceleme. Her PR'da otomatik kontroller çalıştı: `pip check`, ruff ve pytest; 300'ü aşkın test fonksiyonu.
- **Belgeler:** Proje beyannamesi, risk kaydı (R01–R27), etik kontrol listesi, kayıt protokolü v1.2 ve etiketleme kılavuzu v0.4 sürümlü belgeler olarak tutuldu.
- **Zaman çizelgesi:**
  - 9 Kasım: başlangıç
  - 25 Kasım: plan v5'e uyarlandı
  - 29 Kasım: etik onay ve ilk kayıtlar
  - 2 Aralık: kayıtlar ve etiketleme tamamlandı
  - 3 Aralık: LOSO deneyi
  - 4 Aralık: analizler ve canlı testler
  - 5 Aralık: teslim
