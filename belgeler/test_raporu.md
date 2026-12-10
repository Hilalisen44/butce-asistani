# Hafta 13 – Test Sonuç Raporu ve Düzeltilen Hatalar

## Nasıl çalıştırılır?
```
python testler.py
```
- Testler Python'un kendi `unittest` kütüphanesiyle yazıldı (ek kurulum gerekmez).
- Her test **geçici bir veritabanı** kurar; gerçek `butce.db` dosyasına dokunulmaz.
- Testler sırasında yapay zekâya (Gemini) istek atılmaz; anahtar boşaltılır, yedek sistem denenir.

## Sonuç
**40 test çalıştı, 40'ı geçti (OK).**

| Grup | Tür | Test sayısı | Neyi deniyor? |
|---|---|---|---|
| İşlem kuralları (Hafta 6) | Birim | 8 | Geçerli işlem, 0 / eksi / yazı tutar, gelecek tarih, olmayan kategori, 200-201 karakter açıklama |
| Kimlik (Hafta 5) | Birim | 5 | Kısa parola, @ olmayan e-posta, aynı e-posta, yanlış / doğru parola |
| Bütçe (Hafta 7) | Birim | 3 | Gelir kategorisine hedef, eksi limit, limit aşım uyarısı |
| Yapay zekâ doğrulama (Hafta 10) | Birim | 7 | Uydurma kategori, düşük güven, bozuk çıktı, yatırım tavsiyesi filtresi, yedek sistem, KYK regresyonu |
| Fiş (Hafta 11) | Birim | 5 | Sahte dosya, boş dosya, 4 MB sınırı, hatalı alanların boşaltılması, virgüllü toplam |
| Rapor (Hafta 12) | Birim | 4 | Yıl dönümünde aylar, yüzdelerin toplamı 100, CSV virgül regresyonu, geçersiz dönem |
| Sayfalar (uçtan uca) | Entegrasyon | 8 | Girişsiz panel, 403 yetki, işlem ekleme akışı, başkasının işlemini silme, fiş yükle-onayla, başkasının fişi, CSV indirme |

## Sınır durumları (edge case)
Tutar 0 ve eksi · gelecek tarih · 200 / 201 karakter açıklama · boş dosya · tam 4 MB üstü dosya · Ocak ayından geriye giderken yıl değişimi · geçersiz dönem (99 ay).

## Düzeltilen hata listesi
| # | Hata | Nasıl bulundu? | Sebep | Düzeltme | Test |
|---|---|---|---|---|---|
| 1 | "KYK bursu" Fatura kategorisine düşüyordu | Elle deneme | "bursu" kelimesinin içinde "su " geçiyordu | Anahtar kelime " su " (iki yanı boşluklu) yapıldı | `test_regresyon_kyk_bursu_fatura_olmamali` |
| 2 | Gemini cevap vermiyordu, hep yedek sistem çalışıyordu | Terminalde tek istek atıp hatayı okudum: `ReadTimeout` | Seçilen model cevap vermeden uzun düşünüyordu | `gemini-flash-lite-latest` modeline geçildi, süre 15 sn | Elle doğrulandı |
| 3 | Sunucuda "anahtar yok" yazıyordu | Dashboard'da dosyanın yolunu gördüm | `.env` ana klasöre kaydedilmişti | `mv ~/.env ~/butce-asistani/.env` | Elle doğrulandı |
| 4 | Excel'de yüzde "23.Mar" görünüyordu | CSV'yi Excel'de açınca | Türkçe Excel ondalık için virgül bekliyor, 23.3'ü tarih sandı | Sayılar virgüllü yazıldı (23,30) | `test_regresyon_csv_ondalik_virgul` |
| 5 | Ay başında "%100 azaldı" yazıyordu | Rapor sayfasına bakınca | Bu ay hiç kayıt yokken geçen ayla karşılaştırma yapılıyordu | Bu ay kayıt yoksa karşılaştırma gösterilmiyor | Elle doğrulandı |

**Regresyon kontrolü:** 1. hata koda geri eklendiğinde `test_regresyon_kyk_bursu_fatura_olmamali` testi **FAIL** verdi. Yani test, düzelen hata geri gelirse onu yakalıyor.

## Neden %100 kapsam hedeflenmedi?
Her satırı test etmek çok zaman alır ve az fayda sağlar (ör. HTML şablonları, dış servis çağrıları). Önce **kritik iş kuralları** (para, yetki, sahiplik, AI doğrulaması) test edildi.
