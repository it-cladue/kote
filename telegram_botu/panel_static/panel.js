/* Telegram Kampanya Botu — Web Paneli (bagimsiz, harici kutuphane yok) */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var CSRF = document.body.getAttribute("data-csrf") || "";

  // ---------- genel ----------
  var tog = $("#menuToggle");
  if (tog) tog.addEventListener("click", function () { $("#sideNav").classList.toggle("open"); });
  $$("[data-confirm]").forEach(function (b) {
    b.addEventListener("click", function (e) { if (!window.confirm(b.getAttribute("data-confirm"))) { e.preventDefault(); e.stopPropagation(); } });
  });
  var pill = $("#botDurum");
  if (pill) {
    fetch("/durum", { credentials: "same-origin", headers: { Accept: "application/json" } }).then(function (r) { return r.json(); }).then(function (d) {
      if (d.telegram && d.telegram.ok) { pill.textContent = "● Bot bağlı: @" + d.telegram.username; pill.className = "pill ok"; }
      else { pill.textContent = "● Telegram bağlantısı yok"; pill.className = "pill bad"; }
    }).catch(function () { pill.textContent = "durum alınamadı"; });
  }
  // hedef secimine gore ek alan
  var hedef = $("#hedefSec");
  function hedefEk() { if (!hedef) return; $$(".hedef-ek").forEach(function (l) { l.hidden = l.getAttribute("data-for") !== hedef.value; }); }
  if (hedef) { hedef.addEventListener("change", hedefEk); hedefEk(); }

  // ---------- cihaz secici / tema / sekme ----------
  $$(".device-select").forEach(function (sel) {
    var dev = document.getElementById(sel.getAttribute("data-target"));
    sel.addEventListener("change", function () { dev.className = "device " + sel.value + (dev.classList.contains("dark") ? " dark" : ""); });
  });
  $$(".dark-toggle").forEach(function (cb) {
    var dev = document.getElementById(cb.getAttribute("data-target"));
    cb.addEventListener("change", function () { dev.classList.toggle("dark", cb.checked); });
  });
  $$(".tabs").forEach(function (tabs) {
    $$(".tab", tabs).forEach(function (t) {
      t.addEventListener("click", function () {
        $$(".tab", tabs).forEach(function (x) { x.classList.remove("active"); }); t.classList.add("active");
        var chat = $(".chat"); if (chat) { chat.setAttribute("data-mode", t.getAttribute("data-tab")); renderAll(); }
      });
    });
  });

  // ---------- Telegram metin donusumu (bot.py ile ayni kurallar) ----------
  function esc(s) { return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
  function rich(s) {
    var t = esc(s);
    t = t.replace(/\[\[([^\]|]{1,80})\|(https?:\/\/[^\]\s]+)\]\]/g, function (m, a, u) { return '<span class="tg-link">' + a + "</span>"; });
    t = t.replace(/\*\*([\s\S]+?)\*\*/g, "<b>$1</b>").replace(/__([\s\S]+?)__/g, "<i>$1</i>")
      .replace(/(^|[^\w+])\+\+(?!\s)([\s\S]+?)(?<!\s)\+\+(?![\w+])/g, "$1<u>$2</u>")
      .replace(/~~([\s\S]+?)~~/g, "<s>$1</s>").replace(/\|\|([\s\S]+?)\|\|/g, '<span class="tg-spoiler">$1</span>')
      .replace(/`([^`\n]{1,120}?)`/g, '<span class="tg-code">$1</span>');
    return t;
  }
  function now() { var d = new Date(); return ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2); }
  function bubble(html, opts) {
    opts = opts || {};
    var media = "";
    if (opts.media) {
      if (opts.mediaType === "video") media = '<video src="' + esc(opts.media) + '" muted></video>';
      else media = '<img src="' + esc(opts.media) + '" alt="" class="prev-img">';
    } else if (opts.mediaPh) media = '<div class="media-ph">' + esc(opts.mediaPh) + "</div>";
    return '<div class="bubble' + (opts.me ? " me" : "") + '">' + media + html + '<span class="time">' + now() + "</span></div>";
  }
  function inlineKb(rows) {
    rows = (rows || []).filter(function (r) { return r && r.length; });
    if (!rows.length) return "";
    return '<div class="inline-kb">' + rows.map(function (r) { return '<div class="r">' + r.map(function (b) { return '<div class="b">' + esc(b) + "</div>"; }).join("") + "</div>"; }).join("") + "</div>";
  }
  function head(name) {
    return '<div class="tg-head"><div class="tg-avatar">🤖</div><div><div class="name">' + esc(name) + '</div><div class="sub">bot</div></div></div>';
  }
  function foot(state, showKb) {
    var mb = state.menu_button_mode === "play" ? '<div class="menu-btn">' + esc(state.menu_button_text || "🎮 PLAY") + "</div>" : '<div class="menu-btn cmd">☰</div>';
    var kb = "", ico = "";
    var hasKb = showKb && state.reply_menu && state.reply_menu.length;
    if (hasKb) {
      var collapsed = !!state.reply_collapsed;
      kb = '<div class="reply-kb"' + (collapsed ? " hidden" : "") + ">" + state.reply_menu.map(function (r) { return '<div class="r">' + r.map(function (b) { return '<div class="b">' + esc(b) + "</div>"; }).join("") + "</div>"; }).join("") + "</div>";
      ico = '<span class="kb-ico toggle" data-toggle="1" title="Alt klavyeyi aç / kapat">' + (collapsed ? "▦" : "⌨") + "</span>";
    }
    return '<div class="tg-foot"><div class="tg-input">' + mb + '<div class="field">Mesaj</div>' + ico + "</div>" + kb + "</div>";
  }
  // Onizlemelerde klavye simgesi: alt klavyeyi ac / kapat (Telegram'daki gibi)
  document.addEventListener("click", function (e) {
    var ico = e.target.closest(".kb-ico[data-toggle]"); if (!ico) return;
    var kb = ico.closest(".tg-foot").querySelector(".reply-kb"); if (!kb) return;
    kb.hidden = !kb.hidden; ico.textContent = kb.hidden ? "▦" : "⌨";
  });
  function pinnedBar(txt) { return txt ? '<div class="tg-pinned">📌 <div><b>Sabitlenmiş mesaj</b><div class="ptxt">' + txt + "</div></div></div>" : ""; }
  function shell(name, bodyHtml, footHtml, pinned) { return head(name) + pinnedBar(pinned) + '<div class="tg-body">' + bodyHtml + "</div>" + (footHtml || ""); }
  function plain(html) { var d = document.createElement("div"); d.innerHTML = html; return (d.textContent || "").replace(/\s+/g, " ").trim().slice(0, 60); }
  // Zengin inline klavye: [{t, cb, url}] — deneme ekraninda tiklanabilir
  function inlineKbRich(rows) {
    rows = (rows || []).filter(function (r) { return r && r.length; });
    if (!rows.length) return "";
    return '<div class="inline-kb">' + rows.map(function (r) {
      return '<div class="r">' + r.map(function (b) {
        if (typeof b === "string") return '<div class="b">' + esc(b) + "</div>";
        return '<div class="b"' + (b.cb ? ' data-cb="' + esc(b.cb) + '"' : "") + (b.url ? ' data-url="' + esc(b.url) + '"' : "") + ">" + esc(b.t) + (b.url ? " ↗" : "") + "</div>";
      }).join("") + "</div>";
    }).join("") + "</div>";
  }

  // ---------- durum (sunucu JSON + formdaki canli degerler) ----------
  var baseState = {};
  var stEl = $("#previewState");
  if (stEl) { try { baseState = JSON.parse(stEl.textContent); } catch (e) { baseState = {}; } }
  function liveState() {
    var st = JSON.parse(JSON.stringify(baseState));
    $$("[data-prev]").forEach(function (el) {
      var k = el.getAttribute("data-prev");
      if (el.classList.contains("kb-editor") || el.classList.contains("cmd-editor")) return;
      if (el.type === "checkbox") st[k] = el.checked;
      else st[k] = el.value;
    });
    // medya secimleri
    var wsel = $("[name=welcome_media_pk]"); var wurl = $("[name=welcome_media_url]");
    if (wsel || wurl) {
      if (wurl && wurl.value) { st.welcome_media = wurl.value; st.welcome_media_type = /\.(mp4|mov|m4v)(\?|$)/i.test(wurl.value) ? "video" : "photo"; }
      else if (wsel && wsel.value) { st.welcome_media = "/medya/goster/" + wsel.value; st.welcome_media_type = wsel.options[wsel.selectedIndex].getAttribute("data-type") || "photo"; }
      else { st.welcome_media = ""; }
    }
    var csel = $("[name=campaign_media_pk]"); var curl = $("[name=campaign_media_url]");
    if (csel || curl) {
      if (curl && curl.value) { st.campaign_media = curl.value; st.campaign_media_type = /\.(mp4|mov|m4v)(\?|$)/i.test(curl.value) ? "video" : "photo"; }
      else if (csel && csel.value) { st.campaign_media = "/medya/goster/" + csel.value; st.campaign_media_type = csel.options[csel.selectedIndex].getAttribute("data-type") || "photo"; }
      else { st.campaign_media = ""; }
    }
    if (replyEditor) st.reply_menu = readReplyRows();
    if (cmdEditor) st.commands = readCmdRows();
    if (mainEditor) st.main_menu_layout = readMainRows();
    if (!st.bot_name) st.bot_name = baseState.bot_name;
    return st;
  }

  // ---------- 1) Bildirim onizlemesi ----------
  var bcPrev = $("#bcPreview");
  function renderBc() {
    if (!bcPrev) return;
    var f = $("#bcForm");
    var title = f.baslik.value, text = f.metin.value;
    var codes = f.kodlar.value.split(/[\n,]/).map(function (x) { return x.trim(); }).filter(Boolean);
    var style = f.kod_stili.value;
    var msel = f.medya; var media = "", mtype = "photo";
    if (msel.value) { media = "/medya/goster/" + msel.value; mtype = msel.options[msel.selectedIndex].getAttribute("data-type") || "photo"; }
    var parts = [];
    if (title) parts.push("<b>" + esc(title) + "</b>");
    if (text) parts.push(rich(text));
    if (codes.length) {
      parts.push("\n🎁 " + (codes.length > 1 ? "Promosyon Kodları:" : "Promosyon Kodu:") + "\n" + codes.map(function (c) {
        return style === "spoiler" ? '<span class="tg-spoiler">' + esc(c) + "</span>" : '<span class="tg-code">' + esc(c) + "</span>";
      }).join("\n"));
    }
    var kb = [];
    var r = [];
    if (f.btn1_text.value) r.push(f.btn1_text.value);
    if (f.btn2_text.value) r.push(f.btn2_text.value);
    if (r.length) kb.push(r);
    var body = bubble(parts.join("\n") || '<span class="muted">(boş mesaj)</span>', { media: media, mediaType: mtype }) + inlineKb(kb);
    var dev = $("#onizleme");
    var pinEl = $("#bcPin");
    bcPrev.innerHTML = shell(dev.getAttribute("data-botname"), body, foot({ menu_button_mode: "menu" }, false), pinEl && pinEl.checked ? plain(parts.join(" ")) : "");
  }
  if (bcPrev) { $$("#bcForm input, #bcForm textarea, #bcForm select").forEach(function (el) { el.addEventListener("input", renderBc); el.addEventListener("change", renderBc); }); }

  // ---------- 2) Acilis ekrani onizlemesi ----------
  var startPrev = $("#startPreview");
  function campaignCaption(st) {
    var parts = ["<b>" + esc(st.campaign_title) + "</b>", rich(st.promo_caption)];
    if (st.caption_link_text && st.caption_link_url) parts.push('<span class="tg-link">' + esc(st.caption_link_text) + "</span>");
    if (st.campaign_code) parts.push("🎁 Kampanya Kodu:\n" + (st.campaign_code_style === "spoiler" ? '<span class="tg-spoiler">' + esc(st.campaign_code) + "</span>" : '<span class="tg-code">' + esc(st.campaign_code) + "</span>"));
    return parts.filter(Boolean).join("\n\n");
  }
  function mainMenuKb(st) {
    var rows = (st.main_menu_layout || []).map(function (r) {
      return r.filter(function (it) { return !(it.id === "ekran" && !st.screenshots_enabled); }).map(function (it) { return it.label || (st.main_menu_items || {})[it.id] || it.id; });
    });
    return inlineKb(rows);
  }
  function renderStart() {
    if (!startPrev) return;
    var st = liveState();
    var mode = startPrev.getAttribute("data-mode") || "before";
    var html;
    if (mode === "before") {
      var what = st.bot_description ? '<div class="what"><b>Bu bot ne yapabilir?</b>' + esc(st.bot_description) + "</div>" : "";
      html = head(st.bot_name) + '<div class="profile"><div class="big">🤖</div><div class="pname">' + esc(st.bot_name) + '</div><div class="pdesc">' + esc(st.bot_short_description || "") + "</div>" + what + "</div>" +
        '<div class="start-btn">BAŞLAT</div>';
    } else {
      var name = "Ahmet";
      var welcome = esc(st.welcome_text || "").replace(/\{name\}/g, "<b>" + name + "</b>").replace(/\\n/g, "\n");
      var kb1 = [];
      var r1 = [];
      if (st.register_link) r1.push(st.register_btn);
      if (st.giris_link) r1.push(st.giris_btn);
      if (r1.length) kb1.push(r1);
      if (st.console_link) kb1.push([st.console_btn]);
      var b = bubble("/start", { me: true });
      if (st.site_id_on_start) {
        b += bubble(welcome, { media: st.welcome_media, mediaType: st.welcome_media_type });
        if (st.channel_link) b += bubble('<span class="tg-link">' + esc(st.channel_text) + "</span>");
        b += bubble(esc(st.site_id_prompt) + "\n\nBir hesabın yoksa 👉 <span class=\"tg-link\">Kayıt Linki</span>\n\n<i>Bunu daha sonra 🤴 Profil menüsünden de yapabilirsin.</i>");
        b += bubble("ABC123", { me: true });
        b += bubble("<b>✅ Site ID onayı</b>\nSite ID: <span class=\"tg-code\">ABC123</span>\nKaydedilsin mi?") + inlineKb([["✅ Evet, Kaydet", "✏️ Hayır, Yeniden Gir"]]);
      } else {
        b += bubble(welcome, { media: st.welcome_media, mediaType: st.welcome_media_type }) + inlineKb(kb1);
        if (st.channel_link) b += bubble('<span class="tg-link">' + esc(st.channel_text) + "</span>");
        b += bubble(campaignCaption(st), { media: st.campaign_media, mediaType: st.campaign_media_type, mediaPh: st.campaign_media ? "" : "🖼 kampanya görseli (images/promo.jpg)" }) + (st.bonus_link ? inlineKb([[st.bonus_btn]]) : "");
        if (st.send_main_menu_on_start) b += bubble("<b>" + esc(st.main_menu_title) + "</b>\n\n" + esc(st.main_menu_text)) + mainMenuKb(st);
        var rkm = st.reply_menu_mode || "katlanir";
        if (rkm === "acik" || (rkm === "katlanir" && !st.channel_link)) b += bubble(esc(st.reply_menu_prompt || "⌨️"));
        st.reply_collapsed = rkm === "katlanir";
      }
      html = shell(st.bot_name, b, foot(st, !st.site_id_on_start && (st.reply_menu_mode || "katlanir") !== "kapali"));
    }
    startPrev.innerHTML = html;
    var body = $(".tg-body", startPrev); if (body) body.scrollTop = body.scrollHeight;
  }
  if (startPrev) { $$("#startForm input, #startForm textarea, #startForm select").forEach(function (el) { el.addEventListener("input", renderStart); el.addEventListener("change", renderStart); }); }

  // ---------- 2b) Bicimlendirme arac cubugu (secili metni sarar) ----------
  $$(".fmt-bar").forEach(function (bar) {
    var form = bar.closest("form"); if (!form) return;
    var ta = form.elements[bar.getAttribute("data-target")]; if (!ta) return;
    bar.addEventListener("mousedown", function (e) { if (e.target.closest("button.fmt")) e.preventDefault(); }); // secim kaybolmasin
    bar.addEventListener("click", function (e) {
      var b = e.target.closest("button.fmt"); if (!b) return;
      e.preventDefault();
      var s0 = ta.selectionStart || 0, s1 = ta.selectionEnd || 0, v = ta.value, sel = v.slice(s0, s1), ins;
      if (b.hasAttribute("data-link")) {
        var url = window.prompt("Bağlantı adresi (https://...)", "https://"); if (!url) return;
        var label = sel || window.prompt("Görünen yazı", "TIKLA") || "TIKLA";
        ins = "[[" + label + "|" + url.trim() + "]]";
      } else {
        var w = b.getAttribute("data-wrap");
        ins = w + (sel || (w === "`" ? "KOD" : "metin")) + w;
      }
      ta.value = v.slice(0, s0) + ins + v.slice(s1);
      ta.focus(); ta.setSelectionRange(s0 + ins.length, s0 + ins.length);
      ta.dispatchEvent(new Event("input", { bubbles: true }));
    });
  });

  // ---------- 2c) Kampanya / duyuru / SSS onizlemesi ----------
  var cPrev = $("#contentPreview");
  function expiryLine(val) {
    if (!val) return "";
    var d = new Date(val); if (isNaN(d.getTime())) return "";
    var diff = (d.getTime() - Date.now()) / 1000; if (diff <= 0) return "";
    var kal = diff < 3600 ? Math.max(1, Math.floor(diff / 60)) + " dk" : diff < 86400 ? Math.floor(diff / 3600) + " saat" : Math.floor(diff / 86400) + " gün";
    var p = function (n) { return ("0" + n).slice(-2); };
    return "\n⏳ <b>Bitiş:</b> " + p(d.getDate()) + "." + p(d.getMonth() + 1) + "." + d.getFullYear() + " " + p(d.getHours()) + ":" + p(d.getMinutes()) + " (son " + kal + ")";
  }
  function renderContent() {
    if (!cPrev) return;
    var f = $("#contentForm"), tur = f.getAttribute("data-tur");
    var v = function (n) { var el = f.elements[n]; return el ? el.value : ""; };
    var kats = {}; try { kats = JSON.parse(f.getAttribute("data-kategoriler") || "{}"); } catch (e) { kats = {}; }
    var parts = [], kb = [], me = "", media = "", mtype = "photo";
    var msel = f.elements.medya;
    if (msel && msel.value) { media = "/medya/goster/" + msel.value; mtype = msel.options[msel.selectedIndex].getAttribute("data-type") || "photo"; }
    if (tur === "sss") {
      me = "❓ SSS / Bilgi Bankası";
      parts.push("❓ <b>" + esc(v("soru") || "Soru") + "</b>"); if (v("cevap")) parts.push(rich(v("cevap")));
      kb = [["◀️ SSS", "🏠 Ana Menü"]];
    } else if (tur === "duyuru") {
      me = "📢 Duyurular";
      parts.push("<b>" + esc(v("baslik") || "Başlık") + "</b>"); if (v("metin")) parts.push(rich(v("metin")));
      kb = [["◀️ Duyurular", "🏠 Ana Menü"]];
    } else {
      me = kats[v("kategori")] || "🎁 Kampanyalar";
      parts.push("<b>" + esc(v("baslik") || "Kampanya başlığı") + "</b>");
      if (v("metin")) parts.push(rich(v("metin")));
      if (v("odul")) parts.push("🏆 <b>Ödül Havuzu:</b> " + esc(v("odul")));
      if (v("sartlar")) parts.push("📋 <b>Katılım Şartları:</b>\n" + esc(v("sartlar")));
      if (v("btn_text") && v("btn_url")) kb.push([v("btn_text")]);
      kb.push(["◀️ Geri", "🏠 Ana Menü"]);
    }
    var body = parts.join("\n\n") + (tur === "kampanya" ? expiryLine(v("bitis")) : "");
    var html = bubble(esc(me), { me: true }) + bubble(body, { media: media, mediaType: mtype }) + inlineKb(kb);
    var dev = $("#onizleme");
    var pinEl = f.elements.sabitle;
    cPrev.innerHTML = shell(dev.getAttribute("data-botname"), html, foot({ menu_button_mode: "menu" }, false), pinEl && pinEl.checked ? plain(parts[0]) : "");
  }
  if (cPrev) { renderContent(); $$("#contentForm input, #contentForm textarea, #contentForm select").forEach(function (el) { el.addEventListener("input", renderContent); el.addEventListener("change", renderContent); }); }

  // ---------- 2c) Yayin plani: "su zamanda" secilince tarih alani ----------
  $$(".yayin-sec").forEach(function (sel) {
    var when = sel.parentNode.querySelector(".yayin-zaman");
    function sync() { if (when) { when.hidden = sel.value !== "zaman"; if (!when.hidden && !when.value) { var d = new Date(Date.now() + 3600000); when.value = d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2) + "T" + ("0" + d.getHours()).slice(-2) + ":00"; } } }
    sel.addEventListener("change", sync); sync();
  });

  // ---------- 2e) Gecmis / zamanli: "nasil gorundu" penceresi ----------
  var modal = $("#previewModal");
  function renderPayload(p) {
    var parts = p.html || '<span class="muted">(boş)</span>';
    var media = p.media && p.media !== "__promo__" ? p.media : "";
    var body = bubble(parts, { media: media, mediaType: p.media_type || "photo", mediaPh: p.media === "__promo__" ? "🖼 kampanya görseli" : "" }) + inlineKbRich(p.kb);
    return shell($("#modalDevice").getAttribute("data-botname"), body, foot({ menu_button_mode: "menu" }, false), p.pin ? plain(parts) : "");
  }
  if (modal) {
    document.addEventListener("click", function (e) {
      var b = e.target.closest("[data-preview]");
      if (b) { try { $("#modalChat").innerHTML = renderPayload(JSON.parse(b.getAttribute("data-preview"))); modal.hidden = false; } catch (err) { /* yoksay */ } return; }
      if (e.target.closest(".modal-close") || e.target === modal) modal.hidden = true;
    });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") modal.hidden = true; });
  }

  // ---------- 2f) Deneme ekrani: gercek kullanici gozuyle ----------
  // Hatirlatma: kullanici sayi + birim secer, chip olarak eklenir (deger dayatilmaz)
  function hatLabel(h) {
    var m = Math.round(h * 60);
    if (m % 1440 === 0) return m === 1440 ? "Son gün" : (m / 1440) + " gün";
    if (m % 60 === 0) return (m / 60) + " saat";
    return m + " dakika";
  }
  function hatFmt(h) { h = Math.round(h * 10000) / 10000; return String(h); }
  function hatRefresh(body) {
    var list = body.querySelector(".hat-list"), bos = body.querySelector(".hat-bos");
    if (bos) bos.hidden = !!list.querySelector(".chip");
    body.dispatchEvent(new Event("input", { bubbles: true }));
  }
  function hatAdd(body) {
    var deger = body.querySelector(".hat-deger"), birim = body.querySelector(".hat-birim"), list = body.querySelector(".hat-list");
    var n = parseInt(deger.value, 10);
    if (!n || n < 1) { deger.focus(); return; }
    var hours = n * parseInt(birim.value, 10) / 60;
    if (hours > 24 * 60) { alert("En fazla 60 gün kala olabilir."); return; }
    if (list.querySelectorAll(".chip").length >= 10) { alert("En fazla 10 hatırlatma."); return; }
    var v = hatFmt(hours);
    if (Array.prototype.some.call(list.querySelectorAll("input"), function (i) { return i.value === v; })) { deger.value = ""; return; }
    var chip = document.createElement("span"); chip.className = "chip sel";
    var inp = document.createElement("input"); inp.type = "hidden"; inp.name = "hatirlat"; inp.value = v;
    var sp = document.createElement("span"); sp.textContent = hatLabel(hours) + " kala ";
    var x = document.createElement("b"); x.className = "chip-x"; x.title = "Kaldır"; x.textContent = "×";
    sp.appendChild(x); chip.appendChild(inp); chip.appendChild(sp); list.appendChild(chip);
    deger.value = ""; deger.focus(); hatRefresh(body);
  }
  $$(".plan-body").forEach(function (body) {
    var ekle = body.querySelector(".hat-ekle"); if (!ekle) return;
    ekle.addEventListener("click", function () { hatAdd(body); });
    body.querySelector(".hat-deger").addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); hatAdd(body); } });
    body.addEventListener("click", function (e) {
      var x = e.target.closest(".chip-x"); if (!x) return;
      x.closest(".chip").remove(); hatRefresh(body);
    });
  });

  var simChat = $("#simChat");
  if (simChat) {
    var simMsgs = [], simReply = [], simCollapsed = false, busy = false;
    function simRender() {
      var html = "";
      simMsgs.forEach(function (m) {
        if (m.me) { html += bubble(esc(m.text), { me: true }); return; }
        if (m.note) { html += '<div class="sysnote">' + m.note + "</div>"; return; }
        var media = m.media && m.media !== "__promo__" ? m.media : "";
        html += bubble(m.html, { media: media, mediaType: m.media_type || "photo", mediaPh: m.media === "__promo__" ? "🖼 kampanya görseli" : "" }) + inlineKbRich(m.kb);
      });
      if (busy) html += '<div class="typing">yazıyor…</div>';
      var dev = $("#onizleme");
      simChat.innerHTML = shell(dev.getAttribute("data-botname"), html, foot({ menu_button_mode: "menu", reply_menu: simReply, reply_collapsed: simCollapsed }, simReply.length > 0));
      var body = $(".tg-body", simChat); if (body) body.scrollTop = body.scrollHeight;
    }
    function simSend(girdi, shown) {
      if (!girdi || busy) return;
      if (shown !== false) simMsgs.push({ me: true, text: shown || girdi });
      busy = true; simRender();
      var fd = new URLSearchParams();
      fd.append("csrf", CSRF); fd.append("girdi", girdi);
      fd.append("ad", ($("#simName") || {}).value || "Ahmet"); fd.append("segment", ($("#simSeg") || {}).value || "");
      fd.append("site_id", $("#simSite") && $("#simSite").checked ? "1" : "0");
      fetch("/deneme/adim", { method: "POST", credentials: "same-origin", body: fd, headers: { Accept: "application/json" } })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          busy = false;
          if (!d.ok) { simMsgs.push({ note: "⚠️ " + esc(d.hata || "hata") }); simRender(); return; }
          (d.mesajlar || []).forEach(function (m) { simMsgs.push(m); if (m.reply_kb) { simReply = m.reply_kb; simCollapsed = !!m.reply_collapsed; } });
          if (!d.mesajlar || !d.mesajlar.length) simMsgs.push({ note: "Bot bu girdiye cevap vermez (sessiz)." });
          simRender();
        }).catch(function () { busy = false; simMsgs.push({ note: "⚠️ Bağlantı hatası" }); simRender(); });
    }
    simChat.addEventListener("click", function (e) {
      var sp = e.target.closest(".tg-spoiler"); if (sp) { sp.classList.toggle("open"); return; }
      var code = e.target.closest(".tg-code"); if (code) { try { navigator.clipboard.writeText(code.textContent); } catch (err) { /* yoksay */ } simMsgs.push({ note: "📋 Kopyalandı: " + esc(code.textContent) }); simRender(); return; }
      var lnk = e.target.closest(".tg-link[data-url]"); if (lnk) { simMsgs.push({ note: "🔗 Telegram'da açılır: " + esc(lnk.getAttribute("data-url")) }); simRender(); return; }
      var b = e.target.closest(".inline-kb .b");
      if (b) {
        if (b.getAttribute("data-cb")) { simSend("cb:" + b.getAttribute("data-cb"), false); }
        else if (b.getAttribute("data-url")) { simMsgs.push({ note: "🔗 Telegram'da açılır: " + esc(b.getAttribute("data-url")) }); simRender(); }
        return;
      }
      var rb = e.target.closest(".reply-kb .b"); if (rb) { if (simCollapsed) simRender(); simSend(rb.textContent.trim()); return; }
    });
  
  $$(".chipbtn[data-send]").forEach(function (c) { c.addEventListener("click", function () { simSend(c.getAttribute("data-send")); }); });
    var inp = $("#simText");
    function sendTyped() { var t = inp.value.trim(); if (!t) return; inp.value = ""; simSend(t); }
    $("#simSend").addEventListener("click", sendTyped);
    inp.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); sendTyped(); } });
    $("#simClear").addEventListener("click", function () { simMsgs = []; simReply = []; simCollapsed = false; simRender(); });
    ["#simSeg", "#simSite", "#simName"].forEach(function (s) { var el = $(s); if (el) el.addEventListener("change", function () { simMsgs.push({ note: "👤 Bakış açısı değişti; /start ile yeniden deneyin." }); simRender(); }); });
    simMsgs.push({ note: "👋 /start yazarak başlayın ya da üstteki hızlı butonlardan birine dokunun." });
    simRender();
  }

  // ---------- 2d) Yapay zeka saglayici hizli secimi ----------
  var prov = $("#aiProvider");
  if (prov) prov.addEventListener("change", function () {
    var o = prov.options[prov.selectedIndex]; if (!o.value) return;
    $("#aiBaseUrl").value = o.value; $("#aiModel").value = o.getAttribute("data-model") || "";
  });

  // ---------- 3) Menu editorleri ----------
  var replyEditor = $("#replyEditor"), cmdEditor = $("#cmdEditor"), mainEditor = $("#mainMenuEditor");
  function mini(txt, cls, title) { return '<button type="button" class="mini ' + (cls || "") + '" data-act="' + cls + '" title="' + (title || "") + '">' + txt + "</button>"; }
  function tools(extra) { return '<div class="tools">' + (extra || "") + mini("▲", "up", "Yukarı") + mini("▼", "down", "Aşağı") + mini("✕", "del", "Satırı sil") + "</div>"; }

  // Alt klavye
  function kbBtn(val) { return '<span class="kb-btn"><input value="' + esc(val || "") + '" maxlength="40" placeholder="Buton yazısı">' + mini("✕", "rm", "Butonu sil") + "</span>"; }
  function replyRow(btns) { return '<div class="kb-row">' + (btns || [""]).map(kbBtn).join("") + tools(mini("+ buton", "add", "Bu satıra buton ekle")) + "</div>"; }
  function readReplyRows() { return $$(".kb-row", replyEditor).map(function (r) { return $$("input", r).map(function (i) { return i.value.trim().slice(0, 40); }).filter(Boolean); }).filter(function (r) { return r.length; }); }
  function syncReply() { $("#replyMenuRaw").value = readReplyRows().map(function (r) { return r.join("|"); }).join(","); renderMenu(); }
  if (replyEditor) {
    var raw = $("#replyMenuRaw").value;
    var rows = raw.split(",").map(function (r) { return r.split("|").map(function (x) { return x.trim(); }).filter(Boolean); }).filter(function (r) { return r.length; });
    replyEditor.innerHTML = rows.map(replyRow).join("");
    $("#addRow").addEventListener("click", function () { replyEditor.insertAdjacentHTML("beforeend", replyRow([""])); syncReply(); });
    replyEditor.addEventListener("input", syncReply);
    replyEditor.addEventListener("click", function (e) { if (rowAction(e, replyEditor, function (r) { if ($$(".kb-btn", r).length < 4) $(".tools", r).insertAdjacentHTML("beforebegin", kbBtn("")); })) syncReply(); });
  }
  function rowAction(e, editor, onAdd) {
    var b = e.target.closest("button[data-act]"); if (!b) return false;
    var act = b.getAttribute("data-act"), row = b.closest(".kb-row, .cmd-row");
    if (act === "rm") { b.parentNode.remove(); }
    else if (act === "del") { row.remove(); }
    else if (act === "up" && row.previousElementSibling) { row.parentNode.insertBefore(row, row.previousElementSibling); }
    else if (act === "down" && row.nextElementSibling) { row.parentNode.insertBefore(row.nextElementSibling, row); }
    else if (act === "add" && onAdd) { onAdd(row); }
    return true;
  }

  // Komutlar
  function cmdRow(c, d) {
    return '<div class="cmd-row"><span class="slash">/</span><input value="' + esc(c || "") + '" maxlength="32" placeholder="komut" pattern="[a-z0-9_]+"><input value="' + esc(d || "") + '" maxlength="120" placeholder="Açıklama (menüde görünür)">' + tools() + "</div>";
  }
  function readCmdRows() { return $$(".cmd-row", cmdEditor).map(function (r) { var i = $$("input", r); return { cmd: i[0].value.trim().toLowerCase().replace(/^\//, ""), desc: i[1].value.trim() }; }).filter(function (c) { return c.cmd && c.desc; }); }
  function syncCmd() { $("#cmdRaw").value = readCmdRows().map(function (c) { return c.cmd + ":" + c.desc; }).join(", "); renderMenu(); }
  if (cmdEditor) {
    var cr = $("#cmdRaw").value;
    var list = cr ? cr.split(",").map(function (p) { var i = p.indexOf(":"); return i < 0 ? null : [p.slice(0, i).trim().replace(/^\//, ""), p.slice(i + 1).trim()]; }).filter(Boolean) : (baseState.commands || []).map(function (c) { return [c.cmd, c.desc]; });
    cmdEditor.innerHTML = list.map(function (p) { return cmdRow(p[0], p[1]); }).join("");
    $("#addCmd").addEventListener("click", function () { cmdEditor.insertAdjacentHTML("beforeend", cmdRow("", "")); });
    cmdEditor.addEventListener("input", syncCmd);
    cmdEditor.addEventListener("click", function (e) { if (rowAction(e, cmdEditor)) syncCmd(); });
  }

  // Ana menu
  var ITEMS = baseState.main_menu_items || {};
  function itemSel(id) { return '<select>' + Object.keys(ITEMS).map(function (k) { return '<option value="' + k + '"' + (k === id ? " selected" : "") + ">" + esc(ITEMS[k]) + "</option>"; }).join("") + "</select>"; }
  function mainBtn(it) { it = it || { id: "giris", label: "" }; return '<span class="kb-btn">' + itemSel(it.id) + '<input value="' + esc(it.label || "") + '" maxlength="40" placeholder="Buton yazısı (boş = varsayılan)">' + mini("✕", "rm", "Butonu kaldır") + "</span>"; }
  function mainRow(items) { return '<div class="kb-row">' + (items || [null]).map(mainBtn).join("") + tools(mini("+ buton", "add", "Satıra buton ekle")) + "</div>"; }
  function readMainRows() {
    return $$(".kb-row", mainEditor).map(function (r) { return $$(".kb-btn", r).map(function (b) { var id = $("select", b).value; var lab = $("input", b).value.trim(); return { id: id, label: lab || ITEMS[id] || id }; }); }).filter(function (r) { return r.length; });
  }
  function syncMain() { $("#mainMenuRaw").value = JSON.stringify(readMainRows()); renderMenu(); }
  if (mainEditor) {
    var lay = [];
    try { lay = JSON.parse($("#mainMenuRaw").value || "[]"); } catch (e) { lay = baseState.main_menu_layout || []; }
    mainEditor.innerHTML = lay.map(mainRow).join("");
    $("#addMainRow").addEventListener("click", function () { mainEditor.insertAdjacentHTML("beforeend", mainRow([null])); syncMain(); });
    mainEditor.addEventListener("input", syncMain); mainEditor.addEventListener("change", syncMain);
    mainEditor.addEventListener("click", function (e) { if (rowAction(e, mainEditor, function (r) { if ($$(".kb-btn", r).length < 3) $(".tools", r).insertAdjacentHTML("beforebegin", mainBtn(null)); })) syncMain(); });
  }

  // ---------- 4) Menu onizlemesi ----------
  var menuPrev = $("#menuPreview");
  function renderMenu() {
    if (!menuPrev) return;
    var st = liveState();
    var mode = menuPrev.getAttribute("data-mode") || "keyboard";
    var body, ft;
    if (mode === "commands") {
      body = bubble("/", { me: true });
      ft = '<div class="cmd-list">' + (st.commands || []).map(function (c) { return '<div class="c"><b>/' + esc(c.cmd) + "</b><span>" + esc(c.desc) + "</span></div>"; }).join("") + "</div>" + foot(st, false);
    } else if (mode === "mainmenu") {
      body = bubble("/menu", { me: true }) + bubble("<b>" + esc(st.main_menu_title) + "</b>\n\n" + esc(st.main_menu_text)) + mainMenuKb(st);
      ft = foot(st, false);
    } else {
      var rkm = st.reply_menu_mode || "katlanir";
      body = bubble("/start", { me: true });
      if (rkm === "kapali") {
        body += bubble("<i>Alt klavye kapalı: kullanıcı ☰ komutlarını ve mesaj altındaki Ana Menü butonlarını kullanır.</i>");
      } else if (rkm === "acik") {
        body += bubble(esc(st.reply_menu_prompt || "")) + bubble("<i>Klavye /start sonrası açık kalır.</i>");
      } else {
        body += (st.channel_link ? bubble('<span class="tg-link">' + esc(st.channel_text || "Kanal") + "</span>") : bubble(esc(st.reply_menu_prompt || "⌨️")));
        body += bubble("<i>Klavye ilk dokunuştan sonra kapanır; sağ alttaki simgeye dokununca açılır (önizlemede de deneyin).</i>");
      }
      st.reply_collapsed = rkm === "katlanir";
      ft = foot(st, rkm !== "kapali");
    }
    menuPrev.innerHTML = shell(st.bot_name, body, ft);
  }
  if (menuPrev) { $$("#menuForm input, #menuForm select").forEach(function (el) { el.addEventListener("input", renderMenu); el.addEventListener("change", renderMenu); }); }

  // CSP inline olay yasakladigi icin gorsel hatasi burada yakalanir.
  document.addEventListener("error", function (e) {
    var t = e.target; if (t && t.classList && t.classList.contains("prev-img")) { var d = document.createElement("div"); d.className = "media-ph"; d.textContent = "🖼 medya yüklenemedi"; t.replaceWith(d); }
  }, true);
  function renderAll() { renderBc(); renderStart(); renderMenu(); }
  renderAll();
  if (replyEditor) syncReply();
  if (mainEditor) syncMain();
})();
