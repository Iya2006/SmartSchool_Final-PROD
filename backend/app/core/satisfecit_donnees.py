"""
SMARTSCHOOL — Qui a droit à un satisfecit, et avec quelles informations.

L'éligibilité se lit sur la **distinction réellement attribuée** au
bulletin, jamais recalculée depuis la moyenne. Les deux ne peuvent donc pas
diverger : un élève blâmé sur son bulletin ne peut pas être félicité sur son
satisfecit le même jour, quelle que soit sa moyenne.

Le refus est prononcé ici, côté serveur. Masquer le bouton dans l'écran ne
protège de rien : l'adresse de la route reste devinable.
"""
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.academique import (
    AnneeScolaire, Bulletin, BulletinLigne, Classe, Eleve, Etablissement,
    Inscription, Matiere, Trimestre,
)


def distinction_du_bulletin(db: Session, bulletin) -> str:
    """La distinction telle que le bulletin Zénith l'imprime.

    Une seule source : la même fonction que la feuille. Deux calculs
    distincts finiraient par diverger, et c'est précisément ce qu'il ne faut
    pas ici — l'un donnerait le satisfecit que l'autre refuse.
    """
    from app.core.zenith_baremes import (
        charger_bareme, charger_verrou_conduite, distinction, est_la_conduite,
        libelles_matiere_conduite,
    )
    from app.services.notation import get_cycle_key

    inscription = db.query(Inscription).filter(
        Inscription.inscription_id == bulletin.inscription_id).first()
    if not inscription:
        return ""
    classe = db.query(Classe).filter(Classe.classe_id == inscription.classe_id).first()
    if not classe:
        return ""

    cycle_key = get_cycle_key(classe.classe_id, db)
    bareme = charger_bareme(db, classe.etablissement_id, cycle_key)
    verrou = charger_verrou_conduite(db, classe.etablissement_id, cycle_key)
    libelles_conduite = libelles_matiere_conduite(db, classe.etablissement_id)

    note_conduite = None
    for ligne, matiere in (
        db.query(BulletinLigne, Matiere)
        .join(Matiere, Matiere.matiere_id == BulletinLigne.matiere_id)
        .filter(BulletinLigne.bulletin_id == bulletin.bulletin_id).all()
    ):
        if est_la_conduite(matiere.libelle, libelles_conduite) and ligne.moyenne_matiere is not None:
            note_conduite = float(ligne.moyenne_matiere)
            break

    return distinction(
        bareme,
        float(bulletin.moyenne_generale) if bulletin.moyenne_generale is not None else None,
        note_conduite=note_conduite,
        seuil_conduite=verrou["seuil"],
        comparateur=verrou["comparateur"],
        sanction_conduite=verrou["sanction"],
    )


def est_eligible(db: Session, bulletin) -> bool:
    from app.core.zenith_baremes import a_le_tableau_d_honneur
    return a_le_tableau_d_honneur(distinction_du_bulletin(db, bulletin))


def construire(db: Session, bulletin, distinction_texte: Optional[str] = None) -> dict:
    """Les informations d'un satisfecit, pour une feuille déjà jugée éligible."""
    from app.core.bulletin_zenith import FONCTION_PAR_CYCLE
    from app.core.bulletin_zenith_donnees import (
        CLE_DEVISE, _chemin_logo, _cycle_de_la_classe, _lignes_tutelle,
    )
    from app.core.documents_settings import get_documents_settings
    from app.services.notation import get_bareme_defaut_cycle, get_cycle_key
    from datetime import date as date_type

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
    cycle_key = get_cycle_key(classe.classe_id, db)
    ville = (getattr(etablissement, "ville", "") or "").strip() if etablissement else ""
    aujourdhui = date_type.today().strftime("%d/%m/%Y")

    periode = trimestre.libelle if trimestre else "Année scolaire"
    if annee and annee.libelle:
        periode = f"{periode} {annee.libelle}"

    return {
        "cycle": cycle,
        "logo_chemin": _chemin_logo(etablissement),
        "ecole_nom": (etablissement.nom if etablissement else "").upper(),
        "tutelle_ligne": " · ".join(_lignes_tutelle(settings, etablissement)),
        "eleve": f"{eleve.prenom or ''} {eleve.nom or ''}".strip().upper() if eleve else "",
        "classe": classe.libelle or classe.code or "",
        "periode": periode,
        # Frappée au centre de la médaille : « 2026-2027 » n'y tient pas,
        # l'année de fin suffit et c'est celle qu'on retient.
        "annee_courte": (annee.libelle or "").split("-")[-1].strip() if annee else "",
        "distinction": distinction_texte or distinction_du_bulletin(db, bulletin),
        "moyenne": float(bulletin.moyenne_generale) if bulletin.moyenne_generale is not None else None,
        "echelle": get_bareme_defaut_cycle(db, classe.etablissement_id, cycle_key),
        "rang": bulletin.rang,
        "effectif": bulletin.effectif_classe,
        "lieu_date": f"{ville}, le {aujourdhui}" if ville else f"Le {aujourdhui}",
        "fonction_chef": FONCTION_PAR_CYCLE.get((cycle or "").upper()[:10], "Le Directeur"),
        "nom_chef": (getattr(etablissement, "directeur", "") or "") if etablissement else "",
        "devise": (settings or {}).get(CLE_DEVISE, "") or "",
    }


def bulletins_eligibles_de_la_classe(
    db: Session, classe_id: int, trimestre_id: Optional[int] = None,
) -> List[tuple]:
    """(bulletin, élève, distinction) des élèves éligibles, par rang.

    Tous ceux qui remplissent les critères, sans quota : le cahier des
    charges insiste, ce n'est pas une récompense réservée aux trois premiers.
    """
    requete = (
        db.query(Bulletin, Eleve)
        .join(Inscription, Inscription.inscription_id == Bulletin.inscription_id)
        .join(Eleve, Eleve.eleve_id == Inscription.eleve_id)
        .filter(Inscription.classe_id == classe_id, Inscription.statut == "ACTIVE")
    )
    requete = (requete.filter(Bulletin.trimestre_id == trimestre_id) if trimestre_id
               else requete.filter(Bulletin.trimestre_id.is_(None)))

    eligibles = []
    for bulletin, eleve in requete.all():
        texte = distinction_du_bulletin(db, bulletin)
        from app.core.zenith_baremes import a_le_tableau_d_honneur
        if a_le_tableau_d_honneur(texte):
            eligibles.append((bulletin, eleve, texte))

    eligibles.sort(key=lambda x: (x[0].rang if x[0].rang is not None else 9999,
                                  (x[1].nom or ""), (x[1].prenom or "")))
    return eligibles


def journaliser(db: Session, etablissement_id: int, utilisateur: Optional[dict],
                details: str) -> None:
    """Trace l'impression : qui, quand, pour qui, combien d'exemplaires.

    Une réimpression doit pouvoir être distinguée d'une première émission
    (§11.2). N'échoue jamais : perdre une ligne de journal ne doit pas
    empêcher une école de remettre ses satisfecits.
    """
    from app.models.academique import AuditLog
    try:
        db.add(AuditLog(
            etablissement_id=etablissement_id,
            utilisateur_id=(utilisateur or {}).get("utilisateur_id"),
            nom_utilisateur=(utilisateur or {}).get("sub") or (utilisateur or {}).get("nom"),
            module="SATISFECIT",
            action="IMPRESSION",
            details=details[:4000],
        ))
        db.commit()
    except Exception:
        db.rollback()
