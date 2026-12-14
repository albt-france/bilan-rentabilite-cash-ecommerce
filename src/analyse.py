"""Calcule le Bilan rentabilité & cash à partir des exports de data/.

Sorties : sortie/resultats.json (lu par la page), sortie/Bilan_calculs.xlsx (le fichier de travail
que le cabinet peut ouvrir) et la liste des contrôles de cohérence.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

RACINE = Path(__file__).resolve().parents[1]
DATA, SQL, SORTIE = RACINE / "data", RACINE / "sql", RACINE / "sortie"
DATE_BILAN = dt.date(2026, 12, 11)
SOLDE_BANQUE = 58_400.0  # solde du compte courant au 11/12/2026 (relevé bancaire, fictif)
PREMIERE_SEMAINE = dt.date(2026, 12, 14)
REASSORT = 0.75  # part des ventes rachetée aux fournisseurs (le reste sort du stock existant)


def charger() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    for f in DATA.glob("*.csv"):
        nom = f.stem.replace("-", "_").replace("stock_30_11_2026", "stock")
        if nom == "grand_livre_extrait_fec":
            nom = "grand_livre"
        con.execute(f"create table {nom} as select * from read_csv('{f.as_posix()}', delim=';', header=true)")
    for f in sorted(SQL.glob("*.sql")):
        con.execute(f.read_text(encoding="utf-8"))
    return con


def r0(x):
    return int(round(float(x)))


def cascade(m: pd.DataFrame) -> dict:
    """Sur 100 € payés par le client (TTC), où va l'argent."""
    ttc = m.total_ttc.sum()
    k = 100 / ttc
    tva = (ttc - m.ca_ht.sum()) * k
    postes = [
        ("TVA reversée à l'État", tva),
        ("Coût des produits", m.cout_produits_ht.sum() * k),
        ("Livraison et emballage", m.livraison_emballage_ht.sum() * k),
        ("Frais de paiement et commission Amazon", m.frais_paiement_ht.sum() * k),
        ("Retours (remboursements, étiquettes, invendus)", m.cout_net_retours_ht.sum() * k),
        ("Publicité", m.pub_ht.sum() * k),
    ]
    reste = 100 - sum(v for _, v in postes)
    return {"postes": [{"libelle": l, "euros": round(v, 1)} for l, v in postes], "reste": round(reste, 1)}


def par_produit(con) -> pd.DataFrame:
    p = con.execute("select * from marge_produit").df()
    p["marge_ht"] = p.ca_ht - p.cout_produits_ht - p.livraison_ht - p.frais_paiement_ht - p.cout_net_retours_ht - p.pub_ht
    p["marge_pct"] = p.marge_ht / p.ca_ht
    p["marge_par_unite"] = p.marge_ht / p.unites_vendues
    return p.sort_values("marge_ht", ascending=False)


def par_canal(m: pd.DataFrame, pub: pd.DataFrame) -> pd.DataFrame:
    g = m.groupby("canal").agg(commandes=("commande", "count"), ca_ttc=("total_ttc", "sum"), ca_ht=("ca_ht", "sum"),
                               marge_avant_pub=("marge_avant_pub_ht", "sum"), pub=("pub_ht", "sum"), marge=("marge_ht", "sum"))
    plat = pub.groupby("canal").ca_attribue_par_la_plateforme_ttc.sum()
    g["roas_annonce_plateforme"] = plat / g.pub
    g["roas_dernier_clic"] = g.ca_ttc / g.pub
    g.loc[g.pub == 0, ["roas_annonce_plateforme", "roas_dernier_clic"]] = np.nan
    g.loc["Emailing", "roas_annonce_plateforme"] = np.nan
    g["marge_pct"] = g.marge / g.ca_ht
    g["roas_point_mort"] = g.ca_ttc / g.marge_avant_pub  # ROAS à partir duquel la pub ne perd plus d'argent
    return g.sort_values("marge")


def livraison_offerte(m: pd.DataFrame) -> dict:
    s = m[(m.canal != "Amazon") & (m.port_facture_ttc == 0)]
    tranche = s[(s.sous_total_ttc >= 60) & (s.sous_total_ttc < 79)]
    return {
        "commandes_60_79": len(tranche),
        "part_des_commandes_boutique": round(len(tranche) / len(m[m.canal != "Amazon"]), 3),
        "cout_livraison_offerte_60_79_ht": r0(tranche.livraison_emballage_ht.sum()),
        "marge_moyenne_60_79_ht": round(float(tranche.marge_ht.mean()), 2),
        "marge_moyenne_79_plus_ht": round(float(s[s.sous_total_ttc >= 79].marge_ht.mean()), 2),
    }


def echantillons(con, m: pd.DataFrame) -> dict:
    seul = con.execute("""
        select commande from shopify_lignes group by commande
        having count(*) = 1 and max(sku) = 'P11'""").df().commande
    s = m[m.commande.isin(seul)]
    return {"commandes": len(s), "marge_totale_ht": r0(s.marge_ht.sum()), "marge_par_commande_ht": round(float(s.marge_ht.mean()), 2)}


def cash_qui_dort(con, prod: pd.DataFrame) -> dict:
    paypal = con.execute("select sum(montant) from paypal_transactions").fetchone()[0]
    dernier_virement = con.execute("select max(date) from paypal_transactions where type = 'virement vers banque'").fetchone()[0]
    doublons = con.execute("select * from paiements_en_double").df()
    ab = con.execute("select * from abonnements_preleves").df()
    a_couper = ab[ab.remarque.fillna("").str.len() > 0 & ~ab.libelle.str.startswith("Suite")]
    a_couper = ab[ab.remarque.fillna("").ne("") & ~ab.libelle.str.startswith("Suite bureautique")]
    stock = con.execute("""
        select s.sku, p.produit, s.stock_unites, p.cout_ht,
               v.unites_nettes / 12.0 as ventes_mensuelles
        from stock s join produits p using (sku)
        join (select l.sku, sum(l.quantite) - coalesce(max(r.q), 0) as unites_nettes
              from shopify_lignes l
              left join (select sku, sum(quantite) as q from shopify_retours where etat = 'remis en stock' group by 1) r using (sku)
              group by 1) v using (sku)""").df()
    stock["mois_de_stock"] = stock.stock_unites / stock.ventes_mensuelles
    stock["valeur_ht"] = stock.stock_unites * stock.cout_ht
    stock["excedent_unites"] = (stock.stock_unites - 4 * stock.ventes_mensuelles).clip(lower=0).round()
    stock["excedent_valeur_ht"] = stock.excedent_unites * stock.cout_ht
    dormant = stock[stock.mois_de_stock > 9].sort_values("excedent_valeur_ht", ascending=False)
    # Déstockage de l'excédent à -40 % du prix TTC, en ligne : cash libéré net de TVA et de livraison
    prix = con.execute("select sku, prix_ttc, poids_kg from produits").df().set_index("sku")
    lib = 0.0
    for r in dormant.itertuples():
        net_unite = prix.loc[r.sku, "prix_ttc"] * 0.6 / 1.2 - 8.0
        lib += r.excedent_unites * 0.5 * net_unite  # hypothèse prudente : la moitié de l'excédent part en 3 mois
    return {
        "paypal": {"solde": r0(paypal), "dernier_virement": str(dernier_virement)},
        "doublons": doublons.assign(dates_reglement=doublons.dates_reglement.astype(str)).to_dict("records"),
        "abonnements": {"lignes": a_couper.to_dict("records"), "annuel_ht": r0(a_couper.mensuel_ht.sum() * 12),
                        "total_abonnements_annuel_ht": r0(ab.mensuel_ht.sum() * 12)},
        "stock": {"lignes": dormant[["sku", "produit", "stock_unites", "mois_de_stock", "valeur_ht", "excedent_valeur_ht"]].to_dict("records"),
                  "valeur_dormante_ht": r0(dormant.excedent_valeur_ht.sum()), "cash_liberable_3_mois": r0(lib),
                  "stock_total_ht": r0(stock.valeur_ht.sum())},
    }


def semaine(d: dt.date) -> int:
    return (d - PREMIERE_SEMAINE).days // 7


def prevision(con, m: pd.DataFrame, cash: dict, canal: pd.DataFrame) -> dict:
    """Trésorerie à 13 semaines, du lundi 14/12/2026 au dimanche 14/03/2027.
    Les ventes reprennent les mêmes semaines de l'an dernier (+6 %)."""
    sem = [PREMIERE_SEMAINE + dt.timedelta(weeks=i) for i in range(13)]
    croissance = 1.06
    m = m.assign(d=pd.to_datetime(m.date).dt.date)

    def an_dernier(i):
        a = sem[i] - dt.timedelta(days=364)
        b = a + dt.timedelta(days=6)
        return m[(m.d >= a) & (m.d <= b)]

    ret = con.execute("select r.*, c.moyen_paiement from shopify_retours r join shopify_commandes c using (commande)").df()
    ret["d"] = pd.to_datetime(ret.date_retour).dt.date

    flux = {k: np.zeros(13) for k in ["stripe", "amazon", "paypal_auto", "remboursements", "pub", "fournisseurs",
                                      "collection", "transport", "salaires", "urssaf", "tva", "loyer_pret", "abonnements",
                                      "cabinet", "prospection_eco"]}
    tva_mois = {}  # TVA nette due par mois de vente
    for i in range(13):
        g = an_dernier(i)
        a = sem[i] - dt.timedelta(days=364)
        rr = ret[(ret.d >= a) & (ret.d <= a + dt.timedelta(days=6))]
        flux["stripe"][i] = g[g.moyen_paiement == "Stripe"].total_ttc.sum() * croissance * (1 - 0.014) - 0.25 * (g.moyen_paiement == "Stripe").sum()
        flux["amazon"][i] = g[g.moyen_paiement == "Amazon"].total_ttc.sum() * croissance * 0.85
        flux["paypal_auto"][i] = g[g.moyen_paiement == "PayPal"].total_ttc.sum() * croissance * (1 - 0.029)
        flux["remboursements"][i] = -rr[rr.moyen_paiement != "PayPal"].rembourse_ttc.sum() * croissance
        flux["pub"][i] = -g.pub_ht.sum() * croissance * 1.0  # Meta et Google prélevés à la carte (autoliquidation de TVA)
        flux["prospection_eco"][i] = g[g.canal == "Meta - prospection"].pub_ht.sum() * croissance
        # Réassorts : coût des produits vendus il y a ~6 semaines, réglé à 40 jours
        d6 = sem[i] - dt.timedelta(days=42)
        if d6 <= dt.date(2026, 11, 30):  # ventes réelles d'octobre-novembre 2026
            cout6 = m[(m.d >= d6) & (m.d <= d6 + dt.timedelta(days=6))].cout_produits_ht.sum()
        else:                            # ventes prévues (mêmes semaines l'an dernier, +6 %)
            a6 = d6 - dt.timedelta(days=364)
            cout6 = m[(m.d >= a6) & (m.d <= a6 + dt.timedelta(days=6))].cout_produits_ht.sum() * croissance
        flux["fournisseurs"][i] = -cout6 * 1.2 * REASSORT
        flux["transport"][i] = 0
    # Factures transport du mois précédent, réglées le 10
    for mois_fact, d_paie in [((2026, 11), dt.date(2026, 12, 10)), ((2026, 12), dt.date(2027, 1, 11)), ((2027, 1), dt.date(2027, 2, 10)), ((2027, 2), dt.date(2027, 3, 10))]:
        y, mo = mois_fact
        ref = m[(pd.to_datetime(m.date).dt.year == y - 1) & (pd.to_datetime(m.date).dt.month == mo)] if y == 2027 or mo == 12 else m[(pd.to_datetime(m.date).dt.year == y) & (pd.to_datetime(m.date).dt.month == mo)]
        montant = ref.livraison_emballage_ht.sum() * 1.2 * (croissance if y == 2027 or mo == 12 else 1)
        if 0 <= semaine(d_paie) < 13:
            flux["transport"][semaine(d_paie)] -= montant
    # Masse salariale (4 personnes), charges, loyer, prêt, abonnements, honoraires
    for d, cle, montant in [
        (dt.date(2026, 12, 31), "salaires", 10_900), (dt.date(2027, 1, 29), "salaires", 10_900), (dt.date(2027, 2, 26), "salaires", 10_900),
        (dt.date(2026, 12, 15), "urssaf", 7_300), (dt.date(2027, 1, 15), "urssaf", 7_300), (dt.date(2027, 2, 15), "urssaf", 7_300), (dt.date(2027, 3, 15), "urssaf", 7_300),
        (dt.date(2027, 1, 5), "loyer_pret", 3_650), (dt.date(2027, 2, 5), "loyer_pret", 3_650), (dt.date(2027, 3, 5), "loyer_pret", 3_650),
        (dt.date(2026, 12, 18), "abonnements", 1_520), (dt.date(2027, 1, 18), "abonnements", 1_520), (dt.date(2027, 2, 18), "abonnements", 1_520),
        (dt.date(2026, 12, 15), "cabinet", 540), (dt.date(2027, 1, 15), "cabinet", 540), (dt.date(2027, 2, 15), "cabinet", 540), (dt.date(2027, 3, 15), "cabinet", 540),
    ]:
        if 0 <= semaine(d) < 13:
            flux[cle][semaine(d)] -= montant * (1.2 if cle == "abonnements" else 1)
    # Collection printemps commandée en novembre : 30 % d'acompte le 15/01, 70 % à l'expédition le 26/02
    collection_ttc = 68_000 * 1.2
    flux["collection"][semaine(dt.date(2027, 1, 15))] -= 0.30 * collection_ttc
    flux["collection"][semaine(dt.date(2027, 2, 26))] -= 0.70 * collection_ttc
    # TVA (régime réel mensuel) : TVA collectée du mois moins TVA déductible, payée vers le 20 du mois suivant
    def tva_nette(y, mo, facteur):
        g = m[(pd.to_datetime(m.date).dt.year == y) & (pd.to_datetime(m.date).dt.month == mo)]
        collectee = (g.total_ttc.sum() - g.ca_ht.sum()) * facteur
        deductible = (g.cout_produits_ht.sum() + g.livraison_emballage_ht.sum()) * 0.2 * facteur
        return collectee - deductible
    for (y, mo, f), d in [((2026, 11, 1.0), dt.date(2026, 12, 21)), ((2025, 12, croissance), dt.date(2027, 1, 20)),
                          ((2026, 1, croissance), dt.date(2027, 2, 22)), ((2026, 2, croissance), dt.date(2027, 3, 22))]:
        if 0 <= semaine(d) < 13:
            flux["tva"][semaine(d)] -= tva_nette(y, mo, f)

    paypal = cash["paypal"]["solde"]
    # Situation actuelle : PayPal n'est viré qu'à la main ; prochain virement attendu fin janvier
    base = (flux["stripe"] + flux["amazon"] + flux["remboursements"] + flux["pub"] + flux["fournisseurs"] + flux["collection"]
            + flux["transport"] + flux["salaires"] + flux["urssaf"] + flux["tva"] + flux["loyer_pret"] + flux["abonnements"] + flux["cabinet"])
    base_paypal = np.zeros(13)
    pp_cumul = paypal + flux["paypal_auto"][:semaine(dt.date(2027, 1, 29))].sum()
    base_paypal[semaine(dt.date(2027, 1, 29))] = pp_cumul * 0.97
    actuel = base + base_paypal
    # Avec les actions
    act = {}
    act["Virer le solde PayPal et passer au virement automatique"] = np.r_[paypal, np.zeros(12)] + flux["paypal_auto"] - base_paypal
    doublon = sum(d["trop_paye_ttc"] for d in cash["doublons"])
    act["Récupérer la facture payée deux fois"] = np.eye(13)[3] * doublon
    eco_ab = cash["abonnements"]["annuel_ht"] / 12 * 1.2
    act["Résilier les abonnements inutiles"] = np.array([eco_ab if sem[i].day <= 24 and any(
        sem[i] <= dt.date(y, mo, 18) <= sem[i] + dt.timedelta(days=6) for y, mo in [(2027, 1), (2027, 2)]) else 0 for i in range(13)])
    # Prospection Meta divisée par deux à partir de la semaine 3 : on économise la moitié de la dépense,
    # on perd (au plus) la moitié des ventes qu'elle apporte en dernier clic, donc leur marge avant pub.
    c = canal.loc["Meta - prospection"]
    taux_marge_avant_pub_ttc = c.marge_avant_pub / c.ca_ttc
    eco_pub = np.where(np.arange(13) >= 2, flux["prospection_eco"] * 0.5, 0)
    ventes_perdues = eco_pub * c.roas_dernier_clic
    act["Diviser par deux la prospection Meta (test)"] = eco_pub - ventes_perdues * taux_marge_avant_pub_ttc
    # Vente privée sur le stock dormant (plaids, rideaux, coussins) de mi-janvier à fin février
    act["Déstocker plaids, rideaux et coussins (vente privée à -40 %)"] = np.where((np.arange(13) >= 5) & (np.arange(13) <= 10), cash["stock"]["cash_liberable_3_mois"] / 6, 0)
    act["Négocier le solde de la collection en deux fois (26/02 et 26/03)"] = np.eye(13)[semaine(dt.date(2027, 2, 26))] * 0.35 * collection_ttc
    cumul_actuel = SOLDE_BANQUE + np.cumsum(actuel)
    total_actions = sum(act.values())
    cumul_actions = SOLDE_BANQUE + np.cumsum(actuel + total_actions)
    i_bas = int(np.argmin(cumul_actuel))
    return {
        "semaines": [s.isoformat() for s in sem],
        "solde_depart": SOLDE_BANQUE,
        "actuel": [r0(x) for x in cumul_actuel],
        "avec_actions": [r0(x) for x in cumul_actions],
        "point_bas": {"semaine": sem[i_bas].isoformat(), "solde": r0(cumul_actuel[i_bas]),
                      "solde_avec_actions": r0(cumul_actions[i_bas]), "min_avec_actions": r0(cumul_actions.min())},
        "actions": [{"action": k, "effet_13_semaines": r0(v.sum())} for k, v in act.items()],
        "detail_actuel": {k: [r0(x) for x in v] for k, v in flux.items() if k not in ("paypal_auto", "prospection_eco")} | {"paypal_virement_manuel": [r0(x) for x in base_paypal]},
        "hypotheses": [
            "Ventes : mêmes semaines que l'an dernier, +6 %.",
            "Stripe versé sous 2 jours ; Amazon versé net de sa commission de 15 %.",
            "PayPal : aujourd'hui viré à la main ; prochain virement supposé le 29/01, comme l'an dernier.",
            "Réassorts : 75 % des produits vendus sont rachetés, payés à 40 jours ; collection de printemps de 68 000 € HT : 30 % le 15/01, 70 % le 26/02.",
            "TVA au réel mensuel, payée vers le 20 du mois suivant.",
            "Salaires, charges, loyer, prêt, abonnements et honoraires aux dates habituelles du relevé bancaire.",
        ],
    }


def controles(con, m: pd.DataFrame) -> list[dict]:
    c = []
    ventes_compta = con.execute("select sum(Credit) from grand_livre where CompteNum::varchar = '707000'").fetchone()[0]
    c.append({"controle": "Chiffre d'affaires Shopify = ventes en comptabilité (707)",
              "ecart": round(abs(m.ca_ht.sum() - ventes_compta), 2), "ok": bool(abs(m.ca_ht.sum() - ventes_compta) < 1)})
    n_l = con.execute("select count(distinct commande) from shopify_lignes").fetchone()[0]
    c.append({"controle": "Chaque commande a au moins une ligne produit", "ecart": int(len(m) - n_l), "ok": bool(n_l == len(m))})
    pub_tot = con.execute("select sum(depense_ht) from publicite_mensuelle").fetchone()[0]
    c.append({"controle": "Publicité répartie sur les commandes = dépenses des plateformes",
              "ecart": round(abs(m.pub_ht.sum() - pub_tot), 2), "ok": bool(abs(m.pub_ht.sum() - pub_tot) < 1)})
    p = con.execute("select sum(ca_ht), sum(cout_produits_ht), sum(cout_net_retours_ht), sum(pub_ht) from marge_produit").fetchone()
    ok = abs(p[0] - m.ca_ht.sum()) < 1 and abs(p[1] - m.cout_produits_ht.sum()) < 1 and abs(p[2] - m.cout_net_retours_ht.sum()) < 1 and abs(p[3] - m.pub_ht.sum()) < 1
    c.append({"controle": "Total des produits = total des commandes (CA, coûts, retours, pub)", "ecart": round(abs(p[0] - m.ca_ht.sum()), 2), "ok": bool(ok)})
    r_orph = con.execute("select count(*) from shopify_retours r left join shopify_commandes c using (commande) where c.commande is null").fetchone()[0]
    c.append({"controle": "Chaque retour correspond à une commande existante", "ecart": int(r_orph), "ok": bool(r_orph == 0)})
    pp = con.execute("""select abs(sum(case when type='encaissement' then montant end)
                        - (select sum(total_ttc - (0.029*total_ttc + 0.35)) from shopify_commandes where moyen_paiement='PayPal'))
                        from paypal_transactions""").fetchone()[0]
    c.append({"controle": "Encaissements PayPal = commandes payées par PayPal (nets de frais)", "ecart": round(pp, 2), "ok": bool(pp < 1)})
    return c


def main():
    SORTIE.mkdir(exist_ok=True)
    con = charger()
    m = con.execute("select * from marge_commande").df()
    pub = con.execute("select * from publicite_mensuelle").df()
    prod = par_produit(con)
    canal = par_canal(m, pub)
    cash = cash_qui_dort(con, prod)
    prev = prevision(con, m, cash, canal)
    ctrl = controles(con, m)
    res = {
        "periode": "1er décembre 2025 – 30 novembre 2026",
        "commandes": len(m),
        "ca_ttc": r0(m.total_ttc.sum()),
        "ca_ht": r0(m.ca_ht.sum()),
        "panier_moyen_ttc": round(float(m.total_ttc.mean()), 1),
        "marge_ht": r0(m.marge_ht.sum()),
        "marge_pct": round(float(m.marge_ht.sum() / m.ca_ht.sum()), 3),
        "commandes_a_perte": round(float((m.marge_ht < 0).mean()), 3),
        "cascade": cascade(m),
        "produits": prod.to_dict("records"),
        "canaux": canal.reset_index().to_dict("records"),
        "livraison_offerte": livraison_offerte(m),
        "echantillons": echantillons(con, m),
        "cash": cash,
        "prevision": prev,
        "controles": ctrl,
    }
    (SORTIE / "resultats.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    with pd.ExcelWriter(SORTIE / "Bilan_calculs.xlsx") as xw:
        prod.to_excel(xw, "Marge par produit", index=False)
        canal.reset_index().to_excel(xw, "Marge par canal", index=False)
        pd.DataFrame(prev["actions"]).to_excel(xw, "Actions trésorerie", index=False)
        pd.DataFrame({"semaine": prev["semaines"], "solde_actuel": prev["actuel"], "solde_avec_actions": prev["avec_actions"]}).to_excel(xw, "Trésorerie 13 semaines", index=False)
        pd.DataFrame(ctrl).to_excel(xw, "Contrôles", index=False)
        m.to_excel(xw, "Marge par commande", index=False)
    print(json.dumps({k: res[k] for k in ["commandes", "ca_ttc", "panier_moyen_ttc", "marge_ht", "marge_pct", "commandes_a_perte", "cascade", "livraison_offerte", "echantillons"]}, ensure_ascii=False, indent=1))
    print(prod[["produit", "unites_vendues", "taux_retour", "ca_ht", "marge_ht", "marge_pct", "marge_par_unite"]].round(2).to_string())
    print(canal[["commandes", "ca_ttc", "pub", "marge_avant_pub", "marge", "roas_annonce_plateforme", "roas_dernier_clic", "roas_point_mort"]].round(2).to_string())
    print(json.dumps({k: v for k, v in cash.items()}, ensure_ascii=False, indent=1, default=float)[:2500])
    print(json.dumps({k: prev[k] for k in ["actuel", "avec_actions", "point_bas", "actions"]}, ensure_ascii=False))
    print(json.dumps(ctrl, ensure_ascii=False))


if __name__ == "__main__":
    main()
