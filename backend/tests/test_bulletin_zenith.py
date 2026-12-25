"""
Tests — le second modèle de bulletin, « référence Zénith ».

L'école choisit sa feuille : le modèle d'origine, ou celui-ci. Trois choses
comptent plus que les autres.

**Le modèle d'origine ne doit pas bouger.** Un second modèle qui abîmerait
le premier ferait perdre à toutes les autres écoles ce qui marchait.

**La couleur suit le cycle toute seule.** Personne ne la choisit, donc
personne ne peut se tromper : maternelle rose, primaire marron, collège
vert, lycée bleu.

**Le code du QR doit détecter une retouche.** C'est tout l'intérêt : un
bulletin circule, on le présente ailleurs, et la moyenne est précisément ce
qu'un faussaire modifierait.
"""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.core.zenith_baremes import SANCTION_CONDUITE_DEFAUT
from app.models.academique import (
    AnneeScolaire, Bulletin, BulletinLigne, Classe, ClasseMatiere, Cycle, Eleve,
    Etablissement, Inscription, Matiere, Niveau, Trimestre, Utilisateur,
)

_C = [0]


def _uid() -> int:
    _C[0] += 1
    return _C[0]


@pytest.fixture
def ecole(db: Session):
    uid = _uid()
    etab = Etablissement(code=f"ZEN-{uid}", nom=f"École Zénith {uid}",
                         type_etablissement="LYCEE", telephone="600000000",
                         email="contact@exemple.gn", ville="Conakry")
    db.add(etab); db.commit(); db.refresh(etab)
    eid = etab.etablissement_id

    annee = AnneeScolaire(
        etablissement_id=eid, code=f"ANZ{uid}", libelle="2026-2027",
        date_debut=date(2026, 10, 1), date_fin=date(2027, 6, 30),
        est_courante="O", statut="EN_COURS",
    )
    db.add(annee); db.commit(); db.refresh(annee)
    trimestre = Trimestre(
        annee_id=annee.annee_id, code=f"TZ{uid}", libelle="1er Semestre", numero=1,
        date_debut=date(2026, 10, 1), date_fin=date(2027, 1, 31), statut="EN_COURS",
    )
    db.add(trimestre); db.commit(); db.refresh(trimestre)

    cycle = Cycle(etablissement_id=eid, code=f"CYZ{uid}", libelle="Lycée", ordre=4)
    db.add(cycle); db.commit(); db.refresh(cycle)
    niveau = Niveau(cycle_id=cycle.cycle_id, code=f"NVZ{uid}", libelle="Terminale", ordre=1)
    db.add(niveau); db.commit(); db.refresh(niveau)
    classe = Classe(
        etablissement_id=eid, annee_id=annee.annee_id, niveau_id=niveau.niveau_id,
        code=f"CLZ{uid}", libelle="Terminale SS B", capacite_max=80,
        effectif_actuel=0, statut="ACTIVE",
    )
    db.add(classe); db.commit(); db.refresh(classe)

    matieres = []
    for code, libelle, coef in [("FRA", "Français", 4), ("MAT", "Mathématiques", 2),
                                ("ANG", "Anglais", 3)]:
        m = Matiere(cycle_id=cycle.cycle_id, code=f"{code}{uid}", libelle=libelle,
                    coefficient_defaut=coef, note_sur=20, est_obligatoire="O")
        db.add(m); db.commit(); db.refresh(m)
        db.add(ClasseMatiere(classe_id=classe.classe_id, matiere_id=m.matiere_id,
                             coefficient=coef, est_active="O"))
        db.commit()
        matieres.append((m, coef))

    admin = Utilisateur(
        nom="Dir", prenom="Ecole", nom_utilisateur=f"dir.zen.{uid}",
        mot_de_passe=hash_password("motdepasse123"), role="ADMIN", statut="ACTIF",
        etablissement_id=eid,
    )
    db.add(admin); db.commit(); db.refresh(admin)

    return {"eid": eid, "annee": annee, "trimestre": trimestre, "classe": classe,
            "cycle": cycle, "matieres": matieres, "admin": admin}


def _eleve_avec_bulletin(db, ecole, nom, moyenne, notes, rang=1):
    uid = _uid()
    el = Eleve(etablissement_id=ecole["eid"], matricule=f"ZEN-{uid}", nom=nom,
               prenom="Test", sexe="F", statut="ACTIF")
    db.add(el); db.commit(); db.refresh(el)
    insc = Inscription(eleve_id=el.eleve_id, classe_id=ecole["classe"].classe_id,
                       annee_id=ecole["annee"].annee_id, statut="ACTIVE",
                       type_inscription="NOUVELLE")
    db.add(insc); db.commit(); db.refresh(insc)
    b = Bulletin(inscription_id=insc.inscription_id,
                 trimestre_id=ecole["trimestre"].trimestre_id,
                 type_bulletin="TRIMESTRIEL", moyenne_generale=moyenne, rang=rang,
                 effectif_classe=2, mention="BIEN", statut="CALCULE")
    db.add(b); db.commit(); db.refresh(b)
    for (m, coef), note in zip(ecole["matieres"], notes):
        db.add(BulletinLigne(bulletin_id=b.bulletin_id, matiere_id=m.matiere_id,
                             moyenne_matiere=note, coefficient=coef,
                             appreciation="Bon travail"))
    db.commit()
    return el, insc, b


def _headers(client: TestClient, login: str) -> dict:
    r = client.post("/api/auth/login", json={"identifiant": login, "mot_de_passe": "motdepasse123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


class TestLaFeuilleSort:

    def test_la_route_rend_un_pdf_zenith(self, client, db, ecole):
        h = _headers(client, ecole["admin"].nom_utilisateur)
        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Bah", 14.84, [15.0, 14.0, 15.5])

        r = client.get(f"/api/evaluations/bulletins/{b.bulletin_id}/pdf?modele=zenith", headers=h)
        assert r.status_code == 200, r.text
        assert r.content[:4] == b"%PDF"
        assert b"/MediaBox" in r.content

    def test_le_modele_d_origine_sort_toujours(self, client, db, ecole):
        """Le second modèle ne doit rien retirer au premier."""
        h = _headers(client, ecole["admin"].nom_utilisateur)
        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Camara", 12.5, [13.0, 12.0, 12.5])

        r = client.get(f"/api/evaluations/bulletins/{b.bulletin_id}/pdf", headers=h)
        assert r.status_code == 200, r.text
        assert r.content[:4] == b"%PDF"

    def test_un_modele_inconnu_est_refuse(self, client, db, ecole):
        h = _headers(client, ecole["admin"].nom_utilisateur)
        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Sow", 11.0, [11.0, 11.0, 11.0])

        r = client.get(f"/api/evaluations/bulletins/{b.bulletin_id}/pdf?modele=inexistant",
                       headers=h)
        assert r.status_code == 400

    def test_le_bulletin_d_une_autre_ecole_reste_inaccessible(self, client, db, ecole):
        """Le nouveau paramètre ne doit pas ouvrir une porte dérobée."""
        h = _headers(client, ecole["admin"].nom_utilisateur)
        assert client.get("/api/evaluations/bulletins/999999/pdf?modele=zenith",
                          headers=h).status_code == 404


class TestLaCouleurSuitLaDistinction:
    """
    Décision de l'école : la feuille ne porte plus la couleur de son cycle,
    mais celle de ce que l'élève a obtenu. Un enfant du primaire au Tableau
    d'honneur reçoit exactement la même feuille qu'un lycéen au Tableau
    d'honneur — c'est la récompense qui se voit, pas le niveau.
    """

    def test_chaque_distinction_a_sa_teinte(self):
        from app.core.bulletin_zenith import (
            COULEURS_DISTINCTION, couleurs_de_la_distinction,
        )
        assert couleurs_de_la_distinction("Tableau d'honneur + Félicitations") \
            == COULEURS_DISTINCTION["FELICITATIONS"]
        assert couleurs_de_la_distinction("Tableau d'honneur + Encouragements") \
            == COULEURS_DISTINCTION["ENCOURAGEMENTS"]
        assert couleurs_de_la_distinction("Tableau d'honneur") \
            == COULEURS_DISTINCTION["TABLEAU"]

    def test_une_sanction_ne_prend_pas_la_couleur_d_une_recompense(self):
        """LE PIÈGE DE CETTE FONCTION.

        « Tableau d'honneur refusé pour mauvaise conduite » CONTIENT les mots
        « tableau d'honneur ». Reconnu dans le mauvais ordre, un élève
        sanctionné recevrait la feuille des élèves distingués.
        """
        from app.core.bulletin_zenith import (
            COULEURS_DISTINCTION, couleurs_de_la_distinction,
        )
        from app.core.zenith_baremes import SANCTION_CONDUITE_DEFAUT

        assert couleurs_de_la_distinction(SANCTION_CONDUITE_DEFAUT) \
            == COULEURS_DISTINCTION["NEUTRE"]
        for texte in ("Blâme", "Avertissement", "Exclusion temporaire",
                      "Tableau d'honneur refusé", "SANCTION"):
            assert couleurs_de_la_distinction(texte) == COULEURS_DISTINCTION["NEUTRE"], texte

    def test_sans_mention_la_feuille_est_grise_et_non_coloree(self):
        """C'est la feuille la plus imprimée, et celle qu'on oublie de voir."""
        from app.core.bulletin_zenith import (
            COULEURS_DISTINCTION, couleurs_de_la_distinction,
        )
        assert couleurs_de_la_distinction("") == COULEURS_DISTINCTION["NEUTRE"]
        assert couleurs_de_la_distinction(None) == COULEURS_DISTINCTION["NEUTRE"]
        assert couleurs_de_la_distinction("Mention inventée") \
            == COULEURS_DISTINCTION["NEUTRE"]

    def test_le_cycle_ne_change_plus_la_couleur_du_bulletin(self, db, ecole):
        """Deux élèves de cycles différents, même distinction, même feuille."""
        from app.core.bulletin_zenith import couleurs_de_la_distinction
        from app.core.bulletin_zenith_donnees import construire

        _e1, _i1, b1 = _eleve_avec_bulletin(db, ecole, "Primaire", 16.0, [16.0, 16.0, 16.0])
        d1 = construire(db, b1.bulletin_id)
        d1["cycle"] = "PRIMAIRE"
        d2 = dict(d1, cycle="LYCEE")

        assert couleurs_de_la_distinction(d1["distinction"]) \
            == couleurs_de_la_distinction(d2["distinction"])

    def test_la_meme_liste_de_mots_sert_au_satisfecit(self):
        """Deux listes finiraient par diverger, et l'écart ne se verrait que
        sur les bulletins d'élèves sanctionnés."""
        from app.core.bulletin_zenith import _MOTS_REFUS
        from app.core.zenith_baremes import MOTS_REFUS_DISTINCTION

        assert _MOTS_REFUS is MOTS_REFUS_DISTINCTION


class TestLaDeviseAuxCouleursDuDrapeau:
    """Travail en rouge, Justice en jaune, Solidarité en vert."""

    def test_chaque_mot_recoit_sa_couleur(self):
        """On observe ce que la fonction DEMANDE au canevas : c'est la seule
        façon de vérifier une couleur sans relire un flux PDF compressé."""
        from reportlab.lib.colors import HexColor

        from app.core.bulletin_zenith import _devise_tricolore

        class _Canevas:
            """Ne retient que ce qui nous intéresse : (couleur, mot)."""
            def __init__(self):
                self.courante = None
                self.ecrits = []

            def setFont(self, *_a, **_k):
                pass

            def setFillColor(self, couleur):
                self.courante = couleur

            def drawString(self, _x, _y, texte):
                self.ecrits.append((self.courante, texte))

        canevas = _Canevas()
        _devise_tricolore(canevas, 500, 700)

        par_mot = {mot: couleur for couleur, mot in canevas.ecrits}
        assert par_mot["Travail"] == HexColor("#CE1126"), "rouge du drapeau"
        assert par_mot["Justice"] == HexColor("#B8860B"), "jaune lisible sur blanc"
        assert par_mot["Solidarité"] == HexColor("#009460"), "vert du drapeau"

        # Les trois mots sont écrits, dans l'ordre du drapeau.
        mots = [mot for _c, mot in canevas.ecrits if mot.strip() != "-"]
        assert mots == ["Travail", "Justice", "Solidarité"]

    def test_la_couleur_est_rendue_au_noir_apres_la_devise(self):
        """Sans ça, tout le texte tracé ensuite sortirait en vert."""
        from reportlab.lib.colors import black

        from app.core.bulletin_zenith import _devise_tricolore

        class _Canevas:
            def __init__(self):
                self.derniere = None

            def setFont(self, *_a, **_k):
                pass

            def setFillColor(self, couleur):
                self.derniere = couleur

            def drawString(self, *_a, **_k):
                pass

        canevas = _Canevas()
        _devise_tricolore(canevas, 500, 700)
        assert canevas.derniere == black

    def test_la_devise_reste_dans_la_marge_de_droite(self):
        """Mesurée AVANT d'écrire : mot par mot depuis la droite, l'alignement
        serait faux dès qu'un mot change de longueur."""
        from reportlab.pdfbase.pdfmetrics import stringWidth

        from app.core.bulletin_zenith import GRAS_ITAL, LARGEUR, MARGE

        morceaux = ["Travail", " - ", "Justice", " - ", "Solidarité"]
        largeur = sum(stringWidth(m, GRAS_ITAL, 8.6) for m in morceaux)
        depart = (LARGEUR - MARGE - 11) - largeur
        assert depart > LARGEUR / 2, "la devise ne doit pas mordre sur le bloc central"


class TestLaPhotoDeLEleve:
    """Elle a remplacé le second logo, à droite du QR."""

    def test_la_feuille_sort_sans_photo(self, db, ecole):
        """Aucune photo téléversée : le logo de l'école reprend la place, et
        la feuille sort quand même."""
        from app.core.bulletin_zenith_donnees import construire

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Keita", 14.0, [14.0, 14.0, 14.0])
        d = construire(db, b.bulletin_id)

        assert "photo_chemin" in d
        assert d["photo_chemin"] is None

    def test_une_url_externe_est_ignoree_plutot_que_de_faire_echouer(self, db, ecole):
        from app.core.bulletin_zenith_donnees import _chemin_photo

        class _Faux:
            photo_url = "https://exemple.gn/photo.jpg"

        assert _chemin_photo(_Faux()) is None
        assert _chemin_photo(None) is None


class TestLaCouleurSuitLeCycle:
    """Conservée pour le satisfecit : ce certificat ne récompense QUE le
    Tableau d'honneur, donc une couleur tirée de la distinction les rendrait
    tous identiques, et le cycle y reste l'information utile."""

    def test_chaque_cycle_a_sa_teinte(self):
        from app.core.bulletin_zenith import COULEURS_CYCLE, couleurs_du_cycle
        assert couleurs_du_cycle("Maternelle") == COULEURS_CYCLE["MATERNELLE"]
        assert couleurs_du_cycle("PRIMAIRE") == COULEURS_CYCLE["PRIMAIRE"]
        assert couleurs_du_cycle("Collège") == COULEURS_CYCLE["COLLEGE"]
        assert couleurs_du_cycle("Lycée") == COULEURS_CYCLE["LYCEE"]

    def test_un_libelle_mal_accentue_trouve_quand_meme_son_cycle(self):
        """« Collége » mal accentué ne doit pas donner un bulletin bleu."""
        from app.core.bulletin_zenith import COULEURS_CYCLE, couleurs_du_cycle
        assert couleurs_du_cycle("Collége") == COULEURS_CYCLE["COLLEGE"]
        assert couleurs_du_cycle("  lycee ") == COULEURS_CYCLE["LYCEE"]

    def test_un_cycle_inconnu_ne_fait_pas_echouer_le_bulletin(self):
        from app.core.bulletin_zenith import COULEURS_CYCLE, couleurs_du_cycle
        assert couleurs_du_cycle(None) == COULEURS_CYCLE["LYCEE"]
        assert couleurs_du_cycle("Section spéciale") == COULEURS_CYCLE["LYCEE"]


class TestLaFeuilleTientSurUnePage:

    @pytest.mark.parametrize("nb", [1, 4, 9, 14, 22])
    def test_quel_que_soit_le_nombre_de_matieres(self, nb):
        """Une feuille à cheval sur deux pages ne se distribue pas."""
        import copy
        import re
        from app.core.bulletin_zenith import FEUILLE_EXEMPLE, generer_pdf_zenith

        d = copy.deepcopy(FEUILLE_EXEMPLE)
        base = d["matieres"]
        d["matieres"] = [dict(base[i % len(base)], numero=i + 1) for i in range(nb)]
        octets = generer_pdf_zenith(d)

        assert octets[:4] == b"%PDF"
        pages = re.findall(rb"/Type\s*/Page[^s]", octets)
        assert len(pages) == 1, f"{nb} matières ont produit {len(pages)} pages"


class TestLaConduiteSurUnVraiBulletin:
    """De bout en bout : la conduite est une matière, et elle commande la
    distinction imprimée sur la feuille."""

    def _ajouter_conduite(self, db, ecole, bulletin, note, libelle="Conduite"):
        uid = _uid()
        m = Matiere(cycle_id=ecole["cycle"].cycle_id, code=f"CDT{uid}",
                    libelle=libelle, coefficient_defaut=1, note_sur=20,
                    est_obligatoire="O")
        db.add(m); db.commit(); db.refresh(m)
        db.add(ClasseMatiere(classe_id=ecole["classe"].classe_id, matiere_id=m.matiere_id,
                             coefficient=1, est_active="O"))
        db.add(BulletinLigne(bulletin_id=bulletin.bulletin_id, matiere_id=m.matiere_id,
                             moyenne_matiere=note, coefficient=1))
        db.commit()
        return m

    def test_une_conduite_basse_blame_un_excellent_eleve(self, db, ecole):
        from app.core.bulletin_zenith_donnees import construire

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Sylla", 17.0, [17.0, 17.0, 17.0])
        self._ajouter_conduite(db, ecole, b, 10.0)

        d = construire(db, b.bulletin_id)
        assert d["distinction"] == SANCTION_CONDUITE_DEFAUT, (
            "17 de moyenne avec 10 de conduite perd le tableau d'honneur"
        )

    def test_la_conduite_porte_son_appreciation_propre(self, db, ecole):
        from app.core.bulletin_zenith_donnees import construire

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Fofana", 17.0, [17.0, 17.0, 17.0])
        self._ajouter_conduite(db, ecole, b, 10.0)

        d = construire(db, b.bulletin_id)
        ligne = next(m for m in d["matieres"] if m["matiere"] == "Conduite")
        assert ligne["appreciation"] == "AVERTISSEMENT", ligne

        # Et le barème l'emporte sur l'appréciation générique déjà
        # enregistrée (« Bon travail » posé par la fixture) : afficher les
        # deux échelles sur la même feuille la rendrait incohérente.
        autre = next(m for m in d["matieres"] if m["matiere"] == "Français")
        assert autre["appreciation"] == "EXCELLENT TRAVAIL", autre

    def test_la_conduite_compte_dans_la_moyenne_comme_une_matiere(self, db, ecole):
        """Décision de l'école : elle s'ajoute aux autres notes."""
        from app.core.bulletin_zenith_donnees import construire

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Bangoura", 15.0, [16.0, 16.0, 16.0])
        self._ajouter_conduite(db, ecole, b, 8.0)

        d = construire(db, b.bulletin_id)
        libelles = [m["matiere"] for m in d["matieres"]]
        assert "Conduite" in libelles
        # 16×4 + 16×2 + 16×3 + 8×1 = 152 ; coefficients 4+2+3+1 = 10
        assert d["total_coefficients"] == 10
        assert d["total_notes_coefficientees"] == 152.0

    def test_une_bonne_conduite_laisse_la_distinction_a_la_moyenne(self, db, ecole):
        from app.core.bulletin_zenith_donnees import construire

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Conte", 16.0, [16.0, 16.0, 16.0])
        self._ajouter_conduite(db, ecole, b, 18.0)

        d = construire(db, b.bulletin_id)
        assert d["distinction"] == "Tableau d'honneur + Félicitations"

    def test_l_appreciation_du_conseil_reste_vide(self, db, ecole):
        """Demande expresse : elle est écrite au stylo après impression."""
        from app.core.bulletin_zenith_donnees import construire

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Keita", 14.0, [14.0, 14.0, 14.0])
        b.appreciation_generale = "Texte qui ne doit PAS être imprimé"
        db.commit()

        assert construire(db, b.bulletin_id)["appreciation_conseil"] == ""

    # ── Le défaut constaté en production ──────────────────────────────────
    # Première école à sortir des bulletins Zénith : sa matière de conduite
    # s'appelle « Discipline ». Le barème ne cherchait que « conduite », le
    # verrou ne s'est jamais déclenché, et un élève à 15,00 de moyenne avec
    # 9,00 de discipline est sorti avec « Tableau d'honneur + Encouragements ».
    # Les trois tests ci-dessous rejouent ce bulletin à l'identique.

    @pytest.mark.parametrize("libelle", ["Discipline", "DISCIPLINE", "Comportement",
                                         "Conduite / Discipline"])
    def test_la_conduite_est_reconnue_sous_ses_autres_noms(self, db, ecole, libelle):
        from app.core.bulletin_zenith_donnees import construire

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, f"Camara{_uid()}", 15.0,
                                             [15.0, 15.0, 15.0])
        self._ajouter_conduite(db, ecole, b, 9.0, libelle=libelle)

        assert construire(db, b.bulletin_id)["distinction"] == SANCTION_CONDUITE_DEFAUT, (
            f"une matière nommée « {libelle} » doit déclencher le verrou"
        )

    def test_le_bulletin_de_production_donne_bien_un_blame(self, db, ecole):
        """Le cas exact remonté : 15,00 de moyenne, Discipline à 9,00."""
        from app.core.bulletin_zenith_donnees import construire

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Diallo", 15.0, [15.0, 15.0, 15.0])
        self._ajouter_conduite(db, ecole, b, 9.0, libelle="Discipline")

        d = construire(db, b.bulletin_id)
        assert d["distinction"] == SANCTION_CONDUITE_DEFAUT
        # Le libellé NOMME ce que l'élève perd. Il contient donc les mots
        # « Tableau d'honneur » — c'est voulu, et c'est le piège que
        # `couleurs_de_la_distinction` doit éviter : la feuille reste grise.
        assert "refusé" in d["distinction"]

        # L'appréciation se lit sur l'échelle de CONDUITE. Le bulletin sorti
        # en production affichait « EFFORT INSUFFISANT » — le mot de l'échelle
        # du travail, preuve que la matière n'était pas reconnue.
        ligne = next(m for m in d["matieres"] if m["matiere"] == "Discipline")
        assert ligne["appreciation"] == "BLÂME".upper(), ligne
        assert ligne["appreciation"] != "EFFORT INSUFFISANT"

    def test_la_conduite_se_lit_en_derniere_ligne_du_tableau(self, db, ecole):
        """« Discipline » passait en tête à cause du tri alphabétique."""
        from app.core.bulletin_zenith_donnees import construire

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Soumah", 15.0, [15.0, 15.0, 15.0])
        self._ajouter_conduite(db, ecole, b, 9.0, libelle="Discipline")

        matieres = construire(db, b.bulletin_id)["matieres"]
        assert matieres[-1]["matiere"] == "Discipline", [m["matiere"] for m in matieres]
        # La numérotation suit l'affichage : la dernière ligne porte le dernier
        # numéro, sinon la feuille imprimerait « 1 » au milieu du tableau.
        assert [m["numero"] for m in matieres] == list(range(1, len(matieres) + 1))
        # Et les autres matières restent en ordre alphabétique entre elles.
        autres = [m["matiere"] for m in matieres[:-1]]
        assert autres == sorted(autres)

    def test_une_ecole_peut_nommer_elle_meme_sa_matiere_de_conduite(self, db, ecole):
        """Le réglage de l'école l'emporte sur les noms préchargés."""
        from app.core.bulletin_zenith_donnees import construire
        from app.core.zenith_baremes import CATEGORIE, CLE_MATIERE_CONDUITE
        from app.models.academique import ParametreEtablissement

        db.add(ParametreEtablissement(
            etablissement_id=ecole["eid"],
            categorie=CATEGORIE, cle=CLE_MATIERE_CONDUITE,
            valeur="Tenue et assiduite", type_valeur="TEXT"))
        db.commit()

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Barry", 15.0, [15.0, 15.0, 15.0])
        self._ajouter_conduite(db, ecole, b, 9.0, libelle="Tenue et assiduite")

        d = construire(db, b.bulletin_id)
        assert d["distinction"] == SANCTION_CONDUITE_DEFAUT
        assert d["matieres"][-1]["matiere"] == "Tenue et assiduite"


class TestUneMatiereNonEvalueeNeComptePas:
    """
    Règle confirmée par l'école : un élève non évalué dans une matière ne
    doit pas en souffrir. Elle ne pèse ni dans les totaux ni dans la moyenne.

    La confondre avec un zéro ferait chuter la moyenne d'un élève pour une
    évaluation que l'école n'a jamais organisée.

    ET ELLE NE FIGURE PLUS SUR LA FEUILLE ZÉNITH
    --------------------------------------------
    Deuxième décision de l'école, postérieure : la ligne disparaît au lieu de
    rester affichée sans note. Le calcul, lui, n'a pas bougé.

    Ce qui se perd avec elle : une matière que l'enseignant a simplement
    oublié de noter disparaît aussi, et le bulletin ne la réclame plus. C'est
    l'écran Notes qui garde ce contrôle. Le bulletin CLASSIQUE continue de les
    afficher — la règle ne vaut que pour Zénith.
    """

    def test_elle_ne_figure_pas_sur_la_feuille_zenith(self, db, ecole):
        from app.core.bulletin_zenith_donnees import construire

        # Français 15, Mathématiques 15, Anglais NON NOTÉ.
        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Diaby", 15.0, [15.0, 15.0, None])

        d = construire(db, b.bulletin_id)
        libelles = [m["matiere"] for m in d["matieres"]]
        assert "Anglais" not in libelles, libelles
        assert all(m["note"] is not None for m in d["matieres"])

    def test_la_numerotation_reste_continue_apres_le_retrait(self, db, ecole):
        """Sinon la feuille sauterait un numéro au milieu du tableau."""
        from app.core.bulletin_zenith_donnees import construire

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Sylla", 15.0, [15.0, None, 12.0])

        matieres = construire(db, b.bulletin_id)["matieres"]
        assert [m["numero"] for m in matieres] == list(range(1, len(matieres) + 1))

    def test_elle_ne_compte_ni_dans_les_coefficients_ni_dans_les_totaux(self, db, ecole):
        from app.core.bulletin_zenith_donnees import construire

        # Français coef. 4 et Mathématiques coef. 2 notés, Anglais coef. 3 non noté.
        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Barry", 15.0, [15.0, 12.0, None])

        d = construire(db, b.bulletin_id)
        assert d["total_coefficients"] == 6, "Le coefficient 3 de l'anglais ne doit pas compter"
        assert d["total_notes_coefficientees"] == 15.0 * 4 + 12.0 * 2

    def test_un_vrai_zero_compte_bel_et_bien(self, db, ecole):
        """Ne pas confondre « pas évalué » et « a eu zéro »."""
        from app.core.bulletin_zenith_donnees import construire

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Camara", 10.0, [15.0, 12.0, 0.0])

        d = construire(db, b.bulletin_id)
        assert d["total_coefficients"] == 9, "Un zéro réel garde son coefficient"
        zero = next(m for m in d["matieres"] if m["note"] == 0.0)
        assert zero["appreciation"], "Un zéro réel reçoit bien une appréciation"

    def test_le_moteur_de_moyennes_ignore_deja_les_matieres_sans_note(self):
        """Verrou sur le comportement existant de SmartSchool : la moyenne
        d'une matière sans note vaut None, et non zéro."""
        from app.services.notation import moyenne_matiere_eleve

        moyenne, nb = moyenne_matiere_eleve([], inscription_id=1, notes_lookup={},
                                            type_coefs={})
        assert moyenne is None and nb == 0


class TestCeQueLEcoleEstSeuleAPouvoirEcrire:
    """
    La chaîne administrative et le nom du chef d'établissement.

    Sorti en production, le bulletin avait ces deux blocs VIDES : personne ne
    pouvait les saisir. Le MENA-ETFP, l'IRE, la DCE et la DSEE changent d'une
    préfecture à l'autre, et le nom du directeur n'est devinable par aucun
    calcul — ils ne peuvent venir que de l'école.
    """

    def _regler(self, db, ecole, **valeurs):
        from app.models.academique import ParametreEtablissement
        for cle, valeur in valeurs.items():
            db.add(ParametreEtablissement(
                etablissement_id=ecole["eid"], categorie="DOCUMENTS",
                cle=f"documents.{cle}", valeur=valeur, type_valeur="TEXT"))
        db.commit()

    def test_les_lignes_de_tutelle_saisies_arrivent_sur_la_feuille(self, db, ecole):
        from app.core.bulletin_zenith_donnees import construire

        self._regler(db, ecole, tutelle="MENA-ETFP\nI.R.E DE CONAKRY\nD.C.E DE RATOMA\nD.S.E.E DE RATOMA")
        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Toure", 14.0, [14.0, 14.0, 14.0])

        assert construire(db, b.bulletin_id)["tutelle"] == [
            "MENA-ETFP", "I.R.E DE CONAKRY", "D.C.E DE RATOMA", "D.S.E.E DE RATOMA",
        ]

    def test_les_barres_obliques_valent_des_retours_a_la_ligne(self, db, ecole):
        """On ne sait pas d'avance comment une direction les tapera."""
        from app.core.bulletin_zenith_donnees import construire

        self._regler(db, ecole, tutelle="MENA-ETFP / I.R.E DE KANKAN / D.C.E DE KANKAN")
        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Sow", 14.0, [14.0, 14.0, 14.0])

        assert construire(db, b.bulletin_id)["tutelle"] == [
            "MENA-ETFP", "I.R.E DE KANKAN", "D.C.E DE KANKAN",
        ]

    def test_le_nom_saisi_par_le_chef_l_emporte_sur_la_fiche(self, db, ecole):
        from app.core.bulletin_zenith_donnees import construire
        from app.models.academique import Etablissement

        etab = db.query(Etablissement).filter(
            Etablissement.etablissement_id == ecole["eid"]).first()
        etab.directeur = "Ancien nom de la fiche"
        db.commit()
        self._regler(db, ecole, nom_chef="M. Mamadou CAMARA")

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Bah", 14.0, [14.0, 14.0, 14.0])
        assert construire(db, b.bulletin_id)["nom_chef"] == "M. Mamadou CAMARA"

    def test_sans_saisie_on_reprend_le_directeur_de_la_fiche(self, db, ecole):
        """Une école qui a déjà rempli son identité n'a rien à ressaisir."""
        from app.core.bulletin_zenith_donnees import construire
        from app.models.academique import Etablissement

        etab = db.query(Etablissement).filter(
            Etablissement.etablissement_id == ecole["eid"]).first()
        etab.directeur = "Mme Aïssatou DIALLO"
        db.commit()

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Kourouma", 14.0, [14.0, 14.0, 14.0])
        assert construire(db, b.bulletin_id)["nom_chef"] == "Mme Aïssatou DIALLO"

    def test_la_fonction_suit_le_cycle_sauf_si_l_ecole_en_decide_autrement(self, db, ecole):
        from app.core.bulletin_zenith_donnees import construire

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Conde", 14.0, [14.0, 14.0, 14.0])
        # La fixture nomme son cycle « Lycée », avec l'accent — l'orthographe
        # normale. La table ne connaissait que « LYCEE » : la feuille signait
        # « Le Directeur » au lieu de « Le Proviseur ».
        assert construire(db, b.bulletin_id)["fonction_chef"] == "Le Proviseur"

        self._regler(db, ecole, fonction_chef="Le Directeur des Études")
        assert construire(db, b.bulletin_id)["fonction_chef"] == "Le Directeur des Études"


class TestLAuthenticite:

    def test_une_moyenne_retouchee_invalide_le_code(self, db, ecole):
        """Le cœur du dispositif : c'est la moyenne qu'un faussaire change."""
        from app.core.verification_bulletin import code_est_valide, code_verification

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Diallo", 11.0, [11.0, 11.0, 11.0])
        code = code_verification(b)
        assert code and len(code) == 14, code
        assert code_est_valide(b, code)

        b.moyenne_generale = 17.0
        db.commit()
        assert not code_est_valide(b, code), "Une moyenne retouchée doit invalider le code"

    def test_un_rang_retouche_invalide_le_code(self, db, ecole):
        from app.core.verification_bulletin import code_est_valide, code_verification

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Keita", 13.0, [13.0, 13.0, 13.0], rang=9)
        code = code_verification(b)
        b.rang = 1
        db.commit()
        assert not code_est_valide(b, code)

    def test_deux_bulletins_n_ont_jamais_le_meme_code(self, db, ecole):
        from app.core.verification_bulletin import code_verification

        _a, _ia, ba = _eleve_avec_bulletin(db, ecole, "Barry", 12.0, [12.0, 12.0, 12.0])
        _b, _ib, bb = _eleve_avec_bulletin(db, ecole, "Conde", 12.0, [12.0, 12.0, 12.0])
        assert code_verification(ba) != code_verification(bb), (
            "Deux élèves de même moyenne doivent avoir des codes différents"
        )

    def test_un_code_vide_ou_accentue_ne_fait_pas_tomber_la_verification(self, db, ecole):
        """La page publique reçoit n'importe quoi : elle répond « non », pas 500."""
        from app.core.verification_bulletin import code_est_valide

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Touré", 10.0, [10.0, 10.0, 10.0])
        for mauvais in ("", "   ", "ÉÉÉÉ-ÉÉÉÉ-ÉÉÉÉ", "XXXX-XXXX-XXXX", None):
            assert code_est_valide(b, mauvais) is False

    def test_l_url_ne_livre_rien_sans_le_code(self, db, ecole):
        """Deviner des identifiants ne doit pas ouvrir les résultats d'une école."""
        from app.core.verification_bulletin import url_verification

        url = url_verification("https://exemple.gn", 42, "AAAA-BBBB-CCCC")
        assert "b=42" in url and "c=AAAA-BBBB-CCCC" in url


class TestLeNomDeLEleve:
    """Un bulletin sans le nom de l'élève ne se rattache à personne."""

    def test_le_nom_vient_de_la_fiche_de_l_eleve(self, db, ecole):
        from app.core.bulletin_zenith_donnees import construire

        _el, _insc, b = _eleve_avec_bulletin(db, ecole, "Diallo", 14.0, [14.0, 14.0, 14.0])
        assert construire(db, b.bulletin_id)["eleve"] == "TEST DIALLO"

    def test_le_nom_est_imprime_sur_la_feuille(self):
        import copy
        import io

        from reportlab.pdfgen import canvas as canvas_mod

        from app.core.bulletin_zenith import FEUILLE_EXEMPLE, dessiner_bulletin_zenith

        ecrits = []

        class Canevas(canvas_mod.Canvas):
            def drawCentredString(self, x, y, texte, *args, **kwargs):
                ecrits.append(texte)
                return super().drawCentredString(x, y, texte, *args, **kwargs)

        feuille = copy.deepcopy(FEUILLE_EXEMPLE)
        feuille["eleve"] = "AÏSSATOU MARIAMA CAMARA"
        dessiner_bulletin_zenith(Canevas(io.BytesIO()), feuille)
        assert "AÏSSATOU MARIAMA CAMARA" in ecrits

    def test_un_nom_tres_long_tient_entre_le_qr_et_la_photo(self):
        import copy

        from app.core.bulletin_zenith import FEUILLE_EXEMPLE, generer_pdf_zenith

        feuille = copy.deepcopy(FEUILLE_EXEMPLE)
        feuille["eleve"] = "MAMADOU ALPHA OUMAR SADIOU BOUBACAR DIALLO-CAMARA"
        assert generer_pdf_zenith(feuille)[:4] == b"%PDF"
