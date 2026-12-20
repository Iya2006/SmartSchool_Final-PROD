"""
VÉRIFIER UN BULLETIN EN LE SCANNANT

Le QR imprimé sur chaque bulletin Zénith portait une adresse à laquelle RIEN
ne répondait : le code était signé depuis la première version, mais ni la
route ni l'écran n'avaient été construits. Scanner un bulletin menait à une
page introuvable — un QR qui ne mène nulle part sur un document officiel
promet une vérification qui n'a jamais eu lieu.

CE QUE CES TESTS PROTÈGENT
--------------------------
  * un bulletin authentique est reconnu, avec les chiffres QUI SONT IMPRIMÉS
    dessus — même moyenne, même rang, même distinction que la feuille ;
  * retoucher la moyenne ou le rang sur le papier rend la vérification
    négative : c'est tout l'objet de la signature ;
  * un identifiant SEUL ne donne rien, et un bulletin inconnu répond
    exactement comme un code faux — sinon on parcourt les bulletins d'une
    école en essayant les identifiants les uns après les autres ;
  * la réponse ne contient NI notes par matière, NI appréciations, NI
    absences, NI rien sur la famille. Qui ramasse un bulletin par terre
    n'apprend rien qu'il n'ait déjà sous les yeux.
"""
from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.academique import (
    AnneeScolaire, Bulletin, BulletinLigne, Classe, ClasseMatiere, Cycle, Eleve,
    Etablissement, Inscription, Matiere, Niveau, Trimestre,
)

_C = [0]


def _uid() -> int:
    _C[0] += 1
    return _C[0]


def _bulletin(db: Session, moyenne=15.0, rang=2, note_conduite=None):
    """Un bulletin complet, prêt à être scanné."""
    uid = _uid()
    etab = Etablissement(code=f"VBP-{uid}", nom=f"Lycée Vérif {uid}",
                         type_etablissement="LYCEE")
    db.add(etab); db.commit(); db.refresh(etab)
    eid = etab.etablissement_id

    annee = AnneeScolaire(etablissement_id=eid, code=f"ANV{uid}", libelle="2026-2027",
                          date_debut=date(2026, 10, 1), date_fin=date(2027, 6, 30),
                          statut="EN_COURS", est_courante="O")
    db.add(annee); db.commit(); db.refresh(annee)
    trimestre = Trimestre(annee_id=annee.annee_id, code=f"TV{uid}", libelle="1er Trimestre",
                          numero=1, date_debut=date(2026, 10, 1), date_fin=date(2027, 1, 31),
                          statut="EN_COURS")
    db.add(trimestre); db.commit(); db.refresh(trimestre)

    cycle = Cycle(etablissement_id=eid, code=f"CYV{uid}", libelle="Lycée", ordre=4)
    db.add(cycle); db.commit(); db.refresh(cycle)
    niveau = Niveau(cycle_id=cycle.cycle_id, code=f"NVV{uid}", libelle="Terminale", ordre=1)
    db.add(niveau); db.commit(); db.refresh(niveau)
    classe = Classe(etablissement_id=eid, annee_id=annee.annee_id, niveau_id=niveau.niveau_id,
                    code=f"CLV{uid}", libelle="Terminale SM", statut="ACTIVE")
    db.add(classe); db.commit(); db.refresh(classe)

    eleve = Eleve(etablissement_id=eid, matricule=f"VBP{uid}", nom="Camara", prenom="Mariama",
                  date_naissance=date(2008, 5, 1), sexe="F", statut="ACTIF")
    db.add(eleve); db.commit(); db.refresh(eleve)
    insc = Inscription(eleve_id=eleve.eleve_id, classe_id=classe.classe_id,
                       annee_id=annee.annee_id, statut="ACTIVE")
    db.add(insc); db.commit(); db.refresh(insc)

    bulletin = Bulletin(inscription_id=insc.inscription_id, trimestre_id=trimestre.trimestre_id,
                        type_bulletin="TRIMESTRIEL", moyenne_generale=moyenne, rang=rang,
                        effectif_classe=30, statut="PUBLIE")
    db.add(bulletin); db.commit(); db.refresh(bulletin)

    if note_conduite is not None:
        m = Matiere(cycle_id=cycle.cycle_id, code=f"CDV{uid}", libelle="Discipline",
                    coefficient_defaut=1, note_sur=20, est_obligatoire="O")
        db.add(m); db.commit(); db.refresh(m)
        db.add(ClasseMatiere(classe_id=classe.classe_id, matiere_id=m.matiere_id,
                             coefficient=1, est_active="O"))
        db.add(BulletinLigne(bulletin_id=bulletin.bulletin_id, matiere_id=m.matiere_id,
                             moyenne_matiere=note_conduite, coefficient=1,
                             appreciation="Ne doit PAS sortir"))
        db.commit()

    return {"etab": etab, "eleve": eleve, "classe": classe, "bulletin": bulletin,
            "trimestre": trimestre}


def _code(bulletin) -> str:
    from app.core.verification_bulletin import code_verification
    return code_verification(bulletin)


def _verifier(client: TestClient, b, c):
    return client.get(f"/api/public/bulletins/verifier?b={b}&c={c}")


# ── Le cas qui marche ───────────────────────────────────────────────────

def test_un_bulletin_authentique_est_reconnu(client: TestClient, db: Session):
    d = _bulletin(db, moyenne=15.0, rang=2)
    bulletin = d["bulletin"]

    r = _verifier(client, bulletin.bulletin_id, _code(bulletin))
    assert r.status_code == 200, r.text
    corps = r.json()

    assert corps["authentique"] is True
    assert corps["eleve"] == "Mariama Camara"
    assert corps["classe"] == "Terminale SM"
    assert corps["periode"] == "1er Trimestre"
    assert corps["moyenne"] == 15.0
    assert corps["rang"] == 2
    assert corps["effectif"] == 30
    assert corps["ecole"] == d["etab"].nom
    assert corps["annee"] == "2026-2027"


def test_la_page_affiche_la_meme_distinction_que_la_feuille(client: TestClient, db: Session):
    """Même source de calcul : une page qui dirait autre chose que le papier
    serait pire qu'une page absente."""
    from app.core.bulletin_zenith_donnees import construire

    d = _bulletin(db, moyenne=15.0, rang=1, note_conduite=9.0)
    bulletin = d["bulletin"]

    sur_la_feuille = construire(db, bulletin.bulletin_id)["distinction"]
    corps = _verifier(client, bulletin.bulletin_id, _code(bulletin)).json()

    assert corps["distinction"] == sur_la_feuille
    # Et c'est bien le verrou de conduite qui parle : 15,00 de moyenne, 9,00
    # de discipline.
    assert "refus" in corps["distinction"].lower()


# ── Ce qu'une signature protège ─────────────────────────────────────────

def test_retoucher_la_moyenne_sur_le_papier_invalide_le_code(client: TestClient, db: Session):
    d = _bulletin(db, moyenne=12.0, rang=8)
    bulletin = d["bulletin"]
    code_imprime = _code(bulletin)

    # Le bulletin est « retouché » après impression.
    bulletin.moyenne_generale = 18.0
    db.commit()

    assert _verifier(client, bulletin.bulletin_id, code_imprime).json() == {"authentique": False}


def test_retoucher_le_rang_invalide_le_code(client: TestClient, db: Session):
    d = _bulletin(db, moyenne=12.0, rang=8)
    bulletin = d["bulletin"]
    code_imprime = _code(bulletin)

    bulletin.rang = 1
    db.commit()

    assert _verifier(client, bulletin.bulletin_id, code_imprime).json() == {"authentique": False}


# ── Ce qu'on ne peut pas deviner ────────────────────────────────────────

def test_un_identifiant_seul_ne_donne_rien(client: TestClient, db: Session):
    d = _bulletin(db)
    bulletin = d["bulletin"]

    assert _verifier(client, bulletin.bulletin_id, "").json() == {"authentique": False}
    assert client.get("/api/public/bulletins/verifier").json() == {"authentique": False}


def test_un_bulletin_inconnu_repond_comme_un_code_faux(client: TestClient, db: Session):
    """Même réponse : sinon on parcourt les bulletins en essayant les numéros."""
    d = _bulletin(db)
    bulletin = d["bulletin"]

    inconnu = _verifier(client, 99999999, "XXXX-XXXX-XXXX").json()
    faux_code = _verifier(client, bulletin.bulletin_id, "XXXX-XXXX-XXXX").json()

    assert inconnu == faux_code == {"authentique": False}


def test_un_identifiant_qui_n_est_pas_un_nombre_ne_casse_rien(client: TestClient, db: Session):
    for b in ("abc", "1; DROP TABLE", "", "1.5", "-1"):
        r = client.get(f"/api/public/bulletins/verifier?b={b}&c=XXXX-XXXX-XXXX")
        assert r.status_code == 200, (b, r.text)
        assert r.json() == {"authentique": False}, b


def test_un_code_accentue_repond_au_lieu_de_tomber_en_erreur(client: TestClient, db: Session):
    """`hmac.compare_digest` refuse le non-ASCII : sans garde, c'était un 500."""
    d = _bulletin(db)
    r = _verifier(client, d["bulletin"].bulletin_id, "XXXX-XXXÉ-XXXX")
    assert r.status_code == 200, r.text
    assert r.json() == {"authentique": False}


# ── Ce que la page ne doit JAMAIS révéler ───────────────────────────────

def test_la_reponse_ne_contient_rien_de_plus_que_le_papier(client: TestClient, db: Session):
    d = _bulletin(db, moyenne=15.0, rang=2, note_conduite=9.0)
    corps = _verifier(client, d["bulletin"].bulletin_id, _code(d["bulletin"])).json()

    attendu = {
        "authentique", "ecole", "eleve", "matricule", "classe", "annee",
        "periode", "moyenne", "rang", "effectif", "distinction",
    }
    assert set(corps) == attendu, f"champ inattendu : {set(corps) - attendu}"

    # En particulier : aucune note par matière, aucune appréciation.
    texte = str(corps)
    assert "Ne doit PAS sortir" not in texte
    assert "Discipline" not in texte
