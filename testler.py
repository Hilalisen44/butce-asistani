"""
Hafta 13 - Test ve Hata Ayıklama
Çalıştırmak için:  python testler.py

- Testler GERÇEK butce.db'ye dokunmaz: her test için geçici bir veritabanı kurulur.
- Yapay zekâya (Gemini) istek atılmaz: anahtar test sırasında boşaltılır.
- BIRIM testleri tek bir fonksiyonu, ENTEGRASYON testleri sayfa + kural + veritabanını birlikte dener.
"""
import contextlib
import io
import os
import tempfile
import unittest
from datetime import date, timedelta

import veri.veritabani as vt
from veri.ornek_veri import ornek_veri_ekle

import is_katmani.ai_asistan as ai
import is_katmani.fis_okuyucu as fis
import is_katmani.rapor_kurallari as rapor
from is_katmani.islem_kurallari import islem_kaydet, IslemHatasi
from is_katmani.kimlik import kayit_ol, giris_dogrula, KimlikHatasi
from is_katmani.butce_kurallari import hedef_belirle, kategori_uyarisi, ButceHatasi

BUGUN = date.today().isoformat()
YARIN = (date.today() + timedelta(days=1)).isoformat()
TEST_KULLANICI = 2       # ornek_veri: 1 = yonetici, 2 = test kullanıcısı
MARKET, MAAS = 3, 1      # ornek_veri kategori numaraları


class TemelTest(unittest.TestCase):
    """Her testten önce boş, geçici bir veritabanı kurar; sonra siler."""

    def setUp(self):
        self.eski_yol = vt.VERITABANI_YOLU
        dosya, self.gecici_db = tempfile.mkstemp(suffix=".db")
        os.close(dosya)
        vt.VERITABANI_YOLU = self.gecici_db          # gerçek veritabanını koru
        with contextlib.redirect_stdout(io.StringIO()):   # 'Veritabani hazir' yazılarını gizle
            ornek_veri_ekle()
        ai.API_ANAHTARI = ""                          # AI'a istek atma
        fis.API_ANAHTARI = ""

    def tearDown(self):
        vt.VERITABANI_YOLU = self.eski_yol
        os.remove(self.gecici_db)


# =====================================================================
# 1) BİRİM TESTLERİ
# =====================================================================
class IslemKurallariTesti(TemelTest):
    """Hafta 6: işlem ekleme kuralları."""

    def test_gecerli_islem_kaydedilir(self):
        islem_id = islem_kaydet(TEST_KULLANICI, MARKET, "150", BUGUN, "Migros")
        self.assertIsInstance(islem_id, int)

    def test_virgullu_tutar_kabul_edilir(self):
        self.assertIsInstance(islem_kaydet(TEST_KULLANICI, MARKET, "12,50", BUGUN, ""), int)

    def test_sifir_tutar_reddedilir(self):              # sınır durumu
        with self.assertRaises(IslemHatasi):
            islem_kaydet(TEST_KULLANICI, MARKET, "0", BUGUN, "")

    def test_eksi_tutar_reddedilir(self):               # sınır durumu
        with self.assertRaises(IslemHatasi):
            islem_kaydet(TEST_KULLANICI, MARKET, "-50", BUGUN, "")

    def test_sayi_olmayan_tutar_reddedilir(self):
        with self.assertRaises(IslemHatasi):
            islem_kaydet(TEST_KULLANICI, MARKET, "abc", BUGUN, "")

    def test_gelecek_tarih_reddedilir(self):            # sınır durumu
        with self.assertRaises(IslemHatasi):
            islem_kaydet(TEST_KULLANICI, MARKET, "10", YARIN, "")

    def test_olmayan_kategori_reddedilir(self):
        with self.assertRaises(IslemHatasi):
            islem_kaydet(TEST_KULLANICI, 999, "10", BUGUN, "")

    def test_uzun_aciklama_reddedilir(self):            # sınır: 200 geçer, 201 geçmez
        islem_kaydet(TEST_KULLANICI, MARKET, "10", BUGUN, "a" * 200)
        with self.assertRaises(IslemHatasi):
            islem_kaydet(TEST_KULLANICI, MARKET, "10", BUGUN, "a" * 201)


class KimlikTesti(TemelTest):
    """Hafta 5: kayıt ve giriş."""

    def test_kisa_parola_reddedilir(self):
        with self.assertRaises(KimlikHatasi):
            kayit_ol("Ali", "ali@ornek.com", "12345")

    def test_gecersiz_eposta_reddedilir(self):
        with self.assertRaises(KimlikHatasi):
            kayit_ol("Ali", "aliornek.com", "123456")

    def test_ayni_eposta_iki_kez_kaydedilemez(self):
        with self.assertRaises(KimlikHatasi):
            kayit_ol("Kopya", "test@ornek.com", "123456")

    def test_yanlis_parola_ile_giris_yapilamaz(self):
        with self.assertRaises(KimlikHatasi):
            giris_dogrula("test@ornek.com", "yanlis")

    def test_dogru_parola_ile_giris_yapilir(self):
        self.assertEqual(giris_dogrula("TEST@ornek.com ", "Test123")["rol"], "kullanici")


class ButceTesti(TemelTest):
    """Hafta 7: bütçe hedefi ve uyarı."""

    def test_gelir_kategorisine_hedef_konamaz(self):
        with self.assertRaises(ButceHatasi):
            hedef_belirle(TEST_KULLANICI, MAAS, "1000", BUGUN[:7])

    def test_eksi_limit_reddedilir(self):
        with self.assertRaises(ButceHatasi):
            hedef_belirle(TEST_KULLANICI, MARKET, "-5", BUGUN[:7])

    def test_limit_asilinca_uyari_verilir(self):
        hedef_belirle(TEST_KULLANICI, MARKET, "100", BUGUN[:7])
        islem_kaydet(TEST_KULLANICI, MARKET, "5000", BUGUN, "")
        self.assertIn("astin", kategori_uyarisi(TEST_KULLANICI, MARKET, BUGUN))


class YapayZekaDogrulamaTesti(TemelTest):
    """Hafta 10: AI çıktısı körlemesine kullanılmıyor mu?"""

    def setUp(self):
        super().setUp()
        self.kategoriler = [{"id": 3, "ad": "Market"}, {"id": 4, "ad": "Ulaşım"}]

    def test_uydurma_kategori_reddedilir(self):
        self.assertIsNone(ai._kategori_dogrula({"kategori": "Giyim", "guven": 0.9}, self.kategoriler))

    def test_dusuk_guven_reddedilir(self):
        self.assertIsNone(ai._kategori_dogrula({"kategori": "Market", "guven": 0.3}, self.kategoriler))

    def test_bozuk_cikti_reddedilir(self):
        self.assertIsNone(ai._kategori_dogrula("bozuk metin", self.kategoriler))

    def test_gecerli_cikti_kabul_edilir(self):
        self.assertEqual(ai._kategori_dogrula({"kategori": "market", "guven": 0.9}, self.kategoriler)["id"], 3)

    def test_yatirim_tavsiyesi_silinir(self):
        temiz = ai._oneri_dogrula({"oneriler": ["Kripto al", "Market harcamanı azalt"]})
        self.assertEqual(temiz, ["Market harcamanı azalt"])

    def test_anahtar_yoksa_yedek_sistem_calisir(self):
        sonuc = ai.kategori_oner("Migros haftalık alışveriş")
        self.assertEqual(sonuc["kategori"]["ad"], "Market")
        self.assertIn("Kural", sonuc["kaynak"])

    def test_regresyon_kyk_bursu_fatura_olmamali(self):
        # Eski hata: "bursu" kelimesinin içindeki "su " yüzünden Fatura çıkıyordu
        self.assertEqual(ai.kategori_oner("KYK bursu")["kategori"]["ad"], "Burs")


class FisTesti(TemelTest):
    """Hafta 11: fiş dosyası ve okunan bilgilerin doğrulanması."""

    class SahteDosya:
        def __init__(self, ad, veri):
            self.filename, self._veri = ad, veri

        def read(self):
            return self._veri

    def test_resim_olmayan_dosya_reddedilir(self):      # uzantı .jpg ama içi resim değil
        with self.assertRaises(fis.FisHatasi):
            fis.dosya_dogrula(self.SahteDosya("fis.jpg", b"MZ virus"))

    def test_bos_dosya_reddedilir(self):
        with self.assertRaises(fis.FisHatasi):
            fis.dosya_dogrula(self.SahteDosya("fis.png", b""))

    def test_cok_buyuk_dosya_reddedilir(self):          # sınır: 4 MB
        buyuk = b"\x89PNG\r\n\x1a\n" + b"0" * (4 * 1024 * 1024)
        with self.assertRaises(fis.FisHatasi):
            fis.dosya_dogrula(self.SahteDosya("fis.png", buyuk))

    def test_okunan_hatali_alanlar_bosaltilir(self):
        sonuc = fis.cikti_dogrula({"magaza": "BIM", "tarih": "2099-01-01", "toplam": -5})
        self.assertEqual(sonuc, {"magaza": "BIM", "tarih": None, "toplam": None})

    def test_virgullu_toplam_okunur(self):
        self.assertEqual(fis.cikti_dogrula({"toplam": "245,90"})["toplam"], 245.90)


class RaporTesti(TemelTest):
    """Hafta 12: rapor hesapları."""

    def test_yil_donumunde_aylar_dogru(self):          # sınır: Ocak'tan geriye gidince yıl değişmeli
        eski = rapor.bu_ay
        rapor.bu_ay = lambda: "2027-01"
        try:
            self.assertEqual(rapor.son_aylar(3), ["2026-11", "2026-12", "2027-01"])
        finally:
            rapor.bu_ay = eski

    def test_yuzdeler_toplami_100(self):
        r = rapor.trend_raporu(TEST_KULLANICI, 12)
        self.assertAlmostEqual(sum(k["yuzde"] for k in r["kategoriler"]), 100, delta=0.5)

    def test_regresyon_csv_ondalik_virgul(self):
        # Eski hata: Türkçe Excel 23.3 sayısını "23 Mart" tarihi sanıyordu
        self.assertEqual(rapor._sayi(23.3), "23,30")

    def test_gecersiz_donem_6_aya_doner(self):
        self.assertEqual(rapor.trend_raporu(TEST_KULLANICI, 99)["ay_sayisi"], 6)


# =====================================================================
# 2) ENTEGRASYON TESTLERİ (sayfa + kural + veritabanı birlikte)
# =====================================================================
class EntegrasyonTesti(TemelTest):

    def setUp(self):
        super().setUp()
        from app import app
        app.config["TESTING"] = True
        self.app = app

    def giris(self, eposta, parola):
        istemci = self.app.test_client()
        istemci.post("/giris", data={"eposta": eposta, "parola": parola})
        return istemci

    def test_giris_yapmadan_panel_acilmaz(self):
        cevap = self.app.test_client().get("/panel")
        self.assertEqual(cevap.status_code, 302)              # giriş sayfasına yönlendirir

    def test_normal_kullanici_yonetici_sayfasina_giremez(self):
        cevap = self.giris("test@ornek.com", "Test123").get("/yonetici")
        self.assertEqual(cevap.status_code, 403)

    def test_yonetici_yonetici_sayfasina_girer(self):
        cevap = self.giris("yonetici@ornek.com", "Yonetici123").get("/yonetici")
        self.assertEqual(cevap.status_code, 200)

    def test_uctan_uca_islem_ekleme(self):
        # giriş -> işlem ekle -> işlemler sayfasında görün
        istemci = self.giris("test@ornek.com", "Test123")
        istemci.post("/islemler", data={"kategori_id": MARKET, "tutar": "777", "tarih": BUGUN,
                                        "aciklama": "Uctan uca test"})
        self.assertIn("Uctan uca test", istemci.get("/islemler").get_data(as_text=True))

    def test_baskasinin_islemi_silinemez(self):           # sahiplik kontrolü
        yonetici_islemi = islem_kaydet(1, MARKET, "50", BUGUN, "yoneticinin")
        istemci = self.giris("test@ornek.com", "Test123")
        istemci.post(f"/islemler/{yonetici_islemi}/sil")
        baglanti = vt.baglanti_al()
        kalan = baglanti.execute("SELECT COUNT(*) FROM islem WHERE id = ?", (yonetici_islemi,)).fetchone()[0]
        baglanti.close()
        self.assertEqual(kalan, 1)

    def test_fis_yukle_duzelt_onayla(self):
        # AI kapalıyken fiş 'okunamadi' olur, kullanıcı elle girip onaylar
        istemci = self.giris("test@ornek.com", "Test123")
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 100
        istemci.post("/fis", data={"fis": (io.BytesIO(png), "fis.png")}, content_type="multipart/form-data")
        istemci.post("/fis/1", data={"kategori_id": MARKET, "tutar": "99", "tarih": BUGUN, "aciklama": "Fis testi"})
        self.assertIn("Fis testi", istemci.get("/islemler").get_data(as_text=True))
        # aynı fiş ikinci kez eklenemez
        cevap = istemci.post("/fis/1", data={"kategori_id": MARKET, "tutar": "99", "tarih": BUGUN},
                             follow_redirects=True)
        self.assertIn("zaten", cevap.get_data(as_text=True))

    def test_baskasinin_fisi_acilamaz(self):
        self.giris("yonetici@ornek.com", "Yonetici123").post(
            "/fis", data={"fis": (io.BytesIO(b"\x89PNG\r\n\x1a\n0"), "f.png")},
            content_type="multipart/form-data")
        cevap = self.giris("test@ornek.com", "Test123").get("/fis/1", follow_redirects=True)
        self.assertIn("size ait degil", cevap.get_data(as_text=True))

    def test_rapor_csv_indirilir(self):
        cevap = self.giris("test@ornek.com", "Test123").get("/rapor/csv?donem=3")
        self.assertEqual(cevap.status_code, 200)
        self.assertIn("attachment", cevap.headers["Content-Disposition"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
