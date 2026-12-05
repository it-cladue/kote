# -*- coding: utf-8 -*-
"""2.5.3-J — Personelin bot menüsü sadeleşir (beş komut; /gyazo menüden ve kişisel kullanımdan çıkar) ve /yanit
etkileşimli olur: kişiye yöneltilmiş açık sorular düğme olarak listelenir, kişi hangisini yanıtlayacağını seçer;
gelen soru mesajında "Yanıtla" düğmesi vardır. Yanıt adımı yarım kalan kanıt akışını bozmaz. Telegram sahte
istemciyle taklit edilir; dış ağ yok."""
from __future__ import annotations

from app import bot_bildirim, db
from app.bot import KOMUT_MENUSU, YARDIM_METNI
from tests.test_bot import callback, feed, message, session
from tests.test_v240_bot import env, foto, giris, q, setup, tg_kayit, web_bot  # noqa: F401
from tests.test_web import web, login, csrf  # noqa: F401


def sor(c, kid, metin):
    r = c.post(f"/kayit/{kid}/yorum", data={"csrf": csrf(c), "yorum": metin, "alici": "tg"}).json
    assert r["ok"], r
    return r["yorum_id"]


def gonderilen(fake):
    return [p for m, p in fake.calls if m == "sendMessage"]


def metinler(fake):
    return [p.get("text", "") for p in gonderilen(fake)]


def liste_klavyesi(fake):
    """Son 'AÇIK SORULARINIZ' mesajının düğmeleri."""
    for p in reversed(gonderilen(fake)):
        if "AÇIK SORULARINIZ" in p.get("text", ""):
            return [b for row in p["reply_markup"]["inline_keyboard"] for b in row]
    return None


def hazir(c, a, sorular=("Üye ID doğru mu?",), chat="1"):
    """Telegram kaydı + paneldeki sorular + bot teslimi. Dönüş: (fake, bot, kid, [yorum_id...])."""
    login(c)
    kid = tg_kayit(a, chat)
    ids = [sor(c, kid, s) for s in sorular]
    fake, bot = web_bot(a)
    giris(bot)
    bot.process_bildirimler()
    return fake, bot, kid, ids


# ------------------------------------------------------------------ menü, /gyazo, /yardim
def test_menu_tam_bes_komut_kisa_aciklama(setup):
    ayar, fake, bot = setup
    assert [c["command"] for c in KOMUT_MENUSU] == ["start", "son", "yanit", "iptal", "yardim"]
    assert {c["command"]: c["description"] for c in KOMUT_MENUSU} == {
        "start": "Başla", "son": "Kayıtlarım", "yanit": "Soruları yanıtla", "iptal": "İptal", "yardim": "Yardım"}
    assert bot.komutlari_kaydet()
    calls = [p for m, p in fake.calls if m == "setMyCommands"]
    assert len(calls) == 1 and calls[0]["commands"] == KOMUT_MENUSU
    assert "gyazo" not in str(calls).lower()


def test_gyazo_komutu_tek_cumle_ve_kisisel_tercih_uygulanmaz(setup, monkeypatch):
    ayar, fake, bot = setup
    monkeypatch.setenv("GYAZO_TOKEN", "x")
    giris(bot)
    conn = db.baglan(ayar["DB"])
    with db.transaction(conn):
        bot_bildirim.gyazo_tercihi_yaz(conn, "1", True)  # eski sürümden kalan kişisel tercih
    conn.close()
    feed(bot, message(5, 5, "/gyazo"))
    yanit = metinler(fake)[-1]
    assert "sunucuda saklanır" in yanit and "kişiye özel değil" in yanit and "<b>açık</b>" not in yanit
    feed(bot, foto(10, 10))
    s = session(ayar, bot)
    assert s["save_mode"] == "local" and not s.get("conversion_job_key") and s["step"] == "project"


def test_yardim_yalin_bes_komut(setup):
    ayar, fake, bot = setup
    giris(bot)
    feed(bot, message(5, 5, "/yardim"))
    t = metinler(fake)[-1]
    assert t == YARDIM_METNI and "KISA REHBER" in t and "Yanıtla" in t
    for komut in ("/start", "/son", "/yanit", "/iptal", "/yardim"):
        assert komut in t
    assert "/gyazo" not in t and "/kimim" not in t and "1203" not in t and "metin" not in t
    assert len([x for x in t.split("\n") if x.strip()]) <= 11
    # Panel tarafı hiç kullanılmamış bot veritabanında da /yanit çalışır.
    feed(bot, message(6, 6, "/yanit"))
    assert metinler(fake)[-1] == "Size yöneltilmiş açık soru yok."
    feed(bot, message(7, 7, "/yanit abc"))
    assert metinler(fake)[-1] == "Size yöneltilmiş açık soru yok."


# ------------------------------------------------------------------ /yanit listesi
def test_yanit_acik_soru_yok(web, env):
    c, a = web
    login(c)
    tg_kayit(a, "1")
    fake, bot = web_bot(a)
    giris(bot)
    feed(bot, message(5, 5, "/yanit"))
    assert metinler(fake)[-1] == "Size yöneltilmiş açık soru yok."


def test_yanit_tek_soru_dugme_metni(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a)
    feed(bot, message(5, 5, "/yanit"))
    kb = liste_klavyesi(fake)
    assert kb == [{"text": f"#{kid} OF/HGST · Üye ID doğru mu? (testadmin)", "callback_data": f"yanit:{q1}"}]


def test_yanit_uc_soru_yeniden_eskiye_ve_en_cok_on(web, env):
    c, a = web
    fake, bot, kid, ids = hazir(c, a, ("Birinci soru", "İkinci soru", "Üçüncü soru çok uzun bir soru metni ki kısaltılsın"))
    feed(bot, message(5, 5, "/yanit"))
    kb = liste_klavyesi(fake)
    assert [b["callback_data"] for b in kb] == [f"yanit:{i}" for i in reversed(ids)]
    assert kb[0]["text"].startswith(f"#{kid} OF/HGST · Üçüncü soru") and "…" in kb[0]["text"]
    assert len(kb[0]["text"]) <= 64
    # 12 açık soru: en yeni 10 listelenir, toplam söylenir.
    for i in range(9):
        sor(c, kid, f"Ek soru {i}")
    bot.process_bildirimler()
    feed(bot, message(6, 6, "/yanit"))
    kb = liste_klavyesi(fake)
    assert len(kb) == 10 and kb[0]["text"].endswith("Ek soru 8 (testadmin)")
    assert "12" in [p for p in gonderilen(fake) if "AÇIK SORULARINIZ" in p.get("text", "")][-1]["text"]


def test_sec_yaz_kaydet_onay_ve_kalan_liste(web, env):
    c, a = web
    fake, bot, kid, (q1, q2) = hazir(c, a, ("Birinci soru", "İkinci soru"))
    feed(bot, message(5, 5, "/yanit"))
    feed(bot, callback(6, 0, f"yanit:{q1}"))
    s = session(a, bot)
    assert s["step"] == "yanit_yaz" and s["yanit_soru_id"] == q1
    istem = gonderilen(fake)[-1]
    assert f"#{kid}" in istem["text"] and "Birinci soru" in istem["text"] and "testadmin" in istem["text"]
    assert "OF" in istem["text"] and "HGST" in istem["text"] and "Yanıtınızı yazın" in istem["text"]
    assert [b["callback_data"] for row in istem["reply_markup"]["inline_keyboard"] for b in row] == ["yanit:vazgec"]
    feed(bot, message(7, 7, "Evet doğru."))
    yanitlar = q(a, "SELECT kullanici,metin,yanit_id,alici,tur FROM yorumlar WHERE tur='yanit'")
    assert yanitlar == [{"kullanici": "Telegram: U", "metin": "Evet doğru.", "yanit_id": q1, "alici": "testadmin", "tur": "yanit"}]
    # Panelde kayıt penceresinde görünür.
    assert any(y["metin"] == "Evet doğru." for y in c.get(f"/kayit/{kid}").json["yorumlar"])
    assert any("✅ Yanıtınız" in x and f"#{kid}" in x for x in metinler(fake))
    assert [b["callback_data"] for b in liste_klavyesi(fake)] == [f"yanit:{q2}"]
    assert session(a, bot) is None
    # Son soru da yanıtlanınca liste yeniden gösterilmez.
    n = len([x for x in metinler(fake) if "AÇIK SORULARINIZ" in x])
    feed(bot, callback(8, 0, f"yanit:{q2}"))
    feed(bot, message(9, 9, "Kod P1"))
    assert len([x for x in metinler(fake) if "AÇIK SORULARINIZ" in x]) == n
    assert "✅ Yanıtınız" in metinler(fake)[-1]
    feed(bot, message(10, 10, "/yanit"))
    assert metinler(fake)[-1] == "Size yöneltilmiş açık soru yok."


def test_vazgec_ve_iptal_yanit_kaydetmez(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a)
    feed(bot, callback(5, 0, f"yanit:{q1}"))
    s = session(a, bot)
    feed(bot, callback(6, s.get("ui_message_id") or 0, "yanit:vazgec"))
    assert session(a, bot) is None and "açık" in metinler(fake)[-1]
    feed(bot, callback(7, 0, f"yanit:{q1}"))
    assert session(a, bot)["step"] == "yanit_yaz"
    feed(bot, message(8, 8, "/iptal"))
    assert session(a, bot) is None
    assert q(a, "SELECT COUNT(*) n FROM yorumlar WHERE tur='yanit'")[0]["n"] == 0


def test_gorsel_akisi_ortasinda_yanit_sonra_akisa_donus(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a)
    feed(bot, foto(10, 10))
    s = session(a, bot)
    assert s["step"] == "project"
    feed(bot, callback(11, s["ui_message_id"], "p:OF"))
    s = session(a, bot)
    assert s["step"] == "category"
    pending = s["pending_path"]
    feed(bot, message(12, 12, "/yanit"))
    feed(bot, callback(13, 0, f"yanit:{q1}"))
    s = session(a, bot)
    assert s["step"] == "yanit_yaz" and s["yanit_onceki_adim"] == "category" and s["project"] == "OF"
    # Yanıt adımında gelen görsel yeni akış başlatmaz; yarım kanıt korunur.
    feed(bot, foto(14, 14, "f2", "u2"))
    s = session(a, bot)
    assert s["step"] == "yanit_yaz" and s["pending_path"] == pending
    # /iptal yalnız yanıt adımını kapatır; kanıt akışı kaldığı adımdadır.
    feed(bot, message(15, 15, "/iptal"))
    s = session(a, bot)
    assert s["step"] == "category" and s["pending_path"] == pending and "yanit_soru_id" not in s
    feed(bot, callback(16, 0, f"yanit:{q1}"))
    feed(bot, message(17, 17, "Yanıtım"))
    s = session(a, bot)
    assert s["step"] == "category" and s["project"] == "OF" and "yanit_soru_id" not in s and "yanit_onceki_adim" not in s
    assert q(a, "SELECT COUNT(*) n FROM yorumlar WHERE tur='yanit'")[0]["n"] == 1
    # Akış kaldığı yerden sürer ve kayıt tamamlanır.
    feed(bot, callback(18, s["ui_message_id"], "k:hgst"))
    feed(bot, message(19, 19, "P-1"))
    feed(bot, message(20, 20, "ÜYE-9"))
    s = session(a, bot)
    assert s["step"] == "summary"
    feed(bot, callback(21, s["ui_message_id"], "confirm"))
    assert q(a, "SELECT COUNT(*) n FROM kayitlar WHERE uye_id='ÜYE-9'")[0]["n"] == 1


def test_yanitlanmis_silinmis_ve_baskasinin_sorusu_reddedilir(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a)
    baska = tg_kayit(a, "2")
    q_baska = sor(c, baska, "Başkasına soru")
    bot.process_bildirimler()
    feed(bot, message(5, 5, "/yanit"))
    assert [b["callback_data"] for b in liste_klavyesi(fake)] == [f"yanit:{q1}"]
    feed(bot, callback(6, 0, f"yanit:{q_baska}"))
    assert "size yöneltilmemiş" in metinler(fake)[-1] and session(a, bot) is None
    # Seçtikten sonra aynı soru Reply ile yanıtlanırsa yanıt adımı da kapanır (sonraki metin boşa gitmez).
    feed(bot, callback(7, 0, f"yanit:{q1}"))
    soru_msg = q(a, "SELECT message_id FROM bot_giden WHERE yorum_id=?", q1)[0]["message_id"]
    upd = message(8, 8, "Reply ile yanıt")
    upd["message"]["reply_to_message"] = {"message_id": soru_msg}
    feed(bot, upd)
    assert [r["metin"] for r in q(a, "SELECT metin FROM yorumlar WHERE tur='yanit'")] == ["Reply ile yanıt"]
    assert session(a, bot) is None
    feed(bot, message(9, 9, "/yanit"))
    assert metinler(fake)[-1] == "Size yöneltilmiş açık soru yok."
    feed(bot, callback(10, 0, f"yanit:{q1}"))
    assert "zaten yanıtlanmış" in "\n".join(metinler(fake)[-2:]) and session(a, bot) is None
    # Silinen kaydın sorusu da kapanır.
    q2 = sor(c, kid, "Yeni soru")
    bot.process_bildirimler()
    conn = db.baglan(a["DB"])
    with db.transaction(conn):
        conn.execute("UPDATE kayitlar SET silindi=1 WHERE id=?", (kid,))
    conn.close()
    feed(bot, message(11, 11, "/yanit"))
    assert metinler(fake)[-1] == "Size yöneltilmiş açık soru yok."
    feed(bot, callback(12, 0, f"yanit:{q2}"))
    assert session(a, bot) is None


def test_gelen_soruda_yanitla_dugmesi(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a)
    giden = q(a, "SELECT metin FROM bot_giden WHERE tur='soru'")[0]
    assert "/yanit" not in giden["metin"] and "Yanıtla düğmesine basın ya da bu mesaja Reply verin" in giden["metin"]
    soru_mesaji = [p for p in gonderilen(fake) if "takım liderinin sorusu" in p.get("text", "")][-1]
    assert soru_mesaji["reply_markup"]["inline_keyboard"] == [[{"text": "Yanıtla", "callback_data": f"yanit:{q1}"}]]
    feed(bot, callback(5, 0, f"yanit:{q1}"))
    assert session(a, bot)["step"] == "yanit_yaz"
    feed(bot, message(6, 6, "Düğmeyle yanıt"))
    assert q(a, "SELECT metin,yanit_id FROM yorumlar WHERE tur='yanit'") == [{"metin": "Düğmeyle yanıt", "yanit_id": q1}]


def test_uyumluluk_yanit_komutu_ve_reply(web, env):
    c, a = web
    fake, bot, kid, (q1, q2) = hazir(c, a, ("Soru A", "Soru B"))
    soru_msg = q(a, "SELECT message_id FROM bot_giden WHERE yorum_id=?", q1)[0]["message_id"]
    upd = message(5, 5, "Reply yanıtı")
    upd["message"]["reply_to_message"] = {"message_id": soru_msg}
    feed(bot, upd)
    feed(bot, message(6, 6, f"/yanit {kid} Komut yanıtı"))
    assert q(a, "SELECT metin,yanit_id FROM yorumlar WHERE tur='yanit' ORDER BY id") == [
        {"metin": "Reply yanıtı", "yanit_id": q1}, {"metin": "Komut yanıtı", "yanit_id": q2}]
    feed(bot, message(7, 7, "/yanıt"))
    assert metinler(fake)[-1] == "Size yöneltilmiş açık soru yok."


# ------------------------------------------------------------------ 2.5.3-J düzeltmeleri (inceleme bulguları)
def oturum_yaz(a, bot, degisiklik, user=1):
    """Testte oturumu doğrudan değiştirir (ör. yanıt isteminin zamanını geriye almak için)."""
    import json
    s = session(a, bot, user)
    s.update(degisiklik)
    conn = db.baglan(a["DB"])
    with db.transaction(conn):
        conn.execute("UPDATE tg_oturumlar SET veri=? WHERE bot_id=? AND user_id=?",
                     (json.dumps(s, ensure_ascii=False), bot.bot_id, str(user)))
    conn.close()


def yanit_metinleri(a):
    return [r["metin"] for r in q(a, "SELECT metin FROM yorumlar WHERE tur='yanit' ORDER BY id")]


def son_dugmeler(fake):
    p = gonderilen(fake)[-1]
    return [b["callback_data"] for row in (p.get("reply_markup") or {}).get("inline_keyboard", []) for b in row]


def kategori_adimina(bot, a):
    feed(bot, foto(10, 10))
    feed(bot, callback(11, session(a, bot)["ui_message_id"], "p:OF"))
    s = session(a, bot)
    assert s["step"] == "category"
    return s


def test_reply_ile_ayni_soru_yanitlaninca_adim_kapanir_sonraki_metin_normal(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a)
    feed(bot, callback(5, 0, f"yanit:{q1}"))
    soru_msg = q(a, "SELECT message_id FROM bot_giden WHERE yorum_id=?", q1)[0]["message_id"]
    upd = message(6, 6, "Reply yanıtı")
    upd["message"]["reply_to_message"] = {"message_id": soru_msg}
    feed(bot, upd)
    assert session(a, bot) is None
    feed(bot, message(7, 7, "LEAD-555"))
    s = session(a, bot)
    assert s["step"] == "lead_confirm" and s["lead_id"] == "LEAD-555"
    assert yanit_metinleri(a) == ["Reply yanıtı"]
    assert not any("zaten yanıtlanmış" in x for x in metinler(fake))


def test_komutla_ayni_soru_yanitlaninca_akisa_donulur(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a)
    kategori_adimina(bot, a)
    feed(bot, callback(12, 0, f"yanit:{q1}"))
    feed(bot, message(13, 13, f"/yanit {kid} komutla"))
    s = session(a, bot)
    assert s["step"] == "category" and "yanit_soru_id" not in s and "yanit_onceki_adim" not in s
    assert yanit_metinleri(a) == ["komutla"]


def test_iki_mesajli_yanit_ikinci_parca_eklenir(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a)
    feed(bot, callback(5, 0, f"yanit:{q1}"))
    feed(bot, message(6, 6, "Tamam yeniden çektim"))
    assert any("soru mesajına Reply" in x for x in metinler(fake))
    feed(bot, message(7, 7, "ve gönderdim"))
    s = session(a, bot)
    assert s["step"] == "yanit_onay" and s["yanit_soru_id"] == q1
    assert f"#{kid}" in metinler(fake)[-1] and "ekleyeyim mi" in metinler(fake)[-1]
    assert son_dugmeler(fake) == ["yanit:ekle", "yanit:hayir"]
    feed(bot, callback(8, 0, "yanit:ekle"))
    assert yanit_metinleri(a) == ["Tamam yeniden çektim", "ve gönderdim"]
    assert session(a, bot) is None
    # Lead ID'ye benzeyen metin soru sormadan yeni kayıt başlatır.
    feed(bot, message(9, 9, "L12345678"))
    assert session(a, bot)["step"] == "lead_confirm"


def test_iki_mesajli_yanit_hayir_derse_metin_normal_islenir(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a)
    feed(bot, callback(5, 0, f"yanit:{q1}"))
    feed(bot, message(6, 6, "Tamam yeniden çektim"))
    feed(bot, message(7, 7, "yeni müşteri kaydı"))
    feed(bot, callback(8, 0, "yanit:hayir"))
    s = session(a, bot)
    assert s["step"] == "lead_confirm" and s["lead_id"] == "yeni müşteri kaydı"
    assert yanit_metinleri(a) == ["Tamam yeniden çektim"]


def test_akis_ortasinda_iki_mesajli_yanit_yarim_ekrani_acmaz(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a)
    s0 = kategori_adimina(bot, a)
    feed(bot, callback(12, 0, f"yanit:{q1}"))
    feed(bot, message(13, 13, "Evet doğru"))
    feed(bot, message(14, 14, "üye 00099"))
    s = session(a, bot)
    assert s["step"] == "yanit_onay" and s["yanit_onceki_adim"] == "category"
    assert not any("Yarım kalan kanıt" in x for x in metinler(fake))
    feed(bot, callback(15, 0, "yanit:ekle"))
    s = session(a, bot)
    assert s["step"] == "category" and s["pending_path"] == s0["pending_path"] and "yanit_soru_id" not in s
    assert yanit_metinleri(a) == ["Evet doğru", "üye 00099"]


def test_ek_penceresi_gecince_metin_normal_islenir(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a)
    feed(bot, callback(5, 0, f"yanit:{q1}"))
    feed(bot, message(6, 6, "Tamam"))
    conn = db.baglan(a["DB"])
    with db.transaction(conn):
        conn.execute("UPDATE yorumlar SET zaman='2020-01-01 10:00:00' WHERE tur='yanit'")
    conn.close()
    feed(bot, message(7, 7, "yeni müşteri kaydı"))
    assert session(a, bot)["step"] == "lead_confirm"


def test_yanitla_sonra_gorsel_kayit_baslatir(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a)
    feed(bot, callback(5, 0, f"yanit:{q1}"))
    feed(bot, foto(10, 10))
    s = session(a, bot)
    assert s["step"] == "project" and s.get("pending_path") and "yanit_soru_id" not in s
    assert (bot.media_root / s["pending_path"]).is_file()
    assert yanit_metinleri(a) == []


def test_bayat_istemde_metin_sessizce_yanit_olmaz(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a)
    feed(bot, callback(5, 0, f"yanit:{q1}"))
    oturum_yaz(a, bot, {"yanit_zaman": 1})
    feed(bot, message(6, 6, "L12345678"))
    assert yanit_metinleri(a) == []
    s = session(a, bot)
    assert s["step"] == "yanit_onay" and "göndereyim mi" in metinler(fake)[-1]
    assert son_dugmeler(fake) == ["yanit:ekle", "yanit:hayir"]
    feed(bot, callback(7, 0, "yanit:hayir"))
    s = session(a, bot)
    assert s["step"] == "lead_confirm" and s["lead_id"] == "L12345678"
    assert yanit_metinleri(a) == []
    # Bayat istemde "Gönder" seçilirse yanıt kaydedilir.
    feed(bot, message(8, 8, "/iptal"))
    feed(bot, callback(9, 0, f"yanit:{q1}"))
    oturum_yaz(a, bot, {"yanit_zaman": 1})
    feed(bot, message(10, 10, "Geç kalan yanıt"))
    feed(bot, callback(11, 0, "yanit:ekle"))
    assert yanit_metinleri(a) == ["Geç kalan yanıt"] and session(a, bot) is None


def test_bayat_istemde_akis_varken_gorsel_yeni_akis_baslatir(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a)
    kategori_adimina(bot, a)
    feed(bot, callback(12, 0, f"yanit:{q1}"))
    oturum_yaz(a, bot, {"yanit_zaman": 1})
    feed(bot, foto(13, 13, "f2", "u2"))
    s = session(a, bot)
    assert s["step"] == "project" and "yanit_soru_id" not in s and (bot.media_root / s["pending_path"]).is_file()


def test_yanit_adiminda_bilinmeyen_komut_istemi_yeniler(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a)
    feed(bot, callback(5, 0, f"yanit:{q1}"))
    feed(bot, message(6, 6, "/2 tane var"))
    assert session(a, bot)["step"] == "yanit_yaz"
    son = metinler(fake)[-1]
    assert "Başlamak için" not in son and "Yanıtınızı yazın" in son and "metin olarak" in son


def test_soru_dugmesi_kisa_ozet_one_cikar_ve_istemde_uye_etiketi(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a, ("Fotoğraf bulanık, yeniden çekip gönderir misiniz lütfen?",))
    conn = db.baglan(a["DB"])
    with db.transaction(conn):
        conn.execute("UPDATE panel_kullanicilari SET ad='Ayşe Yılmaz' WHERE kullanici_adi='testadmin'")
    conn.close()
    feed(bot, message(5, 5, "/yanit"))
    t = liste_klavyesi(fake)[0]["text"]
    assert t.startswith(f"#{kid} OF/HGST · Fotoğraf bulanık, yeniden") and t.endswith("(Ayşe)") and "Yılmaz" not in t
    assert len(t) <= 52
    feed(bot, callback(6, 0, f"yanit:{q1}"))
    istem = metinler(fake)[-1]
    uye = q(a, "SELECT uye_id,ana_uye_id,lead_id FROM kayitlar WHERE id=?", kid)[0]
    etiket = "Üye" if uye["uye_id"] else ("Ana üye" if uye["ana_uye_id"] else "Lead")
    assert f"{etiket}: " in istem and "Soran: Ayşe Yılmaz" in istem


def test_liderin_yeni_sorusu_eskisini_listeden_kaldirir(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a)
    r = c.post(f"/kayit/{kid}/yorum", data={"csrf": csrf(c), "yorum": "Ek soru", "alici": "tg", "yanit_id": q1}).json
    assert r["ok"], r
    bot.process_bildirimler()
    feed(bot, message(5, 5, "/yanit"))
    assert [b["callback_data"] for b in liste_klavyesi(fake)] == [f"yanit:{r['yorum_id']}"]


def test_teslim_edilmemis_soru_listelenmez(web, env):
    c, a = web
    fake, bot, kid, (q1,) = hazir(c, a)
    q2 = sor(c, kid, "Kuyrukta bekleyen soru")  # process_bildirimler çağrılmadı: henüz teslim edilmedi
    feed(bot, message(5, 5, "/yanit"))
    assert [b["callback_data"] for b in liste_klavyesi(fake)] == [f"yanit:{q1}"]
    feed(bot, callback(6, 0, f"yanit:{q2}"))
    assert session(a, bot) is None


def test_komutla_yanit_acik_adimdaki_eski_soruya_gider(web, env):
    """Aynı kayıtta iki açık soru: eskisi seçiliyken yazılan '/yanit <no> metin' seçili soruya kaydedilir, adım kapanır."""
    c, a = web
    fake, bot, kid, (eski, yeni) = hazir(c, a, sorular=("Eski soru?", "Yeni soru?"))
    feed(bot, callback(5, 0, f"yanit:{eski}"))
    assert session(a, bot)["step"] == "yanit_yaz"
    feed(bot, message(6, 6, f"/yanit {kid} eskiye cevap"))
    assert session(a, bot) is None
    satir = q(a, "SELECT yanit_id, metin FROM yorumlar WHERE tur='yanit'")
    assert [(r["yanit_id"], r["metin"]) for r in satir] == [(eski, "eskiye cevap")]
    # Yeni soru hâlâ açık: liste onu gösterir.
    assert [b["callback_data"] for b in liste_klavyesi(fake)] == [f"yanit:{yeni}"]


import pytest  # noqa: E402  (2.6.0-Q)


@pytest.fixture(autouse=True)
def _v260_serbest_mod(monkeypatch):
    """2.6.0-Q: bu dosya 2.5.7 Telegram akışını (karşılama metinleri, BOT_GYAZO_SOR saklama sorusu) sınar; o davranış
    TELEGRAM_KANIT_MODU=serbest ile birebir korunur. Gyazo öncelikli mod tests/test_v260_q_gyazo_oncelik.py'de."""
    monkeypatch.setenv("TELEGRAM_KANIT_MODU", "serbest")
