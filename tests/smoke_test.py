#!/usr/bin/env python3
"""Site duman testi (smoke test).

BEKLENTI: App Store'un zorunlu tuttugu iki adres (gizlilik ve destek) her
zaman acilmali, okunur olmali ve oyunun gercek durumunu anlatmali. Bu
sayfalar kirilirsa Apple incelemesi uygulamayi reddedebilir.

Denetimler (cevrimdisi, depodaki dosyalar uzerinde):
  1. Zorunlu sayfalar var: index.html, privacy.html, support.html
  2. Her sayfa: <!DOCTYPE html>, <html lang>, charset, viewport, <title>
  3. Etiketler dengeli (kapanmamis <p>/<a>/<div> yok)
  4. Ic baglantilar ve kaynaklar (href/src) gercek bir dosyaya gidiyor
  5. Gizlilik ve destek sayfasinda bir iletisim adresi (mailto) var
  6. Gizlilik sayfasinda "son guncelleme" tarihi var
  7. 1.0 reklamsiz: gizlilik sayfasi reklam/analiz SDK'si adi gecirmiyor

Canli denetim (--canli <taban-url>): yayindaki sayfalar 200 donuyor ve
icerik depodakiyle ayni basligi tasiyor. CI'da calisir; Burak'in
bilgisayarinda da:  python3 tests/smoke_test.py --canli https://...

Uyari ([UYARI]) basarisizlik degil, karar isteyen bulgu.
"""
import os
import re
import sys
import urllib.request
from html.parser import HTMLParser

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZORUNLU = ["index.html", "privacy.html", "support.html"]
# App Store Connect'teki uygulama adi (CLAUDE.md). Sitede farkli yaziliyorsa uyari.
MAGAZA_ADI = "Miners Puzzle"  # kesme isareti yok (10 Aralik 2026 karari)
REKLAM_SDK = ["applovin", "admob", "google analytics", "gtag(", "facebook pixel",
              "firebase", "unity ads", "ironsource"]
BOS_ETIKETLER = {"meta", "link", "br", "img", "hr", "input", "source", "wbr"}
DENGELI = {"p", "a", "div", "section", "ul", "ol", "li", "h1", "h2", "h3", "body", "html", "head"}

gecti = kaldi = uyari = 0


def check(ad, ok, detay=""):
    global gecti, kaldi
    if ok:
        gecti += 1
        print(f"  [GECTI] {ad}")
    else:
        kaldi += 1
        print(f"  [KALDI] {ad}  {detay}")


def warn(ad, detay):
    global uyari
    uyari += 1
    print(f"  [UYARI] {ad}  {detay}")


class Sayfa(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.yigin, self.hatalar = [], []
        self.lang = None
        self.charset = self.viewport = False
        self.title = ""
        self._in_title = False
        self.linkler = []
        self.metin = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        if tag == "meta" and "charset" in a:
            self.charset = True
        if tag == "meta" and a.get("name") == "viewport":
            self.viewport = True
        if tag == "title":
            self._in_title = True
        for k in ("href", "src"):
            if a.get(k):
                self.linkler.append(a[k])
        # <p> kendiliginden kapanabilir; HTML kurali geregi blok etiketi acilinca kapat
        if tag in ("p", "div", "ul", "ol", "h1", "h2", "h3", "section") and self.yigin and self.yigin[-1] == "p":
            self.yigin.pop()
        if tag in DENGELI:
            self.yigin.append(tag)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag not in DENGELI:
            return
        if tag == "li" and self.yigin and self.yigin[-1] != "li":
            return
        if self.yigin and self.yigin[-1] == tag:
            self.yigin.pop()
        elif tag in self.yigin:
            # aradaki kapanmamislari raporla (p haric, p kendiliginden kapanir)
            while self.yigin and self.yigin[-1] != tag:
                acik = self.yigin.pop()
                if acik != "p":
                    self.hatalar.append(f"<{acik}> kapanmadan </{tag}> geldi (satir {self.getpos()[0]})")
            self.yigin.pop()
        else:
            self.hatalar.append(f"fazladan </{tag}> (satir {self.getpos()[0]})")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        self.metin.append(data)


def oku(ad):
    with open(os.path.join(KOK, ad), encoding="utf-8") as f:
        return f.read()


def cevrimdisi():
    print("--- Depodaki sayfalar ---")
    for ad in ZORUNLU:
        check(f"{ad} var", os.path.exists(os.path.join(KOK, ad)))

    sayfalar = {}
    for ad in sorted(os.listdir(KOK)):
        if not ad.endswith(".html"):
            continue
        html = oku(ad)
        p = Sayfa()
        p.feed(html)
        p.close()
        sayfalar[ad] = (html, p)
        kalan = [t for t in p.yigin if t not in ("p", "li")]
        check(f"{ad}: DOCTYPE", html.lstrip().lower().startswith("<!doctype html>"))
        check(f"{ad}: <html lang>", bool(p.lang), "lang yok")
        check(f"{ad}: charset ve viewport", p.charset and p.viewport,
              f"charset={p.charset} viewport={p.viewport}")
        check(f"{ad}: baslik dolu", p.title.strip() != "")
        check(f"{ad}: etiketler dengeli", not p.hatalar and not kalan,
              "; ".join(p.hatalar[:3] + [f"kapanmamis <{t}>" for t in kalan[:3]]))

        kirik = []
        for l in p.linkler:
            if re.match(r"^(https?:|mailto:|tel:|#|data:)", l):
                continue
            hedef = os.path.normpath(os.path.join(KOK, l.split("#")[0].split("?")[0]))
            if not os.path.exists(hedef):
                kirik.append(l)
        check(f"{ad}: ic baglantilar calisiyor", not kirik, ", ".join(kirik))

    for ad in ("privacy.html", "support.html"):
        if ad in sayfalar:
            html, p = sayfalar[ad]
            check(f"{ad}: iletisim adresi (mailto) var", any(l.startswith("mailto:") for l in p.linkler))

    if "privacy.html" in sayfalar:
        html, p = sayfalar["privacy.html"]
        metin = " ".join(p.metin).lower()
        check("privacy.html: son guncelleme tarihi var",
              re.search(r"(last updated|son g[uü]ncelleme)", metin) is not None)
        bulunan = [s for s in REKLAM_SDK if s in html.lower()]
        check("privacy.html: reklam/analiz SDK'si gecmiyor (1.0 reklamsiz)", not bulunan, ", ".join(bulunan))

    # Uygulama adi tutarliligi: karar Burak'in, o yuzden uyari
    adlar = set()
    for ad, (html, p) in sayfalar.items():
        for m in re.finditer(r"Miner'?s Puzzle|Mine Puzzle", html):
            adlar.add(m.group(0))
    if MAGAZA_ADI not in adlar or len(adlar) > 1:
        warn("Sitede uygulama adi App Store adiyla ayni degil",
             f"sitede {sorted(adlar)}, App Store'da '{MAGAZA_ADI}'")
    return sayfalar


def canli(taban, sayfalar):
    print(f"--- Canli site: {taban} ---")
    for ad in ZORUNLU:
        url = taban.rstrip("/") + "/" + ad
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "site-smoke-test"})
            with urllib.request.urlopen(req, timeout=20) as r:
                kod = r.status
                govde = r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001 - her hata raporlanir
            check(f"{url} aciliyor", False, str(e))
            continue
        check(f"{url} aciliyor (200)", kod == 200, f"HTTP {kod}")
        if ad in sayfalar:
            beklenen = sayfalar[ad][1].title.strip()
            check(f"{ad}: yayindaki surum depoyla ayni baslikta",
                  f"<title>{beklenen}</title>" in govde, f"beklenen '{beklenen}'")


def main():
    print("=" * 66)
    print("SITE DUMAN TESTI")
    print("=" * 66)
    sayfalar = cevrimdisi()
    if "--canli" in sys.argv:
        i = sys.argv.index("--canli")
        if i + 1 < len(sys.argv):
            canli(sys.argv[i + 1], sayfalar)
    print()
    print(f"SONUC: {gecti} gecti, {kaldi} kaldi, {uyari} uyari")
    sys.exit(1 if kaldi else 0)


if __name__ == "__main__":
    main()
