"""
İş katmanı: Panel özeti ve yönetici işlemleri.
"""
import sqlite3
from veri import rapor_veri, islem_veri
from is_katmani.islem_kurallari import bakiye_ozeti
from is_katmani.butce_kurallari import hedef_durumlari, bu_ay


class YonetimHatasi(Exception):
    """Yönetici işlemlerinde kullanıcıya gösterilecek hata."""


def panel_ozeti(kullanici_id):
    """Kullanıcının panelinde gösterilecek her şeyi tek yerde toplar."""
    ay = bu_ay()
    harcamalar = rapor_veri.kategori_harcamalari(kullanici_id, ay)
    en_buyuk = max([h["toplam"] for h in harcamalar], default=0)
    hedefler = hedef_durumlari(kullanici_id, ay)
    return {
        "ay": ay,
        "ozet": bakiye_ozeti(kullanici_id),
        # Her kategorinin çubuk uzunluğu: en çok harcanan kategoriye göre yüzde
        "harcamalar": [
            {"kategori": h["kategori"], "toplam": h["toplam"],
             "yuzde": round(h["toplam"] / en_buyuk * 100) if en_buyuk else 0}
            for h in harcamalar
        ],
        "asilan": [d for d in hedefler if d["durum"] == "asildi"],
        "yaklasan": [d for d in hedefler if d["durum"] == "yaklasiyor"],
        "son_islemler": islem_veri.islemleri_listele(kullanici_id)[:5],
    }


def yonetici_ozeti():
    """Yönetici ekranı için sistem geneli bilgiler."""
    return {
        "sayilar": rapor_veri.genel_sayilar(),
        "kullanicilar": rapor_veri.kullanici_istatistikleri(),
        "kategoriler": rapor_veri.kategori_kullanimi(),
    }


def kategori_olustur(ad, tur):
    """Kuralları kontrol edip yeni kategori ekler."""
    ad = (ad or "").strip()
    if not ad:
        raise YonetimHatasi("Kategori adi bos olamaz.")
    if len(ad) > 30:
        raise YonetimHatasi("Kategori adi en fazla 30 karakter olabilir.")
    if tur not in ("gelir", "gider"):
        raise YonetimHatasi("Tur gelir ya da gider olmali.")
    try:
        rapor_veri.kategori_ekle(ad, tur)
    except sqlite3.IntegrityError:
        raise YonetimHatasi("Bu isimde bir kategori zaten var.")


# ---------------- Hafta 12: Harcama trendi ve rapor ----------------
import csv
import io

IZINLI_DONEMLER = (3, 6, 12)


def son_aylar(ay_sayisi):
    """Bu ay dahil son N ayı eskiden yeniye liste olarak verir: ['2026-07', ..., '2026-12']"""
    yil, ay = map(int, bu_ay().split("-"))
    aylar = []
    for _ in range(ay_sayisi):
        aylar.append(f"{yil:04d}-{ay:02d}")
        ay -= 1
        if ay == 0:
            ay, yil = 12, yil - 1
    return list(reversed(aylar))


def trend_raporu(kullanici_id, ay_sayisi):
    if ay_sayisi not in IZINLI_DONEMLER:
        ay_sayisi = 6
    aylar = son_aylar(ay_sayisi)

    # Eksik veri: hiç işlem olmayan ay da listede 0 olarak görünsün (atlanmasın)
    bulunan = {s["ay"]: s for s in rapor_veri.aylik_toplamlar(kullanici_id, aylar[0])}
    aylik = []
    for a in aylar:
        gelir = bulunan[a]["gelir"] if a in bulunan else 0
        gider = bulunan[a]["gider"] if a in bulunan else 0
        aylik.append({"ay": a, "gelir": gelir, "gider": gider, "net": gelir - gider,
                      "kayit_var": a in bulunan})

    kategoriler = rapor_veri.donem_kategori_giderleri(kullanici_id, aylar[0])
    toplam_gider = sum(k["toplam"] for k in kategoriler)
    kategori_listesi = [
        {"kategori": k["kategori"], "toplam": k["toplam"], "adet": k["adet"],
         "yuzde": round(k["toplam"] / toplam_gider * 100, 1) if toplam_gider else 0}
        for k in kategoriler
    ]

    # Metrikler
    kayitli_aylar = [m for m in aylik if m["kayit_var"]]
    ortalama = toplam_gider / len(kayitli_aylar) if kayitli_aylar else 0
    bu_ay_gider, gecen_ay_gider = aylik[-1]["gider"], aylik[-2]["gider"]
        # Bu ay hiç kayıt yoksa karşılaştırma yapma (yanıltıcı olur)
    degisim = (round((bu_ay_gider - gecen_ay_gider) / gecen_ay_gider * 100)
               if gecen_ay_gider and aylik[-1]["kayit_var"] else None)

    return {
        "ay_sayisi": ay_sayisi,
        "aylik": aylik,
        "kategoriler": kategori_listesi,
        "metrik": {
            "toplam_gelir": sum(m["gelir"] for m in aylik),
            "toplam_gider": toplam_gider,
            "ortalama_gider": ortalama,
            "en_cok": kategori_listesi[0] if kategori_listesi else None,
            "degisim": degisim,
            "bos_ay": len(aylik) - len(kayitli_aylar),
        },
    }


def _sayi(x):
    """Türkçe Excel için ondalık ayırıcı virgül olmalı: 23.3 -> 23,3 (yoksa tarih sanıyor)."""
    return f"{x:.2f}".replace(".", ",")


def rapor_csv(rapor):
    """Raporu Excel'in açabileceği CSV metnine çevirir (Türkçe Excel için ; ayraç)."""
    cikti = io.StringIO()
    yaz = csv.writer(cikti, delimiter=";")
    yaz.writerow(["Ay", "Gelir", "Gider", "Net"])
    for m in rapor["aylik"]:
        yaz.writerow([m["ay"], _sayi(m["gelir"]), _sayi(m["gider"]), _sayi(m["net"])])
    yaz.writerow([])
    yaz.writerow(["Kategori", "Toplam gider", "İşlem sayısı", "Yüzde"])
    for k in rapor["kategoriler"]:
        yaz.writerow([k["kategori"], _sayi(k["toplam"]), k["adet"], _sayi(k["yuzde"])])
    return "\ufeff" + cikti.getvalue()      # BOM: Excel Türkçe karakterleri doğru göstersin