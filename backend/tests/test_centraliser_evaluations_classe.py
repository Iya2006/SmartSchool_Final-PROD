"""
VALIDER TOUTES LES NOTES D'UNE CLASSE EN UN GESTE

Demande de la direction : « dès qu'il valide, que ce soit pour toutes les notes
pour tous les élèves ». Avant, il fallait centraliser chaque épreuve une par
une — douze clics sur une classe de douze matières, en sachant d'avance qu'on
allait tout valider. Et il suffisait d'en oublier une pour qu'elle sorte des
moyennes sans que personne ne le voie : une épreuve non centralisée ne proteste
pas, elle ne compte simplement pas.

Ce que ces tests protègent :
  * tout est validé d'un coup, toutes matières confondues ;
  * une épreuve ANNULÉE reste annulée — c'était une décision, pas un oubli ;
  * une épreuve sans aucune note n'est PAS validée. La centraliser ferait
    compter une matière où personne n'a été évalué et tirerait toutes les
    moyennes de la classe vers le bas ; elle est signalée nommément à la place ;
  * une période clôturée refuse la validation ;
  * une école ne valide pas les évaluations d'une autre.
"""
from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.academique import (
    AnneeScolaire, Classe, ClasseMatiere, Cycle, Eleve, Enseignant,
    Etablissement, Evaluation, Inscription, Matiere, Niveau, Note, Trimestre,
    TypeEvaluation, Utilisateur,
)

_C = [0]


def _uid() -> int:
    _C[0] += 1
    return _C[0]


def _ecole(db: Session):
    """Une école complète : classe, trois matières, un élève, un admin."""
    uid = _uid()
    etab = Etablissement(code=f"CTR-{uid}", nom=f"École Centr {uid}",
                         type_etablissement="COLLEGE")
    db.add(etab); db.commit(); db.refresh(etab)
    eid = etab.etablissement_id

    annee = AnneeScolaire(etablissement_id=eid, code=f"ANC{uid}", libelle="2026-2027",
                          date_debut=date(2026, 9, 1), date_fin=date(2027, 7, 1),
                          statut="EN_COURS", est_courante="O")
    db.add(annee); db.commit(); db.refresh(annee)
    trimestre = Trimestre(annee_id=annee.annee_id, code=f"TC{uid}", libelle="1er Trimestre",
                          numero=1, date_debut=date(2026, 9, 1), date_fin=date(2026, 12, 20),
                          statut="EN_COURS")
    db.add(trimestre); db.commit(); db.refresh(trimestre)

    cycle = Cycle(etablissement_id=eid, code=f"CYC{uid}", libelle="Collège", ordre=2)
    db.add(cycle); db.commit(); db.refresh(cycle)
    niveau = Niveau(cycle_id=cycle.cycle_id, code=f"NVC{uid}", libelle="10ème année", ordre=1)
    db.add(niveau); db.commit(); db.refresh(niveau)
    classe = Classe(etablissement_id=eid, annee_id=annee.annee_id, niveau_id=niveau.niveau_id,
                    code=f"CLC{uid}", libelle="10A", statut="ACTIVE")
    db.add(classe); db.commit(); db.refresh(classe)

    matieres = []
    for code, libelle in (("MAT", "Maths"), ("FRA", "Français"), ("ANG", "Anglais")):
        m = Matiere(cycle_id=cycle.cycle_id, code=f"{code}C{uid}", libelle=libelle, note_sur=20)
        db.add(m); db.commit(); db.refresh(m)
        db.add(ClasseMatiere(classe_id=classe.classe_id, matiere_id=m.matiere_id,
                             coefficient=2, est_active="O"))
        db.commit()
        matieres.append(m)

    eleve = Eleve(etablissement_id=eid, matricule=f"CTRELV{uid}", nom="Diallo", prenom="Awa",
                  date_naissance=date(2011, 1, 1), sexe="F", statut="ACTIF")
    db.add(eleve); db.commit(); db.refresh(eleve)
    insc = Inscription(eleve_id=eleve.eleve_id, classe_id=classe.classe_id,
                       annee_id=annee.annee_id, statut="ACTIVE")
    db.add(insc); db.commit(); db.refresh(insc)

    ens = Enseignant(etablissement_id=eid, matricule=f"CTRENS{uid}", nom="Bah", prenom="Ousmane",
                     sexe="M", telephone=f"96100{uid:04d}",
                     mot_de_passe=hash_password("x"), statut="ACTIF")
    db.add(ens); db.commit(); db.refresh(ens)
    # Code UNIQUE, et non « COMPO ». `test_lot9_correctifs_defauts_ecole1.py`
    # cherche le type d'évaluation par `code == "COMPO"` SANS filtrer par
    # établissement : il ramasse le premier de toute la base de test. Ce
    # fichier passant avant lui dans l'ordre alphabétique, un COMPO créé ici
    # lui était servi à la place du sien, et son test d'isolation échouait.
    te = TypeEvaluation(etablissement_id=eid, code=f"CMP{uid}", libelle="Composition",
                        coefficient=2, statut="ACTIF")
    db.add(te); db.commit(); db.refresh(te)

    admin = Utilisateur(nom="Admin", prenom=f"CTR{uid}", nom_utilisateur=f"ctr.admin.{uid}",
                        email=f"ctr.admin.{uid}@smartschool.gn", telephone=f"95100{uid:04d}",
                        mot_de_passe=hash_password("motdepasse123"), role="ADMIN",
                        statut="ACTIF", etablissement_id=eid)
    db.add(admin); db.commit(); db.refresh(admin)

    return {"eid": eid, "classe": classe, "trimestre": trimestre, "matieres": matieres,
            "insc": insc, "ens": ens, "te": te, "admin": admin}


def _epreuve(db: Session, ecole, matiere, statut="PUBLIEE", avec_note=True):
    ev = Evaluation(matiere_id=matiere.matiere_id, classe_id=ecole["classe"].classe_id,
                    trimestre_id=ecole["trimestre"].trimestre_id,
                    type_eval_id=ecole["te"].type_eval_id,
                    enseignant_id=ecole["ens"].enseignant_id,
                    libelle=f"Compo {matiere.libelle}", date_evaluation=date(2026, 10, 1),
                    note_sur=20, coefficient=2, statut=statut)
    db.add(ev); db.commit(); db.refresh(ev)
    if avec_note:
        db.add(Note(evaluation_id=ev.evaluation_id, inscription_id=ecole["insc"].inscription_id,
                    valeur=14, est_absent="N"))
        db.commit()
    return ev


def _headers(client: TestClient, nom_utilisateur: str) -> dict:
    r = client.post("/api/auth/login",
                    json={"identifiant": nom_utilisateur, "mot_de_passe": "motdepasse123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _valider(client: TestClient, ecole, headers):
    return client.put(
        f"/api/evaluations/classe/{ecole['classe'].classe_id}/evaluations/centraliser-tout"
        f"?trimestre_id={ecole['trimestre'].trimestre_id}",
        headers=headers,
    )


def test_un_seul_geste_valide_toutes_les_matieres(client: TestClient, db: Session):
    ecole = _ecole(db)
    epreuves = [_epreuve(db, ecole, m) for m in ecole["matieres"]]
    headers = _headers(client, ecole["admin"].nom_utilisateur)

    r = _valider(client, ecole, headers)
    assert r.status_code == 200, r.text
    assert r.json()["validees"] == 3

    for ev in epreuves:
        db.refresh(ev)
        assert ev.statut == "CENTRALISEE", ev.libelle


def test_une_epreuve_annulee_reste_annulee(client: TestClient, db: Session):
    """L'annulation était une décision de l'école, pas un oubli."""
    ecole = _ecole(db)
    gardee = _epreuve(db, ecole, ecole["matieres"][0])
    annulee = _epreuve(db, ecole, ecole["matieres"][1], statut="ANNULEE")
    headers = _headers(client, ecole["admin"].nom_utilisateur)

    r = _valider(client, ecole, headers)
    assert r.status_code == 200, r.text
    assert r.json()["validees"] == 1

    db.refresh(gardee); db.refresh(annulee)
    assert gardee.statut == "CENTRALISEE"
    assert annulee.statut == "ANNULEE"


def test_une_epreuve_sans_note_est_ignoree_et_signalee(client: TestClient, db: Session):
    """La centraliser ferait compter une matière où personne n'a été évalué."""
    ecole = _ecole(db)
    notee = _epreuve(db, ecole, ecole["matieres"][0])
    vide = _epreuve(db, ecole, ecole["matieres"][1], avec_note=False)
    headers = _headers(client, ecole["admin"].nom_utilisateur)

    r = _valider(client, ecole, headers)
    assert r.status_code == 200, r.text
    corps = r.json()
    assert corps["validees"] == 1
    assert vide.libelle in corps["ignorees_sans_notes"], corps

    db.refresh(notee); db.refresh(vide)
    assert notee.statut == "CENTRALISEE"
    assert vide.statut == "PUBLIEE", "une épreuve sans note ne doit pas être validée"


def test_valider_deux_fois_ne_casse_rien(client: TestClient, db: Session):
    ecole = _ecole(db)
    _epreuve(db, ecole, ecole["matieres"][0])
    headers = _headers(client, ecole["admin"].nom_utilisateur)

    assert _valider(client, ecole, headers).json()["validees"] == 1
    deuxieme = _valider(client, ecole, headers)
    assert deuxieme.status_code == 200
    assert deuxieme.json()["validees"] == 0


def test_une_periode_cloturee_refuse_la_validation(client: TestClient, db: Session):
    ecole = _ecole(db)
    ev = _epreuve(db, ecole, ecole["matieres"][0])
    ecole["trimestre"].statut = "CLOTURE"
    db.commit()
    headers = _headers(client, ecole["admin"].nom_utilisateur)

    r = _valider(client, ecole, headers)
    assert r.status_code == 400, r.text

    db.refresh(ev)
    assert ev.statut == "PUBLIEE"


def test_une_ecole_ne_valide_pas_la_classe_d_une_autre(client: TestClient, db: Session):
    """Isolation : la classe appartient à l'école A, l'admin à l'école B."""
    a = _ecole(db)
    b = _ecole(db)
    ev = _epreuve(db, a, a["matieres"][0])
    headers_b = _headers(client, b["admin"].nom_utilisateur)

    r = client.put(
        f"/api/evaluations/classe/{a['classe'].classe_id}/evaluations/centraliser-tout"
        f"?trimestre_id={a['trimestre'].trimestre_id}",
        headers=headers_b,
    )
    assert r.status_code == 404, r.text

    db.refresh(ev)
    assert ev.statut == "PUBLIEE"
