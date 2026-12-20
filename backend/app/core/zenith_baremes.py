"""
SMARTSCHOOL — Barèmes Zénith : appréciations, distinctions et sanctions.

CE QUE CE MODULE DÉCIDE
-----------------------
Trois choses, à partir d'une table de tranches :

1. **L'appréciation d'une matière**, d'après la note de cette matière
   (« Bon travail », « Effort insuffisant »…).
2. **L'appréciation de conduite**, d'après la note de conduite
   (« Bonne conduite », « Avertissement », « Blâme »). Même table, autre
   colonne : la conduite se lit sur la même échelle que le travail, mais ne
   se dit pas avec les mêmes mots.
3. **La distinction ou la sanction**, d'après la moyenne générale — puis
   écrasée par un blâme si la conduite est insuffisante.

LA CONDUITE EST UNE MATIÈRE COMME LES AUTRES
--------------------------------------------
Décision de l'école, et elle est structurante : la note de conduite est
saisie comme une note de matière, avec son coefficient, et **elle entre dans
la moyenne générale** au même titre que le français. Il n'y a donc pas de
module de conduite séparé, pas de seconde saisie, pas de pondération à
inventer. Ce qui la distingue tient en deux points : son appréciation se lit
dans une autre colonne du barème, et sa note commande la distinction.

LE VERROU DE CONDUITE
---------------------
Au secondaire, une conduite inférieure ou égale à 11/20 donne **Blâme**,
quelle que soit la moyenne : un élève à 17 de moyenne avec 10 de conduite
est blâmé. C'est une règle de discipline, pas une règle de calcul — elle ne
se négocie pas avec le niveau académique, et c'est tout son objet.

TOUT EST CONFIGURABLE, RIEN N'EST IMPOSÉ
-----------------------------------------
Les valeurs ci-dessous sont celles de Zénith, préchargées. Une autre école
qui choisit cette feuille garde ses propres seuils, ses propres intitulés et
son propre verrou de conduite. Les barèmes sont rangés par établissement ET
par cycle : le primaire note sur 10, le secondaire sur 20, et une école peut
décider autrement pour chacun.

CE QUE CE MODULE NE FAIT PAS
----------------------------
Il n'écrit pas l'appréciation du conseil : elle reste manuscrite, l'école
l'écrit au stylo après impression. C'est une demande expresse, et la
remplacer par une phrase choisie automatiquement reviendrait à faire parler
le conseil de classe à sa place.
"""
import json
from typing import List, Optional

# Catégorie et clé où les barèmes sont rangés (table ss_parametres).
CATEGORIE = "NOTATION"
CLE_BAREME = "zenith.bareme.{cycle}"
CLE_SEUIL_CONDUITE = "zenith.conduite.seuil.{cycle}"
CLE_COMPARATEUR_CONDUITE = "zenith.conduite.comparateur.{cycle}"
CLE_SANCTION_CONDUITE = "zenith.conduite.sanction.{cycle}"
CLE_MATIERE_CONDUITE = "zenith.conduite.matiere"

# Libellés qui désignent la matière de conduite quand l'école n'a rien précisé.
#
# PLUSIEURS noms, et c'est délibéré. La première mise en production l'a prouvé :
# le barème ne cherchait que « conduite », l'école avait nommé sa matière
# « Discipline », et le verrou ne s'est jamais déclenché — un élève à 15,00 de
# moyenne avec 9,00 de discipline est sorti avec un Tableau d'honneur. Un
# verrou qui ne reconnaît pas la matière qu'il surveille ne proteste pas : il
# se tait, et le bulletin part quand même. D'où la liste, et le réglage par
# école juste en dessous.
LIBELLES_CONDUITE_DEFAUT = ("conduite", "discipline", "comportement")

# Conservé pour les appels existants qui attendaient un seul libellé.
LIBELLE_CONDUITE_DEFAUT = LIBELLES_CONDUITE_DEFAUT[0]

# Un libellé trop court reconnaîtrait n'importe quelle matière (« a » est dans
# « Mathématiques »). En dessous de trois lettres, on l'ignore : mieux vaut un
# réglage sans effet qu'un verrou qui blâme toute une classe.
LONGUEUR_MINIMALE_LIBELLE = 3

# Comparateurs acceptés pour le verrou de conduite. L'école choisit si
# l'égalité exacte au seuil bloque ou non : à 11,00 pile, un élève bascule
# d'un côté ou de l'autre, et ce n'est pas au logiciel d'en décider.
COMPARATEURS = {
    "<=": lambda note, seuil: note <= seuil,
    "<": lambda note, seuil: note < seuil,
}
# Décision de l'école : une conduite EXACTEMENT au seuil ne bloque pas.
# 11/20 pile est une conduite acceptable, c'est en dessous que la sanction
# tombe. Le comparateur reste réglable par cycle.
COMPARATEUR_DEFAUT = "<"


def _t(mini, maxi, distinction, conduite, appreciation,
       min_inclus=False, max_inclus=True) -> dict:
    """Une tranche. Par défaut `mini < M ≤ maxi`, comme les fiches Zénith.

    Les bornes sont explicites parce qu'une moyenne tombe exactement dessus
    plus souvent qu'on ne croit : 12,50 n'est pas un cas d'école, et selon
    l'inclusivité l'élève est « Passable » ou « Satisfaisant ».
    """
    return {
        "min": mini, "max": maxi,
        "min_inclus": min_inclus, "max_inclus": max_inclus,
        "distinction": distinction, "conduite": conduite,
        "appreciation": appreciation,
    }


# ── Barème primaire Zénith, sur 10 ─────────────────────────────────────
BAREME_PRIMAIRE = [
    _t(0, 2.50, "Blâme", "Blâme", "Mauvais travail"),
    _t(2.50, 3.50, "Blâme", "Blâme", "Très faible"),
    _t(3.50, 4.00, "Blâme", "Blâme", "Faible"),
    _t(4.00, 4.75, "Avertissement", "Blâme", "Effort insuffisant"),
    _t(4.75, 5.00, "", "Avertissement", "Acceptable"),
    _t(5.00, 6.25, "", "Avertissement", "Passable"),
    # Le seuil du Tableau d'honneur est INCLUSIF : un élève exactement à
    # 6,75 l'obtient. La tranche précédente s'arrête donc juste avant,
    # sinon 6,75 appartiendrait aux deux.
    _t(6.25, 6.75, "", "Avertissement", "Assez bon travail", max_inclus=False),
    _t(6.75, 7.00, "Tableau d'honneur", "Bonne conduite", "Bon travail", min_inclus=True),
    _t(7.00, 7.75, "Tableau d'honneur + Encouragements", "Bonne conduite", "Très bon travail"),
    _t(7.75, None, "Tableau d'honneur + Félicitations", "Bonne conduite", "Excellent travail"),
]

# ── Barème secondaire Zénith (collège et lycée), sur 20 ────────────────
# Les tranches intermédiaires laissent la distinction VIDE plutôt que de
# porter « Avertissement » : le cahier des charges dit qu'une moyenne
# insuffisante sans faute de conduite laisse le champ vide. Annoncer un
# avertissement à un élève simplement moyen serait une sanction qu'aucun
# conseil n'a prononcée. L'école peut le changer : c'est un paramètre.
BAREME_SECONDAIRE = [
    _t(0, 5.00, "Blâme", "Blâme", "Mauvais travail"),
    _t(5.00, 7.00, "Blâme", "Blâme", "Très faible"),
    _t(7.00, 8.00, "Blâme", "Blâme", "Faible"),
    _t(8.00, 9.50, "Avertissement", "Blâme", "Effort insuffisant"),
    _t(9.50, 10.50, "", "Avertissement", "Acceptable"),
    _t(10.50, 11.50, "", "Avertissement", "Passable"),
    _t(11.50, 12.50, "", "Avertissement", "Satisfaisant"),
    # Le seuil du Tableau d'honneur est INCLUSIF : un élève exactement à
    # 13,50 l'obtient, et son satisfecit avec. La tranche précédente
    # s'arrête donc juste avant, sinon 13,50 appartiendrait aux deux.
    _t(12.50, 13.50, "", "Bonne conduite", "Assez bon travail", max_inclus=False),
    _t(13.50, 14.50, "Tableau d'honneur", "Bonne conduite", "Bon travail", min_inclus=True),
    _t(14.50, 15.50, "Tableau d'honneur + Encouragements", "Bonne conduite", "Très bon travail"),
    _t(15.50, None, "Tableau d'honneur + Félicitations", "Bonne conduite", "Excellent travail"),
]

# Verrou de conduite : valeurs confirmées par Zénith.
SEUIL_CONDUITE = {"maternelle": 6.0, "primaire": 6.0, "college": 11.0, "lycee": 11.0}
# Ce qui s'imprime quand le verrou de conduite s'applique — le cas d'un élève
# qui méritait la distinction mais dont la conduite ne suit pas.
#
# « Blâme » disait la sanction sans dire ce qu'elle coûte. Le libellé nomme
# désormais ce que l'élève PERD, parce que c'est l'information utile pour la
# famille : il avait la moyenne, c'est sa conduite qui l'a privé du tableau
# d'honneur. Reste modifiable par école depuis l'écran des barèmes.
SANCTION_CONDUITE_DEFAUT = "Tableau d'honneur refusé pour mauvaise conduite"

# Les mots qui font d'une « distinction » une sanction.
#
# UNE SEULE LISTE, et elle est ici. Deux endroits en ont besoin — le satisfecit
# (`a_le_tableau_d_honneur`) et la couleur de la feuille
# (`bulletin_zenith.couleurs_de_la_distinction`) — et tous deux tombent dans le
# même piège : « Tableau d'honneur refusé pour mauvaise conduite » CONTIENT
# « tableau d'honneur ». Tenir deux listes séparées finirait par n'en corriger
# qu'une, et l'écart ne se verrait que sur les bulletins d'élèves sanctionnés.
MOTS_REFUS_DISTINCTION = ("refus", "blame", "avertissement", "sanction", "exclusion")
_MOTS_REFUS_DISTINCTION = MOTS_REFUS_DISTINCTION  # usage interne

_PAR_CYCLE = {
    "maternelle": BAREME_PRIMAIRE,
    "primaire": BAREME_PRIMAIRE,
    "college": BAREME_SECONDAIRE,
    "lycee": BAREME_SECONDAIRE,
}


def bareme_par_defaut(cycle_key: str) -> List[dict]:
    """Le barème Zénith du cycle. Copie profonde : l'appelant peut le
    modifier sans contaminer les autres écoles du même processus."""
    import copy
    return copy.deepcopy(_PAR_CYCLE.get((cycle_key or "").lower(), BAREME_SECONDAIRE))


# ════════════════════════════════════════════════════════════════════════
# LECTURE DES TRANCHES
# ════════════════════════════════════════════════════════════════════════

def _dans_la_tranche(tranche: dict, valeur: float) -> bool:
    mini, maxi = tranche.get("min"), tranche.get("max")
    if mini is not None:
        if tranche.get("min_inclus"):
            if valeur < mini:
                return False
        elif valeur <= mini:
            return False
    if maxi is not None:
        if tranche.get("max_inclus", True):
            if valeur > maxi:
                return False
        elif valeur >= maxi:
            return False
    return True


def tranche_pour(bareme: List[dict], valeur: Optional[float]) -> Optional[dict]:
    """La tranche où tombe une note, ou None.

    None aussi quand la note est absente : une matière non évaluée n'a pas
    d'appréciation. Inventer « Mauvais travail » pour un élève qu'on n'a
    jamais noté serait une accusation, pas une information.
    """
    if valeur is None:
        return None
    try:
        valeur = float(valeur)
    except (TypeError, ValueError):
        return None
    for tranche in bareme or []:
        if _dans_la_tranche(tranche, valeur):
            return tranche
    return None


def appreciation_travail(bareme: List[dict], note: Optional[float]) -> str:
    tranche = tranche_pour(bareme, note)
    return (tranche or {}).get("appreciation", "") or ""


def appreciation_conduite(bareme: List[dict], note_conduite: Optional[float]) -> str:
    tranche = tranche_pour(bareme, note_conduite)
    return (tranche or {}).get("conduite", "") or ""


def distinction(
    bareme: List[dict],
    moyenne_generale: Optional[float],
    note_conduite: Optional[float] = None,
    seuil_conduite: Optional[float] = None,
    comparateur: str = COMPARATEUR_DEFAUT,
    sanction_conduite: str = SANCTION_CONDUITE_DEFAUT,
) -> str:
    """Ce qui s'imprime dans « Distinction / Sanction ».

    **La conduite l'emporte sur la moyenne.** Un élève à 17 de moyenne avec
    10 de conduite est blâmé : c'est une règle de discipline, et la contourner
    par un bon bulletin la viderait de son sens.

    Sans note de conduite, on ne bloque rien : on ne sanctionne pas un élève
    pour une note que l'école n'a pas saisie.
    """
    if note_conduite is not None and seuil_conduite is not None:
        teste = COMPARATEURS.get(comparateur, COMPARATEURS[COMPARATEUR_DEFAUT])
        try:
            if teste(float(note_conduite), float(seuil_conduite)):
                return sanction_conduite
        except (TypeError, ValueError):
            pass
    tranche = tranche_pour(bareme, moyenne_generale)
    return (tranche or {}).get("distinction", "") or ""


def a_le_tableau_d_honneur(texte_distinction: str) -> bool:
    """Le Tableau d'honneur est le prérequis du satisfecit (§11.1).

    On regarde le texte réellement attribué, et non la moyenne : un élève
    privé de distinction par sa conduite ne doit jamais recevoir de
    satisfecit.

    ATTENTION AU PIÈGE, IL A DÉJÀ MORDU
    -----------------------------------
    La sanction de conduite s'appelle « Tableau d'honneur REFUSÉ pour mauvaise
    conduite » : elle nomme ce que l'élève perd, et contient donc les mots
    « tableau d'honneur ». Un simple test d'inclusion répondait OUI sur ce
    texte, et l'élève sanctionné recevait le satisfecit que le verrou venait
    précisément de lui retirer.

    Les mots de refus se cherchent donc EN PREMIER. Même piège, même ordre et
    même liste que `couleurs_de_la_distinction` dans `bulletin_zenith.py` :
    toute distinction qui parle de refus ou de sanction n'en est pas une.
    """
    texte = _sans_accent(texte_distinction)
    if not texte:
        return False
    if any(mot in texte for mot in _MOTS_REFUS_DISTINCTION):
        return False
    return "tableau d'honneur" in texte or "tableau d honneur" in texte


# ════════════════════════════════════════════════════════════════════════
# COHÉRENCE D'UN BARÈME MODIFIÉ PAR UNE ÉCOLE
# ════════════════════════════════════════════════════════════════════════

def verifier_coherence(bareme: List[dict]) -> List[str]:
    """Les anomalies d'un barème, en français, pour l'écran de paramétrage.

    Un trou entre deux tranches laisse un élève sans appréciation ; un
    chevauchement lui en donne deux selon l'ordre des lignes. Les deux se
    découvrent le jour de la distribution des bulletins si personne ne
    vérifie avant.
    """
    anomalies = []
    if not bareme:
        return ["Le barème est vide."]

    rangees = sorted(bareme, key=lambda t: (t.get("min") if t.get("min") is not None else -1e9))
    for i, tranche in enumerate(rangees):
        mini, maxi = tranche.get("min"), tranche.get("max")
        if mini is not None and maxi is not None and mini >= maxi:
            anomalies.append(f"Tranche {i + 1} : la borne basse ({mini}) n'est pas sous la borne haute ({maxi}).")

    for i in range(len(rangees) - 1):
        fin, debut = rangees[i].get("max"), rangees[i + 1].get("min")
        if fin is None:
            anomalies.append(f"Tranche {i + 1} : une tranche sans borne haute doit être la dernière.")
            continue
        if debut is None:
            continue
        if debut > fin:
            anomalies.append(
                f"Trou entre {fin} et {debut} : une moyenne dans cet intervalle n'aurait aucune appréciation.")
        elif debut < fin:
            anomalies.append(
                f"Chevauchement entre {debut} et {fin} : une moyenne y tomberait dans deux tranches.")
        elif rangees[i].get("max_inclus", True) and rangees[i + 1].get("min_inclus"):
            anomalies.append(
                f"La valeur {fin} appartient à deux tranches : une seule des deux bornes peut l'inclure.")
        elif not rangees[i].get("max_inclus", True) and not rangees[i + 1].get("min_inclus"):
            anomalies.append(
                f"La valeur {fin} n'appartient à aucune tranche : une des deux bornes doit l'inclure.")

    if rangees and rangees[-1].get("max") is not None:
        anomalies.append(
            "La dernière tranche a une borne haute : une moyenne au-dessus n'aurait aucune appréciation.")
    return anomalies


# ════════════════════════════════════════════════════════════════════════
# CHARGEMENT DEPUIS LES PARAMÈTRES DE L'ÉCOLE
# ════════════════════════════════════════════════════════════════════════

def _parametre(db, etablissement_id: int, cle: str) -> Optional[str]:
    from app.models.academique import ParametreEtablissement
    try:
        ligne = db.query(ParametreEtablissement).filter(
            ParametreEtablissement.etablissement_id == etablissement_id,
            ParametreEtablissement.categorie == CATEGORIE,
            ParametreEtablissement.cle == cle,
        ).first()
        return ligne.valeur if ligne else None
    except Exception:
        return None


def charger_bareme(db, etablissement_id: int, cycle_key: str) -> List[dict]:
    """Le barème de cette école pour ce cycle, ou celui de Zénith à défaut.

    Un barème enregistré illisible (JSON abîmé par une manipulation) retombe
    sur le défaut plutôt que de faire échouer l'impression : un bulletin doit
    sortir, même quand un paramètre est cassé.
    """
    brut = _parametre(db, etablissement_id, CLE_BAREME.format(cycle=(cycle_key or "").lower()))
    if not brut:
        return bareme_par_defaut(cycle_key)
    try:
        charge = json.loads(brut)
        return charge if isinstance(charge, list) and charge else bareme_par_defaut(cycle_key)
    except (ValueError, TypeError):
        return bareme_par_defaut(cycle_key)


def charger_verrou_conduite(db, etablissement_id: int, cycle_key: str) -> dict:
    """Seuil, comparateur et sanction de conduite pour ce cycle."""
    cycle = (cycle_key or "").lower()

    brut = _parametre(db, etablissement_id, CLE_SEUIL_CONDUITE.format(cycle=cycle))
    try:
        seuil = float(brut) if brut not in (None, "") else SEUIL_CONDUITE.get(cycle, 11.0)
    except (TypeError, ValueError):
        seuil = SEUIL_CONDUITE.get(cycle, 11.0)

    comparateur = _parametre(db, etablissement_id, CLE_COMPARATEUR_CONDUITE.format(cycle=cycle))
    if comparateur not in COMPARATEURS:
        comparateur = COMPARATEUR_DEFAUT

    sanction = _parametre(db, etablissement_id, CLE_SANCTION_CONDUITE.format(cycle=cycle))
    return {
        "seuil": seuil,
        "comparateur": comparateur,
        "sanction": sanction or SANCTION_CONDUITE_DEFAUT,
    }


def _sans_accent(texte: str) -> str:
    table = str.maketrans("àáâãäçèéêëìíîïñòóôõöùúûüýÿ", "aaaaaceeeeiiiinooooouuuuyy")
    return (texte or "").strip().lower().translate(table)


def libelles_matiere_conduite(db, etablissement_id: int) -> tuple:
    """Comment s'appelle la matière de conduite dans cette école.

    L'école peut en saisir plusieurs, séparées par une virgule, un point-virgule,
    une barre oblique ou un retour à la ligne : certaines écoles tiennent
    « Conduite » au collège et « Comportement » au primaire, sur la même feuille
    de paramètres. On accepte les quatre séparateurs parce qu'on ne sait pas
    d'avance lequel une direction emploiera, et qu'un réglage mal découpé ne
    reconnaîtrait plus rien — sans le dire. Sans rien de saisi, on retombe sur
    les noms courants.
    """
    brut = str(_parametre(db, etablissement_id, CLE_MATIERE_CONDUITE) or "")
    for separateur in (";", "/", "\n"):
        brut = brut.replace(separateur, ",")
    morceaux = (_sans_accent(m) for m in brut.split(","))
    choisis = tuple(m for m in morceaux if len(m) >= LONGUEUR_MINIMALE_LIBELLE)
    return choisis or LIBELLES_CONDUITE_DEFAUT


def libelle_matiere_conduite(db, etablissement_id: int) -> str:
    """Le premier libellé de conduite — conservé pour les appels existants."""
    return libelles_matiere_conduite(db, etablissement_id)[0]


def est_la_conduite(libelle_matiere: str, libelles_attendus=LIBELLES_CONDUITE_DEFAUT) -> bool:
    """Cette matière est-elle la conduite ?

    Comparaison sans accent ni casse, sur plusieurs noms possibles : une école
    écrit « Conduite », une autre « DISCIPLINE », une troisième
    « Conduite / Comportement ». Rater la reconnaissance reviendrait à
    n'appliquer aucun verrou de conduite — et personne ne s'en apercevrait,
    puisque les bulletins sortiraient quand même. C'est exactement ce qui
    s'est produit la première fois.

    Accepte un libellé seul ou une liste, pour que les appels déjà écrits
    continuent de fonctionner sans changement.
    """
    if isinstance(libelles_attendus, str):
        libelles_attendus = (libelles_attendus,)
    matiere = _sans_accent(libelle_matiere)
    if not matiere:
        return False
    # La longueur se mesure APRÈS nettoyage : « ab » entouré d'espaces ferait
    # six caractères avant, deux après, et reconnaîtrait « Arabe ».
    candidats = (_sans_accent(a) for a in (libelles_attendus or ()))
    return any(
        len(candidat) >= LONGUEUR_MINIMALE_LIBELLE and candidat in matiere
        for candidat in candidats
    )
