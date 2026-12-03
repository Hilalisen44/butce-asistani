"""
İş katmanı: Fiş fotoğrafı okuma (Hafta 11).
Akış: fotoğraf yükle -> doğrula -> Gemini ile oku -> çıktıyı doğrula
      -> kullanıcı düzeltip onaylar -> işlem olarak kaydedilir.
Gizlilik: Fotoğraf sunucuya KAYDEDİLMEZ, sadece okunan bilgiler saklanır.
"""
import base64
import json
from datetime import date, datetime

import requests
from veri import fis_veri
from is_katmani.ai_asistan import API_ANAHTARI, MODEL, API_URL, ZAMAN_ASIMI, AIHatasi
from is_katmani.islem_kurallari import islem_kaydet, IslemHatasi

MAKS_BOYUT = 4 * 1024 * 1024        # 4 MB
MAKS_TUTAR = 1_000_000

# Dosyanın gerçekten resim olup olmadığını ilk baytlarından anlarız (uzantıya güvenmeyiz)
IMZALAR = {
    b"\xff\xd8\xff": "image/jpeg",
    b"\x89PNG\r\n\x1a\n": "image/png",
}

ISTEM_FIS = """Bu bir alışveriş fişi fotoğrafı.
Görev: Fişten mağaza adını, fiş tarihini ve GENEL TOPLAM tutarını çıkar.
Kurallar:
- Okuyamadığın ya da emin olmadığın alanı UYDURMA, null yaz.
- Tarih biçimi YYYY-AA-GG olsun. Tutar sadece sayı olsun (ör. 245.90).
- Fotoğraf bir fiş değilse tüm alanları null yap.
- Cevabı SADECE şu JSON biçiminde ver:
{"magaza": "..." veya null, "tarih": "YYYY-AA-GG" veya null, "toplam": sayı veya null}"""


class FisHatasi(Exception):
    """Kullanıcıya gösterilecek fiş hatası."""


# ---------------- 1) DOSYA DOĞRULAMA ----------------
def _resim_turu(veri):
    for imza, tur in IMZALAR.items():
        if veri.startswith(imza):
            return tur
    return None


def dosya_dogrula(dosya):
    """Dosyayı okur ve kontrol eder. (bayt, tür) döndürür."""
    if dosya is None or not dosya.filename:
        raise FisHatasi("Lutfen bir fis fotografi secin.")
    veri = dosya.read()
    if not veri:
        raise FisHatasi("Dosya bos.")
    if len(veri) > MAKS_BOYUT:
        raise FisHatasi("Dosya en fazla 4 MB olabilir.")
    tur = _resim_turu(veri)
    if tur is None:
        raise FisHatasi("Sadece JPG veya PNG fotograf yukleyebilirsiniz.")
    return veri, tur


# ---------------- 2) GEMINI İLE OKUMA ----------------
def _gorselden_oku(veri, tur):
    """Fotoğrafı Gemini'ye gönderir, JSON cevabı sözlük olarak döndürür."""
    if not API_ANAHTARI:
        raise AIHatasi("API anahtari yok")
    govde = {
        "contents": [{"parts": [
            {"text": ISTEM_FIS},
            {"inline_data": {"mime_type": tur, "data": base64.b64encode(veri).decode()}},
        ]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
    }
    try:
        cevap = requests.post(
            API_URL.format(MODEL),
            headers={"x-goog-api-key": API_ANAHTARI, "Content-Type": "application/json"},
            json=govde,
            timeout=ZAMAN_ASIMI + 10,     # resim daha uzun sürer
        )
        cevap.raise_for_status()
        return json.loads(cevap.json()["candidates"][0]["content"]["parts"][0]["text"])
    except requests.Timeout:
        raise AIHatasi("zaman asimi")
    except (requests.RequestException, KeyError, IndexError, ValueError, TypeError):
        raise AIHatasi("gecersiz cevap")
    # ---------------- 3) ÇIKTI DOĞRULAMA ----------------
def cikti_dogrula(cikti):
    """Her alanı ayrı kontrol eder. Geçersiz alan None olur (kullanıcı elle girer)."""
    sonuc = {"magaza": None, "tarih": None, "toplam": None}
    if not isinstance(cikti, dict):
        return sonuc

    magaza = cikti.get("magaza")
    if isinstance(magaza, str) and 0 < len(magaza.strip()) <= 60:
        sonuc["magaza"] = magaza.strip()

    try:
        tarih = datetime.strptime(str(cikti.get("tarih")), "%Y-%m-%d").date()
        if tarih <= date.today():                       # gelecek tarihli fiş olamaz
            sonuc["tarih"] = tarih.isoformat()
    except ValueError:
        pass

    try:
        toplam = float(str(cikti.get("toplam")).replace(",", "."))
        if 0 < toplam <= MAKS_TUTAR:
            sonuc["toplam"] = round(toplam, 2)
    except ValueError:
        pass
    return sonuc


# ---------------- 4) ANA AKIŞ ----------------
def fis_isle(kullanici_id, dosya):
    """Fotoğrafı doğrular, okur, sonucu kaydeder. Fiş id'sini döndürür."""
    veri, tur = dosya_dogrula(dosya)
    try:
        okunan = cikti_dogrula(_gorselden_oku(veri, tur))
    except AIHatasi:
        okunan = {"magaza": None, "tarih": None, "toplam": None}
    # Hiçbir alan okunamadıysa durum 'okunamadi' olur, kullanıcı elle girer
    durum = "okundu" if any(okunan.values()) else "okunamadi"
    return fis_veri.fis_ekle(kullanici_id, okunan["magaza"], okunan["toplam"], okunan["tarih"], durum)


def fis_bul(kullanici_id, fis_id):
    fis = fis_veri.fis_getir(fis_id, kullanici_id)
    if fis is None:
        raise FisHatasi("Fis bulunamadi ya da size ait degil.")
    return fis


def fis_onayla(kullanici_id, fis_id, kategori_id, tutar, tarih, aciklama):
    """Kullanıcının düzelttiği bilgilerle işlemi kaydeder."""
    fis = fis_bul(kullanici_id, fis_id)
    if fis["durum"] == "onaylandi":
        raise FisHatasi("Bu fis zaten isleme eklendi.")   # aynı fiş iki kez eklenmesin
    try:
        islem_id = islem_kaydet(kullanici_id, kategori_id, tutar, tarih, aciklama)  # Hafta 6 kuralları
    except IslemHatasi as hata:
        raise FisHatasi(str(hata))
    fis_veri.fis_onayla(fis_id, kullanici_id, islem_id)