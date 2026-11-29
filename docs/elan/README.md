# ELAN şablonu ve kullanım (#37)

Etiketleme kuralları: [labeling-protocol.md](../labeling-protocol.md). Bu sayfa yalnız aracın kurulumunu ve ayarlarını anlatır.

> İzin öncesinde ELAN alıştırması yalnız açık lisanslı ya da sentetik videolarla yapılır (labeling-protocol.md §8). Gönüllü videoları etik onay ve erişim kararı olmadan açılmaz.

## Kurulum

- ELAN 7.1, Windows 64 bit: https://archive.mpi.nl/tla/elan/download (`ELAN_7-1_win.exe`, Java içinde gelir).
- Kurulum dosyası dijital imzalı değildir; Windows "Bilinmeyen yayıncı" uyarısı gösterebilir.
- İki etiketleyici de aynı sürümü kullanır. Sürüm değişirse bu sayfaya yazılır.

## Şablon: `davranis_sablonu.etf`

| Katman | Değerler | Kural |
| --- | --- | --- |
| `davranis` | `MATERYAL`, `TELEFON`, `DIS_YON`, `BELIRSIZ` | Yalnız kontrollü sözlükten seçilir; serbest metin girilemez |
| `not` | `yuz_ortulu`, `kadraj_disi`, `telefon_etkilesimi_belirsiz`, `diger` | Yalnız `BELIRSIZ` kesitlerin gerekçesi için; kişiyi tanımlayan bilgi yazılmaz |

Şablon video yolu içermez. `.eaf` proje dosyaları video yolunu içerdiği için **Git'e eklenmez**; `local_data/labels/` altında durur (labeling-protocol.md §3).

## Yeni etiketleme dosyası

1. **File → New...**
2. Açılan pencerede videoyu seç ve **Add** ile listeye ekle. Dosya türü filtresini "Template (.etf)" yapıp `docs/elan/davranis_sablonu.etf` dosyasını da ekle. İkisi birlikte listedeyken **OK**.
3. Dosyayı hemen `local_data/labels/` altına protokoldeki adla kaydet: `P03_SCENARIO_r1_A1.eaf`.

## Etiketleme

- **Annotation** modunda çalışılır. `davranis` katmanında bir aralık seçip çift tıklayınca değer listesi açılır; değer listeden seçilir.
- Sınırlar kare kare ilerlenerek belirlenir (labeling-protocol.md §4.2 madde 5). Medya denetim çubuğundaki kare ileri/geri düğmeleri kullanılır; fareyle düğmenin üstüne gelince kısayolu görünür.
- En kısa aralık 0,5 sn'dir. Aralıklar çakışmaz; boş bırakılan süre `UNLABELED` sayılır, otomatik `MATERYAL` olmaz.

## Dışa aktarma

İşlem hattı (`visual_attention.labeling.read_elan_tsv`) sekme ayrımlı `start_ms`, `end_ms`, `label` sütunlarını okur; başlık satırı isteğe bağlıdır. Dosya adı `P03_SCENARIO_r1_A1.txt` (ya da `.tsv`) biçiminde olmalıdır.

**File → Export As → Tab-delimited Text...** ayarları (ELAN 7.1'de denendi, 29 Kasım 2026):

| Bölüm | Ayar |
| --- | --- |
| Select tiers | Yalnız `davranis` işaretli (`not` dışa aktarılmaz) |
| Output options | ☑ Exclude tier names from output, ☑ Exclude participant names from output; diğerleri işaretsiz |
| Include time column for | ☑ Begin Time, ☑ End Time, ☐ Duration |
| Include time format | Yalnız ☑ msec |
| Kaydetme | Encoding **UTF-8** |

Bu ayarlarla her satır `başlangıç_ms ⇥ bitiş_ms ⇥ etiket` olur (ör. `2000	3980	DIS_YON`). ELAN başlık satırı yazmaz ve dosyayı `.txt` uzantısıyla kaydeder.

Okuyucu (`read_elan_tsv`) bu başlıksız `.txt` dosyasını doğrudan okur; başlık eklemek ya da uzantı değiştirmek gerekmez. Katman adı, süre sütunu ya da msec dışı zaman biçimi kalırsa okuyucu dosyayı anlaşılır bir hatayla reddeder.

> **Uyarı: kaydetme klasörü.** ELAN'ın kaydetme penceresi varsayılan olarak `Belgeler` klasörünü açabilir. Bu klasör OneDrive'a bağlıysa dosya buluta yüklenir. Gerçek etiket dosyaları yalnız `local_data/labels/` altına (ya da şifreli diske) kaydedilir; kaydetmeden önce pencerenin üstündeki klasör adına bakılır. Pencereye tam yol yazmak çalışmaz; klasöre tıklayarak gidilir.

ELAN, `.eaf` dosyasının yanına aynı adla bir `.pfsx` ayar dosyası yazar. O da `local_data/labels/` altında kalır.
