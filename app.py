"""
Uygulamanın giriş noktası. Sayfa adresleri (route) burada tanımlanır.
"""
import os
from pathlib import Path
from datetime import timedelta


def _env_yukle():
    """.env dosyasındaki gizli ayarları (API anahtarı gibi) okur.
    .env, .gitignore'da olduğu için GitHub'a gitmez."""
    yol = Path(__file__).parent / ".env"
    if not yol.exists():
        return
    for satir in yol.read_text(encoding="utf-8").splitlines():
        satir = satir.strip()
        if satir and not satir.startswith("#") and "=" in satir:
            ad, deger = satir.split("=", 1)
            os.environ.setdefault(ad.strip(), deger.strip().strip('"').strip("'"))


_env_yukle()   # diğer importlardan ÖNCE çalışmalı
from flask import Flask, render_template, request, redirect, url_for, flash, session, Response

from is_katmani.kimlik import kayit_ol, giris_dogrula, KimlikHatasi
from sunum.yetki import giris_gerekli, yonetici_gerekli

from is_katmani.islem_kurallari import islem_kaydet, islem_kaldir, bakiye_ozeti, IslemHatasi
from is_katmani.butce_kurallari import hedef_belirle, hedef_durumlari, kategori_uyarisi, hedef_kaldir, bu_ay, ButceHatasi
from veri import islem_veri, kategori_veri
from datetime import date
from is_katmani.doviz_servisi import guncel_kurlar, tl_cevir
from is_katmani.rapor_kurallari import panel_ozeti, yonetici_ozeti, kategori_olustur, YonetimHatasi, trend_raporu, rapor_csv
from is_katmani.ai_asistan import kategori_oner, tasarruf_icgorusu, ai_aktif_mi
from is_katmani.fis_okuyucu import fis_isle, fis_bul, fis_onayla, FisHatasi
from veri import fis_veri
app = Flask(__name__, template_folder="sunum/sablonlar")

# Oturum çerezini imzalamak için gizli anahtar.
# Gerçek kullanımda ortam değişkeninden (.env) okunur, koda yazılmaz.
app.secret_key = os.environ.get("SECRET_KEY", "gelistirme-icin-gecici-anahtar")
app.permanent_session_lifetime = timedelta(minutes=30)   # 30 dk sonra oturum düşer


@app.route("/")
def ana_sayfa():
    if session.get("kullanici_id"):
        return redirect(url_for("panel"))
    return redirect(url_for("giris"))


@app.route("/kayit", methods=["GET", "POST"])
def kayit():
    if request.method == "POST":
        try:
            kayit_ol(request.form["ad"], request.form["eposta"], request.form["parola"])
            flash("Kayit basarili! Simdi giris yapabilirsin.", "basari")
            return redirect(url_for("giris"))
        except KimlikHatasi as hata:
            flash(str(hata), "hata")
    return render_template("kayit.html")


@app.route("/giris", methods=["GET", "POST"])
def giris():
    if request.method == "POST":
        try:
            kullanici = giris_dogrula(request.form["eposta"], request.form["parola"])
            session.clear()
            session.permanent = True
            session["kullanici_id"] = kullanici["id"]
            session["ad"] = kullanici["ad"]
            session["rol"] = kullanici["rol"]
            flash("Giris basarili.", "basari")
            return redirect(url_for("panel"))
        except KimlikHatasi as hata:
            flash(str(hata), "hata")
    return render_template("giris.html")


@app.route("/cikis")
def cikis():
    session.clear()
    flash("Cikis yaptin.", "basari")
    return redirect(url_for("giris"))


@app.route("/panel")
@giris_gerekli
def panel():
    # Panel: kullanıcının özet ekranı (Hafta 5-6-7-9 modüllerini bir araya getirir)
    return render_template("panel.html", p=panel_ozeti(session["kullanici_id"]))


@app.route("/yonetici", methods=["GET", "POST"])
@yonetici_gerekli
def yonetici():
    # Yönetici: sistem istatistikleri + yeni kategori ekleme
    if request.method == "POST":
        try:
            kategori_olustur(request.form.get("ad"), request.form.get("tur"))
            flash("Kategori eklendi.", "basari")
        except YonetimHatasi as hata:
            flash(str(hata), "hata")
        return redirect(url_for("yonetici"))
    return render_template("yonetici.html", y=yonetici_ozeti())


@app.errorhandler(403)
def yetkisiz(hata):
    return "<h2>403 - Bu sayfaya erisim yetkin yok.</h2><a href='/panel'>Panele don</a>", 403




# ---------------- Gelir / Gider (Hafta 6) ----------------
@app.route("/islemler", methods=["GET", "POST"])
@giris_gerekli
def islemler():
    kullanici_id = session["kullanici_id"]

    # Yeni işlem ekleme (form gönderildiyse)
    if request.method == "POST":
        try:
            islem_kaydet(
                kullanici_id,
                request.form.get("kategori_id"),
                request.form.get("tutar"),
                request.form.get("tarih"),
                request.form.get("aciklama"),
            )
            flash("Islem eklendi.", "basari")
            uyari = kategori_uyarisi(kullanici_id, request.form.get("kategori_id"), request.form.get("tarih"))
            if uyari:
                flash(uyari, "hata")
        except IslemHatasi as hata:
            flash(str(hata), "hata")
        return redirect(url_for("islemler"))

    # Listeleme + filtre
    filtre = {
        "kategori": request.args.get("kategori", ""),
        "baslangic": request.args.get("baslangic", ""),
        "bitis": request.args.get("bitis", ""),
        "arama": request.args.get("arama", "").strip(),
    }
    liste = islem_veri.islemleri_listele(
        kullanici_id,
        kategori_id=filtre["kategori"] or None,
        arama=filtre["arama"] or None,
        baslangic=filtre["baslangic"] or None,
        bitis=filtre["bitis"] or None,
    )
    return render_template(
        "islemler.html",
        islemler=liste,
        kategoriler=kategori_veri.kategorileri_listele(),
        ozet=bakiye_ozeti(kullanici_id),
        filtre=filtre,
        bugun=date.today().isoformat(),
    )


@app.route("/islemler/<int:islem_id>/sil", methods=["POST"])
@giris_gerekli
def islem_silme(islem_id):
    try:
        islem_kaldir(session["kullanici_id"], islem_id)
        flash("Islem silindi.", "basari")
    except IslemHatasi as hata:
        flash(str(hata), "hata")
    return redirect(url_for("islemler"))
# ---------------- Bütçe Hedefi (Hafta 7) ----------------
@app.route("/butce", methods=["GET", "POST"])
@giris_gerekli
def butce():
    kullanici_id = session["kullanici_id"]

    if request.method == "POST":
        ay = request.form.get("ay") or bu_ay()
        try:
            hedef_belirle(kullanici_id, request.form.get("kategori_id"), request.form.get("limit"), ay)
            flash("Hedef kaydedildi.", "basari")
        except ButceHatasi as hata:
            flash(str(hata), "hata")
        return redirect(url_for("butce", ay=ay))

    ay = request.args.get("ay") or bu_ay()
    return render_template(
        "butce.html",
        ay=ay,
        durumlar=hedef_durumlari(kullanici_id, ay),
        kategoriler=kategori_veri.kategorileri_listele(),
    )


@app.route("/butce/<int:hedef_id>/sil", methods=["POST"])
@giris_gerekli
def hedef_silme(hedef_id):
    try:
        hedef_kaldir(session["kullanici_id"], hedef_id)
        flash("Hedef silindi.", "basari")
    except ButceHatasi as hata:
        flash(str(hata), "hata")
    return redirect(url_for("butce"))



# ---------------- Döviz Kurları (Hafta 9) ----------------
@app.route("/doviz")
@giris_gerekli
def doviz():
    sonuc = guncel_kurlar()
    bakiye = bakiye_ozeti(session["kullanici_id"])["bakiye"]
    return render_template(
        "doviz.html",
        sonuc=sonuc,
        bakiye=bakiye,
        karsilik=tl_cevir(bakiye, sonuc["kurlar"]),
    )
# ---------------- Yapay Zekâ Asistanı (Hafta 10) ----------------
@app.route("/asistan", methods=["GET", "POST"])
@giris_gerekli
def asistan():
    oneri = None
    if request.method == "POST":
        oneri = kategori_oner(request.form.get("aciklama"))
        if oneri.get("hata"):
            flash(oneri["hata"], "hata")
            oneri = None
    return render_template(
        "asistan.html",
        oneri=oneri,
        icgoru=tasarruf_icgorusu(session["kullanici_id"]),
        ai_aktif=ai_aktif_mi(),
        bugun=date.today().isoformat(),
    )
# ---------------- Fiş Okuma (Hafta 11) ----------------
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024   # 5 MB'tan büyük yükleme reddedilir


@app.errorhandler(413)
def dosya_buyuk(hata):
    flash("Dosya cok buyuk (en fazla 4 MB).", "hata")
    return redirect(url_for("fisler"))


@app.route("/fis", methods=["GET", "POST"])
@giris_gerekli
def fisler():
    kullanici_id = session["kullanici_id"]
    if request.method == "POST":
        try:
            fis_id = fis_isle(kullanici_id, request.files.get("fis"))
            return redirect(url_for("fis_duzelt", fis_id=fis_id))
        except FisHatasi as hata:
            flash(str(hata), "hata")
            return redirect(url_for("fisler"))
    return render_template("fis.html", fisler=fis_veri.fisleri_listele(kullanici_id))


@app.route("/fis/<int:fis_id>", methods=["GET", "POST"])
@giris_gerekli
def fis_duzelt(fis_id):
    kullanici_id = session["kullanici_id"]
    try:
        fis = fis_bul(kullanici_id, fis_id)          # sahiplik kontrolü
    except FisHatasi as hata:
        flash(str(hata), "hata")
        return redirect(url_for("fisler"))

    if request.method == "POST":
        try:
            fis_onayla(kullanici_id, fis_id, request.form.get("kategori_id"),
                       request.form.get("tutar"), request.form.get("tarih"),
                       request.form.get("aciklama"))
            flash("Fis islem olarak eklendi.", "basari")
            return redirect(url_for("fisler"))
        except FisHatasi as hata:
            flash(str(hata), "hata")

    # Hafta 10 ile entegrasyon: mağaza adına göre kategori öner
    oneri = kategori_oner(fis["okunan_magaza"]) if fis["okunan_magaza"] else None
    return render_template(
        "fis_duzelt.html",
        fis=fis,
        oneri=oneri,
        kategoriler=kategori_veri.kategorileri_listele(),
        bugun=date.today().isoformat(),
    )
# ---------------- Harcama Trendi ve Rapor (Hafta 12) ----------------
@app.route("/rapor")
@giris_gerekli
def rapor():
    ay_sayisi = request.args.get("donem", 6, type=int)
    return render_template("rapor.html", r=trend_raporu(session["kullanici_id"], ay_sayisi))


@app.route("/rapor/csv")
@giris_gerekli
def rapor_indir():
    ay_sayisi = request.args.get("donem", 6, type=int)
    r = trend_raporu(session["kullanici_id"], ay_sayisi)
    return Response(
        rapor_csv(r),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=harcama_raporu_{r['ay_sayisi']}ay.csv"},
    )

if __name__ == "__main__":
    app.run(debug=True)