"""
Veri katmanı: Fiş tablosu işlemleri (Hafta 11).
"""
import sqlite3
from datetime import datetime
from veri.veritabani import baglanti_al


def fis_ekle(kullanici_id, magaza, tutar, tarih, durum):
    """Okunan fişi kaydeder, yeni kaydın id'sini döndürür."""
    baglanti = baglanti_al()
    try:
        imlec = baglanti.execute(
            "INSERT INTO fis (kullanici_id, yuklenme, okunan_magaza, okunan_tutar, okunan_tarih, durum) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (kullanici_id, datetime.now().strftime("%Y-%m-%d %H:%M"), magaza, tutar, tarih, durum),
        )
        baglanti.commit()
        return imlec.lastrowid
    except sqlite3.Error:
        baglanti.rollback()
        raise
    finally:
        baglanti.close()


def fis_getir(fis_id, kullanici_id):
    """Sahiplik kontrolü: sadece kendi fişini getirir, değilse None."""
    baglanti = baglanti_al()
    try:
        return baglanti.execute(
            "SELECT * FROM fis WHERE id = ? AND kullanici_id = ?", (fis_id, kullanici_id)
        ).fetchone()
    finally:
        baglanti.close()


def fisleri_listele(kullanici_id):
    """Kullanıcının fişlerini, bağlı işlemle birlikte (LEFT JOIN) listeler."""
    baglanti = baglanti_al()
    try:
        return baglanti.execute(
            """
            SELECT f.*, i.tutar AS islem_tutar
            FROM fis f
            LEFT JOIN islem i ON f.islem_id = i.id
            WHERE f.kullanici_id = ?
            ORDER BY f.id DESC
            """,
            (kullanici_id,),
        ).fetchall()
    finally:
        baglanti.close()


def fis_onayla(fis_id, kullanici_id, islem_id):
    """Fişi oluşan işleme bağlar ve durumunu 'onaylandi' yapar."""
    baglanti = baglanti_al()
    try:
        baglanti.execute(
            "UPDATE fis SET durum = 'onaylandi', islem_id = ? WHERE id = ? AND kullanici_id = ?",
            (islem_id, fis_id, kullanici_id),
        )
        baglanti.commit()
    except sqlite3.Error:
        baglanti.rollback()
        raise
    finally:
        baglanti.close()