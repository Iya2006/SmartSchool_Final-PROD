"""
Tests — barèmes Zénith : appréciations, distinctions et verrou de conduite.

Trois automatisations, et elles ne lisent pas la même note : l'appréciation
d'une matière vient de la note de cette matière, celle de la conduite de la
note de conduite, et la distinction de la moyenne générale.

**Le test qui compte le plus est celui du verrou de conduite.** Un élève à
17 de moyenne avec 10 de conduite doit être blâmé. Si cette règle cédait
devant un bon bulletin, elle n'aurait aucun sens — et une école qui
distribue un Tableau d'honneur à un élève qu'elle vient de sanctionner perd
sa crédibilité devant les familles.

Le second est celui des bornes exactes. Une moyenne tombe sur 13,50 ou sur
7,00 plus souvent qu'on ne croit, et selon l'inclusivité l'élève a le
Tableau d'honneur ou n'a rien.
"""
import pytest

from app.core.zenith_baremes import (
    BAREME_PRIMAIRE, BAREME_SECONDAIRE, SANCTION_CONDUITE_DEFAUT,
    a_le_tableau_d_honneur, appreciation_conduite, appreciation_travail,
    bareme_par_defaut, distinction, est_la_conduite, tranche_pour,
    verifier_coherence,
)

SEC = BAREME_SECONDAIRE
PRI = BAREME_PRIMAIRE


class TestLeVerrouDeConduite:

    def test_une_conduite_insuffisante_blame_malgre_une_excellente_moyenne(self):
        """Le cœur de la règle : la discipline l'emporte sur l'académique."""
        assert distinction(SEC, 17.0) == "Tableau d'honneur + Félicitations"
        assert distinction(SEC, 17.0, note_conduite=10.0, seuil_conduite=11.0) == SANCTION_CONDUITE_DEFAUT

    def test_l_egalite_au_seuil_ne_bloque_pas(self):
        """Décision de l'école : 11/20 pile est une conduite acceptable.
        C'est EN DESSOUS que la sanction tombe."""
        assert distinction(SEC, 17.0, note_conduite=11.0,
                           seuil_conduite=11.0) == "Tableau d'honneur + Félicitations"
        assert distinction(SEC, 17.0, note_conduite=10.9, seuil_conduite=11.0) == SANCTION_CONDUITE_DEFAUT

    def test_le_comparateur_est_configurable(self):
        """Une école peut vouloir au contraire que 11 pile bloque."""
        assert distinction(SEC, 17.0, note_conduite=11.0, seuil_conduite=11.0,
                           comparateur="<=") == SANCTION_CONDUITE_DEFAUT

    def test_sans_note_de_conduite_on_ne_sanctionne_pas(self):
        """On ne punit pas un élève pour une note que l'école n'a pas saisie."""
        assert distinction(SEC, 17.0, note_conduite=None,
                           seuil_conduite=11.0) == "Tableau d'honneur + Félicitations"

    def test_la_sanction_est_configurable(self):
        assert distinction(SEC, 17.0, note_conduite=8.0, seuil_conduite=11.0,
                           sanction_conduite="Conseil de discipline") == "Conseil de discipline"

    def test_bonne_conduite_mais_moyenne_insuffisante_laisse_le_champ_vide(self):
        """Une bonne conduite ne crée pas à elle seule un Tableau d'honneur."""
        assert distinction(SEC, 12.0, note_conduite=18.0, seuil_conduite=11.0) == ""

    def test_le_seuil_du_primaire_est_sur_dix(self):
        assert distinction(PRI, 7.80, note_conduite=5.9, seuil_conduite=6.0) == SANCTION_CONDUITE_DEFAUT
        assert distinction(PRI, 7.80, note_conduite=8.0,
                           seuil_conduite=6.0) == "Tableau d'honneur + Félicitations"


class TestLesTroisAutomatisations:

    def test_l_appreciation_d_une_matiere_vient_de_sa_note(self):
        assert appreciation_travail(SEC, 16.0) == "Excellent travail"
        assert appreciation_travail(SEC, 14.0) == "Bon travail"
        assert appreciation_travail(SEC, 6.0) == "Très faible"

    def test_l_appreciation_de_conduite_vient_de_l_autre_colonne(self):
        """Même échelle, autres mots : la conduite ne se dit pas comme le travail."""
        assert appreciation_conduite(SEC, 16.0) == "Bonne conduite"
        assert appreciation_conduite(SEC, 10.0) == "Avertissement"
        assert appreciation_conduite(SEC, 6.0) == "Blâme"
        assert appreciation_travail(SEC, 16.0) != appreciation_conduite(SEC, 16.0)

    def test_la_distinction_vient_de_la_moyenne_generale(self):
        assert distinction(SEC, 14.0) == "Tableau d'honneur"
        assert distinction(SEC, 15.0) == "Tableau d'honneur + Encouragements"
        assert distinction(SEC, 16.0) == "Tableau d'honneur + Félicitations"
        assert distinction(SEC, 4.0) == "Blâme"

    def test_une_matiere_non_notee_n_a_pas_d_appreciation(self):
        """Inventer « Mauvais travail » pour un élève jamais noté serait une
        accusation, pas une information."""
        assert appreciation_travail(SEC, None) == ""
        assert appreciation_conduite(SEC, None) == ""
        assert tranche_pour(SEC, None) is None


class TestLesBornesExactes:

    @pytest.mark.parametrize("moyenne,attendu", [
        (13.49, "Assez bon travail"),
        (13.50, "Bon travail"),
        (14.50, "Bon travail"),
        (14.51, "Très bon travail"),
        (15.50, "Très bon travail"),
        (15.51, "Excellent travail"),
        (5.00, "Mauvais travail"),
        (5.01, "Très faible"),
    ])
    def test_secondaire(self, moyenne, attendu):
        """`mini < M ≤ maxi` : la borne haute appartient à la tranche."""
        assert appreciation_travail(SEC, moyenne) == attendu

    @pytest.mark.parametrize("moyenne,attendu", [
        (6.74, "Assez bon travail"),
        (6.75, "Bon travail"),
        (7.00, "Bon travail"),
        (7.75, "Très bon travail"),
        (7.76, "Excellent travail"),
    ])
    def test_primaire_sur_dix(self, moyenne, attendu):
        assert appreciation_travail(PRI, moyenne) == attendu

    def test_la_derniere_tranche_n_a_pas_de_plafond(self):
        """Une moyenne de 20 doit rester « Excellent travail », pas vide."""
        assert appreciation_travail(SEC, 20.0) == "Excellent travail"
        assert appreciation_travail(PRI, 10.0) == "Excellent travail"


class TestLeTableauDHonneur:

    def test_il_se_lit_sur_la_distinction_reellement_attribuee(self):
        """Le prérequis du satisfecit. On regarde le texte obtenu, pas la
        moyenne : un élève privé de distinction par sa conduite ne doit
        jamais recevoir de satisfecit."""
        assert a_le_tableau_d_honneur(distinction(SEC, 16.0))
        assert not a_le_tableau_d_honneur(
            distinction(SEC, 16.0, note_conduite=9.0, seuil_conduite=11.0))
        assert not a_le_tableau_d_honneur(distinction(SEC, 12.0))
        assert not a_le_tableau_d_honneur("")


class TestCoherenceDUnBaremeModifie:

    def test_les_baremes_livres_sont_coherents(self):
        assert verifier_coherence(BAREME_PRIMAIRE) == []
        assert verifier_coherence(BAREME_SECONDAIRE) == []

    def test_un_trou_est_signale(self):
        """Une moyenne dans le trou n'aurait aucune appréciation."""
        troue = [
            {"min": 0, "max": 10, "max_inclus": True, "appreciation": "Bas",
             "distinction": "", "conduite": ""},
            {"min": 12, "max": None, "appreciation": "Haut", "distinction": "", "conduite": ""},
        ]
        anomalies = verifier_coherence(troue)
        assert any("Trou" in a for a in anomalies), anomalies

    def test_un_chevauchement_est_signale(self):
        chevauche = [
            {"min": 0, "max": 12, "max_inclus": True, "appreciation": "Bas",
             "distinction": "", "conduite": ""},
            {"min": 10, "max": None, "appreciation": "Haut", "distinction": "", "conduite": ""},
        ]
        assert any("Chevauchement" in a for a in verifier_coherence(chevauche))

    def test_une_borne_partagee_par_deux_tranches_est_signalee(self):
        """À 10,00 pile, l'élève tomberait dans deux tranches à la fois."""
        ambigu = [
            {"min": 0, "max": 10, "max_inclus": True, "appreciation": "Bas",
             "distinction": "", "conduite": ""},
            {"min": 10, "max": None, "min_inclus": True, "appreciation": "Haut",
             "distinction": "", "conduite": ""},
        ]
        assert any("appartient à deux tranches" in a for a in verifier_coherence(ambigu))

    def test_un_plafond_sur_la_derniere_tranche_est_signale(self):
        plafonne = [{"min": 0, "max": 20, "max_inclus": True, "appreciation": "Tout",
                     "distinction": "", "conduite": ""}]
        assert any("au-dessus" in a for a in verifier_coherence(plafonne))

    def test_un_bareme_vide_est_signale(self):
        assert verifier_coherence([]) == ["Le barème est vide."]


class TestReconnaissanceDeLaConduite:

    @pytest.mark.parametrize("libelle", [
        "Conduite", "CONDUITE", "conduite", " Conduite ",
        "Conduite / Discipline", "Note de conduite",
    ])
    def test_elle_est_reconnue_quelle_que_soit_l_ecriture(self, libelle):
        """Rater la reconnaissance n'appliquerait aucun verrou de conduite —
        et personne ne s'en apercevrait, les bulletins sortiraient quand même."""
        assert est_la_conduite(libelle)

    @pytest.mark.parametrize("libelle", ["Français", "Mathématiques", "EPS", "Histoire"])
    def test_une_vraie_matiere_n_est_pas_prise_pour_la_conduite(self, libelle):
        assert not est_la_conduite(libelle)

    def test_une_ecole_peut_la_nommer_autrement(self):
        assert est_la_conduite("Comportement", "comportement")
        assert not est_la_conduite("Français", "comportement")


class TestIsolationParEcoleEtParCycle:

    def test_chaque_cycle_a_son_bareme(self):
        assert bareme_par_defaut("primaire") == BAREME_PRIMAIRE
        assert bareme_par_defaut("maternelle") == BAREME_PRIMAIRE
        assert bareme_par_defaut("college") == BAREME_SECONDAIRE
        assert bareme_par_defaut("lycee") == BAREME_SECONDAIRE

    def test_modifier_le_bareme_recu_ne_contamine_pas_les_autres_ecoles(self):
        """Copie profonde : deux écoles servies par le même processus ne
        doivent jamais partager leurs seuils."""
        a = bareme_par_defaut("college")
        a[0]["appreciation"] = "MODIFIÉ PAR UNE ÉCOLE"
        assert bareme_par_defaut("college")[0]["appreciation"] == "Mauvais travail"
        assert BAREME_SECONDAIRE[0]["appreciation"] == "Mauvais travail"
