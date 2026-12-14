-- Marge contributive de chaque commande, en euros HT.
-- Une ligne par commande : ce que la boutique encaisse, moins tout ce que la commande coûte.
-- Les retours sont rattachés à la commande d'origine ; la publicité est répartie
-- sur les commandes du même canal et du même mois, au prorata du chiffre d'affaires.
create or replace table marge_commande as
with
lignes as (
    select l.commande,
           sum(l.quantite * p.cout_ht)  as cout_produits_ht,
           sum(l.remise_ttc) / 1.2      as remises_ht
    from shopify_lignes l join produits p using (sku)
    group by 1
),
retours as (
    select r.commande,
           sum(r.rembourse_ttc) / 1.2                                         as rembourse_ht,
           sum(r.etiquette_retour_ht)                                         as etiquettes_ht,
           sum(case when r.etat = 'remis en stock' then r.quantite * p.cout_ht else 0 end) as stock_recupere_ht
    from shopify_retours r join produits p using (sku)
    group by 1
),
base as (
    select c.*,
           strftime(c.date::date, '%Y-%m')                     as mois,
           c.total_ttc / 1.2                                   as ca_ht,
           l.cout_produits_ht,
           l.remises_ht,
           c.cout_expedition_ht + 1.10                         as livraison_emballage_ht,
           case c.moyen_paiement
                when 'Stripe' then 0.014 * c.total_ttc + 0.25
                when 'PayPal' then 0.029 * c.total_ttc + 0.35
                when 'Amazon' then 0.15 * c.total_ttc
           end                                                 as frais_paiement_ht,
           coalesce(r.rembourse_ht, 0) + coalesce(r.etiquettes_ht, 0)
             - coalesce(r.stock_recupere_ht, 0)                as cout_net_retours_ht
    from shopify_commandes c
    join lignes l using (commande)
    left join retours r using (commande)
),
pub as (
    select b.commande,
           coalesce(p.depense_ht * b.ca_ht / sum(b.ca_ht) over (partition by b.mois, b.canal), 0) as pub_ht
    from base b
    left join publicite_mensuelle p on p.mois = b.mois and p.canal = b.canal
)
select b.commande, b.date, b.mois, b.canal, b.moyen_paiement, b.code_promo,
       b.sous_total_ttc, b.port_facture_ttc, b.total_ttc, b.ca_ht, b.remises_ht,
       b.cout_produits_ht, b.livraison_emballage_ht, b.frais_paiement_ht,
       b.cout_net_retours_ht, p.pub_ht,
       b.ca_ht - b.cout_produits_ht - b.livraison_emballage_ht - b.frais_paiement_ht
         - b.cout_net_retours_ht                                as marge_avant_pub_ht,
       b.ca_ht - b.cout_produits_ht - b.livraison_emballage_ht - b.frais_paiement_ht
         - b.cout_net_retours_ht - p.pub_ht                     as marge_ht
from base b join pub p using (commande);
