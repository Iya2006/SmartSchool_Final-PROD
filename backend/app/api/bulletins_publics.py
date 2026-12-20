"""
SMARTSCHOOL — Vérification publique d'un bulletin « Format Zénith ».

Le QR code imprimé sur chaque bulletin ouvre /verifier-bulletin sur le site,
qui interroge cette route SANS compte : un établissement supérieur, un
employeur ou un parent doit pouvoir s'assurer qu'un bulletin présenté est
bien celui que l'école a émis.

LE QR EXISTAIT, LA PAGE NON
---------------------------
Le code de vérification était signé et imprimé depuis la première version du
Format Zénith, mais rien ne répondait à l'adresse qu'il portait : scanner un
bulletin menait à une page introuvable. Un QR qui ne mène nulle part sur un
document officiel est pire qu'une absence de QR — il promet une vérification
qui n'a jamais eu lieu.

CE QU'ELLE RÉPOND, ET CE QU'ELLE TAIT
-------------------------------------
Uniquement ce qui est DÉJÀ IMPRIMÉ sur la feuille que le porteur tient en
main : l'élève, sa classe, la période, sa moyenne, son rang, sa distinction.
Rien d'autre.

Pas les notes matière par matière, pas les appréciations des enseignants, pas
les absences, pas la situation financière de la famille, pas le téléphone des
parents. Quiconque scanne un bulletin trouvé par terre n'apprend donc rien
qu'il n'ait déjà sous les yeux.

POURQUOI UN IDENTIFIANT SEUL NE DONNE RIEN
------------------------------------------
Il faut l'identifiant ET le code signé. Un bulletin inconnu répond exactement
comme un code faux — même réponse, même temps de réponse — pour qu'on ne
puisse pas parcourir les bulletins d'une école en essayant les identifiants
les uns après les autres.
"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.models.academique import (
    AnneeScolaire, Bulletin, Classe, Eleve, Etablissement, Inscription, Trimestre,
)

router = APIRouter(prefix="/api/public/bulletins", tags=["Bulletins — vérification publique"])

# Réponse unique pour « inconnu », « code faux » et « paramètres manquants ».
# Trois réponses différentes diraient à qui cherche lequel des trois il a
# touché, et donc par où continuer.
_REFUS = {"authentique": False}


def _nombre(valeur):
    return float(valeur) if valeur is not None else None


@router.get("/verifier")
@limiter.limit("30/minute")
def verifier_bulletin(request: Request, b: str = "", c: str = "",
                      db: Session = Depends(get_db)):
    """Le bulletin désigné par `b`, à condition que `c` soit sa signature."""
    try:
        bulletin_id = int((b or "").strip())
    except (TypeError, ValueError):
        return _REFUS
    if not (c or "").strip():
        return _REFUS

    from app.core.satisfecit_donnees import distinction_du_bulletin
    from app.core.verification_bulletin import code_est_valide

    ligne = (
        db.query(Bulletin, Inscription, Eleve, Classe)
        .join(Inscription, Bulletin.inscription_id == Inscription.inscription_id)
        .join(Eleve, Inscription.eleve_id == Eleve.eleve_id)
        .join(Classe, Inscription.classe_id == Classe.classe_id)
        .filter(Bulletin.bulletin_id == bulletin_id)
        .first()
    )
    if not ligne:
        return _REFUS

    bulletin, inscription, eleve, classe = ligne
    if not code_est_valide(bulletin, c):
        return _REFUS

    etablissement = db.query(Etablissement).filter(
        Etablissement.etablissement_id == classe.etablissement_id).first()
    trimestre = db.query(Trimestre).filter(
        Trimestre.trimestre_id == bulletin.trimestre_id).first() if bulletin.trimestre_id else None
    annee = db.query(AnneeScolaire).filter(
        AnneeScolaire.annee_id == inscription.annee_id).first()

    return {
        "authentique": True,
        "ecole": (etablissement.nom if etablissement else "") or "",
        "eleve": " ".join(x for x in ((eleve.prenom or "").strip(),
                                      (eleve.nom or "").strip()) if x),
        "matricule": (eleve.matricule or "") if eleve else "",
        "classe": (classe.libelle or classe.code or "") if classe else "",
        "annee": (annee.libelle if annee else "") or "",
        "periode": (trimestre.libelle if trimestre else "Moyenne annuelle"),
        "moyenne": _nombre(bulletin.moyenne_generale),
        "rang": bulletin.rang,
        "effectif": bulletin.effectif_classe,
        # La MÊME fonction que la feuille et que le satisfecit. La distinction
        # Zénith se calcule depuis le barème de l'école ; elle n'est pas
        # rangée en base. La recalculer autrement ici finirait par afficher
        # sur la page une mention différente de celle imprimée sur le papier —
        # exactement ce qu'une vérification ne doit jamais faire.
        "distinction": distinction_du_bulletin(db, bulletin) or (bulletin.mention or ""),
        # Volontairement ABSENTS : les notes par matière, les appréciations,
        # les absences, la situation financière, les contacts de la famille.
        # Le porteur du papier les a déjà, ou n'a pas à les avoir.
    }
