# Format Zénith — analyse de l'existant et plan

Réponse au §20 du cahier des charges, qui demande une analyse en lecture
seule avant toute implémentation. Rien n'a été modifié en production.

Pour : le fondateur, et le coéquipier qui relira le code.
Date : 12 décembre 2026.

---

## 1. En une page

Le chantier est réalisable sans toucher au bulletin standard. Il se décompose
en **cinq briques**, dont une seule est déjà faite :

| Brique | État | Difficulté |
|---|---|---|
| La feuille Zénith (tracé PDF, couleur par cycle, QR) | **faite** | — |
| Barèmes paramétrables (tranches → appréciation + distinction) | **faite** | — |
| Verrou de conduite bloquant la distinction | **fait** | — |
| Récapitulatif semestriel et bulletin annuel | à faire | moyenne |
| Satisfecits (impression individuelle et par classe) | à faire | faible |
| Écran de paramétrage des barèmes | à faire | moyenne |

Le module conduite que redoutait la première version de ce document **n'a
pas lieu d'être** : l'école a tranché, la conduite est une matière comme
les autres (voir D7). C'est la décision qui a le plus allégé le chantier.

---

## 2. Ce qui existe et se réutilise tel quel

**Le registre des modèles de bulletin.** `TEMPLATES_BULLETIN`
(`app/core/documents_settings.py`) et le réglage
`documents.template_bulletin` existaient déjà : le choix du modèle par
l'école n'est pas à inventer.

**Le calcul académique.** `app/services/notation.py` porte déjà tout ce dont
le §9 a besoin : `appliquer_rangs` (avec ex æquo), `resultats_annuels_bulk`
(moyenne annuelle = somme des moyennes de période ÷ nombre de périodes —
exactement la règle du §9), `calculer_resultats_periode`,
`get_seuil_passage`. **Aucun calcul n'est à réécrire.**

**Les bulletins en base.** `ss_bulletins` porte déjà `moyenne_generale`,
`rang`, `effectif_classe`, `mention`, `decision`, `appreciation_generale`.
`ss_bulletin_lignes` porte `moyenne_matiere`, `moyenne_classe`, `note_min`,
`note_max`, `coefficient`, `appreciation`. Le récapitulatif semestriel du §9
se lit dans ces tables sans rien ajouter.

**Les absences.** `ss_presences` existe, et le constructeur du bulletin
standard calcule déjà `presences_periode` et `taux_presence`.

**L'authenticité.** Les reçus de paiement sont déjà signés en HMAC-SHA256
avec une clé serveur, et une page publique les vérifie sans compte
(`app/core/recu_paiement.py`, `app/api/recus_publics.py`). Le §12 décrit
exactement ce mécanisme.

**L'isolation par établissement.** `require_etablissement` est posé partout.
Le §14 (pas de contamination entre écoles) est la règle de la maison, pas
une nouveauté.

---

## 3. Ce qui manque

### 3.1 Les barèmes Zénith ne tiennent pas dans le système actuel

Aujourd'hui, les mentions sont **quatre seuils fixes** (`tb`, `b`, `ab`,
`p`) donnant **cinq libellés figés** — `get_notation_seuils` /
`get_mention`. Le barème Zénith est autre chose : **dix tranches**, chacune
produisant **trois sorties** (appréciation du travail, distinction/sanction
travail, appréciation de conduite), avec des **bornes inclusives ou
exclusives explicites** (`0 < M ≤ 2,50`).

On ne peut pas le plier dans les quatre seuils existants. Il faut une table
de tranches propre à l'école et au cycle. Le système de mentions actuel
**reste en place** pour les écoles qui l'utilisent.

### 3.2 La conduite n'existe pas — pas une ligne

Recherche faite sur tout `app/models` : aucune entité, aucune colonne,
aucun parcours. Le §7 demande :

- une note générale de classe **et** une note individuelle, saisies par le
  surveillant général ;
- des contributions facultatives du directeur et des professeurs ;
- deux modes de calcul, avec pondérations explicites totalisant 100 % ;
- la traçabilité de chaque saisie (auteur, rôle, date, période) ;
- une échelle configurable /10 ou /20 ;
- un seuil qui **bloque toute distinction**, indépendamment de la moyenne.

C'est un module à part entière : table, API, écran de saisie, droits.

**Une observation qui mérite votre arbitrage.** Sur le bulletin que vous
m'avez envoyé, « Conduite » est la **ligne 9 du tableau des matières**, avec
un coefficient 1, une note de 15,00 et un rang — donc traitée comme une
matière, et comptée dans la moyenne générale. Le cahier des charges, lui,
décrit un module séparé dont la note ne compte pas dans la moyenne mais
conditionne la distinction. **Les deux ne disent pas la même chose.** Voir
la décision D7 plus bas.

### 3.3 Les satisfecits

Rien n'existe. C'est la brique la plus simple : un second document, une
règle d'éligibilité (Tableau d'honneur obtenu pour la période), une
impression unitaire et une impression par classe, et un journal des
impressions (§15).

### 3.4 Figer les paramètres d'un bulletin émis

Le §4 demande qu'« une réimpression utilise une version de paramètres
identifiable » et que modifier un barème plus tard ne change pas
silencieusement un bulletin déjà émis. Rien dans SmartSchool ne fait ça
aujourd'hui. C'est une exigence sérieuse : elle impose de **recopier** la
distinction et l'appréciation obtenues dans le bulletin au moment de son
calcul, au lieu de les recalculer à chaque impression.

---

## 4. Ce que j'ai déjà construit

Fait avant la lecture du cahier des charges, et conforme à ce qu'il demande.

| Fichier | Rôle |
|---|---|
| `app/core/bulletin_zenith.py` | Le tracé de la feuille. Ne connaît pas la base. |
| `app/core/bulletin_zenith_donnees.py` | Alimente le tracé depuis la base. |
| `app/core/verification_bulletin.py` | Signature HMAC du QR. |
| `tests/test_bulletin_zenith.py` | 17 tests, tous au vert. |

Le modèle est enregistré dans `TEMPLATES_BULLETIN` sous la clé `zenith`, et
la route `GET /api/evaluations/bulletins/{id}/pdf?modele=zenith` permet de
choisir la feuille **à chaque impression** sans toucher au réglage de
l'école — ce que demande le §4.

Vérifié : le bulletin standard sort toujours à l'identique (test dédié), la
feuille tient sur **une seule page** de 1 à 22 matières, la couleur suit le
cycle sans que personne ne la choisisse, et toute retouche de la moyenne ou
du rang invalide le code du QR.

**Non vérifié, et je le dis clairement :** l'apparence. Je n'ai pas pu
installer de convertisseur PDF→image ici, donc je n'ai jamais vu la feuille.
La géométrie est contrôlée bloc par bloc, mais les tailles de police et
l'équilibre des colonnes restent à juger à l'œil.

---

## 5. Risques

**Le plus sérieux : la conduite bloque des distinctions.** Un seuil mal
réglé ou un mode de calcul mal compris retire un Tableau d'honneur à un
élève qui le mérite — et le satisfecit avec. C'est visible par les familles
et difficile à rattraper. D'où les décisions D1 à D4 ci-dessous : je ne
coderai pas ces règles avant qu'elles soient tranchées par l'école.

**Le bulletin standard.** Tout le tracé Zénith vit dans ses propres
fichiers, et la route s'en détourne avant la première ligne du dessin
existant. Le risque est faible, et un test le verrouille.

**Les notes manquantes (§10).** Le cahier des charges demande de distinguer
une matière non évaluée d'une vraie note zéro. Il faut vérifier ce que fait
SmartSchool aujourd'hui **avant** de toucher à quoi que ce soit : une
mauvaise interprétation changerait des moyennes déjà communiquées.

**Le hors-ligne.** Le module conduite devra être saisissable sur un poste
déconnecté, comme les notes et les présences. À cadrer avec votre
coéquipier, qui tient cette partie.

---

## 6. Migration de base

**Aucune pour ce qui est déjà fait.** Le tracé et le QR n'ajoutent ni table
ni colonne.

**Nécessaires pour la suite :**

| Table | Pourquoi |
|---|---|
| `ss_bareme_tranches` | les tranches par école et par cycle (§6.3) |
| `ss_conduite_evaluations` | une saisie = une ligne, avec auteur, rôle, date, période (§7.1) |
| `ss_satisfecits_journal` | la journalisation des impressions (§15) |
| colonnes sur `ss_bulletins` | figer la distinction et l'appréciation à l'émission (§4) |

Toutes additives : aucune donnée existante n'est modifiée, et l'ancien code
continue de fonctionner sur une base migrée. Le retour en arrière reste
donc ouvert à chaque étape.

---

## 7. Plan de tests

Les règles de calcul sont testables sans interface, et c'est là que les
erreurs coûtent cher :

- **Barèmes** : chaque borne exactement (M = 2,50 ; M = 7,75 ; M = 11,50…),
  pour vérifier l'inclusivité. Absence de chevauchement et de trou.
- **Conduite** : option A seule, option B avec moyenne simple, option B avec
  pondération. Évaluation manquante. Conversion /10 ↔ /20.
- **Blocage** : moyenne suffisante + conduite insuffisante → pas de
  distinction. Bonne conduite + moyenne insuffisante → champ vide.
- **Satisfecit** : un élève non éligible refusé **côté serveur**, même en
  appelant la route directement.
- **Récapitulatif** : bulletin de S2 portant S1 ; moyenne annuelle = somme ÷
  nombre de semestres ; ex æquo au même rang ; période manquante non inventée.
- **Isolation** : les barèmes d'une école invisibles depuis une autre.
- **Non-régression** : le bulletin standard inchangé.
- **PDF** : une page, de 1 à 22 matières, pour chaque cycle.

---

## 8. Ce qui vous revient — à trancher avant que je code

Le §19 en liste six. J'en ajoute deux que la lecture du code a fait
apparaître.

| | Décision | État |
|---|---|---|
| **D7** | La conduite : matière du tableau, ou module séparé ? | **TRANCHÉ — une matière comme les autres.** Elle entre dans la moyenne avec son coefficient ; seule son appréciation se lit dans l'autre colonne du barème, et sa note commande la distinction. Il n'y a donc **pas** de module conduite à construire : D3 et le §7.2 (deux modes de calcul, pondérations) tombent avec. |
| **D8** | Primaire sur 10 ou sur 20 ? | **TRANCHÉ — sur 10.** Le bloc du bulletin affiche désormais l'échelle réelle du cycle au lieu de « / 20 » écrit en dur. |
| D1 | Primaire : une conduite exactement à 6/10 bloque-t-elle ? | Par défaut **oui** (comparateur `≤`, comme au secondaire), et le comparateur est un paramètre. À confirmer. |
| D2 | Le seuil de 11/20 vaut-il pour collège **et** lycée ? | Préchargé à 11 pour les deux, réglable séparément par cycle. À confirmer. |
| D4 | Bonification +1/+2, plafonds 17/18, planchers 8 et 5 | **Non automatisé**, conformément au §19 qui l'interdit sans règle précise. |
| D5 | Matière sans note : champ vide ou vrai zéro ? | Ouvert. Le code actuel n'attribue **aucune** appréciation à une matière non notée, et ne la compte pas dans les totaux. |
| D6 | Bulletin annuel : quelles colonnes ? | Ouvert — à voir au moment du récapitulatif annuel. |

**Conséquence de D7 :** le chantier perd sa brique la plus lourde. Plus de
table de conduite, plus de saisie par le surveillant général, plus de
pondérations entre évaluateurs. La conduite se saisit comme une note de
matière, par le parcours de notes qui existe déjà.

---

## 9. Ordre que je propose

1. **Valider la feuille** (les quatre PDF sont à la racine du dépôt).
2. **Trancher D7 et D8** — elles conditionnent le reste.
3. Barèmes paramétrables + distinction automatique. *Livrable visible : la
   case « Distinction / Sanction » se remplit toute seule.*
4. Conduite, selon D7.
5. Récapitulatif semestriel et bulletin annuel.
6. Satisfecits.
7. Écran de paramétrage.

Chaque étape est livrable et testable seule. Aucune ne touche au bulletin
standard.
