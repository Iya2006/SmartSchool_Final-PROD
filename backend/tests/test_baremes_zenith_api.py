"""
MODIFIER LES BARÈMES DEPUIS L'ÉCRAN

Jusqu'ici une école qui voulait d'autres seuils devait passer par la base.
Ces routes lui donnent la main — mais elles relisent ce qu'elle écrit.

CE QUE CES TESTS PROTÈGENT
--------------------------
Un barème incohérent ne se voit pas. Un trou entre 13,00 et 13,50 laisse sans
appréciation ET sans distinction les seuls élèves dont la moyenne tombe dans
cet intervalle : le bulletin sort, les autres élèves sont corrects, et
personne ne cherche. Un chevauchement donne deux appréciations selon l'ordre
des lignes. Une dernière tranche fermée prive de mention tous les meilleurs
élèves de l'école.

Chacun de ces cas doit être REFUSÉ à l'enregistrement, avec sa raison en
français. Et l'isolation doit tenir : une école ne réécrit pas le barème
d'une autre.
"""
from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.academique import Etablissement, ParametreEtablissement, Utilisateur

_C = [0]


def _uid() -> int:
    _C[0] += 1
    return _C[0]


def _ecole(db: Session, role="ADMIN"):
    uid = _uid()
    etab = Etablissement(code=f"BAR-{uid}", nom=f"École Barème {uid}",
                         type_etablissement="COLLEGE")
    db.add(etab); db.commit(); db.refresh(etab)
    admin = Utilisateur(
        nom="Admin", prenom=f"BAR{uid}", nom_utilisateur=f"bar.admin.{uid}",
        email=f"bar.admin.{uid}@smartschool.gn", telephone=f"94100{uid:04d}",
        mot_de_passe=hash_password("motdepasse123"), role=role, statut="ACTIF",
        etablissement_id=etab.etablissement_id,
    )
    db.add(admin); db.commit(); db.refresh(admin)
    return {"eid": etab.etablissement_id, "admin": admin}


def _headers(client: TestClient, nom_utilisateur: str) -> dict:
    r = client.post("/api/auth/login",
                    json={"identifiant": nom_utilisateur, "mot_de_passe": "motdepasse123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _t(mini, maxi, appreciation="Bon travail", conduite="Bonne conduite",
       distinction="", min_inclus=False, max_inclus=True):
    return {"min": mini, "max": maxi, "min_inclus": min_inclus, "max_inclus": max_inclus,
            "appreciation": appreciation, "conduite": conduite, "distinction": distinction}


def _bareme_correct():
    """Deux tranches qui se touchent proprement, la dernière ouverte."""
    return [
        _t(0, 10, "Insuffisant", "Blâme", "Blâme"),
        _t(10, None, "Bon travail", "Bonne conduite", "Tableau d'honneur"),
    ]


# ── Lecture ─────────────────────────────────────────────────────────────

def test_une_ecole_neuve_lit_le_bareme_zenith_precharge(client: TestClient, db: Session):
    ecole = _ecole(db)
    r = client.get("/api/parametrage/baremes-zenith",
                   headers=_headers(client, ecole["admin"].nom_utilisateur))
    assert r.status_code == 200, r.text
    corps = r.json()

    assert set(corps["cycles"]) == {"maternelle", "primaire", "college", "lycee"}
    for cycle, bloc in corps["cycles"].items():
        assert bloc["personnalise"] is False, cycle
        assert bloc["tranches"], cycle
        # Le barème livré doit lui-même être cohérent : s'il ne l'était pas,
        # toutes les écoles sortiraient des bulletins muets dès l'installation.
        assert bloc["anomalies"] == [], (cycle, bloc["anomalies"])

    assert corps["cycles"]["primaire"]["echelle"] == 10
    assert corps["cycles"]["college"]["echelle"] == 20
    assert "conduite" in corps["matiere_conduite_defaut"]
    assert "discipline" in corps["matiere_conduite_defaut"]


# ── Écriture ────────────────────────────────────────────────────────────

def test_un_bareme_coherent_est_enregistre_et_relu(client: TestClient, db: Session):
    ecole = _ecole(db)
    headers = _headers(client, ecole["admin"].nom_utilisateur)

    r = client.put("/api/parametrage/baremes-zenith/college", headers=headers, json={
        "tranches": _bareme_correct(),
        "seuil_conduite": 12.5,
        "comparateur_conduite": "<=",
        "sanction_conduite": "Exclusion temporaire",
    })
    assert r.status_code == 200, r.text

    relu = client.get("/api/parametrage/baremes-zenith", headers=headers).json()
    college = relu["cycles"]["college"]
    assert college["personnalise"] is True
    assert len(college["tranches"]) == 2
    assert college["seuil_conduite"] == 12.5
    assert college["comparateur_conduite"] == "<="
    assert college["sanction_conduite"] == "Exclusion temporaire"
    # Les autres cycles n'ont pas bougé.
    assert relu["cycles"]["lycee"]["personnalise"] is False


def test_le_bareme_enregistre_commande_vraiment_le_bulletin(client: TestClient, db: Session):
    """Enregistrer sans effet sur la feuille serait le pire des cas."""
    from app.core.zenith_baremes import appreciation_travail, charger_bareme, distinction

    ecole = _ecole(db)
    headers = _headers(client, ecole["admin"].nom_utilisateur)

    r = client.put("/api/parametrage/baremes-zenith/college", headers=headers,
                   json={"tranches": [
                       _t(0, 15, "Doit progresser", "Avertissement", ""),
                       _t(15, None, "Remarquable", "Bonne conduite", "Prix d'excellence"),
                   ]})
    assert r.status_code == 200, r.text

    bareme = charger_bareme(db, ecole["eid"], "college")
    assert appreciation_travail(bareme, 12.0) == "Doit progresser"
    assert appreciation_travail(bareme, 18.0) == "Remarquable"
    assert distinction(bareme, 18.0) == "Prix d'excellence"


# ── Refus : les quatre façons d'abîmer un barème ────────────────────────

def test_un_trou_est_refuse(client: TestClient, db: Session):
    ecole = _ecole(db)
    headers = _headers(client, ecole["admin"].nom_utilisateur)

    r = client.put("/api/parametrage/baremes-zenith/college", headers=headers,
                   json={"tranches": [_t(0, 10), _t(13, None)]})
    assert r.status_code == 400, r.text
    detail = r.json()["detail"]
    assert "Trou" in " ".join(detail["anomalies"]), detail

    # Et rien n'a été écrit.
    relu = client.get("/api/parametrage/baremes-zenith", headers=headers).json()
    assert relu["cycles"]["college"]["personnalise"] is False


def test_un_chevauchement_est_refuse(client: TestClient, db: Session):
    ecole = _ecole(db)
    headers = _headers(client, ecole["admin"].nom_utilisateur)

    r = client.put("/api/parametrage/baremes-zenith/college", headers=headers,
                   json={"tranches": [_t(0, 12), _t(10, None)]})
    assert r.status_code == 400, r.text
    assert "Chevauchement" in " ".join(r.json()["detail"]["anomalies"])


def test_une_borne_partagee_est_refusee(client: TestClient, db: Session):
    """À 10,00 pile, l'élève doit tomber dans UNE tranche, pas deux."""
    ecole = _ecole(db)
    headers = _headers(client, ecole["admin"].nom_utilisateur)

    r = client.put("/api/parametrage/baremes-zenith/college", headers=headers,
                   json={"tranches": [
                       _t(0, 10, max_inclus=True),
                       _t(10, None, min_inclus=True),
                   ]})
    assert r.status_code == 400, r.text
    assert "deux tranches" in " ".join(r.json()["detail"]["anomalies"])


def test_une_derniere_tranche_fermee_est_refusee(client: TestClient, db: Session):
    """Sinon les meilleurs élèves de l'école n'ont plus de mention."""
    ecole = _ecole(db)
    headers = _headers(client, ecole["admin"].nom_utilisateur)

    r = client.put("/api/parametrage/baremes-zenith/college", headers=headers,
                   json={"tranches": [_t(0, 10), _t(10, 20)]})
    assert r.status_code == 400, r.text
    assert "au-dessus" in " ".join(r.json()["detail"]["anomalies"])


def test_un_bareme_vide_est_refuse(client: TestClient, db: Session):
    ecole = _ecole(db)
    r = client.put("/api/parametrage/baremes-zenith/college",
                   headers=_headers(client, ecole["admin"].nom_utilisateur),
                   json={"tranches": []})
    assert r.status_code == 400, r.text


def test_un_comparateur_inconnu_est_refuse(client: TestClient, db: Session):
    ecole = _ecole(db)
    r = client.put("/api/parametrage/baremes-zenith/college",
                   headers=_headers(client, ecole["admin"].nom_utilisateur),
                   json={"tranches": _bareme_correct(), "comparateur_conduite": ">"})
    assert r.status_code == 400, r.text


def test_un_cycle_inconnu_est_refuse(client: TestClient, db: Session):
    ecole = _ecole(db)
    r = client.put("/api/parametrage/baremes-zenith/superieur",
                   headers=_headers(client, ecole["admin"].nom_utilisateur),
                   json={"tranches": _bareme_correct()})
    assert r.status_code == 400, r.text


# ── Retour au barème livré ──────────────────────────────────────────────

def test_la_reinitialisation_efface_le_reglage_au_lieu_de_le_recopier(
        client: TestClient, db: Session):
    """Le barème livré peut évoluer ; une école revenue au défaut doit suivre."""
    from app.core.zenith_baremes import CLE_BAREME

    ecole = _ecole(db)
    headers = _headers(client, ecole["admin"].nom_utilisateur)
    client.put("/api/parametrage/baremes-zenith/college", headers=headers,
               json={"tranches": _bareme_correct(), "seuil_conduite": 12.5})

    r = client.delete("/api/parametrage/baremes-zenith/college", headers=headers)
    assert r.status_code == 200, r.text

    reste = db.query(ParametreEtablissement).filter(
        ParametreEtablissement.etablissement_id == ecole["eid"],
        ParametreEtablissement.cle == CLE_BAREME.format(cycle="college"),
    ).first()
    assert reste is None, "le paramètre doit être supprimé, pas réécrit"

    relu = client.get("/api/parametrage/baremes-zenith", headers=headers).json()
    assert relu["cycles"]["college"]["personnalise"] is False
    assert relu["cycles"]["college"]["seuil_conduite"] == 11.0


# ── Matière de conduite ─────────────────────────────────────────────────

def test_l_ecole_nomme_sa_matiere_de_conduite(client: TestClient, db: Session):
    ecole = _ecole(db)
    headers = _headers(client, ecole["admin"].nom_utilisateur)

    r = client.put("/api/parametrage/baremes-zenith/conduite/matiere", headers=headers,
                   json={"matiere": "Tenue et assiduité"})
    assert r.status_code == 200, r.text

    relu = client.get("/api/parametrage/baremes-zenith", headers=headers).json()
    assert relu["matiere_conduite"] == "Tenue et assiduité"

    from app.core.zenith_baremes import est_la_conduite, libelles_matiere_conduite
    libelles = libelles_matiere_conduite(db, ecole["eid"])
    assert est_la_conduite("Tenue et assiduité", libelles)
    assert not est_la_conduite("Mathématiques", libelles)


# ── Isolation et droits ─────────────────────────────────────────────────

def test_une_ecole_ne_reecrit_pas_le_bareme_d_une_autre(client: TestClient, db: Session):
    from app.core.zenith_baremes import CLE_BAREME

    a = _ecole(db)
    b = _ecole(db)
    headers_b = _headers(client, b["admin"].nom_utilisateur)

    r = client.put("/api/parametrage/baremes-zenith/college", headers=headers_b,
                   json={"tranches": _bareme_correct()})
    assert r.status_code == 200, r.text

    # Écrit chez B, rien chez A.
    chez_a = db.query(ParametreEtablissement).filter(
        ParametreEtablissement.etablissement_id == a["eid"],
        ParametreEtablissement.cle == CLE_BAREME.format(cycle="college"),
    ).first()
    assert chez_a is None

    chez_b = db.query(ParametreEtablissement).filter(
        ParametreEtablissement.etablissement_id == b["eid"],
        ParametreEtablissement.cle == CLE_BAREME.format(cycle="college"),
    ).first()
    assert chez_b is not None


def test_un_enseignant_ne_modifie_pas_le_bareme(client: TestClient, db: Session):
    """Lecture ouverte, écriture réservée à la direction."""
    ecole = _ecole(db, role="ENSEIGNANT")
    headers = _headers(client, ecole["admin"].nom_utilisateur)

    assert client.get("/api/parametrage/baremes-zenith", headers=headers).status_code == 200
    r = client.put("/api/parametrage/baremes-zenith/college", headers=headers,
                   json={"tranches": _bareme_correct()})
    assert r.status_code == 403, r.text


def test_sans_jeton_rien_n_est_lisible(client: TestClient, db: Session):
    assert client.get("/api/parametrage/baremes-zenith").status_code in (401, 403)
