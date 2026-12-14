"""Construit la page (site/index.html), le Bilan d'une page (site/bilan-brume-et-lin.pdf)
et copie le fichier de calcul, à partir de sortie/resultats.json."""
from __future__ import annotations

import datetime as dt
import html
import json
import shutil
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
R = json.loads((RACINE / "sortie" / "resultats.json").read_text(encoding="utf-8"))
SITE = RACINE / "site"
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


# ---------- formats ----------
def eur(x, dec=0, signe=False):
    s = f"{abs(x):,.{dec}f}".replace(",", " ").replace(".", ",")
    s = s.replace(" ", " ")
    pre = "−" if x < 0 else ("+" if signe and x > 0 else "")
    return f"{pre}{s} €"


def nb(x, dec=0):
    return f"{x:,.{dec}f}".replace(",", " ").replace(".", ",")


def pct(x, dec=0):
    return f"{x * 100:.{dec}f}".replace(".", ",") + " %"


def jour(iso):
    d = dt.date.fromisoformat(iso[:10])
    return f"{d.day} {MOIS[d.month - 1]}"


e = html.escape

# ---------- chiffres clés ----------
casc = R["cascade"]
prod = R["produits"]
canaux = {c["canal"]: c for c in R["canaux"]}
meta = canaux["Meta - prospection"]
cash = R["cash"]
prev = R["prevision"]
pp = cash["paypal"]["solde"]
doublon = sum(d["trop_paye_ttc"] for d in cash["doublons"])
immediat = pp + doublon
perdants = [p for p in prod if p["marge_ht"] < -1000]
bas_actuel = min(prev["actuel"])
i_bas = prev["actuel"].index(bas_actuel)
i_bas1 = min(range(6), key=lambda i: prev["actuel"][i])
lo = R["livraison_offerte"]
ech = R["echantillons"]
stock = cash["stock"]
abo = cash["abonnements"]
plaid = next(p for p in prod if p["sku"] == "P05")
rideau = next(p for p in prod if p["sku"] == "P09")
kit = next(p for p in prod if p["sku"] == "P11")


# ---------- graphiques (SVG en ligne) ----------
def svg_cascade():
    rows = casc["postes"] + [{"libelle": "Ce qui reste à la boutique", "euros": casc["reste"]}]
    W, lh, x0, wbar = 680, 34, 300, 300
    H = lh * len(rows) + 30
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Sur 100 euros payés par un client, où va l\'argent">']
    cum = 0
    sx = wbar / 100
    out.append(f'<line x1="{x0}" x2="{x0}" y1="6" y2="{H - 22}" class="axe"/><line x1="{x0 + wbar}" x2="{x0 + wbar}" y1="6" y2="{H - 22}" class="grille"/>')
    for i, r in enumerate(rows):
        y = 10 + i * lh
        last = i == len(rows) - 1
        x = x0 + (0 if last else cum) * sx
        w = r["euros"] * sx
        cls = "barre-reste" if last else "barre-cout"
        tip = f'{r["libelle"]} : {nb(r["euros"], 1)} € sur 100 €'
        out.append(f'<g class="cible" data-tip="{e(tip)}"><rect x="{x0 - 245}" y="{y - 4}" width="{W - 5}" height="{lh}" fill="transparent"/>'
                   f'<text x="{x0 - 10}" y="{y + 16}" class="lib" text-anchor="end">{e(r["libelle"])}</text>'
                   f'<rect x="{x:.1f}" y="{y + 3}" width="{max(w, 2):.1f}" height="18" rx="3" class="{cls}"/>'
                   f'<text x="{x + w + 6:.1f}" y="{y + 17}" class="val{" fort" if last else ""}">{nb(r["euros"], 1)} €</text></g>')
        cum += r["euros"]
    out.append(f'<text x="{x0}" y="{H - 6}" class="tick">0 €</text><text x="{x0 + wbar}" y="{H - 6}" class="tick" text-anchor="end">100 € payés par le client</text>')
    out.append("</svg>")
    return "".join(out)


def svg_produits():
    rows = sorted(prod, key=lambda p: p["marge_ht"], reverse=True)
    W, lh, x0 = 680, 30, 190
    vmax = max(abs(p["marge_ht"]) for p in rows)
    neg = min(p["marge_ht"] for p in rows)
    span = vmax - neg
    wtot = W - x0 - 80
    zx = x0 + (-neg) / span * wtot
    H = lh * len(rows) + 30
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Marge sur un an par produit">']
    out.append(f'<line x1="{zx:.1f}" x2="{zx:.1f}" y1="4" y2="{H - 22}" class="axe"/>')
    for i, p in enumerate(rows):
        y = 8 + i * lh
        v = p["marge_ht"]
        w = abs(v) / span * wtot
        x = zx if v >= 0 else zx - w
        cls = "barre-pos" if v >= 0 else "barre-neg"
        tip = (f'{p["produit"]} : {eur(v)} de marge sur un an · {nb(p["unites_vendues"])} vendus · '
               f'{pct(p["taux_retour"])} retournés · {eur(p["marge_par_unite"], 2)} par unité')
        tx = x + w + 6 if v >= 0 else zx + 6  # montant négatif : à droite du zéro, dans l'espace libre
        anchor = "start"
        out.append(f'<g class="cible" data-tip="{e(tip)}"><rect x="0" y="{y - 3}" width="{W}" height="{lh}" fill="transparent"/>'
                   f'<text x="0" y="{y + 15}" class="lib" text-anchor="start">{e(p["produit"])}</text>'
                   f'<rect x="{x:.1f}" y="{y + 3}" width="{max(w, 2):.1f}" height="16" rx="3" class="{cls}"/>'
                   f'<text x="{tx:.1f}" y="{y + 15}" class="val" text-anchor="{anchor}">{eur(v)}</text></g>')
    out.append(f'<text x="{zx:.1f}" y="{H - 6}" class="tick" text-anchor="middle">0</text></svg>')
    return "".join(out)


def svg_tresorerie(H=300):
    a, b = prev["actuel"], prev["avec_actions"]
    sem = prev["semaines"]
    W, ml, mr, mt, mb = 680, 60, 120, 16, 40
    vals = a + b + [0, prev["solde_depart"]]
    lo_, hi_ = min(vals), max(vals)
    pad = (hi_ - lo_) * 0.08
    lo_, hi_ = lo_ - pad, hi_ + pad
    n = len(a)
    X = lambda i: ml + i * (W - ml - mr) / (n - 1)
    Y = lambda v: mt + (hi_ - v) / (hi_ - lo_) * (H - mt - mb)
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Solde bancaire prévu sur 13 semaines, avec et sans les actions">']
    pas = 50_000
    t = int(lo_ // pas) * pas
    while t <= hi_:
        if t >= lo_:
            out.append(f'<line x1="{ml}" x2="{W - mr}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" class="{"axe" if t == 0 else "grille"}"/>'
                       f'<text x="{ml - 8}" y="{Y(t) + 4:.1f}" class="tick" text-anchor="end">{nb(t / 1000)} k€</text>')
        t += pas
    out.append(f'<rect x="{ml}" y="{Y(0):.1f}" width="{W - ml - mr}" height="{Y(lo_) - Y(0):.1f}" class="zone-neg"/>')
    for i in range(0, n, 2):
        out.append(f'<text x="{X(i):.1f}" y="{H - 14}" class="tick" text-anchor="middle">{jour(sem[i])}</text>')
    for serie, cls in ((a, "ligne-2"), (b, "ligne-1")):
        pts = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(serie))
        out.append(f'<polyline points="{pts}" class="{cls}" fill="none"/>')
        for i, v in enumerate(serie):
            out.append(f'<circle cx="{X(i):.1f}" cy="{Y(v):.1f}" r="4" class="pt {cls}"/>')
    out.append(f'<text x="{X(n - 1) + 10:.1f}" y="{Y(b[-1]) + 4:.1f}" class="lib fort">Avec les actions</text>'
               f'<text x="{X(n - 1) + 10:.1f}" y="{Y(a[-1]) + 4:.1f}" class="lib">Sans rien changer</text>')
    # zones de survol par semaine
    for i in range(n):
        tip = f'Semaine du {jour(sem[i])} · sans rien changer : {eur(a[i])} · avec les actions : {eur(b[i])}'
        w = (W - ml - mr) / (n - 1)
        out.append(f'<rect class="cible survol-col" data-tip="{e(tip)}" x="{X(i) - w / 2:.1f}" y="{mt}" width="{w:.1f}" height="{H - mt - mb}" fill="transparent"/>')
    out.append("</svg>")
    return "".join(out)


# ---------- versions étroites (téléphone) : libellé au-dessus de la barre ----------
def svg_cascade_etroit():
    rows = casc["postes"] + [{"libelle": "Ce qui reste à la boutique", "euros": casc["reste"]}]
    W, lh, wbar = 360, 44, 290
    H = lh * len(rows) + 8
    sx = wbar / 100
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Sur 100 euros payés par un client, où va l\'argent">']
    cum = 0
    for i, r in enumerate(rows):
        y = i * lh
        last = i == len(rows) - 1
        x = 0 if last else cum * sx
        w = r["euros"] * sx
        out.append(f'<g class="cible" data-tip="{e(r["libelle"])} : {nb(r["euros"], 1)} € sur 100 €"><rect x="0" y="{y}" width="{W}" height="{lh}" fill="transparent"/>'
                   f'<text x="0" y="{y + 15}" class="lib{" fort" if last else ""}">{e(r["libelle"])}</text>'
                   f'<rect x="{x:.1f}" y="{y + 22}" width="{max(w, 2):.1f}" height="14" rx="3" class="{"barre-reste" if last else "barre-cout"}"/>'
                   f'<text x="{x + w + 6:.1f}" y="{y + 34}" class="val{" fort" if last else ""}">{nb(r["euros"], 1)}\u00a0€</text></g>')
        cum += r["euros"]
    out.append("</svg>")
    return "".join(out)


def svg_produits_etroit():
    rows = sorted(prod, key=lambda p: p["marge_ht"], reverse=True)
    W, lh = 360, 40
    vmax = max(p["marge_ht"] for p in rows)
    neg = min(p["marge_ht"] for p in rows)
    wtot = 270
    span = vmax - neg
    zx = (-neg) / span * wtot
    H = lh * len(rows) + 4
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Marge sur un an par produit">']
    for i, p in enumerate(rows):
        y = i * lh
        out.append(f'<line x1="{zx:.1f}" x2="{zx:.1f}" y1="{y + 17}" y2="{y + 34}" class="axe"/>')
        v = p["marge_ht"]
        w = abs(v) / span * wtot
        x = zx if v >= 0 else zx - w
        tx = x + w + 6 if v >= 0 else zx + 6
        out.append(f'<g class="cible" data-tip="{e(p["produit"])} : {eur(v)} sur un an"><rect x="0" y="{y}" width="{W}" height="{lh}" fill="transparent"/>'
                   f'<text x="0" y="{y + 13}" class="lib">{e(p["produit"])}</text>'
                   f'<rect x="{x:.1f}" y="{y + 19}" width="{max(w, 2):.1f}" height="13" rx="3" class="{"barre-pos" if v >= 0 else "barre-neg"}"/>'
                   f'<text x="{tx:.1f}" y="{y + 30}" class="val">{eur(v)}</text></g>')
    out.append("</svg>")
    return "".join(out)


def svg_tresorerie_etroit():
    a, b = prev["actuel"], prev["avec_actions"]
    sem = prev["semaines"]
    W, H, ml, mr, mt, mb = 360, 260, 46, 10, 10, 30
    lo_, hi_ = min(a + b + [0]), max(a + b)
    pad = (hi_ - lo_) * 0.08
    lo_, hi_ = lo_ - pad, hi_ + pad
    n = len(a)
    X = lambda i: ml + i * (W - ml - mr) / (n - 1)
    Y = lambda v: mt + (hi_ - v) / (hi_ - lo_) * (H - mt - mb)
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Solde bancaire prévu sur 13 semaines">']
    t = int(lo_ // 50_000) * 50_000
    while t <= hi_:
        if t >= lo_:
            out.append(f'<line x1="{ml}" x2="{W - mr}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" class="{"axe" if t == 0 else "grille"}"/>'
                       f'<text x="{ml - 6}" y="{Y(t) + 4:.1f}" class="tick" text-anchor="end">{nb(t / 1000)}\u00a0k€</text>')
        t += 50_000
    out.append(f'<rect x="{ml}" y="{Y(0):.1f}" width="{W - ml - mr}" height="{Y(lo_) - Y(0):.1f}" class="zone-neg"/>')
    for i in range(0, n, 4):
        out.append(f'<text x="{X(i):.1f}" y="{H - 8}" class="tick" text-anchor="{"start" if i == 0 else ("end" if i == n - 1 else "middle")}">{jour(sem[i])}</text>')
    for serie, cls in ((a, "ligne-2"), (b, "ligne-1")):
        out.append(f'<polyline points="{" ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(serie))}" class="{cls}" fill="none"/>')
        for i, v in enumerate(serie):
            out.append(f'<circle cx="{X(i):.1f}" cy="{Y(v):.1f}" r="3.5" class="pt {cls}"/>')
    w = (W - ml - mr) / (n - 1)
    for i in range(n):
        out.append(f'<rect class="cible" data-tip="Semaine du {jour(sem[i])} · sans rien changer : {eur(a[i])} · avec les actions : {eur(b[i])}" x="{X(i) - w / 2:.1f}" y="{mt}" width="{w:.1f}" height="{H - mt - mb}" fill="transparent"/>')
    out.append("</svg>")
    return "".join(out)


def deux_formats(large, etroit):
    return f'<div class="v-large">{large}</div><div class="v-etroit">{etroit}</div>'


# ---------- tableaux ----------
def table_canaux():
    ordre = ["Meta - prospection", "Google Shopping", "Meta - retargeting", "Google - marque", "Emailing", "Amazon", "Direct / SEO"]
    lignes = []
    for c in ordre:
        r = canaux[c]
        ann = nb(r["roas_annonce_plateforme"], 1) if r.get("roas_annonce_plateforme") == r.get("roas_annonce_plateforme") and r.get("roas_annonce_plateforme") else "–"
        reel = nb(r["roas_dernier_clic"], 1) if r.get("roas_dernier_clic") == r.get("roas_dernier_clic") and r.get("roas_dernier_clic") and c != "Emailing" else "–"
        pm = nb(r["roas_point_mort"], 1) if r["pub"] > 0 and c != "Emailing" else "–"
        cls = ' class="perte"' if r["marge"] < 0 else ""
        lignes.append(f"<tr{cls}><th scope='row'>{e(c)}</th><td>{eur(r['pub'])}</td><td>{ann}</td><td>{reel}</td><td>{pm}</td><td>{eur(r['marge'])}</td></tr>")
    return ("<table class='t'><thead><tr><th>Canal</th><th>Pub HT</th><th>ROAS annoncé par la plateforme</th><th>ROAS mesuré dans Shopify</th>"
            "<th>ROAS pour ne pas perdre d'argent</th><th>Marge après pub</th></tr></thead><tbody>" + "".join(lignes) + "</tbody></table>")


def table_produits():
    lignes = "".join(
        f"<tr{' class=perte' if p['marge_ht'] < 0 else ''}><th scope='row'>{e(p['produit'])}</th><td>{nb(p['unites_vendues'])}</td><td>{pct(p['taux_retour'])}</td>"
        f"<td>{eur(p['ca_ht'])}</td><td>{eur(p['marge_ht'])}</td><td>{eur(p['marge_par_unite'], 2)}</td></tr>"
        for p in sorted(prod, key=lambda p: p["marge_ht"], reverse=True))
    return ("<table class='t'><thead><tr><th>Produit</th><th>Unités</th><th>Retours</th><th>CA HT</th><th>Marge HT</th><th>Par unité</th></tr></thead><tbody>"
            + lignes + "</tbody></table>")


def table_treso():
    sem = prev["semaines"]
    lignes = "".join(f"<tr{' class=perte' if prev['actuel'][i] < 0 else ''}><th scope='row'>{jour(s)}</th><td>{eur(prev['actuel'][i])}</td><td>{eur(prev['avec_actions'][i])}</td></tr>"
                     for i, s in enumerate(sem))
    return "<table class='t'><thead><tr><th>Semaine du</th><th>Sans rien changer</th><th>Avec les actions</th></tr></thead><tbody>" + lignes + "</tbody></table>"


ACTIONS = [
    ("Virer le solde PayPal sur le compte et activer le virement automatique", "PayPal", f"{eur(pp)} tout de suite", "10 minutes", "Dirigeante"),
    ("Demander le remboursement de la facture F-2026-0477 payée deux fois", "Confection Atlantique", f"{eur(doublon)}", "1 email", "Cabinet ou dirigeante"),
    ("Vendre en vente privée l'excédent de plaids, rideaux et coussins", "Stock", f"≈ {eur(stock['cash_liberable_3_mois'])} d'ici fin février", "2 semaines", "Dirigeante"),
    ("Payer le solde de la collection en deux fois (26/02 et 26/03)", "Fournisseur", f"{eur(next(a['effet_13_semaines'] for a in prev['actions'] if 'collection' in a['action']))} décalés d'un mois", "1 appel", "Dirigeante"),
    ("Couper la moitié de la prospection Meta pendant 6 semaines, et mesurer", "Publicité", f"{eur(next(a['effet_13_semaines'] for a in prev['actions'] if 'Meta' in a['action']), signe=True)} sur 13 semaines, et la vraie réponse", "1 jour", "Dirigeante ou agence"),
]


# ---------- page ----------
CSS = """
:root{--page:#f9f9f9;--surface:#fff;--ink:#191919;--ink2:#666;--grille:#e7e7e7;--axe:#c2c2c2;--bord:rgba(11,11,11,.10);
--s1:#257de0;--s2:#f47230;--neg:#ec4647;--negbg:rgba(236,70,71,.07);--ok:#006c10;--accent:#1757ac;color-scheme:light}
@media (prefers-color-scheme:dark){:root{--page:#0b0b0b;--surface:#191919;--ink:#efefef;--ink2:#9c9c9c;--grille:#303030;--axe:#474747;
--bord:rgba(255,255,255,.10);--s1:#338ced;--s2:#e76624;--neg:#eb6263;--negbg:rgba(235,98,99,.10);--ok:#53c556;--accent:#84b9f3;color-scheme:dark}}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--page);color:var(--ink);font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.bandeau{background:var(--ink);color:var(--page);font-size:13px;text-align:center;padding:7px 12px}
main{max-width:780px;margin:0 auto;padding:0 18px 60px}
header{padding:30px 0 0}h1{font-size:clamp(28px,5.4vw,40px);line-height:1.15;margin:0 0 14px;letter-spacing:-.01em}
.chapo{font-size:18px;color:var(--ink2);margin:0 0 6px}
h2{font-size:24px;line-height:1.25;margin:52px 0 6px;letter-spacing:-.01em}h3{font-size:18px;margin:26px 0 4px}
.surtitre{font-size:12.5px;text-transform:uppercase;letter-spacing:.08em;color:var(--ink2);margin:52px 0 -44px;font-weight:600}
p{margin:10px 0}.gris{color:var(--ink2)}.petit{font-size:14px}
.kpis{display:grid;grid-template-columns:repeat(2,1fr);gap:12px;margin:26px 0 6px}
@media(min-width:700px){.kpis{grid-template-columns:repeat(4,1fr)}}
.kpi{background:var(--surface);border:1px solid var(--bord);border-radius:12px;padding:14px 14px 12px}
.kpi b{display:block;font-size:26px;line-height:1.15;letter-spacing:-.01em;font-variant-numeric:tabular-nums}
.kpi span{display:block;font-size:13.5px;color:var(--ink2);margin-top:4px;line-height:1.35}.kpi.neg b{color:var(--neg)}
.carte{background:var(--surface);border:1px solid var(--bord);border-radius:14px;padding:18px 18px 10px;margin:16px 0}
.citation{border-left:3px solid var(--s1);padding:2px 0 2px 14px;font-size:18px;margin:16px 0}
svg{width:100%;height:auto;display:block;font-family:inherit;overflow:visible}
svg .lib{font-size:13px;fill:var(--ink)}svg .lib.fort,svg .val.fort{font-weight:700}svg .val{font-size:12.5px;fill:var(--ink);font-variant-numeric:tabular-nums}
svg .tick{font-size:11.5px;fill:var(--ink2)}svg .grille{stroke:var(--grille);stroke-width:1}svg .axe{stroke:var(--axe);stroke-width:1.2}
.barre-cout{fill:var(--axe)}.barre-reste,.barre-pos{fill:var(--s1)}.barre-neg{fill:var(--neg)}
.ligne-1{stroke:var(--s1);stroke-width:2.5}.ligne-2{stroke:var(--s2);stroke-width:2;stroke-dasharray:6 4}
.pt{stroke:var(--surface);stroke-width:2}.pt.ligne-1{fill:var(--s1)}.pt.ligne-2{fill:var(--s2);stroke-dasharray:none}
.zone-neg{fill:var(--negbg)}.cible:hover rect:not([fill=transparent]){opacity:.82}
.legende{display:flex;gap:18px;flex-wrap:wrap;font-size:13.5px;color:var(--ink2);margin:6px 0 4px}
.legende i{display:inline-block;width:18px;height:0;border-top:3px solid var(--s1);vertical-align:middle;margin-right:6px}
.legende i.l2{border-top:3px dashed var(--s2)}
#tip{position:fixed;pointer-events:none;background:var(--ink);color:var(--page);font-size:13px;line-height:1.4;padding:7px 10px;border-radius:8px;max-width:290px;opacity:0;transition:opacity .1s;z-index:9}
details{margin:8px 0 10px}summary{cursor:pointer;color:var(--accent);font-size:14.5px;font-weight:600}
.t{width:100%;border-collapse:collapse;font-size:13.5px;font-variant-numeric:tabular-nums;margin:8px 0}
.t th,.t td{padding:6px 6px;border-bottom:1px solid var(--grille);text-align:right;vertical-align:top}.t th:first-child,.t td:first-child{text-align:left}
.t thead th{font-size:12px;color:var(--ink2);font-weight:600}.t tr.perte th,.t tr.perte td{color:var(--neg)}
.defile{overflow-x:auto}
.liste{padding-left:0;list-style:none;margin:10px 0}.liste li{padding:10px 0;border-bottom:1px solid var(--grille)}
.liste li{display:flex;justify-content:space-between;align-items:baseline;gap:14px}.montant{font-weight:700;font-variant-numeric:tabular-nums;white-space:nowrap}
.actions{counter-reset:a;list-style:none;padding:0}.actions li{counter-increment:a;position:relative;padding:12px 0 12px 42px;border-bottom:1px solid var(--grille)}
.actions li:before{content:counter(a);position:absolute;left:0;top:12px;width:28px;height:28px;border-radius:50%;background:var(--s1);color:#fff;font-weight:700;text-align:center;line-height:28px;font-size:14px}
.actions .meta{display:block;font-size:13.5px;color:var(--ink2)}
.sources{display:grid;grid-template-columns:1fr;gap:8px;margin:12px 0}@media(min-width:620px){.sources{grid-template-columns:1fr 1fr}}
.source{background:var(--surface);border:1px solid var(--bord);border-radius:10px;padding:10px 12px;font-size:14.5px}.source small{display:block;color:var(--ink2)}
.apercu{display:block;border:1px solid var(--bord);border-radius:10px;overflow:hidden;box-shadow:0 6px 24px rgba(0,0,0,.08);max-width:520px;margin:14px auto}
.apercu img{width:100%;display:block}
.boutons{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0}
.btn{display:inline-block;padding:10px 16px;border-radius:10px;text-decoration:none;font-weight:600;font-size:15px;border:1px solid var(--bord);color:var(--ink);background:var(--surface)}
.btn.plein{background:var(--s1);color:#fff;border-color:var(--s1)}
.deux{display:grid;grid-template-columns:1fr;gap:12px}@media(min-width:640px){.deux{grid-template-columns:1fr 1fr}}
.ok{color:var(--ok);font-weight:700}
.fin{background:var(--surface);border:1px solid var(--bord);border-radius:16px;padding:22px;margin-top:50px}
.v-etroit{display:none}@media(max-width:560px){.v-large{display:none}.v-etroit{display:block}}
.surtitre-haut{font-size:12.5px;text-transform:uppercase;letter-spacing:.08em;color:var(--ink2);font-weight:600;margin:0 0 10px}
.trois{display:grid;grid-template-columns:1fr;gap:10px;margin:14px 0 8px}@media(min-width:640px){.trois{grid-template-columns:repeat(3,1fr)}}
.centre{justify-content:center}.separe{border-top:1px solid var(--grille);padding-top:40px;margin-top:60px}
details.carte{padding:12px 18px}details.carte[open]{padding-bottom:14px}
footer{max-width:780px;margin:0 auto;padding:0 18px 40px;font-size:13px;color:var(--ink2)}
"""

JS = """
const tip=document.getElementById('tip');
function show(t,x,y){tip.textContent=t;tip.style.opacity=1;const r=tip.getBoundingClientRect();
let L=x+14,T=y+14;if(L+r.width>innerWidth-8)L=x-r.width-14;if(T+r.height>innerHeight-8)T=y-r.height-14;tip.style.left=Math.max(8,L)+'px';tip.style.top=Math.max(8,T)+'px'}
document.querySelectorAll('[data-tip]').forEach(el=>{
el.addEventListener('mousemove',ev=>show(el.dataset.tip,ev.clientX,ev.clientY));
el.addEventListener('mouseleave',()=>tip.style.opacity=0);
el.addEventListener('click',ev=>{show(el.dataset.tip,ev.clientX,ev.clientY);setTimeout(()=>tip.style.opacity=0,2600)})});
"""


def _lignes(h):
    import re
    return re.sub(r"<li>(.*?)<span class=['\"]montant['\"]>", r"<li><span>\1</span><span class='montant'>", h)


def page():
    a_pp, a_dbl = eur(pp), eur(doublon)
    sem_bas1 = jour(prev["semaines"][i_bas1])
    controles = "".join(f"<li><span class='ok'>✓</span> {e(c['controle'])}</li>" for c in R["controles"])
    abo_lignes = "".join(f"<li>{e(a['libelle'])} <span class='gris'>· {e(a['remarque'])}</span><span class='montant'>{eur(a['mensuel_ht'] * 12)}/an</span></li>" for a in abo["lignes"])
    stock_lignes = "".join(f"<li>{e(s['produit'])} <span class='gris'>· {nb(s['stock_unites'])} en stock, soit {nb(s['mois_de_stock'], 1)} mois de ventes</span><span class='montant'>{eur(s['excedent_valeur_ht'])}</span></li>" for s in stock["lignes"])
    actions = "".join(f"<li><b>{e(t)}</b><span class='meta'>{e(q)} · {e(eff)}</span></li>" for t, _, q, eff, qui in ACTIONS)
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Bilan rentabilité &amp; cash d'une boutique en ligne · exemple pour cabinets comptables</title>
<meta name="description" content="Exemple complet, sur une boutique fictive : la marge réelle par commande, par produit et par canal, l'argent qui dort et la trésorerie à 13 semaines. Livré en 10 jours, sous le nom du cabinet.">
<meta property="og:title" content="Une boutique à 2 M€ de CA, et jamais d'argent sur le compte : l'exemple complet">
<meta property="og:description" content="Ce qu'un cabinet peut livrer à un client e-commerce à partir des exports de son logiciel comptable (Pennylane, Cegid, ACD…) et de Shopify.">
<style>{CSS}</style></head><body>
<div class="bandeau">Exemple fictif : la boutique, ses chiffres et le cabinet sont inventés. La méthode et les calculs sont réels.</div>
<main>
<header>
<p class="surtitre-haut">Pour les cabinets comptables · clients e-commerce</p>
<h1>Une mission de conseil pour vos clients e-commerce, livrée sous votre nom.</h1>
<p class="chapo">Exemple sur une boutique fictive à {nb(R['ca_ttc'] / 1e6, 1)}&nbsp;M€ de chiffre d'affaires, qui « vend plus mais n'a jamais d'argent sur le compte ».</p>
<div class="kpis">
<div class="kpi"><b>{nb(casc['reste'], 1)}&nbsp;€</b><span>restent à la boutique sur 100&nbsp;€ payés</span></div>
<div class="kpi neg"><b>1 sur {round(1 / R['commandes_a_perte'])}</b><span>commande fait perdre de l'argent</span></div>
<div class="kpi"><b>{eur(immediat)}</b><span>récupérables tout de suite</span></div>
<div class="kpi neg"><b>{eur(bas_actuel)}</b><span>prévus en mars sans action</span></div>
</div>
</header>

<h2>Ce que votre client reçoit</h2>
<p>Une page à l'en-tête du cabinet : un montant, cinq actions, sa trésorerie semaine par semaine.</p>
<a class="apercu" href="bilan-brume-et-lin.pdf"><img src="bilan-apercu.png" alt="Aperçu du Bilan d'une page remis au client, à l'en-tête du cabinet"></a>
<div class="boutons centre"><a class="btn plein" href="bilan-brume-et-lin.pdf">Ouvrir le Bilan (PDF)</a><a class="btn" href="Bilan_calculs.xlsx">Le fichier de calcul</a></div>

<h2>Ce que ça demande au cabinet</h2>
<div class="trois">
<div class="kpi"><b>≈ 1&nbsp;h</b><span>de votre temps : choisir le client, m'envoyer 6 exports (votre logiciel comptable : Pennylane, Cegid, ACD…, plus Shopify et la pub), présenter le Bilan</span></div>
<div class="kpi"><b>590 - 990&nbsp;€</b><span>HT, facturés par vous à votre client (repère)</span></div>
<div class="kpi"><b>10 jours</b><span>sans accès à vos outils, sous accord de confidentialité</span></div>
</div>
<p class="petit gris">Je ne fais ni tenue comptable, ni conseil fiscal ou juridique : je travaille pour le cabinet, pas à côté de lui.</p>
<div class="fin">
<p style="margin-top:0"><b>Le premier est offert.</b> Choisissez un client e-commerce : je fais son Bilan gratuitement, vous jugez sur pièce.</p>
<p class="petit gris" style="margin-bottom:4px">Pour en parler, répondez simplement au message qui vous a amené ici.</p><div class="boutons"><a class="btn" href="#detail">Voir le détail de l'analyse</a></div>
</div>

<h2 id="detail" class="separe">Le détail, pour vérifier</h2>
<p class="gris">Brume &amp; Lin (fictive) vend du linge en lin sur Shopify et Amazon : {nb(R['commandes'])} commandes en un an, 4 salariés, comptabilité tenue par le cabinet. Cinq constats, chacun avec son montant.</p>

<h3>① Sur 100&nbsp;€ payés, il en reste {nb(casc['reste'], 1)}</h3>
<div class="carte">{deux_formats(svg_cascade(), svg_cascade_etroit())}
<details><summary>Comment c'est calculé</summary><p class="petit">Pour chaque commande : le prix payé, moins la TVA, le coût d'achat, l'expédition réelle au poids et l'emballage, les frais Stripe, PayPal ou Amazon, le coût net des retours et la pub du canal qui a amené la commande. La pub et les retours pèsent ensemble {nb(casc['postes'][4]['euros'] + casc['postes'][5]['euros'], 0)}&nbsp;€, presque autant que le lin lui-même.</p></details></div>

<h3>② Trois produits perdent de l'argent à chaque vente</h3>
<div class="carte"><div class="legende"><span><i></i>Marge positive</span><span><i style="border-color:var(--neg)"></i>Marge négative</span></div>{deux_formats(svg_produits(), svg_produits_etroit())}
<details><summary>Pourquoi, et que faire</summary><p class="petit">Le plaid ({pct(plaid['taux_retour'])} de retours, 2,6&nbsp;kg à expédier) et le rideau ({pct(rideau['taux_retour'])} de retours, souvent une erreur de taille) sont aussi ceux que Meta met en avant. Le kit d'échantillons à 9&nbsp;€ part avec la livraison offerte. Pistes : un guide des tailles, une livraison payante pour le plaid, un kit remboursé sur la première commande.</p><div class="defile">{table_produits()}</div></details></div>

<h3>③ La prospection Meta perd {eur(-meta['marge'])} par an</h3>
<p>Meta annonce {nb(meta['roas_annonce_plateforme'], 1)}&nbsp;€ de ventes par euro dépensé. Shopify en mesure {nb(meta['roas_dernier_clic'], 1)}. Il en faut {nb(meta['roas_point_mort'], 1)} pour ne pas perdre d'argent.</p>
<details class="carte"><summary>Tous les canaux</summary><div class="defile">{table_canaux()}</div><p class="petit gris">Shopify sous-estime un peu la pub, Meta la surestime : la vraie réponse vient d'un test de 6 semaines à budget réduit.</p></details>

<h3>④ {eur(immediat)} dorment, plus {eur(stock['valeur_dormante_ht'])} de stock en trop</h3>
<div class="carte"><ul class="liste">
<li><b>Solde PayPal jamais viré</b><span class="montant">{a_pp}</span></li>
<li><b>Facture fournisseur payée deux fois</b><span class="montant">{a_dbl}</span></li>
<li><b>Six abonnements inutiles</b><span class="montant">{eur(abo['annuel_ht'])}/an</span></li>
<li><b>Stock au-delà de 4 mois de ventes</b><span class="montant">{eur(stock['valeur_dormante_ht'])}</span></li>
</ul>
<details><summary>Le détail et comment c'est trouvé</summary><ul class="liste petit">{stock_lignes}{abo_lignes}</ul><p class="petit"><b>PayPal :</b> encaissements moins remboursements et virements ; dernier virement le {jour(cash['paypal']['dernier_virement'])}, à la main. <b>Doublon :</b> au grand livre, une même facture (F-2026-0477) réglée deux fois au 401, le 30 sept. et le 6 oct. <b>Stock :</b> unités en stock divisées par les ventes mensuelles nettes. <b>Livraison offerte :</b> les commandes de 60 à 79&nbsp;€ ne rapportent que {eur(lo['marge_moyenne_60_79_ht'], 2)} en moyenne.</p></details></div>

<h3>⑤ Le compte passe sous zéro mi-janvier, puis à {eur(bas_actuel)} en mars</h3>
<div class="carte"><div class="legende"><span><i></i>Avec les actions</span><span><i class="l2"></i>Sans rien changer</span></div>{deux_formats(svg_tresorerie(), svg_tresorerie_etroit())}
<details><summary>Pourquoi, et les hypothèses</summary><p class="petit">L'acompte de la collection de printemps, le transporteur et la TVA de décembre tombent du 11 au 20 janvier, puis le solde de la collection fin février. Avec les cinq actions, le compte ne descend pas sous {eur(prev['point_bas']['min_avec_actions'])}.</p><ul class="petit">{''.join(f'<li>{e(h)}</li>' for h in prev['hypotheses'])}<li>Solde de départ : {eur(prev['solde_depart'])} au 11 décembre 2026.</li></ul><div class="defile">{table_treso()}</div></details></div>

<h3>Les cinq actions</h3>
<ol class="actions">{actions}</ol>

<details class="carte"><summary>Les contrôles et les limites</summary><ul class="liste petit">{controles}</ul>
<p class="petit gris">Calculs en SQL et Python, relançables. Les données sont simulées. Sur un vrai dossier, le FEC ne donne pas les échéances : il faut aussi la balance âgée et les relevés bancaires.</p></details>

<div class="fin">
<h2 style="margin-top:0">Et sur un de vos dossiers ?</h2>
<p>Je fais le premier Bilan gratuitement, sur le client e-commerce de votre choix.</p>
<p>Pour en parler, répondez simplement au message qui vous a amené ici.</p>
</div>
</main>
<footer>Exemple fictif construit pour illustrer une méthode. « Brume &amp; Lin », « cabinet Horizon » et leurs fournisseurs n'existent pas. Toute ressemblance serait fortuite.</footer>
<div id="tip" role="tooltip"></div>
<script>{JS}</script>
</body></html>"""


PAGE = page


# ---------- Bilan d'une page (remis au client, au nom du cabinet) ----------
def bilan():
    act = "".join(f"<tr><td class='n'>{i + 1}</td><td>{e(t)}</td><td class='m'>{e(q)}</td></tr>" for i, (t, _, q, _, _) in enumerate(ACTIONS))
    pertes = "".join(f"<li>{e(p['produit'])} : <b>{eur(p['marge_ht'])}</b> sur un an" + (f" ({pct(p['taux_retour'])} de retours)" if p['taux_retour'] > 0.01 else " (envoyé gratuitement)") + "</li>" for p in sorted(perdants, key=lambda p: p['marge_ht']))
    return f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><style>
@page{{size:A4;margin:0}}*{{box-sizing:border-box}}body{{margin:0;font:9.4pt/1.38 system-ui,"Segoe UI",Roboto,sans-serif;color:#191919}}
.p{{width:210mm;height:297mm;padding:13mm 14mm 9mm;display:flex;flex-direction:column}}
.tete{{display:flex;justify-content:space-between;align-items:flex-end;border-bottom:2px solid #191919;padding-bottom:8px}}
.cab{{font-weight:800;font-size:13pt;letter-spacing:.02em}}.cab small{{display:block;font-weight:400;font-size:8.5pt;color:#666;letter-spacing:0}}
.tit{{text-align:right;font-size:9pt;color:#666}}.tit b{{display:block;color:#191919;font-size:12.5pt}}
h1{{font-size:17pt;line-height:1.15;margin:11px 0 3px}}.sous{{color:#555;margin:0 0 6px}}
.k{{display:grid;grid-template-columns:repeat(4,1fr);gap:7px;margin:6px 0 4px}}.k div{{border:1px solid #ddd;border-radius:8px;padding:8px 9px}}
.k b{{display:block;font-size:14pt;line-height:1.1}}.k span{{font-size:8.3pt;color:#555;display:block;margin-top:3px;line-height:1.25}}.k .r b{{color:#c62f30}}
h2{{font-size:10.6pt;margin:9px 0 3px;border-bottom:1px solid #ddd;padding-bottom:3px}}ul{{margin:4px 0;padding-left:16px}}li{{margin:2px 0}}
table{{width:100%;border-collapse:collapse}}td{{padding:3px 4px;border-bottom:1px solid #eee;vertical-align:top}}td.n{{width:18px;font-weight:800;color:#1757ac}}td.m{{text-align:right;white-space:nowrap;font-weight:600}}
.cols{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}
.graph{{flex:1;min-height:0;display:flex;align-items:flex-end}}.pied{{margin-top:6px;font-size:7.4pt;color:#777;border-top:1px solid #ddd;padding-top:5px}}
.tag{{display:inline-block;background:#191919;color:#fff;font-size:7.5pt;padding:1px 6px;border-radius:4px;margin-left:6px;vertical-align:middle}}
</style></head><body><div class="p">
<div class="tete"><div class="cab">CABINET HORIZON<small>Expertise comptable · Nantes</small></div>
<div class="tit"><b>Bilan rentabilité &amp; cash</b>Brume &amp; Lin · au 11 décembre 2026<span class="tag">EXEMPLE FICTIF</span></div></div>
<h1>{eur(immediat)} à récupérer cette semaine, et un découvert à éviter en mars.</h1>
<p class="sous">Analyse des {nb(R['commandes'])} commandes du {R['periode']}, croisées avec la comptabilité, la publicité, les retours, PayPal et le stock.</p>
<div class="k"><div><b>{nb(casc['reste'], 1)}&nbsp;€</b><span>restent sur 100&nbsp;€ payés, avant loyer et salaires</span></div>
<div class="r"><b>{pct(R['commandes_a_perte'])}</b><span>des commandes font perdre de l'argent</span></div>
<div class="r"><b>{eur(meta['marge'])}</b><span>par an : la prospection Meta, une fois ses coûts réels comptés</span></div>
<div class="r"><b>{eur(bas_actuel)}</b><span>solde prévu en mars si rien ne change</span></div></div>
<h2>Vos cinq actions</h2><table>{act}</table>
<div class="cols"><div><h2>Ce qui coûte de l'argent</h2><ul>{pertes}
<li>Prospection Meta : rapporte {nb(meta['roas_dernier_clic'], 1)}&nbsp;€ par euro, il en faut {nb(meta['roas_point_mort'], 1)}</li>
<li>Commandes de 60 à 79&nbsp;€ livrées gratuitement : {eur(lo['marge_moyenne_60_79_ht'], 2)} de marge en moyenne</li></ul></div>
<div><h2>L'argent qui dort</h2><ul><li>Solde PayPal non viré : <b>{eur(pp)}</b></li><li>Facture F-2026-0477 payée deux fois : <b>{eur(doublon)}</b></li>
<li>Abonnements inutiles : <b>{eur(abo['annuel_ht'])}</b> par an</li><li>Stock au-delà de 4 mois de ventes : <b>{eur(stock['valeur_dormante_ht'])}</b> au prix d'achat</li></ul></div></div>
<h2>Votre trésorerie, semaine par semaine</h2>
<p style="margin:4px 0">Sans rien changer : {eur(prev['actuel'][i_bas1])} la semaine du {jour(prev['semaines'][i_bas1])} (acompte de collection, transporteur et TVA en dix jours), puis {eur(bas_actuel)} en mars après le solde de la collection. <b>Avec les cinq actions, le compte ne descend pas sous {eur(prev['point_bas']['min_avec_actions'])}.</b></p>
<div class="graph">{svg_tresorerie(320).replace('class="cible survol-col"', 'class="x"')}</div>
<div class="pied">Exemple fictif : Brume &amp; Lin et le cabinet Horizon n'existent pas, les données sont simulées. Ce bilan relève de l'analyse de gestion ; il ne constitue ni un conseil fiscal ni un conseil juridique. Détail des calculs et contrôles dans le fichier joint.</div>
</div></body></html>"""


BILAN_CSS_SVG = """<style>svg .lib{font-size:13px;fill:#191919}svg .lib.fort{font-weight:700}svg .tick{font-size:11px;fill:#666}
svg .grille{stroke:#e7e7e7}svg .axe{stroke:#c2c2c2;stroke-width:1.2}.zone-neg{fill:rgba(236,70,71,.07)}
.ligne-1{stroke:#257de0;stroke-width:2.5}.ligne-2{stroke:#f47230;stroke-width:2;stroke-dasharray:6 4}.pt{stroke:#fff;stroke-width:2}
.pt.ligne-1{fill:#257de0}.pt.ligne-2{fill:#f47230;stroke-dasharray:none}svg{width:100%;height:auto}</style>"""


def main():
    SITE.mkdir(exist_ok=True)
    (SITE / "index.html").write_text(_lignes(page()), encoding="utf-8")
    b = bilan().replace("</head>", BILAN_CSS_SVG + "</head>")
    (SITE / "bilan.html").write_text(b, encoding="utf-8")
    shutil.copy(RACINE / "sortie" / "Bilan_calculs.xlsx", SITE / "Bilan_calculs.xlsx")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": 794, "height": 1123}, device_scale_factor=2)
        pg.goto((SITE / "bilan.html").as_uri())
        pg.pdf(path=str(SITE / "bilan-brume-et-lin.pdf"), format="A4", print_background=True)
        pg.screenshot(path=str(SITE / "bilan-apercu.png"), full_page=False)
        br.close()
    (SITE / "bilan.html").unlink()
    print("site construit :", [f.name for f in SITE.iterdir()])


if __name__ == "__main__":
    main()
