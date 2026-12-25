"""
Tests — le satisfecit, récompense du Tableau d'honneur.

**Le test qui compte le plus est le refus côté serveur.** Un élève privé de
distinction par sa conduite ne doit jamais recevoir de satisfecit, même
avec 17 de moyenne, et même en appelant l'adresse directement. Masquer le
bouton dans l'écran ne protège de rien : l'adresse reste devinable, et une
école qui remet une récompense à un élève qu'elle vient de sanctionner perd
sa crédibilité devant les familles.

Le second est l'accord entre le bulletin et le satisfecit. Les deux lisent
la même distinction : il ne peut pas y avoir un élève blâmé sur sa feuille
et félicité sur son diplôme le même jour.
"""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.academique import (
    AnneeScolaire, Bulletin, BulletinLigne, Classe, ClasseMatiere, Cycle, Eleve,
    Etablissement, Inscription, Matiere, Niveau, Trimestre, Utilisateur,
)
from app.core.zenith_baremes import SANCTION_CONDUITE_DEFAUT

_C = [0]


def _uid() -> int:
    _C[0] += 1
    return _C[0]


@pytest.fixture
def ecole(db: Session):
    uid = _uid()
    etab = Etablissement(code=f"SAT-{uid}", nom=f"École {uid}", type_etablissement="LYCEE",
                         ville="Conakry", directeur="A. DIALLO")
    db.add(etab); db.commit(); db.refresh(etab)
    eid = etab.etablissement_id

    annee = AnneeScolaire(
        etablissement_id=eid, code=f"ANS{uid}", libelle="2026-2027",
        date_debut=date(2026, 10, 1), date_fin=date(2027, 6, 30),
        est_courante="O", statut="EN_COURS",
    )
    db.add(annee); db.commit(); db.refresh(annee)
    trimestre = Trimestre(
        annee_id=annee.annee_id, code=f"TS{uid}", libelle="1er Semestre", numero=1,
        date_debut=date(2026, 10, 1), date_fin=date(2027, 1, 31), statut="EN_COURS",
    )
    db.add(trimestre); db.commit(); db.refresh(trimestre)
    cycle = Cycle(etablissement_id=eid, code=f"CYS{uid}", libelle="Collège", ordre=3)
    db.add(cycle); db.commit(); db.refresh(cycle)
    niveau = Niveau(cycle_id=cycle.cycle_id, code=f"NVS{uid}", libelle="3e", ordre=1)
    db.add(niveau); db.commit(); db.refresh(niveau)
    classe = Classe(
        etablissement_id=eid, annee_id=annee.annee_id, niveau_id=niveau.niveau_id,
        code=f"CLS{uid}", libelle="3e A", capacite_max=60, effectif_actuel=0, statut="ACTIVE",
    )
    db.add(classe); db.commit(); db.refresh(classe)

    matieres = {}
    for code, libelle, coef in [("FRA", "Français", 4), ("CDT", "Conduite", 1)]:
        m = Matiere(cycle_id=cycle.cycle_id, code=f"{code}{uid}", libelle=libelle,
                    coefficient_defaut=coef, note_sur=20, est_obligatoire="O")
        db.add(m); db.commit(); db.refresh(m)
        db.add(ClasseMatiere(classe_id=classe.classe_id, matiere_id=m.matiere_id,
                             coefficient=coef, est_active="O"))
        db.commit()
        matieres[code] = m

    admin = Utilisateur(
        nom="Dir", prenom="Ecole", nom_utilisateur=f"dir.sat.{uid}",
        mot_de_passe=hash_password("motdepasse123"), role="ADMIN", statut="ACTIF",
        etablissement_id=eid,
    )
    db.add(admin); db.commit(); db.refresh(admin)
    return {"eid": eid, "annee": annee, "trimestre": trimestre, "classe": classe,
            "matieres": matieres, "admin": admin}


def _eleve(db, ecole, nom, moyenne, note_conduite, rang=1):
    uid = _uid()
    el = Eleve(etablissement_id=ecole["eid"], matricule=f"SAT-{uid}", nom=nom,
               prenom="Test", sexe="M", statut="ACTIF")
    db.add(el); db.commit(); db.refresh(el)
    insc = Inscription(eleve_id=el.eleve_id, classe_id=ecole["classe"].classe_id,
                       annee_id=ecole["annee"].annee_id, statut="ACTIVE",
                       type_inscription="NOUVELLE")
    db.add(insc); db.commit(); db.refresh(insc)
    b = Bulletin(inscription_id=insc.inscription_id,
                 trimestre_id=ecole["trimestre"].trimestre_id,
                 type_bulletin="TRIMESTRIEL", moyenne_generale=moyenne, rang=rang,
                 effectif_classe=30, statut="CALCULE")
    db.add(b); db.commit(); db.refresh(b)
    db.add(BulletinLigne(bulletin_id=b.bulletin_id,
                         matiere_id=ecole["matieres"]["FRA"].matiere_id,
                         moyenne_matiere=moyenne, coefficient=4))
    if note_conduite is not None:
        db.add(BulletinLigne(bulletin_id=b.bulletin_id,
                             matiere_id=ecole["matieres"]["CDT"].matiere_id,
                             moyenne_matiere=note_conduite, coefficient=1))
    db.commit()
    return el, b


def _headers(client: TestClient, login: str) -> dict:
    r = client.post("/api/auth/login", json={"identifiant": login, "mot_de_passe": "motdepasse123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


class TestLeRefusCoteServeur:

    def test_une_conduite_insuffisante_refuse_le_satisfecit_malgre_17_de_moyenne(
            self, client, db, ecole):
        """Le test central. L'écran ne protège de rien : l'adresse est devinable."""
        h = _headers(client, ecole["admin"].nom_utilisateur)
        _el, b = _eleve(db, ecole, "Bah", 17.0, note_conduite=9.0)

        r = client.get(f"/api/evaluations/bulletins/{b.bulletin_id}/satisfecit/pdf", headers=h)
        assert r.status_code == 403, r.text
        assert "Tableau d'honneur" in r.json()["detail"]

    def test_une_moyenne_insuffisante_refuse_aussi(self, client, db, ecole):
        h = _headers(client, ecole["admin"].nom_utilisateur)
        _el, b = _eleve(db, ecole, "Camara", 12.0, note_conduite=18.0)

        assert client.get(f"/api/evaluations/bulletins/{b.bulletin_id}/satisfecit/pdf",
                          headers=h).status_code == 403

    def test_le_bulletin_d_une_autre_ecole_reste_inaccessible(self, client, db, ecole):
        h = _headers(client, ecole["admin"].nom_utilisateur)
        assert client.get("/api/evaluations/bulletins/999999/satisfecit/pdf",
                          headers=h).status_code == 404


class TestLEleveEligible:

    def test_il_recoit_bien_son_satisfecit(self, client, db, ecole):
        h = _headers(client, ecole["admin"].nom_utilisateur)
        _el, b = _eleve(db, ecole, "Sow", 16.0, note_conduite=15.0)

        r = client.get(f"/api/evaluations/bulletins/{b.bulletin_id}/satisfecit/pdf", headers=h)
        assert r.status_code == 200, r.text
        assert r.content[:4] == b"%PDF"

    def test_le_cas_limite_tranche_par_l_ecole(self, client, db, ecole):
        """13,50 pile avec 11 pile : l'élève a son satisfecit."""
        h = _headers(client, ecole["admin"].nom_utilisateur)
        _el, b = _eleve(db, ecole, "Conte", 13.50, note_conduite=11.0)

        r = client.get(f"/api/evaluations/bulletins/{b.bulletin_id}/satisfecit/pdf", headers=h)
        assert r.status_code == 200, r.text

    def test_juste_en_dessous_du_seuil_de_conduite_il_est_refuse(self, client, db, ecole):
        h = _headers(client, ecole["admin"].nom_utilisateur)
        _el, b = _eleve(db, ecole, "Keita", 13.50, note_conduite=10.9)

        assert client.get(f"/api/evaluations/bulletins/{b.bulletin_id}/satisfecit/pdf",
                          headers=h).status_code == 403


class TestLaListeEtLImpressionGroupee:

    def test_seuls_les_eligibles_sont_listes(self, client, db, ecole):
        h = _headers(client, ecole["admin"].nom_utilisateur)
        _eleve(db, ecole, "Admis", 16.0, note_conduite=15.0, rang=1)
        _eleve(db, ecole, "Blame", 17.0, note_conduite=8.0, rang=2)
        _eleve(db, ecole, "Moyen", 11.0, note_conduite=15.0, rang=3)

        r = client.get(
            f"/api/evaluations/classe/{ecole['classe'].classe_id}/satisfecits/eligibles"
            f"?trimestre_id={ecole['trimestre'].trimestre_id}", headers=h)
        assert r.status_code == 200, r.text
        noms = [e["nom_complet"] for e in r.json()["eleves"]]
        assert r.json()["nb_eligibles"] == 1
        assert noms == ["Test Admis"], noms

    def test_tous_les_eligibles_sont_pris_sans_quota(self, client, db, ecole):
        """Ce n'est pas une récompense réservée aux trois premiers."""
        h = _headers(client, ecole["admin"].nom_utilisateur)
        for i in range(6):
            _eleve(db, ecole, f"Eleve{i}", 16.0, note_conduite=15.0, rang=i + 1)

        r = client.get(
            f"/api/evaluations/classe/{ecole['classe'].classe_id}/satisfecits/eligibles"
            f"?trimestre_id={ecole['trimestre'].trimestre_id}", headers=h)
        assert r.json()["nb_eligibles"] == 6

    def test_l_impression_groupee_ne_contient_que_les_eligibles(self, client, db, ecole):
        h = _headers(client, ecole["admin"].nom_utilisateur)
        _eleve(db, ecole, "Admis", 16.0, note_conduite=15.0, rang=1)
        _eleve(db, ecole, "Blame", 17.0, note_conduite=8.0, rang=2)

        r = client.get(
            f"/api/evaluations/classe/{ecole['classe'].classe_id}/satisfecits/pdf"
            f"?trimestre_id={ecole['trimestre'].trimestre_id}", headers=h)
        assert r.status_code == 200, r.text
        assert r.content[:4] == b"%PDF"
        import re
        pages = re.findall(rb"/Type\s*/Page[^s]", r.content)
        assert len(pages) == 1, f"Un seul élève éligible, donc une page ; reçu {len(pages)}"

    def test_une_classe_sans_eligible_le_dit_au_lieu_d_un_pdf_vide(self, client, db, ecole):
        h = _headers(client, ecole["admin"].nom_utilisateur)
        _eleve(db, ecole, "Moyen", 10.0, note_conduite=15.0)

        r = client.get(
            f"/api/evaluations/classe/{ecole['classe'].classe_id}/satisfecits/pdf"
            f"?trimestre_id={ecole['trimestre'].trimestre_id}", headers=h)
        assert r.status_code == 404
        assert "Tableau d'honneur" in r.json()["detail"]

    def test_la_classe_d_une_autre_ecole_est_introuvable(self, client, db, ecole):
        h = _headers(client, ecole["admin"].nom_utilisateur)
        assert client.get("/api/evaluations/classe/999999/satisfecits/eligibles",
                          headers=h).status_code == 404


class TestAccordAvecLeBulletin:

    def test_la_distinction_du_satisfecit_est_celle_du_bulletin(self, db, ecole):
        """Il ne peut pas y avoir un élève blâmé sur sa feuille et félicité
        sur son diplôme le même jour."""
        from app.core.bulletin_zenith_donnees import construire as construire_bulletin
        from app.core.satisfecit_donnees import distinction_du_bulletin

        _el, b = _eleve(db, ecole, "Diallo", 16.0, note_conduite=15.0)
        assert construire_bulletin(db, b.bulletin_id)["distinction"] == distinction_du_bulletin(db, b)

    def test_y_compris_quand_la_conduite_bloque(self, db, ecole):
        from app.core.bulletin_zenith_donnees import construire as construire_bulletin
        from app.core.satisfecit_donnees import distinction_du_bulletin

        _el, b = _eleve(db, ecole, "Barry", 17.0, note_conduite=8.0)
        assert distinction_du_bulletin(db, b) == SANCTION_CONDUITE_DEFAUT
        assert construire_bulletin(db, b.bulletin_id)["distinction"] == SANCTION_CONDUITE_DEFAUT


class TestJournalisation:

    def test_l_impression_laisse_une_trace(self, client, db, ecole):
        """Qui, quand, pour qui, combien d'exemplaires — une réimpression
        doit pouvoir se distinguer d'une première émission."""
        from app.models.academique import AuditLog

        h = _headers(client, ecole["admin"].nom_utilisateur)
        _el, b = _eleve(db, ecole, "Toure", 16.0, note_conduite=15.0)
        avant = db.query(AuditLog).filter(AuditLog.module == "SATISFECIT").count()

        assert client.get(f"/api/evaluations/bulletins/{b.bulletin_id}/satisfecit/pdf",
                          headers=h).status_code == 200

        lignes = db.query(AuditLog).filter(AuditLog.module == "SATISFECIT").all()
        assert len(lignes) == avant + 1
        assert "exemplaire" in lignes[-1].details

    def test_un_refus_ne_laisse_pas_de_trace_d_impression(self, client, db, ecole):
        from app.models.academique import AuditLog

        h = _headers(client, ecole["admin"].nom_utilisateur)
        _el, b = _eleve(db, ecole, "Refuse", 17.0, note_conduite=5.0)
        avant = db.query(AuditLog).filter(AuditLog.module == "SATISFECIT").count()

        client.get(f"/api/evaluations/bulletins/{b.bulletin_id}/satisfecit/pdf", headers=h)
        assert db.query(AuditLog).filter(AuditLog.module == "SATISFECIT").count() == avant


class TestLaMemeCouleurQueLeBulletin:
    """Remis ensemble, le bulletin Zénith et le satisfecit portent la même teinte :
    celle de la distinction, plus celle du cycle."""

    def _couleurs_peintes(self, feuille):
        import io

        from reportlab.pdfgen import canvas as canvas_mod

        from app.core.satisfecit import dessiner_satisfecit

        peintes = []

        class Canevas(canvas_mod.Canvas):
            def setFillColor(self, couleur, *args, **kwargs):
                peintes.append(couleur)
                return super().setFillColor(couleur, *args, **kwargs)

        dessiner_satisfecit(Canevas(io.BytesIO()), feuille)
        return peintes

    @pytest.mark.parametrize("distinction, cle", [
        ("Tableau d'honneur + Félicitations", "FELICITATIONS"),
        ("Tableau d'honneur + Encouragements", "ENCOURAGEMENTS"),
        ("Tableau d'honneur", "TABLEAU"),
    ])
    def test_la_teinte_est_celle_du_bulletin(self, distinction, cle):
        from app.core.bulletin_zenith import (
            COULEURS_CYCLE, COULEURS_DISTINCTION, couleurs_de_la_distinction,
        )

        # Un élève du primaire : avant, son satisfecit sortait marron.
        peintes = self._couleurs_peintes({"cycle": "PRIMAIRE", "distinction": distinction,
                                          "eleve": "TEST BAH"})
        assert couleurs_de_la_distinction(distinction) is COULEURS_DISTINCTION[cle]
        assert COULEURS_DISTINCTION[cle]["fonce"] in peintes
        assert COULEURS_CYCLE["PRIMAIRE"]["fonce"] not in peintes

    def test_le_cycle_ne_change_plus_la_couleur(self):
        base = {"distinction": "Tableau d'honneur", "eleve": "TEST BAH"}
        assert self._couleurs_peintes({**base, "cycle": "MATERNELLE"}) \
            == self._couleurs_peintes({**base, "cycle": "LYCEE"})
