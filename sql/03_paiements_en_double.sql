-- Paiements fournisseurs en double, à partir du grand livre (format FEC).
-- Règle : même fournisseur (CompAuxNum), même pièce (PieceRef), plus d'un règlement
-- au débit du compte 401. Le montant à récupérer est le total réglé moins le total facturé.
create or replace table paiements_en_double as
select CompAuxNum                                   as fournisseur,
       PieceRef                                     as facture,
       min(EcritureLib)                             as libelle,
       sum(Credit)                                  as facture_ttc,
       sum(Debit)                                   as regle_ttc,
       count(*) filter (where Debit > 0)            as nb_reglements,
       list(EcritureDate order by EcritureDate) filter (where Debit > 0) as dates_reglement,
       sum(Debit) - sum(Credit)                     as trop_paye_ttc
from grand_livre
where CompteNum::varchar like '401%'
group by 1, 2
having count(*) filter (where Debit > 0) > 1;
