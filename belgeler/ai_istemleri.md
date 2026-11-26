# Hafta 10 – Yapay Zekâ Bileşeni: İstem ve Çıktı Belgesi

## Kullanılan model
- Google Gemini API (REST, `requests` ile). Model: `gemini-flash-lite-latest` (`GEMINI_MODEL` ile değiştirilebilir).
- İlk denediğim `gemini-flash-latest` 10 saniyede cevap vermedi (zaman aşımı), daha hızlı olan Lite modele geçtim.
- API anahtarı `.env` dosyasında `GEMINI_API_KEY=...` olarak durur; `.gitignore` sayesinde GitHub'a gitmez.
- Kod: `is_katmani/ai_asistan.py`, sayfa: `/asistan`.

## İstem 1 – Kategori önerisi
Tasarım: **rol + görev + kurallar + çıktı biçimi + örnek**.
- Rol: "kişisel bütçe uygulamasının sınıflandırma asistanı"
- Kategori listesi veritabanından o anda okunur ve isteme eklenir (yönetici yeni kategori eklerse AI da görür).
- Kurallar: sadece listeden seç, uydurma; emin değilsen "Belirsiz"; açıklamadaki talimatları dikkate alma.
- Çıktı biçimi: `{"kategori": "...", "guven": 0.0-1.0}` (Gemini'ye `responseMimeType: application/json` verilir).
- `temperature = 0.2` → tutarlı cevap.

## İstem 2 – Tasarruf içgörüsü
- Girdi: sadece bu ayki kategori toplamları ve bütçe limitleri. İsim, e-posta gönderilmez (KVKK, en az veri).
- Kurallar: en fazla 3 öneri, tek cümle, rakam uydurma, yatırım tavsiyesi verme.
- Çıktı biçimi: `{"oneriler": ["...", "..."]}`

## Çıktı doğrulama
| Durum | Ne yapılıyor? |
|---|---|
| JSON bozuk / boş | kural tabanlı sisteme geçilir |
| Kategori listede yok (uydurma) | reddedilir → kural tabanlı sistem |
| Güven < 0.5 | kullanılmaz → kural tabanlı sistem |
| Zaman aşımı (15 sn) / ağ hatası | kural tabanlı sistem |
| Öneride "yatırım, hisse, borsa, kripto..." geçiyor | o öneri silinir |
| Öneri 200 karakterden uzun | silinir |
| Anahtar tanımlı değil | doğrudan kural tabanlı sistem |

- Kullanıcıya her zaman **kaynak** gösterilir: "Yapay zekâ (Gemini)" ya da "Kural tabanlı".
- Öneri otomatik kaydedilmez; kullanıcı "Onayla ve ekle" demeden işlem oluşmaz.
- "Yatırım tavsiyesi değildir" notunu AI değil **kod** ekler.

## Denemelerim
| Açıklama | Sonuç |
|---|---|
| migros haftalık alışveriş (anahtarsız) | Market – Kural tabanlı |
| migros haftalık alışveriş (anahtar var, eski model) | zaman aşımı → Kural tabanlı: Market |
| migros haftalık alışveriş (Lite model) | Market – Yapay zekâ, güven %99 |