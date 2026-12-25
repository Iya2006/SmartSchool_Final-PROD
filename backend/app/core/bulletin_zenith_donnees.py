"""
SMARTSCHOOL — Alimenter le bulletin « référence Zénith » depuis la base.

Le dessin (`bulletin_zenith.py`) ne sait rien de la base ; ce module fait le
pont. Les deux restent séparés pour une raison pratique : on peut relire une
feuille d'exemple sans base pour juger la mise en page, et le jour où une
règle de calcul change, le tracé ne bouge pas.

Rien ici n'invente un calcul. Les moyennes, les rangs et les mentions
viennent de ce que l'école a déjà calculé (`ss_bulletins`, `ss_bulletin_lignes`) :
un bulletin qui afficherait un chiffre différent de l'écran Résultats serait
pire qu'un bulletin absent.
"""
from typing import Optional

from sqlalchemy.orm import Session

from app.models.academique import (
    Affectation, AnneeScolaire, Bulletin, BulletinLigne, Classe, ClasseMatiere,
    Cycle, Eleve, Enseignant, Etablissement, Inscription, Matiere, Niveau, Trimestre,
)

# Clé de paramètre où l'école saisit sa chaîne administrative. Propre à
# chaque école : deux établissements de deux préfectures n'ont ni la même
# IRE, ni la même DCE, ni la même DSEE.
CLE_TUTELLE = "documents.tutelle"
CLE_DEVISE = "documents.devise_bulletin"
# Le chef d'établissement signe la feuille. Son nom est d'abord celui qu'il a
# saisi pour les documents ; à défaut on reprend le directeur de la fiche
# établissement, pour qu'une école qui a déjà rempli son identité n'ait rien à
# ressaisir. Sa fonction se déduit du cycle, sauf si l'école en décide autrement
# (un « Directeur des études » n'est ni un Proviseur ni un Principal).
CLE_NOM_CHEF = "documents.nom_chef"
CLE_FONCTION_CHEF = "documents.fonction_chef"


def _lignes_tutelle(settings: dict, etablissement) -> list:
    """Les quatre lignes de tutelle, telles que l'école les a saisies.

    Acceptées en texte libre, une par ligne ou séparées par « / » : on ne
    sait pas d'avance comment une direction les tapera, et refuser sa
    saisie pour une virgule serait absurde.
    """
    brut = (settings or {}).get(CLE_TUTELLE) or ""
    if not brut and etablissement is not None:
        brut = getattr(etablissement, "tutelle", "") or ""
    morceaux = [m.strip() for m in str(brut).replace("/", "\n").splitlines()]
    return [m for m in morceaux if m][:4]


def _contact(etablissement) -> str:
    if etablissement is None:
        return ""
    bouts = []
    email = (getattr(etablissement, "email", "") or "").strip()
    if email:
        bouts.append(f"Email : {email}")
    quartier = (getattr(etablissement, "adresse", "") or "").strip()
    ville = (getattr(etablissement, "ville", "") or "").strip()
    lieu = " / ".join(x for x in (quartier, ville) if x)
    if lieu:
        bouts.append(f"Quartier : {lieu}")
    return " / ".join(bouts)


def _telephone(etablissement) -> str:
    tel = (getattr(etablissement, "telephone", "") or "").strip() if etablissement else ""
    return f"Tél : {tel}" if tel else ""


def _chemin_logo(etablissement) -> Optional[str]:
    """Chemin disque du logo téléversé, s'il existe.

    L'école enregistre une URL servie par l'API ; le PDF a besoin du fichier.
    On ne devine qu'une chose, le dossier des téléversements — toute autre
    forme d'URL (lien externe) est ignorée plutôt que d'échouer.
    """
    import os

    url = (getattr(etablissement, "logo_url", "") or "").strip() if etablissement else ""
    if not url or url.startswith(("http://", "https://")):
        return None
    racine = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    chemin = os.path.join(racine, url.lstrip("/\\").replace("/", os.sep))
    return chemin if os.path.isfile(chemin) else None


def _chemin_photo(eleve) -> Optional[str]:
    """Chemin disque de la photo de l'élève, si elle existe.

    Même résolution que le logo de l'école : l'application enregistre une URL
    servie par l'API, le PDF a besoin du fichier. Une URL externe est ignorée
    plutôt que d'échouer — un bulletin ne doit jamais rater son impression à
    cause d'une image.
    """
    import os

    url = (getattr(eleve, "photo_url", "") or "").strip() if eleve else ""
    if not url or url.startswith(("http://", "https://")):
        return None
    racine = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    chemin = os.path.join(racine, url.lstrip("/\\").replace("/", os.sep))
    return chemin if os.path.isfile(chemin) else None


def _cycle_de_la_classe(db: Session, classe) -> str:
    niveau = db.query(Niveau).filter(Niveau.niveau_id == classe.niveau_id).first()
    if not niveau:
        return ""
    cycle = db.query(Cycle).filter(Cycle.cycle_id == niveau.cycle_id).first()
    return (cycle.libelle if cycle else "") or ""


def _enseignants_de_la_classe(db: Session, classe_id: int) -> dict:
    """{matiere_id: « M. KEÏTA »} — l'enseignant affecté à cette matière.

    Une matière sans enseignant affecté rend une case vide : mieux qu'un nom
    approché, qu'un parent lirait comme une erreur de l'école.
    """
    lignes = (
        db.query(Affectation, Enseignant)
        .join(Enseignant, Enseignant.enseignant_id == Affectation.enseignant_id)
        .filter(Affectation.classe_id == classe_id)
        .all()
    )
    par_matiere = {}
    for aff, ens in lignes:
        if aff.matiere_id in par_matiere:
            continue
        initiale = (ens.prenom or "").strip()[:1]
        nom = (ens.nom or "").strip().upper()
        par_matiere[aff.matiere_id] = f"{initiale}. {nom}".strip(". ") if initiale else nom
    return par_matiere


def _rangs_par_matiere(db: Session, bulletin, classe_id: int) -> dict:
    """{matiere_id: rang de CET élève dans la classe, en « 3e »}.

    Calculé sur les bulletins de la même période et de la même classe : le
    rang par matière ne figure nulle part en base, et le recalculer ici
    garantit qu'il correspond aux moyennes imprimées juste à côté.
    Les ex æquo partagent le même rang, comme partout ailleurs.
    """
    requete = (
        db.query(BulletinLigne.matiere_id, BulletinLigne.moyenne_matiere, Bulletin.inscription_id)
        .join(Bulletin, Bulletin.bulletin_id == BulletinLigne.bulletin_id)
        .join(Inscription, Inscription.inscription_id == Bulletin.inscription_id)
        .filter(
            Inscription.classe_id == classe_id,
            Bulletin.type_bulletin == bulletin.type_bulletin,
            BulletinLigne.moyenne_matiere.isnot(None),
        )
    )
    if bulletin.trimestre_id:
        requete = requete.filter(Bulletin.trimestre_id == bulletin.trimestre_id)
    else:
        requete = requete.filter(Bulletin.trimestre_id.is_(None))

    par_matiere = {}
    for matiere_id, moyenne, inscription_id in requete.all():
        par_matiere.setdefault(matiere_id, []).append((float(moyenne), inscription_id))

    rangs = {}
    for matiere_id, valeurs in par_matiere.items():
        valeurs.sort(key=lambda v: v[0], reverse=True)
        for position, (valeur, inscription_id) in enumerate(valeurs, start=1):
            if inscription_id != bulletin.inscription_id:
                continue
            # Ex æquo : on remonte au premier qui a la même moyenne.
            rang = next(i + 1 for i, (v, _) in enumerate(valeurs) if v == valeur)
            rangs[matiere_id] = f"{rang}e" if rang > 1 else "1e"
            break
    return rangs


def _moyennes_de_la_classe(db: Session, bulletin, classe_id: int) -> tuple:
    """(plus élevée, plus faible, effectif classé) pour la même période."""
    requete = (
        db.query(Bulletin.moyenne_generale)
        .join(Inscription, Inscription.inscription_id == Bulletin.inscription_id)
        .filter(
            Inscription.classe_id == classe_id,
            Bulletin.type_bulletin == bulletin.type_bulletin,
            Bulletin.moyenne_generale.isnot(None),
        )
    )
    if bulletin.trimestre_id:
        requete = requete.filter(Bulletin.trimestre_id == bulletin.trimestre_id)
    else:
        requete = requete.filter(Bulletin.trimestre_id.is_(None))
    valeurs = [float(m) for (m,) in requete.all()]
    if not valeurs:
        return None, None, 0
    return max(valeurs), min(valeurs), len(valeurs)


def _titre(bulletin, trimestre, annee) -> str:
    periode = (trimestre.libelle if trimestre else "ANNÉE").upper()
    libelle_annee = (annee.libelle if annee else "") or ""
    return f"BULLETIN DE NOTES ({periode}{' ' + libelle_annee if libelle_annee else ''})"


def construire(db: Session, bulletin_id: int, base_publique: str = "") -> dict:
    """Le dictionnaire attendu par `bulletin_zenith.generer_pdf_zenith`."""
    from app.core.bulletin_zenith import couleurs_du_cycle, fonction_du_cycle  # noqa: F401
    from app.core.documents_settings import get_documents_settings
    from app.core.verification_bulletin import code_verification, url_verification

    bulletin = db.query(Bulletin).filter(Bulletin.bulletin_id == bulletin_id).first()
    if not bulletin:
        raise ValueError("Bulletin non trouvé")
    inscription = db.query(Inscription).filter(
        Inscription.inscription_id == bulletin.inscription_id).first()
    eleve = db.query(Eleve).filter(Eleve.eleve_id == inscription.eleve_id).first()
    classe = db.query(Classe).filter(Classe.classe_id == inscription.classe_id).first()
    annee = db.query(AnneeScolaire).filter(
        AnneeScolaire.annee_id == inscription.annee_id).first()
    trimestre = db.query(Trimestre).filter(
        Trimestre.trimestre_id == bulletin.trimestre_id).first() if bulletin.trimestre_id else None
    etablissement = db.query(Etablissement).filter(
        Etablissement.etablissement_id == classe.etablissement_id).first()
    settings = get_documents_settings(db, classe.etablissement_id)

    cycle = _cycle_de_la_classe(db, classe)
    enseignants = _enseignants_de_la_classe(db, classe.classe_id)
    rangs = _rangs_par_matiere(db, bulletin, classe.classe_id)

    coefficients = {
        cm.matiere_id: float(cm.coefficient or 1)
        for cm in db.query(ClasseMatiere).filter(
            ClasseMatiere.classe_id == classe.classe_id).all()
    }

    lignes = (
        db.query(BulletinLigne, Matiere)
        .join(Matiere, Matiere.matiere_id == BulletinLigne.matiere_id)
        .filter(BulletinLigne.bulletin_id == bulletin_id)
        .order_by(Matiere.libelle)
        .all()
    )

    # ── Barème de l'école pour ce cycle ──
    # Les appréciations et la distinction ne sont plus recopiées à la main :
    # elles se lisent dans le barème. Trois automatisations distinctes, et
    # elles ne lisent pas la même note : l'appréciation d'une matière vient
    # de la note de cette matière, celle de la conduite de la note de
    # conduite, et la distinction de la moyenne générale.
    from app.core.zenith_baremes import (
        appreciation_conduite, appreciation_travail, charger_bareme,
        charger_verrou_conduite, distinction, est_la_conduite,
        libelles_matiere_conduite,
    )
    from app.services.notation import get_bareme_defaut_cycle, get_cycle_key

    cycle_key = get_cycle_key(classe.classe_id, db)
    echelle = get_bareme_defaut_cycle(db, classe.etablissement_id, cycle_key)
    bareme = charger_bareme(db, classe.etablissement_id, cycle_key)
    verrou = charger_verrou_conduite(db, classe.etablissement_id, cycle_key)
    libelles_conduite = libelles_matiere_conduite(db, classe.etablissement_id)

    # La conduite se lit en DERNIÈRE ligne du tableau, après les matières
    # enseignées — c'est sa place sur le modèle, et elle se justifie : ce n'est
    # pas une matière du programme, c'est le jugement de l'école sur la tenue
    # de l'élève, et c'est elle qui commande la distinction juste en dessous.
    # Le tri par ordre alphabétique la plaçait en tête quand elle s'appelait
    # « Discipline ». `sorted` est stable : l'ordre alphabétique est conservé
    # à l'intérieur de chaque groupe.
    lignes = sorted(
        lignes,
        key=lambda couple: 1 if est_la_conduite(couple[1].libelle, libelles_conduite) else 0,
    )

    # Une matière où l'élève n'a aucune note NE FIGURE PAS sur la feuille
    # Zénith — décision de l'école. Le calcul, lui, ne change pas : elle ne
    # comptait déjà ni dans les totaux ni dans la moyenne.
    #
    # Ce qui se perd avec elle : une matière que l'enseignant a simplement
    # oublié de noter disparaît aussi, et le bulletin ne la réclame plus.
    # C'est l'écran Notes qui garde ce contrôle — il affiche le nombre de
    # notes saisies par épreuve, et le bouton de validation en lot signale
    # nommément les épreuves sans aucune note.
    #
    # Le bulletin CLASSIQUE continue de les afficher : cette règle ne vaut
    # que pour Zénith.
    lignes = [(ligne, matiere) for ligne, matiere in lignes
              if ligne.moyenne_matiere is not None]

    matieres = []
    total_coef = 0.0
    total_notes = 0.0
    total_coefficientees = 0.0
    note_conduite = None
    for i, (ligne, matiere) in enumerate(lignes, start=1):
        note = float(ligne.moyenne_matiere) if ligne.moyenne_matiere is not None else None
        coef = float(ligne.coefficient) if ligne.coefficient else coefficients.get(matiere.matiere_id, 1.0)
        coefficientee = round(note * coef, 2) if note is not None else None
        # La conduite est une matière comme les autres : elle compte dans la
        # moyenne, avec son coefficient. Elle n'est mise à part que sur deux
        # points — son appréciation se lit dans l'autre colonne du barème, et
        # sa note commande la distinction.
        conduite = est_la_conduite(matiere.libelle, libelles_conduite)
        if conduite and note is not None:
            note_conduite = note
        if note is not None:
            total_coef += coef
            total_notes += note
            total_coefficientees += coefficientee
        # Le barème de l'école l'emporte sur l'appréciation déjà enregistrée.
        # Celle-ci vient de l'échelle générique de SmartSchool ; l'afficher
        # ici mettrait sur la même feuille des mots qui contredisent le
        # barème imprimé juste à côté. On ne retombe sur elle que si le
        # barème ne dit rien — typiquement une matière non notée.
        if note is None:
            # Pas évalué : pas d'appréciation. Surtout pas celle qui traîne
            # en base — elle viendrait d'une période où l'élève avait été
            # noté, et laisserait croire à un travail jamais constaté.
            texte = ""
        elif conduite:
            texte = appreciation_conduite(bareme, note)
        else:
            texte = appreciation_travail(bareme, note) or (ligne.appreciation or "")
        matieres.append({
            "numero": i,
            "matiere": matiere.libelle,
            "coefficient": int(coef) if float(coef).is_integer() else coef,
            "note": note,
            "note_coefficientee": coefficientee,
            "rang": rangs.get(matiere.matiere_id, ""),
            "appreciation": (texte or "").upper(),
            "enseignant": enseignants.get(matiere.matiere_id, ""),
        })

    plus_haute, plus_basse, effectif_classe = _moyennes_de_la_classe(db, bulletin, classe.classe_id)
    effectif = bulletin.effectif_classe or effectif_classe or 0

    code = code_verification(bulletin)
    url = url_verification(base_publique, bulletin.bulletin_id, code) if (base_publique and code) else None

    libelle_periode = (trimestre.libelle if trimestre else "Moyenne annuelle")
    return {
        "cycle": cycle,
        "cycle_libelle": (cycle or "").upper(),
        "titre": _titre(bulletin, trimestre, annee),
        "tutelle": _lignes_tutelle(settings, etablissement),
        "logo_chemin": _chemin_logo(etablissement),
        # Posée à droite du QR, dans la même cage. Absente, c'est le logo de
        # l'école qui reprend sa place.
        "photo_chemin": _chemin_photo(eleve),
        "ecole_nom": (etablissement.nom if etablissement else "").upper(),
        "ecole_cycles": (getattr(etablissement, "slogan", "") or "") if etablissement else "",
        "ecole_tel": _telephone(etablissement),
        "ecole_contact": _contact(etablissement),
        "classe": classe.libelle or classe.code or "",
        "effectif": effectif or "",
        "matricule": eleve.matricule if eleve else "",
        # Même écriture que sur le satisfecit : prénom puis nom, en capitales.
        "eleve": f"{eleve.prenom or ''} {eleve.nom or ''}".strip().upper() if eleve else "",
        "url_verification": url,
        "matieres": matieres,
        "total_coefficients": int(total_coef) if float(total_coef).is_integer() else round(total_coef, 2),
        "total_notes": round(total_notes, 2),
        "total_notes_coefficientees": round(total_coefficientees, 2),
        # Distinction / Sanction, calculée par le barème de l'école. La
        # conduite l'emporte : un élève à 17 de moyenne avec 10 de conduite
        # est blâmé, et c'est tout l'objet de la règle.
        "distinction": distinction(
            bareme,
            float(bulletin.moyenne_generale) if bulletin.moyenne_generale is not None else None,
            note_conduite=note_conduite,
            seuil_conduite=verrou["seuil"],
            comparateur=verrou["comparateur"],
            sanction_conduite=verrou["sanction"],
        ),
        "absences": {"total": "", "justifiees": "", "non_justifiees": ""},
        # Le primaire note sur 10, le secondaire sur 20. Écrire « / 20 » en
        # dur afficherait une moyenne de 7,75 sur une échelle de 20 et ferait
        # passer un excellent élève du primaire pour un élève en échec.
        "libelle_moyennes": f"MOYENNES / {echelle:g}",
        "libelle_rang": f"RANG / {effectif}" if effectif else "RANG",
        "periodes": [{
            "libelle": libelle_periode,
            "plus_elevee": plus_haute,
            "moyenne": float(bulletin.moyenne_generale) if bulletin.moyenne_generale is not None else None,
            "plus_faible": plus_basse,
            "rang": bulletin.rang or "",
        }],
        # Volontairement VIDE. L'appréciation du conseil est écrite au stylo
        # après impression : c'est le conseil de classe qui parle, pas une
        # phrase choisie d'après une moyenne. La case est dimensionnée pour
        # ça, et la remplir automatiquement reviendrait à faire parler le
        # conseil à sa place.
        "appreciation_conseil": "",
        "decision": bulletin.decision or "",
        "fonction_chef": (
            ((settings or {}).get(CLE_FONCTION_CHEF) or "").strip()
            or fonction_du_cycle(cycle)
        ),
        "nom_chef": (
            ((settings or {}).get(CLE_NOM_CHEF) or "").strip()
            or ((getattr(etablissement, "directeur", "") or "") if etablissement else "")
        ),
        "devise": (settings or {}).get(CLE_DEVISE, "") or "",
    }
