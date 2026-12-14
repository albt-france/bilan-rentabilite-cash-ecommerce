"""Génère les exports fictifs d'une boutique Shopify (marque inventée « Brume & Lin »).

Tout est simulé, avec une graine fixe : les mêmes chiffres sortent à chaque exécution.
Les exports imitent ce qu'un cabinet récupère en 15 minutes chez un client e-commerce :
commandes Shopify, retours, dépenses publicitaires, solde PayPal, grand livre (format FEC
simplifié), abonnements prélevés, stock, et l'historique bancaire utile à la prévision.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd

RNG = np.random.default_rng(20261211)
OUT = Path(__file__).resolve().parents[1] / "data"
DEBUT = dt.date(2025, 12, 1)
FIN = dt.date(2026, 11, 30)
TVA = 0.20

# Catalogue : prix TTC, coût d'achat HT, poids (kg), taux de retour, poids dans les ventes
PRODUITS = pd.DataFrame(
    [
        ("P01", "Parure lin 240x220", 189.0, 61.0, 2.1, 0.08, 9),
        ("P02", "Parure lin 140x200", 139.0, 45.0, 1.6, 0.07, 10),
        ("P03", "Drap housse lin", 59.0, 18.5, 0.9, 0.06, 12),
        ("P04", "Taies d'oreiller x2", 35.0, 9.0, 0.4, 0.04, 13),
        ("P05", "Plaid gaufré", 89.0, 36.0, 2.6, 0.24, 9),
        ("P06", "Nappe lin", 79.0, 24.0, 1.1, 0.07, 7),
        ("P07", "Serviettes éponge x4", 45.0, 13.0, 0.8, 0.05, 10),
        ("P08", "Housse de coussin", 39.0, 14.0, 0.7, 0.19, 9),
        ("P09", "Rideau lin 140x260", 99.0, 42.0, 1.9, 0.27, 7),
        ("P10", "Peignoir gaufré", 95.0, 30.0, 1.3, 0.14, 6),
        ("P11", "Kit échantillons tissus", 9.0, 5.5, 0.1, 0.0, 8),
    ],
    columns=["sku", "produit", "prix_ttc", "cout_ht", "poids_kg", "taux_retour", "poids_vente"],
)

# Canaux (dernier clic, UTM Shopify) : part des commandes et produits mis en avant
CANAUX = {
    "Meta - prospection": 0.21,
    "Meta - retargeting": 0.11,
    "Google Shopping": 0.14,
    "Google - marque": 0.09,
    "Emailing": 0.16,
    "Direct / SEO": 0.20,
    "Amazon": 0.09,
}
# La prospection Meta pousse les produits des publicités (plaid, coussins, rideaux)
BIAIS_CANAL = {"Meta - prospection": {"P05": 3.0, "P08": 2.5, "P09": 2.5, "P11": 2.0}}

SAISON = {12: 1.75, 1: 1.25, 2: 0.80, 3: 0.90, 4: 0.95, 5: 1.0, 6: 0.85, 7: 0.80, 8: 0.62, 9: 0.92, 10: 1.0, 11: 1.45}
BLACK_FRIDAY = (dt.date(2026, 11, 23), dt.date(2026, 11, 30))
SOLDES_HIVER = (dt.date(2026, 1, 7), dt.date(2026, 2, 3))
SOLDES_ETE = (dt.date(2026, 6, 24), dt.date(2026, 7, 21))


def jours():
    d = DEBUT
    while d <= FIN:
        yield d
        d += dt.timedelta(days=1)


def frais_port_ht(kg: float) -> float:
    if kg < 1:
        return 6.20
    if kg < 2:
        return 7.90
    if kg < 5:
        return 11.40
    return 15.90


def generer_commandes():
    commandes, lignes = [], []
    n = 0
    canaux = list(CANAUX)
    p_canaux = np.array(list(CANAUX.values()))
    for d in jours():
        mult = SAISON[d.month]
        if BLACK_FRIDAY[0] <= d <= BLACK_FRIDAY[1]:
            mult *= 2.6
        if dt.date(d.year, 12, 1) <= d <= dt.date(d.year, 12, 20):
            mult *= 1.15
        if d.month == 12 and d.day > 22:
            mult *= 0.45
        nb = RNG.poisson(44 * mult)
        for _ in range(nb):
            n += 1
            canal = RNG.choice(canaux, p=p_canaux)
            poids = PRODUITS["poids_vente"].to_numpy(dtype=float).copy()
            for sku, f in BIAIS_CANAL.get(canal, {}).items():
                poids[PRODUITS.index[PRODUITS.sku == sku][0]] *= f
            poids /= poids.sum()
            nb_lignes = RNG.choice([1, 2, 3], p=[0.62, 0.29, 0.09])
            idx = RNG.choice(len(PRODUITS), size=nb_lignes, replace=False, p=poids)

            remise = 0.0
            code = ""
            if BLACK_FRIDAY[0] <= d <= BLACK_FRIDAY[1]:
                remise, code = 0.20, "BLACKFRIDAY20"
            elif (SOLDES_HIVER[0] <= d <= SOLDES_HIVER[1] or SOLDES_ETE[0] <= d <= SOLDES_ETE[1]) and RNG.random() < 0.45:
                remise, code = 0.30, "SOLDES"
            elif canal == "Meta - prospection" and RNG.random() < 0.35:
                remise, code = 0.10, "BIENVENUE10"
            elif canal == "Emailing" and RNG.random() < 0.25:
                remise, code = 0.10, "MERCI10"
            elif canal != "Amazon" and RNG.random() < 0.08:
                remise, code = 0.10, "BIENVENUE10"
            if canal == "Amazon":
                remise, code = 0.0, ""

            cid = f"#{1000 + n}"
            sous_total = 0.0
            kg = 0.0
            for i in idx:
                p = PRODUITS.iloc[i]
                qte = 1 if RNG.random() < 0.9 else 2
                if p.sku == "P11":
                    qte = 1
                prix = round(p.prix_ttc * qte * (1 - remise), 2)
                sous_total += prix
                kg += p.poids_kg * qte
                lignes.append(
                    dict(commande=cid, sku=p.sku, quantite=qte, prix_ttc_brut=p.prix_ttc * qte,
                         remise_ttc=round(p.prix_ttc * qte - prix, 2), prix_ttc_net=prix)
                )
            port_facture = 0.0 if (canal == "Amazon" or sous_total >= 60) else 5.90
            paiement = "Amazon" if canal == "Amazon" else ("PayPal" if RNG.random() < 0.16 else "Stripe")
            commandes.append(
                dict(commande=cid, date=d.isoformat(), canal=canal, code_promo=code, moyen_paiement=paiement,
                     sous_total_ttc=round(sous_total, 2), port_facture_ttc=port_facture,
                     total_ttc=round(sous_total + port_facture, 2), poids_kg=round(kg, 2),
                     cout_expedition_ht=frais_port_ht(kg))
            )
    return pd.DataFrame(commandes), pd.DataFrame(lignes)


def generer_retours(commandes: pd.DataFrame, lignes: pd.DataFrame) -> pd.DataFrame:
    taux = PRODUITS.set_index("sku")["taux_retour"]
    dates = commandes.set_index("commande")["date"]
    rows = []
    for r in lignes.itertuples():
        if RNG.random() < taux[r.sku]:
            d = dt.date.fromisoformat(dates[r.commande]) + dt.timedelta(days=int(RNG.integers(6, 25)))
            invendable = RNG.random() < 0.30
            rows.append(dict(commande=r.commande, sku=r.sku, date_retour=d.isoformat(), quantite=r.quantite,
                             rembourse_ttc=r.prix_ttc_net, etiquette_retour_ht=6.50,
                             etat="invendable" if invendable else "remis en stock"))
    return pd.DataFrame(rows)


def generer_pub(commandes: pd.DataFrame) -> pd.DataFrame:
    """Dépenses mensuelles par canal. La prospection Meta est réglée pour un ROAS « dernier clic »
    proche de 1,9 ; Meta s'attribue davantage de ventes (clic 7 j + vue 1 j)."""
    commandes = commandes.assign(mois=commandes.date.str[:7])
    ca = commandes.groupby(["mois", "canal"]).total_ttc.sum().unstack(fill_value=0)
    roas_cible = {"Meta - prospection": 2.2, "Meta - retargeting": 7.5, "Google Shopping": 4.2, "Google - marque": 11.0}
    surattribution = {"Meta - prospection": 1.65, "Meta - retargeting": 1.25, "Google Shopping": 1.10, "Google - marque": 1.05}
    rows = []
    for mois in ca.index:
        for canal, roas in roas_cible.items():
            dep = ca.loc[mois, canal] / (roas * RNG.uniform(0.92, 1.08))
            rows.append(dict(mois=mois, canal=canal, depense_ht=round(dep, 2),
                             ca_attribue_par_la_plateforme_ttc=round(ca.loc[mois, canal] * surattribution[canal] * RNG.uniform(0.95, 1.05), 2)))
        rows.append(dict(mois=mois, canal="Emailing", depense_ht=450.0, ca_attribue_par_la_plateforme_ttc=None))
    return pd.DataFrame(rows)


def generer_paypal(commandes: pd.DataFrame, retours: pd.DataFrame) -> pd.DataFrame:
    """Le solde PayPal n'est viré vers la banque qu'à la main, quatre fois dans l'année."""
    pp = commandes[commandes.moyen_paiement == "PayPal"]
    rows = [dict(date=r.date, type="encaissement", reference=r.commande, montant=round(r.total_ttc - (0.029 * r.total_ttc + 0.35), 2))
            for r in pp.itertuples()]
    pp_ids = set(pp.commande)
    for r in retours[retours.commande.isin(pp_ids)].itertuples():
        rows.append(dict(date=r.date_retour, type="remboursement", reference=r.commande, montant=-r.rembourse_ttc))
    df = pd.DataFrame(rows).sort_values("date")
    solde = 0.0
    virements = []
    for d in ["2026-01-30", "2026-03-31", "2026-05-29", "2026-07-31", "2026-09-30", "2026-11-06"]:
        solde = df[df.date <= d].montant.sum() + sum(v["montant"] for v in virements)
        virements.append(dict(date=d, type="virement vers banque", reference="manuel", montant=-round(solde * 0.97, 2)))
    return pd.concat([df, pd.DataFrame(virements)]).sort_values("date").reset_index(drop=True)


def generer_grand_livre(commandes, lignes, retours, pub):
    """Extrait simplifié au format FEC (JournalCode, EcritureDate, CompteNum, CompAuxNum, PieceRef,
    EcritureLib, Debit, Credit). Seules les écritures utiles à l'analyse sont générées."""
    e = []

    def ecr(j, d, compte, aux, piece, lib, debit=0.0, credit=0.0):
        e.append(dict(JournalCode=j, EcritureDate=d, CompteNum=compte, CompAuxNum=aux, PieceRef=piece,
                      EcritureLib=lib, Debit=round(debit, 2), Credit=round(credit, 2)))

    commandes = commandes.assign(mois=commandes.date.str[:7])
    for mois, g in commandes.groupby("mois"):
        ttc = g.total_ttc.sum()
        d = f"{mois}-28"
        ecr("VT", d, "707000", "", f"VT-{mois}", f"Ventes en ligne {mois}", credit=ttc / (1 + TVA))
        ecr("VT", d, "445710", "", f"VT-{mois}", f"TVA collectée {mois}", credit=ttc - ttc / (1 + TVA))
    # Fournisseurs : réassorts mensuels, dont une facture payée deux fois
    fournisseurs = [("FTISSNORD", "Tissages du Nord (fictif)"), ("FCONFATL", "Confection Atlantique (fictif)"),
                    ("FEMBALL", "Emballages Loire (fictif)")]
    num = 400
    for m in pd.period_range("2025-12", "2026-11", freq="M"):
        for code, nom in fournisseurs:
            num += 1
            montant = {"FTISSNORD": 21000, "FCONFATL": 14500, "FEMBALL": 1900}[code] * RNG.uniform(0.8, 1.25)
            ttc = round(montant * 1.2, 2)
            ref = f"F-{m.year}-{num:04d}"
            d_fact = f"{m}-10"
            ecr("HA", d_fact, "401000", code, ref, f"{nom} facture {ref}", credit=ttc)
            d_paie = (m.to_timestamp() + pd.Timedelta(days=39)).date().isoformat()
            ecr("BQ", d_paie, "401000", code, ref, f"Règlement {nom} {ref}", debit=ttc)
    # Commande ponctuelle de rideaux, réglée une fois à 40 jours puis une seconde fois par erreur
    ref, nom, code, ttc = "F-2026-0477", "Confection Atlantique (fictif)", "FCONFATL", 7_200 * 1.2
    ecr("HA", "2026-08-21", "401000", code, ref, f"{nom} facture {ref}", credit=ttc)
    ecr("BQ", "2026-09-30", "401000", code, ref, f"Règlement {nom} {ref}", debit=ttc)
    ecr("BQ", "2026-10-06", "401000", code, ref, f"Règlement {nom} {ref} (relance)", debit=ttc)
    return pd.DataFrame(e)


def generer_abonnements() -> pd.DataFrame:
    """Prélèvements récurrents relevés sur le compte bancaire (montants HT, mensuels)."""
    rows = [
        ("Shopify - forfait", 289.0, "socle", ""),
        ("Appli avis clients A", 49.0, "avis clients", ""),
        ("Appli avis clients B", 39.0, "avis clients", "deux applis pour la même fonction"),
        ("Appli ventes additionnelles", 59.0, "conversion", "désinstallée de la boutique en mai 2026, toujours prélevée"),
        ("Emailing", 450.0, "emailing", ""),
        ("Appli SMS marketing", 79.0, "emailing", "aucun envoi depuis mars 2026 selon le client"),
        ("Appli traduction", 34.0, "boutique", "boutique en français uniquement"),
        ("Outil de transport", 99.0, "logistique", ""),
        ("Banque d'images", 29.0, "contenu", "deuxième abonnement ouvert par une stagiaire en 2025"),
        ("Banque d'images (2)", 29.0, "contenu", "doublon du précédent"),
        ("Outil de design", 26.0, "contenu", ""),
        ("Suite bureautique (5 licences)", 70.0, "socle", "4 salariés"),
    ]
    return pd.DataFrame(rows, columns=["libelle", "mensuel_ht", "fonction", "remarque"])


def generer_stock() -> pd.DataFrame:
    """Stock au 30/11/2026 (quantités) ; la couverture se calcule avec les ventes."""
    q = {"P01": 210, "P02": 260, "P03": 380, "P04": 520, "P05": 2300, "P06": 240, "P07": 330,
         "P08": 1900, "P09": 1450, "P10": 190, "P11": 900}
    return pd.DataFrame([(k, v) for k, v in q.items()], columns=["sku", "stock_unites"])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    commandes, lignes = generer_commandes()
    retours = generer_retours(commandes, lignes)
    pub = generer_pub(commandes)
    paypal = generer_paypal(commandes, retours)
    gl = generer_grand_livre(commandes, lignes, retours, pub)
    fichiers = {
        "produits.csv": PRODUITS.drop(columns=["taux_retour", "poids_vente"]),
        "shopify_commandes.csv": commandes,
        "shopify_lignes.csv": lignes,
        "shopify_retours.csv": retours,
        "publicite_mensuelle.csv": pub,
        "paypal_transactions.csv": paypal,
        "grand_livre_extrait_fec.csv": gl,
        "abonnements_preleves.csv": generer_abonnements(),
        "stock_30-11-2026.csv": generer_stock(),
    }
    for nom, df in fichiers.items():
        df.to_csv(OUT / nom, index=False, sep=";", encoding="utf-8")
    print(f"{len(commandes)} commandes, {len(lignes)} lignes, {len(retours)} retours")


if __name__ == "__main__":
    main()
