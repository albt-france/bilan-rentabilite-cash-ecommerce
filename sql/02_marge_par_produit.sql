-- Marge contributive par produit, en euros HT.
-- Les coûts de la commande sont répartis sur ses lignes : la livraison au poids,
-- les frais de paiement et la publicité au prix payé, les retours à la ligne retournée.
create or replace table marge_produit as
with
lignes as (
    select l.*, p.produit, p.cout_ht, p.poids_kg,
           l.quantite * p.poids_kg                                                   as kg_ligne,
           sum(l.quantite * p.poids_kg) over (partition by l.commande)               as kg_commande,
           l.prix_ttc_net / nullif(sum(l.prix_ttc_net) over (partition by l.commande), 0) as part_valeur
    from shopify_lignes l join produits p using (sku)
),
retours as (
    select r.commande, r.sku,
           sum(r.rembourse_ttc) / 1.2 + sum(r.etiquette_retour_ht)
             - sum(case when r.etat = 'remis en stock' then r.quantite * p.cout_ht else 0 end) as cout_net_retours_ht,
           sum(r.quantite) as unites_retournees
    from shopify_retours r join produits p using (sku)
    group by 1, 2
)
select l.sku, l.produit,
       sum(l.quantite)                                                        as unites_vendues,
       sum(coalesce(r.unites_retournees, 0)) / sum(l.quantite)                as taux_retour,
       sum(l.prix_ttc_net / 1.2 + m.port_facture_ttc / 1.2 * l.part_valeur)  as ca_ht,
       sum(l.quantite * l.cout_ht)                                            as cout_produits_ht,
       sum(m.livraison_emballage_ht * l.kg_ligne / nullif(l.kg_commande, 0))  as livraison_ht,
       sum(m.frais_paiement_ht * l.part_valeur)                               as frais_paiement_ht,
       sum(coalesce(r.cout_net_retours_ht, 0))                                as cout_net_retours_ht,
       sum(m.pub_ht * l.part_valeur)                                          as pub_ht
from lignes l
join marge_commande m using (commande)
left join retours r on r.commande = l.commande and r.sku = l.sku
group by 1, 2;
