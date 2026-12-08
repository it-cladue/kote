"""Telegram ekleyen profili için yalnızca-okunur, proje kapsamlı kanıt sorguları.

Bu modül Flask bağlamına bağlı değildir: endpoint, kendi yetki denetiminden sonra
``get_profile`` çağırır.  ``allowed_projects`` her sorguda kullanılır; süper
admin bayrağı yalnızca sıfır kayıtlı bir Telegram kullanıcısının meta verisinin
okunmasına izin verir, proje kapsamını genişletmez.
"""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from . import db, kategori_baslik

_PAGE_SIZE = 50
_STRICT_TG_ID = re.compile(r"[0-9]+\Z")
_CONFIDENT_SOURCES = ("kesin", "telegram")
_VALID_STATES = {"hepsi", "onayli", "bekleyen", "reddedilen", "silinen"}  # 2.6.3: reddedilen


def _tg_id(value: Any) -> str:
    """Yalnızca ondalık Telegram kimliklerini kabul eder; boşluk düzeltmez."""
    identifier = str(value)
    if not _STRICT_TG_ID.fullmatch(identifier):
        raise ValueError("Geçersiz Telegram kullanıcı kimliği.")
    return identifier


def _allowed_projects(projects: Sequence[Any] | None) -> list[str]:
    """Sorguda kullanılacak izinli proje adlarını sabit sırayla tekilleştirir."""
    result: list[str] = []
    for project in projects or ():
        if not isinstance(project, str) or not project or project in result:
            continue
        result.append(project)
    return result


def _filter_value(filters: Mapping[str, Any] | None, *names: str, default: Any = "") -> Any:
    if not filters:
        return default
    for name in names:
        try:
            value = filters.get(name, None)
        except AttributeError:
            return default
        if value is not None:
            if isinstance(value, (list, tuple)):
                return value[0] if value else default
            return value
    return default


def _normalise_filters(
    filters: Mapping[str, Any] | None,
    allowed: list[str],
    expected_project: str | None,
) -> dict[str, Any]:
    """İstemci girdisini güvenli filtre durumuna dönüştürür.

    Açık kapsam dışı istek başka projedeki sonuçlara sessizce dönmez.
    Proje hiç seçilmemişse yalnız izinli kapsamın tamamı kullanılır.
    """
    project = _filter_value(filters, "project", "proje")
    if project and (not isinstance(project, str) or project not in allowed):
        raise PermissionError("Proje kapsamı dışında.")
    project = project or ""

    category = _filter_value(filters, "kategori")
    category = category.strip()[:100] if isinstance(category, str) else ""

    state = _filter_value(filters, "kt", "durum", default="hepsi")
    state = state if state in _VALID_STATES else "hepsi"

    outside = "1" if _filter_value(filters, "outside", default="0") == "1" and expected_project else "0"
    if project and project == expected_project and outside == "1":
        outside = "0"

    raw_page = _filter_value(filters, "page", "s", default="1")
    try:
        page = int(raw_page)
    except (TypeError, ValueError):
        raise ValueError("Geçersiz sayfa.") from None
    if page < 1:
        raise ValueError("Geçersiz sayfa.")
    page = min(page, 1000000)  # 2.5.2: devasa sayfa numarası OFFSET taşması (500) yapmasın; öbür sayfalarla aynı üst sınır

    # 2.3.1: tarih aralığı (Kayıtlar gelişmiş filtresiyle aynı biçim); ters aralık düzeltilir ve uyarıyla bildirilir.
    dates: dict[str, str] = {}
    for name in ("tarih1", "tarih2"):
        value = _filter_value(filters, name)
        value = value.strip()[:10] if isinstance(value, str) else ""
        if value:
            try:
                datetime.strptime(value, "%Y-%m-%d")
            except ValueError:
                raise ValueError("Tarih biçimi geçersiz; takvimden seçin (YYYY-AA-GG).") from None
        dates[name] = value
    warning = ""
    if dates["tarih1"] and dates["tarih2"] and dates["tarih1"] > dates["tarih2"]:
        dates["tarih1"], dates["tarih2"] = dates["tarih2"], dates["tarih1"]
        warning = "Başlangıç tarihi bitişten sonraydı; tarihler yer değiştirildi (%s → %s)." % (dates["tarih1"], dates["tarih2"])

    return {"project": project, "kategori": category, "kt": state, "outside": outside, "page": page,
            "tarih1": dates["tarih1"], "tarih2": dates["tarih2"], "uyari": warning}


def _date_where(current: Mapping[str, Any]) -> tuple[list[str], list[Any]]:
    """Kayıt tarihi (``tarih``) aralığı; Kayıtlar sayfasıyla aynı sınırlar (gün başı / gün sonu)."""
    parts: list[str] = []
    params: list[Any] = []
    if current.get("tarih1"):
        parts.append("tarih >= ?"); params.append(current["tarih1"] + " 00:00:00")
    if current.get("tarih2"):
        parts.append("tarih <= ?"); params.append(current["tarih2"] + " 23:59:59")
    return parts, params


TIP_SUTUNLARI = (("sessiz", "Sessiz"), ("telesekreter", "Telesekreter"), ("diger", "Diğer / boş"))


def _tip_kodu(value: Any) -> str:
    text = str(value or "").strip().casefold()
    if text.startswith("sessiz"):
        return "sessiz"
    if text.startswith("tele"):
        return "telesekreter"
    return "diger"


def _bos_sayac() -> dict[str, int]:
    return {"sessiz": 0, "telesekreter": 0, "diger": 0, "toplam": 0}


def _baslik(harita: Any, kategori: Any, kategori_code: Any = None) -> str:
    """2.6.0-S3 (S3-02): kaydın panel başlığı (Kayıtlar ve Rapor'la aynı: katalog adı, 'Manuel kayıt' ya da boş için '').
    Harita yoksa (katalog okunamadı) eskisi gibi kırpılmış ham yazım."""
    if harita is None:
        return str(kategori or "").strip()
    baslik = harita.baslik(kategori, kategori_code)
    return "" if baslik == kategori_baslik.BOS else baslik


def _capraz_tablo(conn: Any, where: str, params: list[Any], harita: Any = None) -> dict[str, Any]:
    """Kategori × tip çapraz tablosu: satır kategori, sütun tip, satır/sütun toplamları; proje birden fazlaysa proje alt toplamları.
    2.6.0-S3: satırlar ham yazıma göre değil başlığa göre gruplanır ('DDS', 'dds', ' DDS ' tek satır; katalogda olmayan
    yazımlar 'Manuel kayıt')."""
    rows = conn.execute(
        f"""SELECT COALESCE(NULLIF(TRIM(kategori), ''), '') AS kategori, COALESCE(kategori_code, '') AS kod,
                   COALESCE(tip, '') AS tip, proje, COUNT(*) AS adet
              FROM kayitlar WHERE {where} GROUP BY 1, 2, 3, 4""",
        tuple(params),
    ).fetchall()
    categories: dict[str, dict[str, int]] = {}
    projects: dict[str, dict[str, int]] = {}
    total = _bos_sayac()
    for row in rows:
        code = _tip_kodu(row["tip"]); count = int(row["adet"] or 0)
        baslik = _baslik(harita, row["kategori"], row["kod"])
        for bucket in (categories.setdefault(baslik, _bos_sayac()), projects.setdefault(row["proje"], _bos_sayac()), total):
            bucket[code] += count; bucket["toplam"] += count
    satirlar = [dict(kategori=name or "— (kategori yok)", **values) for name, values in categories.items()]
    satirlar.sort(key=lambda item: (-item["toplam"], item["kategori"].casefold()))
    proje_satirlari = [dict(proje=name, **values) for name, values in sorted(projects.items(), key=lambda item: (-item[1]["toplam"], item[0]))]
    return {"satirlar": satirlar, "toplam": total, "projeler": proje_satirlari if len(proje_satirlari) > 1 else [],
            "sutunlar": [dict(kod=code, etiket=label) for code, label in TIP_SUTUNLARI]}


def _scope_where(identifier: str, allowed: list[str], onayli_zorunlu: list[str] | None = None,
                 ek_kosul: Any = None) -> tuple[str, list[Any]]:
    """Tüm profile sorgularında zorunlu olan ekleyen + proje kapsamı.

    2.3.1 ``onayli_zorunlu``: bu projelerde yalnız onaylı, silinmemiş kayıtlar kapsama girer (ONAYSIZ_GORUNUM=gizle,
    kullanıcının kt yetkisi olmayan projeler)."""
    if not allowed:
        return "1=0", []
    where = "ekleyen_id=? AND proje IN ({})".format(",".join("?" for _ in allowed))
    params: list[Any] = [identifier, *allowed]
    gizli = [p for p in (onayli_zorunlu or ()) if p in allowed]
    if gizli:
        where += " AND (proje NOT IN ({}) OR (kt=1 AND silindi=0))".format(",".join("?" for _ in gizli))
        params.extend(gizli)
    if ek_kosul and ek_kosul[0]:  # 2.5.6 (M): panelin kategori kapsamı koşulu
        where += " AND " + ek_kosul[0]
        params.extend(ek_kosul[1])
    return where, params


def _has_eligible_evidence(conn: Any, scope: str, scope_params: list[Any]) -> bool:
    return conn.execute(
        f"SELECT 1 FROM kayitlar WHERE {scope} LIMIT 1", tuple(scope_params)
    ).fetchone() is not None


def _user_metadata(conn: Any, identifier: str) -> dict[str, str | None]:
    """Ana proje sütunu henüz eklenmemiş eski veritabanlarıyla da okunur."""
    columns = {row[1] for row in conn.execute("PRAGMA table_info(tg_kullanicilar)")}
    has_expected = "ana_proje" in columns
    select = "id, username, first_name" + (", ana_proje" if has_expected else "")
    row = conn.execute(f"SELECT {select} FROM tg_kullanicilar WHERE id=?", (identifier,)).fetchone()
    if not row:
        return {"id": identifier, "username": "", "first_name": "", "ana_proje": None, "kayitli": False}
    return {
        "id": str(row["id"]),
        "username": row["username"] or "",
        "first_name": row["first_name"] or "",
        "ana_proje": (row["ana_proje"] if has_expected else None),
        "kayitli": True,  # 2.6.0-S3 (S3-03): tg_kullanicilar satırı var; Kişi ayarları açılabilir
    }


def _computed_expected(conn: Any, scope: str, scope_params: list[Any]) -> str | None:
    """Yalnız güvenilir Telegram atfından proje göstergesi hesaplar.

    Tahmini veya kimliği olmayan eski satırlar, sayfalansa bile bu karara etki
    etmez.  Eşitlikte proje adı ile kararlı bir sonuç seçilir.
    """
    row = conn.execute(
        f"""
        SELECT proje, COUNT(*) AS adet
          FROM kayitlar
         WHERE {scope}
           AND (ekleyen_guven IN (?, ?) OR kaynak=?)
         GROUP BY proje
         ORDER BY adet DESC, proje COLLATE UNICODE_NOCASE ASC
         LIMIT 1
        """,
        (*scope_params, *_CONFIDENT_SOURCES, "telegram"),
    ).fetchone()
    return row["proje"] if row else None


def _count_value(row: Any, key: str) -> int:
    return int(row[key] or 0)


def _safe_rows(conn: Any, where: str, params: list[Any], page: int, harita: Any = None) -> tuple[list[dict[str, Any]], int]:
    total = int(conn.execute(f"SELECT COUNT(*) FROM kayitlar WHERE {where}", tuple(params)).fetchone()[0])
    offset = (page - 1) * _PAGE_SIZE
    rows = conn.execute(
        f"""
        SELECT id, proje, kategori, kategori_code, tarih, personel, uye_id, kt, silindi, red,
               ekleyen_id, ekleyen_ad, ekleyen_guven, kaynak, surum
          FROM kayitlar
         WHERE {where}
         ORDER BY COALESCE(tarih, '') DESC, id DESC
         LIMIT ? OFFSET ?
        """,
        (*params, _PAGE_SIZE, offset),
    ).fetchall()
    result: list[dict[str, Any]] = []
    for source_row in rows:
        row = dict(source_row)
        # 2.6.0-S3 (S3-02): satırda başlık; ham yazım başlıktan farklıysa ikinci bilgi olarak.
        row["kategori_basligi"] = _baslik(harita, row.get("kategori"), row.get("kategori_code"))
        ham = str(row.get("kategori") or "").strip()
        row["kategori_ham"] = ham if ham and ham != row["kategori_basligi"] else ""
        confidence = row.get("ekleyen_guven")
        # Eski/tahmini eşleşmeler görünür kalır; kesin kullanıcı göstergesi
        # hesaplanırken sessizce kullanılmış gibi gösterilmez.
        row["estimated"] = confidence not in _CONFIDENT_SOURCES
        row["confidence_label"] = {
            "kesin": "Kesin eşleştirme",
            "telegram": "Telegram kaydı",
            "tahmini": "Tahmini geçmiş eşleştirme",
        }.get(confidence, "Geçmiş / belirsiz eşleştirme")
        result.append(row)
    return result, total


def _katalog_haritasi(conn: Any) -> Any:
    """Katalog başlık haritası; katalog tabloları okunamazsa None (eski davranış: ham yazım)."""
    try:
        from . import katalog
        return kategori_baslik.Harita(katalog.list_categories(conn, active_only=False))
    except Exception:
        return None


def _kategori_secenekleri(conn: Any, scope: str, scope_params: list[Any], harita: Any, secili: str) -> list[dict[str, Any]]:
    """2.6.0-S3 (S3-02): profil kategori süzgecinin seçenekleri — bu kişinin kapsam içi kayıtlarında geçen başlıklar (katalog
    adları alfabetik, sonra 'Manuel kayıt' ve '(boş)'). Seçili değer listede yoksa (eski bağlantıdaki ham yazım) o da eklenir."""
    adlar: set[str] = set()
    manuel = bos = False
    for row in conn.execute(
        f"SELECT DISTINCT TRIM(COALESCE(kategori, '')) AS k, COALESCE(kategori_code, '') AS c FROM kayitlar WHERE {scope}",
        tuple(scope_params),
    ):
        baslik = harita.baslik(row["k"], row["c"]) if harita is not None else (str(row["k"] or "").strip() or kategori_baslik.BOS)
        if baslik == kategori_baslik.BOS:
            bos = True
        elif baslik == kategori_baslik.MANUEL and harita is not None:
            manuel = True
        else:
            adlar.add(baslik)
    out = [{"deger": ad, "ad": ad} for ad in sorted(adlar, key=str.casefold)]
    if manuel:
        out.append({"deger": kategori_baslik.MANUEL_DEGER, "ad": kategori_baslik.MANUEL})
    if bos:
        out.append({"deger": kategori_baslik.BOS_DEGER, "ad": kategori_baslik.BOS})
    if secili and not any(s["deger"] == secili for s in out):
        out.append({"deger": secili, "ad": kategori_baslik.deger_adi(secili)})
    return out


def get_profile(
    conn: Any,
    tg_id: Any,
    allowed_projects: Sequence[Any] | None,
    filters: Mapping[str, Any] | None,
    superadmin: bool = False,
    onayli_zorunlu: Sequence[str] | None = None,
    ek_kosul: Any = None,
    harita: Any = None,
) -> dict[str, Any]:
    """Bir Telegram ekleyenin, yalnızca izinli projelerdeki kanıt profilini döndürür.

    Dönüş sözleşmesi endpoint için kasıtlı olarak yalnızca okuma verisi içerir.
    ``PermissionError`` alan çağrı, normal bir panel kullanıcısı için kapsamda
    hiç kayıt bulunmadığında 403 üretmelidir.  Bu denetim **kullanıcı meta
    verisi sorgulanmadan önce** yapıldığı için profil varlığı sızdırılmaz.
    """
    identifier = _tg_id(tg_id)
    allowed = _allowed_projects(allowed_projects)
    scope, scope_params = _scope_where(identifier, allowed, _allowed_projects(onayli_zorunlu), ek_kosul)

    if not superadmin and not _has_eligible_evidence(conn, scope, scope_params):
        raise PermissionError("Bu kullanıcı için erişilebilir kanıt yok.")

    metadata = _user_metadata(conn, identifier)
    assigned = metadata.pop("ana_proje", None)
    kayitli = bool(metadata.pop("kayitli", False))
    # Atanmış fakat bu panel oturumunun kapsamı dışında kalan bir proje adı
    # asla dönüşe konmaz. Güvenilir, kapsam içi kanıt varsa onun göstergesi
    # kullanılabilir; yoksa gösterge belirsizdir.
    if assigned in allowed:
        expected_project: str | None = assigned
        expected_source = "atanan"
    else:
        expected_project = _computed_expected(conn, scope, scope_params)
        expected_source = "hesaplanan" if expected_project else "belirsiz"

    current_filters = _normalise_filters(filters, allowed, expected_project)
    if harita is None:
        harita = _katalog_haritasi(conn)
    if harita is not None:
        # 2.6.0-S3 (S3-02): süzgeç değeri Kayıtlar'daki gibi kararlı değere çevrilir (katalog adı, '__manuel__', '__bos__' ya da
        # eski bağlantıdaki ham yazım).
        current_filters["kategori"] = kategori_baslik.kanonik(current_filters["kategori"], harita)
    # Tarih aralığı sayaçları, proje listesini, satırları ve çapraz tabloyu daraltır; beklenen proje ve erişim denetimi tüm geçmişe bakar.
    date_parts, date_params = _date_where(current_filters)
    ranged = " AND ".join([scope, *date_parts])
    ranged_params = [*scope_params, *date_params]

    count_row = conn.execute(
        f"""
        SELECT COUNT(*) AS total,
               SUM(CASE WHEN {db.BEKLEYEN_SQL} THEN 1 ELSE 0 END) AS pending,
               SUM(CASE WHEN kt=1 AND silindi=0 THEN 1 ELSE 0 END) AS approved,
               SUM(CASE WHEN silindi=1 THEN 1 ELSE 0 END) AS deleted,
               SUM(CASE WHEN red=1 AND silindi=0 THEN 1 ELSE 0 END) AS rejected,
               SUM(CASE WHEN COALESCE(ekleyen_guven, '') NOT IN (?, ?)
                        THEN 1 ELSE 0 END) AS estimated
          FROM kayitlar
         WHERE {ranged}
        """,
        (*_CONFIDENT_SOURCES, *ranged_params),
    ).fetchone()
    counts = {
        "total": _count_value(count_row, "total"),
        "outside": 0,
        "pending": _count_value(count_row, "pending"),
        "approved": _count_value(count_row, "approved"),
        "deleted": _count_value(count_row, "deleted"),
        "rejected": _count_value(count_row, "rejected"),
        "estimated": _count_value(count_row, "estimated"),
    }
    if expected_project:
        outside_row = conn.execute(
            f"SELECT COUNT(*) FROM kayitlar WHERE {ranged} AND proje<>?",
            (*ranged_params, expected_project),
        ).fetchone()
        counts["outside"] = int(outside_row[0])

    projects = [
        {"proje": row["proje"], "adet": int(row["adet"])}
        for row in conn.execute(
            f"""SELECT proje, COUNT(*) AS adet
                  FROM kayitlar
                 WHERE {ranged}
                 GROUP BY proje
                 ORDER BY adet DESC, proje COLLATE UNICODE_NOCASE ASC""",
            tuple(ranged_params),
        ).fetchall()
    ]

    where_parts = [ranged]
    row_params: list[Any] = list(ranged_params)
    if current_filters["project"]:
        where_parts.append("proje=?")
        row_params.append(current_filters["project"])
    if current_filters["kategori"]:
        kosul = kategori_baslik.filtre_sql(current_filters["kategori"], harita) if harita is not None else None
        if kosul:
            where_parts.append(kosul[0])
            row_params.extend(kosul[1])
        else:
            where_parts.append("kategori COLLATE UNICODE_NOCASE=?")
            row_params.append(current_filters["kategori"])
    if current_filters["outside"] == "1":
        where_parts.append("proje<>?")
        row_params.append(expected_project)
    state = current_filters["kt"]
    if state == "onayli":
        where_parts.append("kt=1 AND silindi=0")
    elif state == "bekleyen":
        where_parts.append(db.BEKLEYEN_SQL)
    elif state == "reddedilen":
        where_parts.append("red=1 AND silindi=0")
    elif state == "silinen":
        where_parts.append("silindi=1")

    rows, total_filtered = _safe_rows(conn, " AND ".join(where_parts), row_params, current_filters["page"], harita)
    pages = max(1, (total_filtered + _PAGE_SIZE - 1) // _PAGE_SIZE)
    # Çapraz tablo bu görünümü (proje, kategori, durum sekmesi, tarih aralığı) izler; "Tümü" sekmesinde silinenler tabloya girmez.
    table_parts = list(where_parts) if state != "hepsi" else [*where_parts, "silindi=0"]
    capraz = _capraz_tablo(conn, " AND ".join(table_parts), row_params, harita)
    capraz["silinen_haric"] = state == "hepsi"
    link_args = {key: value for key, value in (("project", current_filters["project"]), ("kategori", current_filters["kategori"]),
                                              ("kt", current_filters["kt"] if current_filters["kt"] != "hepsi" else ""),
                                              ("outside", "1" if current_filters["outside"] == "1" else ""),
                                              ("tarih1", current_filters["tarih1"]), ("tarih2", current_filters["tarih2"])) if value}
    return {
        "kategori_secenekleri": _kategori_secenekleri(conn, scope, scope_params, harita, current_filters["kategori"]),
        "capraz": capraz,
        "link_args": link_args,
        "user": metadata,
        "kayitli": kayitli,
        "expected_project": expected_project,
        "expected_source": expected_source,
        "counts": counts,
        "projects": projects,
        "rows": rows,
        "page": current_filters["page"],
        "pages": pages,
        "total_filtered": total_filtered,
        "filters": current_filters,
    }
