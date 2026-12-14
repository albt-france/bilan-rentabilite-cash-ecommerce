# Bilan rentabilité & cash : exemple pour cabinets comptables

## [→ Voir l'étude de cas en ligne](https://albt-france.github.io/bilan-rentabilite-cash-ecommerce/)

Exemple **fictif** de la mission « Bilan cash » vendue en marque blanche à un cabinet comptable (Pennylane, Cegid, ACD…), pour un client e-commerce.
La boutique « Brume & Lin », le « cabinet Horizon » et leurs fournisseurs n'existent pas. Les données sont simulées, mais les calculs sont réels.

## Ce qu'il y a dedans
| Fichier | Rôle |
|---|---|
| `site/index.html` | La page à envoyer au cabinet (pensée pour une lecture en 60 s sur un téléphone, avec mode sombre) |
| `site/bilan-brume-et-lin.pdf` | Le Bilan d'une page que la dirigeante reçoit, au nom du cabinet |
| `site/Bilan_calculs.xlsx` | Le fichier de travail : marge par commande, par produit et par canal, trésorerie, contrôles |
| `src/generate.py` | Génère les exports fictifs (Shopify, pub, PayPal, FEC, abonnements, stock) dans `data/` |
| `sql/*.sql` | Marge par commande, marge par produit, paiements fournisseurs en double (DuckDB) |
| `src/analyse.py` | Lance le SQL, calcule les constats et la trésorerie à 13 semaines, écrit `sortie/` |
| `src/build_site.py` | Construit la page, le PDF (Playwright) et l'aperçu |

## Relancer
```
PYTHONIOENCODING=utf-8 python src/generate.py
PYTHONIOENCODING=utf-8 python src/analyse.py
PYTHONIOENCODING=utf-8 python src/build_site.py
```

## Ce que l'exemple montre (chiffres simulés)
- Sur 100 € payés par un client, 14,9 € restent à la boutique, et une commande sur trois fait perdre de l'argent.
- Trois produits perdent de l'argent : le plaid et le rideau à cause des retours et du poids, et le kit d'échantillons.
- La prospection Meta annonce un ROAS de 3,7 alors qu'elle rapporte 2,2 dans Shopify et qu'il en faut 3,8 pour ne pas perdre d'argent.
- 40 767 € dorment : le solde PayPal non viré et une facture payée deux fois. S'y ajoutent 103 550 € de stock en trop.
- Le compte tombe à −81 279 € en mars sans action. Avec les cinq actions, il ne descend pas sous 43 787 €.
- Six contrôles de cohérence passent tous (CA Shopify = 707, pub répartie = dépenses, PayPal rapproché…).

## Limites
Le FEC ne donne pas les échéances. Sur un vrai dossier, il faut aussi la balance âgée et les relevés bancaires. Le gain sur la publicité se prouve par un test, pas par un calcul.
