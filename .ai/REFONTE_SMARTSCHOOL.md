# Refonte de SmartSchool — analyse et préparation

Préparé le 28/11/2026. **Rien n'est commencé.** La refonte démarre le jour où tu
dis : « on commence la refonte de SmartSchool ». Ce document dit d'où l'on part,
où l'on va, et comment y aller sans rien casser.

## Ta demande

- **Plus de « bleu de nuit ».** Une interface claire et lumineuse, comme celle
  de Scolaris (scolarisafrique.com).
- **Notre propre couleur**, vraiment jolie, et **des petits dessins de fond**.
- **Tout SmartSchool**, y compris les pages de la comptabilité et **le reçu de
  paiement**, aujourd'hui trop simple.
- On s'inspire de Scolaris sans le copier : ni son nom, ni son logo, ni ses
  dessins, ni ses textes.

## 1. Ce que l'on retient de Scolaris

Analysé le 28/11/2026 sur leur page d'accueil : captures et mesures des styles
réels. Les captures sont gardées **en local** dans
`.ai/refonte/reference-scolaris/`, hors de git, car le dépôt est public.

| Élément | Chez eux |
|---|---|
| Fond | Blanc bleuté, quadrillage très fin façon papier millimétré, et de grands halos bleus flous |
| Couleur principale | Bleu vif `#1557F0` ; titres en bleu nuit `#0E1E45` ; texte `#33405E` |
| Titres | Poppins, très gras, serrés ; un mot clé coloré dans chaque titre |
| Texte courant | Inter |
| Cartes | Blanches, très arrondies (environ 24 px), bordure fine, ombre douce ; illustration dans un panneau bleu pâle (dégradé `#F4F8FF` → `#DFE9FB`) |
| Boutons | Pleins avec un léger reflet et une ombre colorée ; secondaires blancs bordés |
| Chiffres clés | Le premier en bleu plein, les autres blancs ; montant coloré (rouge pour le reste à encaisser, vert pour le jour) |
| Graphiques | Barres arrondies en dégradé bleu |
| Statuts | Pastilles : Payé (vert), Partiel (ambre), En retard (rouge) |
| Reçu | Numéroté, lignes séparées par des pointillés, « Reste à payer » en vert |
| Contraste | Quelques sections sombres pour marquer un temps fort ; un bouton mode sombre |

À noter : leur application garde un menu bleu nuit. Nous allons plus loin : un
menu clair, comme tu le demandes.

## 2. SmartSchool aujourd'hui

### Les chiffres

| Mesure | Valeur |
|---|---|
| Pages | 92 (4 mises en page, 18 feuilles de style, 31 composants) |
| Lignes d'interface | environ 70 000 |
| Styles écrits directement dans les pages | 10 526 |
| Couleurs écrites en dur | 10 349, pour 238 couleurs différentes |
| Usages des variables de thème | 1 061 |

**Ce que cela veut dire :** changer le thème ne suffit pas, car les couleurs sont
écrites page par page. La bonne nouvelle : **25 couleurs font 72 % des usages**,
une table de correspondance en remplacera donc la plus grande part d'un coup
(voir § 6).

Couleurs en dur par espace :
- comptabilité : 1 998 ;
- personnel : 1 064 ;
- paramètres : 1 037 ;
- portail enseignant : 1 006 ;
- portail parent : 599 ;
- composants : 504 ;
- classes : 399 ;
- élèves : 214 ;
- tableau de bord : 206.

### Ce qui existe déjà et qu'on garde

- **Le thème par école** (Paramètres → Apparence) :
  - chaque école choisit sa couleur principale, secondaire et d'accent ;
  - six préréglages, dont « SmartSchool » en indigo `#4f46e5` ;
  - un mode sombre, le choix de la police, des thèmes saisonniers et une
    couleur par portail.
  - Tout passe par des variables (`--brand-primary`…) posées dans
    `context/AppContext.tsx` (`applyThemeStyles`). **La refonte doit garder ce
    choix par école.**
- **Les polices embarquées** (hors-ligne) : Inter, Poppins, Plus Jakarta Sans,
  Sora, Nunito, Fraunces. Rien à télécharger.
- **Le logo SmartSchool** (`public/brand/`) :
  - un bleu électrique, du cyan au bleu roi (environ `#0A66F0`) ;
  - le nom en bleu très foncé ;
  - une toque de diplômé et un livre ouvert.

### Ce que tu ne veux plus

- **Le menu bleu nuit** de l'administration (`components/Sidebar.module.css`,
  dégradé `#0f172a` → `#111827`).
- **Le grand bandeau sombre** du tableau de bord de la direction.
- Captures « avant » : `.ai/refonte/avant/`, en local.

### Les espaces à refaire

| Espace | Mise en page | Remarque |
|---|---|---|
| Administration | `AppShell` + `Sidebar` + `Topbar` | Menu bleu nuit |
| Comptabilité | `app/comptabilite/layout.tsx` | Menu blanc à accent vert, 20 pages |
| Portail enseignant | une seule page, 4 075 lignes | Ses propres styles |
| Portail du personnel | une seule page, 2 980 lignes | idem |
| Portail parent | une seule page, 2 622 lignes | idem |
| Portail élève | 360 lignes | idem |
| Connexion, vitrine | `login.module.css`, `accueil.module.css` | Refaites en août |
| Pages publiques | installation, hors-ligne, vérification d'un reçu | Courtes |

### Le reçu de paiement aujourd'hui

- **Trois rendus qui doivent rester identiques** :
  - le **PDF du serveur**, la référence : `backend/app/core/recu_paiement.py`,
    format A5, avec reportlab ;
  - **l'écran** : `frontend/src/components/RecuPaiement.tsx` ;
  - la **page de vérification** par QR code : `app/verifier-recu`.
- **Sa sécurité est à garder telle quelle** :
  - un code de vérification signé, par ordinateur, ce qui le rend valable
    hors-ligne ;
  - le QR ;
  - une numérotation propre à chaque poste ;
  - le tampon « ANNULÉ » ;
  - le filigrane en option.
- **Défauts relevés sur un vrai reçu** de la copie de test :
  - motif « scolarite », en minuscules et sans accent : c'est le code brut ;
  - « Année scolaire Année Scolaire 2026-2027 », en double ;
  - « PAYÉ À 0 % » pour 1 000 GNF versés sur 2 500 000 GNF ;
  - un grand vide au milieu ;
  - un filigrane répété qui alourdit tout ;
  - aucun historique visible des versements précédents.

## 3. La nouvelle identité proposée

### La couleur

Ce sont des propositions, à choisir au lancement. Chaque choix reste
modifiable par école dans Apparence.

| | Couleur principale | Accent | Pour |
|---|---|---|---|
| **A — Bleu SmartSchool (recommandé)** | `#0A66F0`, le bleu du logo ; `#0757D4` pour les liens | jaune soleil `#FFB020`, en décoration seulement | Cohérent avec notre logo ; lumineux ; à distinguer de Scolaris par le fond et les dessins (ci-dessous) |
| B — Indigo | `#4F46E5`, le thème actuel | cyan `#06B6D4` | Continuité avec les écoles déjà en place |
| C — Émeraude | `#047857` | ambre `#F59E0B` | Une identité « argent et croissance » |

**Lisibilité.** Contraste calculé sur fond blanc, minimum 4,5 pour du texte :

| Couleur | Contraste | Usage permis |
|---|---|---|
| bleu du logo `#0A66F0` | 5,0 | texte et boutons |
| `#0757D4` | 6,3 | texte et boutons |
| bleu clair du logo `#18A0FB` | 2,8 | décoration seulement |
| encre `#0B1B4D` | 16,4 | titres |
| jaune soleil | 1,8 | décoration seulement |
| vert actuel des montants payés `#059669` | **3,8** | **trop pâle pour du texte** ; à remplacer par `#047857` (5,5) |

Le bleu nuit ne sert plus jamais de grand fond. Il reste seulement la couleur
des titres (`#0B1B4D`, celle de « Smart » dans le logo).

### Le fond et les petits dessins

C'est ce qui nous rendra reconnaissables.

- **Le papier « cahier d'écolier » (Seyès).** Les grands carreaux des cahiers
  français, connus de toutes les écoles francophones :
  - des lignes bleues très légères (4 à 6 % d'opacité) ;
  - la **marge rouge** sur la connexion, la vitrine et les en-têtes de page.
  
  C'est notre équivalent du papier millimétré de Scolaris, mais à nous.
- **Des petits dessins d'école**, au trait, très légers :
  - toque, livre ouvert (repris du logo), crayon, règle, équerre, globe,
    étoile, ampoule ;
  - pour la comptabilité : calculatrice, pièces, billet, tirelire.
  
  Disposés dans les en-têtes, les écrans vides, la connexion et le portail
  parent, jamais derrière un tableau de chiffres.
- **Des halos doux** de la couleur de l'école, aux coins des pages.
- **Réalisation** :
  - des SVG écrits dans le code (rien à télécharger, donc hors-ligne) ;
  - les icônes Lucide déjà utilisées dans l'application (licence libre) ;
  - **désactivés à l'impression** ;
  - désactivables par l'école dans Apparence (« fond décoratif »).

### Les lettres

- **Titres** : Plus Jakarta Sans, très gras. Scolaris utilise Poppins : ce choix
  nous distingue. Sora est une alternative. Les deux sont déjà embarquées.
- **Texte courant** : Inter.
- **Chiffres** : à chasse fixe dans les tableaux et les montants
  (`tabular-nums`).

### Les éléments

- **Menu clair** :
  - fond blanc ou très légèrement teinté ;
  - l'entrée active en pastille de la couleur de l'école ;
  - le même dessin pour l'administration et la comptabilité : aujourd'hui,
    elles ont deux menus différents.
- **Cartes** : blanches, arrondies (16 à 24 px), bordure fine, ombre douce.
- **Chiffres clés** : le principal en aplat dégradé de la couleur de l'école,
  les autres blancs.
- **Statuts** : pastilles identiques partout (Payé, Partiel, En retard, Annulé,
  Brouillon…).
- **Boutons** :
  - principal plein ;
  - secondaire blanc bordé ;
  - discret ;
  - danger.
- **Graphiques** : barres arrondies en dégradé de la couleur de l'école.
- **Écrans vides** : un petit dessin, une phrase et une action.

## 4. Le nouveau reçu (cahier des charges)

- **Mêmes données, même sécurité** : code signé, QR, numérotation par poste,
  « ANNULÉ », filigrane en option.
- **Lisible en noir et blanc** : la plupart des écoles impriment ainsi.
- **Mise en page A5**, de haut en bas :
  1. **en-tête** : logo, nom de l'école, coordonnées ; une fine bande de la
     couleur de l'école, au lieu d'un grand aplat ;
  2. **« Reçu de paiement »**, son numéro, la date et l'heure ;
  3. **le montant versé**, en très grand, avec la somme en toutes lettres ;
  4. **le statut** en pastille : « Soldé » en vert, ou « Reste à payer
     X GNF » en ambre ;
  5. **les lignes**, séparées par des pointillés : motif en clair (« Frais de
     scolarité », plus jamais « scolarite »), tranche ou période, mode de
     paiement, référence ;
  6. **l'élève** : nom, matricule, classe, année (une seule fois), parent ;
  7. **les versements précédents** : petit tableau (date, n°, montant). Ce qui
     manque aujourd'hui ;
  8. **total facture, payé, reste**, puis la barre d'avancement : « moins
     de 1 % » au lieu de « 0 % » ;
  9. **en bas** : le QR, le code de vérification, la zone cachet et signature.
- **Un seul modèle** pour le PDF, l'écran et la page de vérification : les
  dimensions et les libellés sont partagés, pour que les trois restent
  identiques.
- Les défauts du § 2 sont corrigés au passage.

## 5. La comptabilité

- **Même cadre** que le reste : menu clair, fond « cahier » discret, même en-tête.
- **Tableau de bord** :
  - chiffres clés (encaissé en aplat, reste à encaisser, élèves en retard,
    aujourd'hui) ;
  - barres des encaissements ;
  - modes de paiement ;
  - derniers paiements avec leurs pastilles.
- **Encaissement** :
  - recherche de l'élève, solde en grand, saisie du versement ;
  - le nouveau reçu s'affiche aussitôt, prêt à imprimer.
- **Impayés, paiements, frais, dépenses, salaires, rapports** :
  - tableaux aérés, en-têtes fixes ;
  - montants alignés à droite, en chiffres à chasse fixe ;
  - statuts en pastilles ;
  - montants « payés » dans le vert lisible.
- **Messages aux familles** : même identité. L'écran a été refait le 28/11, la
  mise à jour visuelle sera légère.

## 6. Méthode (pour que ce soit propre)

1. **Les jetons de couleur d'abord** (`frontend/src/app/globals.css`) :
   - on étend les variables existantes, sans les renommer :
     - nuances de la couleur de l'école (`--brand-primary-50` à `-700`),
       calculées avec `color-mix()` ;
     - fonds, surfaces, textes, bordures ;
     - succès, alerte, danger et info, chacun avec son fond et son texte
       lisible ;
     - arrondis, ombres, polices ;
   - si une école choisit une couleur trop claire, une couleur de texte lisible
     est calculée, comme pour le reçu (`couleur_lisible` côté serveur).
2. **La table de correspondance**, appliquée par un script, espace par espace,
   avec vérification à l'écran à chaque fois :

   | Aujourd'hui | Usage | Devient |
   |---|---|---|
   | `#e2e8f0` (870), `#cbd5e1` (226) | bordures | `--border-light`, `--border-strong` |
   | `#64748b` (840), `#94a3b8` (734), `#475569` (445), `#334155` (137) | textes secondaires | `--text-secondary`, `--text-muted` |
   | `#0f172a` (436), `#1e293b` (295) | titres | `--text-primary` (encre `#0B1B4D`) |
   | `#f8fafc` (411), `#f1f5f9` (453), `#ffffff` (129) | fonds | `--bg-body`, `--bg-soft`, `--bg-surface` |
   | `#6366f1` (162), `#3b82f6` (253), `#2563eb` (119) | marque, liens | `--brand-primary` |
   | `#10b981` (416), `#059669` (241), `#f0fdf4` (121) | payé, succès | `--success`, `--success-text` (`#047857`), `--success-bg` |
   | `#f59e0b` (249), `#d97706` (108), `#92400e` (106), `#fef3c7` (109) | partiel, alerte | `--warning`, `--warning-text`, `--warning-bg` |
   | `#ef4444` (233), `#dc2626` (151), `#fef2f2` (131), `#fee2e2` (109) | retard, erreur | `--danger`, `--danger-text`, `--danger-bg` |

   Le vert, l'ambre et le rouge gardent leur sens (payé, partiel, en retard) :
   le script ne les transforme jamais en couleur de l'école.
3. **Les composants partagés** (`components/ui/`) : Carte, Chiffre clé, Bouton,
   Pastille, En-tête de page, Tableau, Onglets, Champ, Fenêtre, Écran vide,
   Fond décoratif. Les pages les adoptent au fil de la refonte.
4. **Les cadres** (menus, en-têtes, fonds), puis **les pages**, espace par
   espace.
5. **À chaque étape** :
   - captures avant et après, avec le balayage du 22/11 (13 rôles, 371 pages,
     en ligne et sur un poste hors-ligne) ;
   - `tsc`, vitest et la suite backend ;
   - téléphone (390 px) ;
   - impression ;
   - application de bureau ;
   - contrôle de contraste.

## 7. Les étapes proposées

À valider au lancement ; chaque étape se termine par ta validation :

| Étape | Contenu | Tu valides |
|---|---|---|
| R0 — Maquettes | Tes choix (§ 8) ; maquettes du tableau de bord, de l'encaissement et du reçu | Les maquettes, avant tout changement en masse |
| R1 — Fondations | Jetons, fond « cahier » et dessins, composants partagés | Une page témoin |
| R2 — Cadres | Menus et en-têtes clairs ; administration et comptabilité unifiées | Navigation |
| R3 — Comptabilité et reçu | Les 20 pages ; le nouveau reçu (PDF, écran, vérification) | Un encaissement complet, reçu imprimé |
| R4 — Administration | Élèves, classes, enseignants, notes, bulletins, paramètres… | Balayage |
| R5 — Portails et accueil | Parent, enseignant, élève, personnel ; connexion ; vitrine | Balayage |
| R6 — Finition | Balayage complet en ligne et hors-ligne, corrections, PR vers `main` | La PR |

C'est un gros chantier, comparable à une phase du hors-ligne : plusieurs
séances. La comptabilité et le reçu (R3) peuvent passer en premier si tu
préfères, juste après les fondations.

## 8. À trancher le jour du lancement

1. **La couleur** : A (bleu du logo, recommandé), B, C, ou la tienne.
2. **La police des titres** : Plus Jakarta Sans (recommandé) ou Sora.
3. **Les dessins de fond** : le cahier Seyès et les dessins d'école te
   plaisent-ils ? Où les veux-tu ?
4. **Le reçu** :
   - A5 seul, ou aussi un **ticket 80 mm** pour les imprimantes de caisse ?
   - Deux exemplaires sur une feuille, école et parent ?
5. **Le mode sombre** : le refaire, ou le retirer ?
6. **Les autres documents** (factures, bulletins, cartes, certificats) :
   prennent-ils la nouvelle identité dans la foulée, ou plus tard ?
7. **L'ordre des étapes** : comptabilité et reçu d'abord ?

## 9. À respecter tout au long

- **Hors-ligne** : polices et dessins embarqués, aucune ressource externe. Le
  test `polices.test.ts` refuse déjà Google Fonts.
- **Le choix de couleur par école** continue de fonctionner partout, reçu
  compris.
- **Le même rendu** en ligne et sur un poste ; l'impression fonctionne dans
  l'application de bureau.
- **Ordinateurs modestes** : pas de flou lourd (`backdrop-filter`) sur de
  grandes surfaces ; des dessins légers.
- **Lisibilité** : contraste suffisant (au moins 4,5), focus visible au
  clavier, animations réduites si le système le demande.
- **Rien ne casse** :
  - le comportement des écrans ne change pas, seule leur apparence ;
  - balayage complet avant la PR.
- **Le dépôt est public** : jamais de captures d'un autre site dans git.

## 10. Où sont les fichiers

- Ce document : `.ai/REFONTE_SMARTSCHOOL.md` ;
- captures de Scolaris : `.ai/refonte/reference-scolaris/`, en local seulement ;
- captures « avant » de SmartSchool, dont le reçu actuel :
  `.ai/refonte/avant/`, en local seulement ;
- le logo : `frontend/public/brand/`.
