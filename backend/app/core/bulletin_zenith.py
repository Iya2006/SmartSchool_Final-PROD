"""
SMARTSCHOOL — Bulletin « référence Zénith ».

Un second modèle de bulletin, à côté du modèle existant. L'école choisit le
sien dans Paramètres > Documents ; le modèle d'origine n'est pas touché.

CE QUI LE DISTINGUE
-------------------
Ce n'est pas une variante de couleurs du bulletin existant, c'est une autre
feuille : en-tête administratif à trois colonnes (tutelle, école, devise de
la République), tableau des matières avec le rang par matière, la note
coefficientée et l'émargement de l'enseignant, puis un bloc « Analyses
générales » qui met la moyenne de l'élève en regard de la plus élevée et de
la plus faible de la classe, et enfin la décision de fin d'année signée.

LA COULEUR DIT LE CYCLE
-----------------------
Le modèle d'origine est bleu. Chaque cycle garde exactement la même feuille
avec sa propre teinte — rose pour la maternelle, marron pour le primaire,
vert pour le collège, bleu pour le lycée. Un parent qui a trois enfants
reconnaît le cycle avant d'avoir lu une ligne, et l'école qui trie des piles
de bulletins les sépare d'un coup d'œil. C'est la seule chose qui change :
une seule mise en page à maintenir, pas quatre.

CE MODULE NE SAIT RIEN DE LA BASE
---------------------------------
Il reçoit un dictionnaire déjà rempli et dessine. Deux raisons : on peut
produire une feuille d'exemple sans base pour juger la mise en page, et le
jour où l'alimentation change, le dessin ne bouge pas. Le contrat est décrit
dans `FEUILLE_EXEMPLE` plus bas, qui sert aussi de jeu d'essai.
"""
from typing import Optional

from reportlab.lib.colors import Color, HexColor, black, white
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as canvas_mod

# ── Polices ────────────────────────────────────────────────────────────
# Les quatre intégrées à ReportLab. Aucune police à installer sur le
# serveur : un bulletin doit sortir sur n'importe quelle machine.
REG = "Helvetica"
GRAS = "Helvetica-Bold"
ITAL = "Helvetica-Oblique"
GRAS_ITAL = "Helvetica-BoldOblique"


# ── Couleurs par cycle ─────────────────────────────────────────────────
# `fonce` : traits, cadres, titres. `pale` : fonds des bandeaux et des
# en-têtes de tableau. Les deux teintes d'une même famille, pour que le
# texte noir reste lisible sur le fond pâle à l'impression noir et blanc.
COULEURS_CYCLE = {
    "MATERNELLE": {"fonce": HexColor("#9C2D5C"), "pale": HexColor("#FBD6E5")},
    "PRIMAIRE":   {"fonce": HexColor("#6B3E1C"), "pale": HexColor("#ECD8C0")},
    "COLLEGE":    {"fonce": HexColor("#14603C"), "pale": HexColor("#C6ECD6")},
    "LYCEE":      {"fonce": HexColor("#15366B"), "pale": HexColor("#BFE1F8")},
}
CYCLE_DEFAUT = "LYCEE"

# ── Couleurs par DISTINCTION ───────────────────────────────────────────
# Décision de l'école : la feuille ne porte plus la couleur de son cycle,
# mais celle de ce que l'élève a obtenu. Un enfant du primaire au Tableau
# d'honneur reçoit exactement la même feuille qu'un lycéen au Tableau
# d'honneur — c'est la récompense qui se voit, pas le niveau.
#
# L'or se repère dans une pile de bulletins sans avoir à lire le texte, et
# le gris neutre ne stigmatise pas : un élève sans mention n'a pas à porter
# une couleur qui le désigne.
COULEURS_DISTINCTION = {
    "FELICITATIONS":   {"fonce": HexColor("#8A6A00"), "pale": HexColor("#FBEFC2")},
    "ENCOURAGEMENTS":  {"fonce": HexColor("#14603C"), "pale": HexColor("#C6ECD6")},
    "TABLEAU":         {"fonce": HexColor("#15366B"), "pale": HexColor("#BFE1F8")},
    "NEUTRE":          {"fonce": HexColor("#44505F"), "pale": HexColor("#E3E8ED")},
}

# Le texte de la distinction est libre : chaque école écrit le sien depuis
# l'écran des barèmes. On reconnaît donc des MOTS, pas des libellés exacts.
#
# L'ORDRE COMPTE, et c'est le piège de cette fonction : « Tableau d'honneur
# refusé pour mauvaise conduite » contient « tableau d'honneur ». Reconnu
# dans le mauvais ordre, un élève sanctionné recevrait la feuille bleue des
# élèves distingués. Les mots de refus se cherchent donc EN PREMIER.
#
# La liste vient des règles, pas d'ici : le satisfecit a besoin exactement de
# la même, et deux copies finiraient par diverger sans que personne ne le voie
# — l'écart ne se montrerait que sur les bulletins d'élèves sanctionnés.
from app.core.zenith_baremes import MOTS_REFUS_DISTINCTION as _MOTS_REFUS  # noqa: E402


def couleurs_de_la_distinction(distinction: Optional[str]) -> dict:
    """Teintes de la feuille, d'après la distinction obtenue.

    Gris neutre par défaut : pas de mention, mention inconnue, ou mention
    refusée pour mauvaise conduite.
    """
    texte = (distinction or "").strip().lower()
    table = str.maketrans("àáâãäçèéêëìíîïñòóôõöùúûüýÿ", "aaaaaceeeeiiiinooooouuuuyy")
    texte = texte.translate(table)

    if not texte or any(mot in texte for mot in _MOTS_REFUS):
        return COULEURS_DISTINCTION["NEUTRE"]
    if "felicitation" in texte:
        return COULEURS_DISTINCTION["FELICITATIONS"]
    if "encouragement" in texte:
        return COULEURS_DISTINCTION["ENCOURAGEMENTS"]
    if "tableau" in texte or "honneur" in texte:
        return COULEURS_DISTINCTION["TABLEAU"]
    return COULEURS_DISTINCTION["NEUTRE"]


def couleurs_du_cycle(cycle: Optional[str]) -> dict:
    """Teintes du cycle, bleu par défaut.

    Ne sert plus ni au bulletin ni au satisfecit, qui se colorent tous deux
    d'après la distinction (`couleurs_de_la_distinction`) : l'école veut que
    les deux documents remis ensemble portent la même teinte.

    Le cycle arrive sous des formes variées selon l'école (« Collège »,
    « COLLEGE », « clg »). On ne reconnaît que le début du mot, sans
    accent : une école qui écrit « Collége » ne doit pas se retrouver avec
    un bulletin de la mauvaise couleur.
    """
    brut = (cycle or "").strip().upper()
    brut = (brut.replace("É", "E").replace("È", "E").replace("Ê", "E"))
    for cle in ("MATERNELLE", "PRIMAIRE", "COLLEGE", "LYCEE"):
        if brut.startswith(cle[:3]):
            return COULEURS_CYCLE[cle]
    return COULEURS_CYCLE[CYCLE_DEFAUT]


# ── Géométrie ──────────────────────────────────────────────────────────
LARGEUR, HAUTEUR = A4
MARGE = 18.0
UTILE = LARGEUR - 2 * MARGE

# Hauteurs relevées sur le modèle d'origine, ramenées en points A4. Une
# feuille qui n'occupe pas toute la page se reconnaît au premier coup d'œil
# comme une imitation : la densité fait autant que le tracé.
H_ENTETE = 94.0
H_TITRE = 20.0
H_LIGNE_NOTES = 19.2        # hauteur nominale d'une ligne de matière
H_LIGNE_NOTES_MIN = 11.5    # plancher quand la classe a beaucoup de matières
H_LIGNE_NOTES_MAX = 24.0    # plafond : au-delà, le tableau paraît distendu
H_ENTETE_NOTES = 23.0
H_TOTAL_NOTES = 17.0
H_DISTINCTION = 19.5
H_ABSENCES = 19.5
H_ANALYSES_BANDEAU = 19.0
H_ANALYSES_L1 = 18.0        # « TOTAL COEF. » / « MOYENNES » / « RANG »
H_ANALYSES_L2 = 22.0        # « Plus élevée / De l'élève / Plus faible »
H_ANALYSES_L3 = 19.0        # une rangée par période
H_ANALYSES = H_ANALYSES_BANDEAU + H_ANALYSES_L1 + H_ANALYSES_L2 + 3 * H_ANALYSES_L3
H_PIED = 34.0
H_DECISION_MIN = 62.0
H_DECISION_MAX = 170.0

# Le QR de vérification et le logo de l'école se font face sous le titre. Un
# seul côté pour les deux, et la même ligne de base : deux carrés de tailles
# différentes, posés à deux hauteurs différentes, se voient immédiatement et
# font passer la feuille pour un montage. Le logo est inscrit dans son carré
# sans déformation — une bannière large y occupe toute la largeur et reste
# centrée en hauteur.
COTE_CAGE = 58.0

# Largeurs du tableau des matières, en part de la largeur utile. Elles
# totalisent 1 : toute modification doit garder cette somme, sinon le
# tableau déborde ou laisse un blanc à droite.
COLONNES_NOTES = [
    ("N°", 0.045, "centre"),
    ("Matière", 0.205, "gauche"),
    ("Coef.", 0.065, "centre"),
    ("Notes", 0.080, "centre"),
    ("Notes c.", 0.090, "centre"),
    ("Rang", 0.075, "centre"),
    ("Appréciations", 0.185, "centre"),
    ("Nom de\nl'Enseignant", 0.160, "gauche"),
    ("Emarg.", 0.095, "centre"),
]


def _texte(valeur) -> str:
    """Rien ne vaut mieux qu'un « None » imprimé sur un bulletin."""
    return "" if valeur is None else str(valeur)


def _nombre(valeur, decimales: int = 2) -> str:
    """12.5 -> « 12,50 ». La virgule décimale est la norme ici ; un point
    sur un bulletin remis à une famille se lit comme une faute."""
    if valeur is None or valeur == "":
        return ""
    try:
        return f"{float(valeur):.{decimales}f}".replace(".", ",")
    except (TypeError, ValueError):
        return _texte(valeur)


def _tronquer(pdf, texte: str, police: str, taille: float, largeur_max: float) -> str:
    """Coupe au caractère près plutôt que de laisser déborder sur la
    colonne voisine : un nom d'enseignant qui chevauche la case
    d'émargement rend la feuille illisible, un nom abrégé non."""
    texte = _texte(texte)
    if stringWidth(texte, police, taille) <= largeur_max:
        return texte
    while texte and stringWidth(texte + "…", police, taille) > largeur_max:
        texte = texte[:-1]
    return texte + "…" if texte else ""


def _centrer(pdf, texte: str, x: float, largeur: float, y: float,
             police: str, taille: float, couleur=black) -> None:
    pdf.setFont(police, taille)
    pdf.setFillColor(couleur)
    pdf.drawCentredString(x + largeur / 2, y, _tronquer(pdf, texte, police, taille, largeur - 4))


def _gauche(pdf, texte: str, x: float, y: float, police: str, taille: float,
            largeur_max: float, couleur=black) -> None:
    pdf.setFont(police, taille)
    pdf.setFillColor(couleur)
    pdf.drawString(x, y, _tronquer(pdf, texte, police, taille, largeur_max))


def _cadre(pdf, x: float, y: float, largeur: float, hauteur: float,
           trait, fond=None, epaisseur: float = 1.0, rayon: float = 0.0) -> None:
    if fond is not None:
        pdf.setFillColor(fond)
    pdf.setStrokeColor(trait)
    pdf.setLineWidth(epaisseur)
    if rayon:
        pdf.roundRect(x, y, largeur, hauteur, rayon, stroke=1, fill=1 if fond is not None else 0)
    else:
        pdf.rect(x, y, largeur, hauteur, stroke=1, fill=1 if fond is not None else 0)


# ════════════════════════════════════════════════════════════════════════
# LES BLOCS DE LA FEUILLE
#
# Chacun dessine à partir du haut `y` qu'on lui donne et rend le `y` du bas :
# la feuille s'assemble en les enchaînant, et déplacer un bloc ne demande
# pas de recalculer les suivants à la main.
# ════════════════════════════════════════════════════════════════════════

def _bloc_entete(pdf, d: dict, c: dict, y: float) -> float:
    haut = y
    bas = y - H_ENTETE
    _cadre(pdf, MARGE, bas, UTILE, H_ENTETE, c["fonce"], white, 1.6, rayon=9)

    # Colonne de gauche : la chaîne administrative dont dépend l'école.
    # Quatre lignes réparties sur toute la hauteur du cadre, comme sur le
    # modèle où la dernière arrive au niveau de la ligne de contact.
    lignes_tutelle = [l for l in (d.get("tutelle") or []) if l][:4]
    yt = haut - 17
    for ligne in lignes_tutelle:
        _gauche(pdf, ligne, MARGE + 11, yt, GRAS, 8.4, UTILE * 0.21)
        yt -= 19

    # Colonne de droite : la devise de la République.
    pdf.setFont(GRAS, 8.8)
    pdf.setFillColor(black)
    pdf.drawRightString(LARGEUR - MARGE - 11, haut - 17, "REPUBLIQUE DE GUINEE")
    _devise_tricolore(pdf, LARGEUR - MARGE - 11, haut - 36)

    # Bloc central : logo puis identité de l'école.
    centre_x = LARGEUR / 2 + 10
    largeur_centre = UTILE * 0.46
    _logo_rond(pdf, c, centre_x - largeur_centre / 2 - 44, haut - 62, 42,
               d.get("logo_chemin"))

    _centrer(pdf, d.get("ecole_nom", ""), centre_x - largeur_centre / 2, largeur_centre,
             haut - 24, GRAS, 16.5)
    _centrer(pdf, d.get("ecole_cycles", ""), centre_x - largeur_centre / 2, largeur_centre,
             haut - 39, GRAS, 9.2)
    _centrer(pdf, d.get("ecole_tel", ""), centre_x - largeur_centre / 2, largeur_centre,
             haut - 56, GRAS, 8.4)

    # Ligne du bas : email et repère géographique, centrés sous l'école.
    contact = d.get("ecole_contact", "")
    if contact:
        _centrer(pdf, contact, MARGE + UTILE * 0.14, UTILE * 0.80, bas + 11, REG, 8.4)

    return bas


def _devise_tricolore(pdf, x_droite: float, y: float, taille: float = 8.6) -> None:
    """« Travail - Justice - Solidarité » aux couleurs du drapeau.

    Chaque mot porte sa couleur : rouge, jaune, vert, dans l'ordre du
    drapeau guinéen. Les tirets restent noirs — en couleur, ils feraient
    bavure entre deux mots.

    Le bloc est calé À DROITE comme le reste de cette colonne : on mesure
    donc l'ensemble d'abord, puis on écrit de gauche à droite depuis le
    point de départ calculé. Écrire mot par mot en partant de la droite
    donnerait un alignement faux dès que l'un des mots change de longueur.

    Le jaune du drapeau (#FCD116) est illisible sur blanc : on l'assombrit
    juste ce qu'il faut pour qu'il reste jaune à l'œil et lisible à
    l'impression.
    """
    morceaux = [
        ("Travail", HexColor("#CE1126")),   # rouge du drapeau
        (" - ", black),
        ("Justice", HexColor("#B8860B")),   # jaune assombri, lisible sur blanc
        (" - ", black),
        ("Solidarité", HexColor("#009460")),  # vert du drapeau
    ]
    pdf.setFont(GRAS_ITAL, taille)
    largeur = sum(stringWidth(mot, GRAS_ITAL, taille) for mot, _ in morceaux)
    x = x_droite - largeur
    for mot, couleur in morceaux:
        pdf.setFillColor(couleur)
        pdf.drawString(x, y, mot)
        x += stringWidth(mot, GRAS_ITAL, taille)
    pdf.setFillColor(black)


def _image_logo(pdf, chemin: Optional[str], x: float, y: float, taille: float) -> bool:
    """Pose le logo téléversé par l'école. Rend False s'il n'y en a pas.

    L'image est inscrite dans un carré et centrée sans être déformée : un
    logo étiré est la première chose qu'une direction remarque sur un
    document officiel. Toute erreur de lecture (fichier effacé, format
    illisible) retombe sur le dessin de secours — un bulletin ne doit jamais
    échouer à s'imprimer à cause d'une image.
    """
    if not chemin:
        return False
    try:
        import os
        if not os.path.isfile(chemin):
            return False
        from reportlab.lib.utils import ImageReader
        image = ImageReader(chemin)
        lw, lh = image.getSize()
        if not lw or not lh:
            return False
        echelle = min(taille / lw, taille / lh)
        w, h = lw * echelle, lh * echelle
        pdf.drawImage(image, x + (taille - w) / 2, y + (taille - h) / 2, w, h,
                      mask="auto", preserveAspectRatio=True)
        return True
    except Exception:
        return False


def _logo_rond(pdf, c: dict, x: float, y: float, taille: float,
               chemin: Optional[str] = None) -> None:
    """Le logo de l'école, ou une pastille dessinée à défaut.

    Le dessin de secours garantit que la feuille reste équilibrée pour une
    école qui n'a encore rien téléversé, au lieu d'un trou dans l'en-tête.
    """
    if _image_logo(pdf, chemin, x, y, taille):
        return
    r = taille / 2
    pdf.setFillColor(c["fonce"])
    pdf.setStrokeColor(c["fonce"])
    pdf.circle(x + r, y + r, r, stroke=0, fill=1)
    pdf.setStrokeColor(white)
    pdf.setLineWidth(0.8)
    pdf.circle(x + r, y + r, r - 2.5, stroke=1, fill=0)
    # Un livre ouvert, stylisé : deux pages qui se rejoignent au centre.
    pdf.setFillColor(white)
    p = pdf.beginPath()
    p.moveTo(x + r, y + r - 5)
    p.curveTo(x + r - 4, y + r + 2, x + 5, y + r + 2, x + 4, y + r + 1)
    p.lineTo(x + 4, y + r - 7)
    p.curveTo(x + 5, y + r - 6, x + r - 4, y + r - 6, x + r, y + r - 11)
    p.curveTo(x + r + 4, y + r - 6, x + taille - 5, y + r - 6, x + taille - 4, y + r - 7)
    p.lineTo(x + taille - 4, y + r + 1)
    p.curveTo(x + taille - 5, y + r + 2, x + r + 4, y + r + 2, x + r, y + r - 5)
    p.close()
    pdf.drawPath(p, stroke=0, fill=1)


def _bloc_titre(pdf, d: dict, c: dict, y: float) -> float:
    bas = y - H_TITRE
    _cadre(pdf, MARGE, bas, UTILE, H_TITRE, c["fonce"], c["pale"], 1.4)
    _centrer(pdf, d.get("titre", "BULLETIN DE NOTES"), MARGE, UTILE, bas + 6, GRAS_ITAL, 12.5)
    return bas


def _bloc_identite(pdf, d: dict, c: dict, y: float) -> float:
    haut = y - 4
    # Ligne « Cycle : »
    _gauche(pdf, "Cycle :", MARGE + 2, haut - 12, GRAS, 12, 60)
    _gauche(pdf, d.get("cycle_libelle", ""), MARGE + 78, haut - 12, GRAS, 12, 160)

    # QR de vérification à gauche, PHOTO DE L'ÉLÈVE à droite : même côté, même
    # ligne de base, mêmes retraits de marge.
    #
    # La photo a remplacé le second logo de l'école. Deux fois le même logo sur
    # une feuille n'apprenait rien ; la photo, elle, rattache le bulletin à son
    # élève au premier coup d'œil, et c'est ce que le QR confirme ensuite.
    #
    # Repli en cascade, parce qu'une feuille doit toujours sortir : la photo,
    # sinon le logo de l'école, sinon l'emblème dessiné.
    y_qr = haut - 20 - COTE_CAGE
    x_qr = MARGE + 2
    x_photo = LARGEUR - MARGE - 2 - COTE_CAGE
    _qr(pdf, d.get("url_verification"), x_qr, y_qr, COTE_CAGE)
    if not _image_logo(pdf, d.get("photo_chemin"), x_photo, y_qr, COTE_CAGE):
        if not _image_logo(pdf, d.get("logo_chemin"), x_photo, y_qr, COTE_CAGE):
            # L'emblème de secours est un dessin large et bas : on le centre
            # dans la cage plutôt que de l'étirer à ses dimensions.
            _embleme(pdf, c, x_photo + COTE_CAGE * 0.04, y_qr + COTE_CAGE * 0.26,
                     COTE_CAGE * 0.92)

    # Le NOM DE L'ÉLÈVE, au centre, entre le QR et la photo : c'est la ligne
    # que la famille cherche d'abord, et sans elle un bulletin ne se rattache
    # à personne. Il prend toute la largeur libre entre les deux cages ; un nom
    # très long se réduit avant d'être coupé.
    x_nom = x_qr + COTE_CAGE + 10
    largeur_nom = x_photo - 10 - x_nom
    _centrer(pdf, "Nom et prénom(s) de l'élève", x_nom, largeur_nom,
             y_qr + COTE_CAGE * 0.64, ITAL, 9.5)
    nom_eleve = _texte(d.get("eleve")).strip()
    if nom_eleve:
        taille_nom = 16.0
        while taille_nom > 10 and stringWidth(nom_eleve, GRAS, taille_nom) > largeur_nom - 4:
            taille_nom -= 0.5
        _centrer(pdf, nom_eleve, x_nom, largeur_nom, y_qr + COTE_CAGE * 0.28, GRAS,
                 taille_nom, c["fonce"])
    pdf.setStrokeColor(c["fonce"])
    pdf.setLineWidth(0.8)
    pdf.line(x_nom + largeur_nom * 0.12, y_qr + COTE_CAGE * 0.20,
             x_nom + largeur_nom * 0.88, y_qr + COTE_CAGE * 0.20)

    # Ligne « Classe : … Effectif : … Matricule : … »
    y_classe = y_qr - 13
    _gauche(pdf, "Classe :", MARGE + 2, y_classe, GRAS, 10.5, 60)
    _centrer(pdf, d.get("classe", ""), MARGE + 70, UTILE * 0.42, y_classe, GRAS, 13)
    pdf.setFont(GRAS, 10.5)
    pdf.setFillColor(black)
    effectif = d.get("effectif")
    pdf.drawString(MARGE + UTILE * 0.60, y_classe,
                   f"Effectif : {effectif}" if effectif not in (None, "") else "Effectif :")
    matricule = _texte(d.get("matricule")) or "…………"
    pdf.drawRightString(LARGEUR - MARGE - 2, y_classe, f"Matricule : {matricule}")

    return y_classe - 8


def _qr(pdf, url: Optional[str], x: float, y: float, taille: float) -> None:
    """Le QR porte le lien de vérification du bulletin.

    Sans lien (feuille d'exemple), on ne dessine rien plutôt qu'un faux
    code : un QR qui ne mène nulle part sur un document officiel est pire
    qu'une case vide.
    """
    if not url:
        return
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing
    from reportlab.graphics import renderPDF

    code = QrCodeWidget(url, barLevel="M")
    x0, y0, x1, y1 = code.getBounds()
    dessin = Drawing(taille, taille,
                     transform=[taille / (x1 - x0), 0, 0, taille / (y1 - y0), 0, 0])
    dessin.add(code)
    renderPDF.draw(dessin, pdf, x, y)


def _embleme(pdf, c: dict, x: float, y: float, largeur: float) -> None:
    """Livre ouvert surmonté de rayons — l'emblème du modèle d'origine."""
    h = largeur * 0.5
    pdf.setFillColor(c["fonce"])
    pdf.setStrokeColor(c["fonce"])
    cx = x + largeur / 2
    p = pdf.beginPath()
    p.moveTo(cx, y + h * 0.62)
    p.curveTo(cx - largeur * 0.16, y + h * 0.88, x + largeur * 0.08, y + h * 0.92, x + largeur * 0.04, y + h * 0.84)
    p.lineTo(x + largeur * 0.04, y + h * 0.18)
    p.curveTo(x + largeur * 0.08, y + h * 0.26, cx - largeur * 0.16, y + h * 0.26, cx, y)
    p.curveTo(cx + largeur * 0.16, y + h * 0.26, x + largeur * 0.92, y + h * 0.26, x + largeur * 0.96, y + h * 0.18)
    p.lineTo(x + largeur * 0.96, y + h * 0.84)
    p.curveTo(x + largeur * 0.92, y + h * 0.92, cx + largeur * 0.16, y + h * 0.88, cx, y + h * 0.62)
    p.close()
    pdf.drawPath(p, stroke=0, fill=1)
    pdf.setLineWidth(2)
    for dx, dy in ((-0.18, 0.30), (0.0, 0.36), (0.18, 0.30)):
        pdf.line(cx + largeur * dx * 0.6, y + h * 0.95,
                 cx + largeur * dx, y + h * 0.95 + h * dy * 0.5)
    pdf.circle(x + largeur * 0.02, y + h * 0.10, 2.6, stroke=0, fill=1)
    pdf.circle(x + largeur * 0.98, y + h * 0.10, 2.6, stroke=0, fill=1)


def hauteur_tableau_notes(nb_matieres: int, h_ligne: float = H_LIGNE_NOTES) -> float:
    return H_ENTETE_NOTES + nb_matieres * h_ligne + H_TOTAL_NOTES


def _bloc_notes(pdf, d: dict, c: dict, y: float, h_ligne: float = H_LIGNE_NOTES) -> float:
    matieres = d.get("matieres") or []
    h_entete = H_ENTETE_NOTES
    h_total = H_TOTAL_NOTES

    xs, largeurs = [], []
    x = MARGE
    for _, part, _ in COLONNES_NOTES:
        xs.append(x)
        largeurs.append(UTILE * part)
        x += UTILE * part

    # ── En-tête ──
    haut = y
    bas_entete = haut - h_entete
    _cadre(pdf, MARGE, bas_entete, UTILE, h_entete, c["fonce"], c["pale"], 1.1)
    for i, (titre, _, _) in enumerate(COLONNES_NOTES):
        if "\n" in titre:
            l1, l2 = titre.split("\n", 1)
            _centrer(pdf, l1, xs[i], largeurs[i], bas_entete + 13, GRAS, 7.8)
            _centrer(pdf, l2, xs[i], largeurs[i], bas_entete + 4.5, GRAS, 7.8)
        else:
            _centrer(pdf, titre, xs[i], largeurs[i], bas_entete + 8, GRAS, 8.4)
    for i in range(1, len(xs)):
        pdf.setStrokeColor(c["fonce"])
        pdf.setLineWidth(1.1)
        pdf.line(xs[i], bas_entete, xs[i], haut)

    # ── Lignes ──
    yc = bas_entete
    for rang, m in enumerate(matieres, start=1):
        bas = yc - h_ligne
        _cadre(pdf, MARGE, bas, UTILE, h_ligne, c["fonce"], white, 1.1)
        for i in range(1, len(xs)):
            pdf.line(xs[i], bas, xs[i], yc)
        ligne_y = bas + 5
        valeurs = [
            (str(m.get("numero", rang)), GRAS, 8.6),
            (m.get("matiere", ""), GRAS, 8.8),
            (_texte(m.get("coefficient")), GRAS, 8.6),
            (_nombre(m.get("note")), GRAS, 8.6),
            (_nombre(m.get("note_coefficientee")), GRAS, 8.6),
            (_texte(m.get("rang")), GRAS, 8.6),
            (_texte(m.get("appreciation")), REG, 7.2),
            (m.get("enseignant", ""), GRAS, 8.4),
            ("", REG, 8),
        ]
        for i, (val, police, taille) in enumerate(valeurs):
            if not val:
                continue
            if COLONNES_NOTES[i][2] == "gauche":
                _gauche(pdf, val, xs[i] + 4, ligne_y, police, taille, largeurs[i] - 7)
            else:
                _centrer(pdf, val, xs[i], largeurs[i], ligne_y, police, taille)
        yc = bas

    # ── Ligne TOTAL ──
    bas = yc - h_total
    _cadre(pdf, MARGE, bas, UTILE, h_total, c["fonce"], c["pale"], 1.1)
    # Séparateurs : « TOTAL » couvre les deux premières colonnes, et la
    # partie droite reste d'un bloc — rien à totaliser dans un rang ni
    # dans une appréciation.
    for i in (2, 3, 4, 5, 8):
        pdf.setStrokeColor(c["fonce"])
        pdf.line(xs[i], bas, xs[i], yc)
    _centrer(pdf, "TOTAL", xs[0], largeurs[0] + largeurs[1], bas + 5.5, GRAS, 10)
    _centrer(pdf, _texte(d.get("total_coefficients")), xs[2], largeurs[2], bas + 5.5, GRAS, 9.5)
    _centrer(pdf, _nombre(d.get("total_notes")), xs[3], largeurs[3], bas + 5.5, GRAS, 9.5)
    _centrer(pdf, _nombre(d.get("total_notes_coefficientees")), xs[4], largeurs[4], bas + 5.5, GRAS, 9.5)

    return bas


def _bloc_distinction(pdf, d: dict, c: dict, y: float) -> float:
    h1, h2 = H_DISTINCTION, H_ABSENCES
    bas1 = y - h1
    _cadre(pdf, MARGE, bas1, UTILE, h1, c["fonce"], white, 1.1)
    _gauche(pdf, "Distinction / Sanction :", MARGE + 5, bas1 + 5.5, GRAS_ITAL, 10, 160)
    _centrer(pdf, d.get("distinction", ""), MARGE + UTILE * 0.32, UTILE * 0.66, bas1 + 5.5, GRAS, 10)

    bas2 = bas1 - h2
    _cadre(pdf, MARGE, bas2, UTILE, h2, c["fonce"], white, 1.1)
    absences = d.get("absences") or {}
    _gauche(pdf, f"NOMBRE D'HEURES D'ABSENCES : {_texte(absences.get('total'))}",
            MARGE + 5, bas2 + 5, GRAS, 8.2, UTILE * 0.36)
    _centrer(pdf, f"ABSENCES JUSTIFIÉES : {_texte(absences.get('justifiees'))}",
             MARGE + UTILE * 0.36, UTILE * 0.30, bas2 + 5, GRAS, 8.2)
    pdf.setFont(GRAS, 8.2)
    pdf.setFillColor(black)
    pdf.drawRightString(LARGEUR - MARGE - 5, bas2 + 5,
                        f"ABSENCES NON JUSTIFIÉES : {_texte(absences.get('non_justifiees'))}")
    return bas2


def _bloc_analyses(pdf, d: dict, c: dict, y: float) -> float:
    # Bandeau
    h_bandeau = H_ANALYSES_BANDEAU
    bas_b = y - h_bandeau
    _cadre(pdf, MARGE, bas_b, UTILE, h_bandeau, c["fonce"], c["pale"], 1.3)
    _centrer(pdf, "ANALYSES GENERALES", MARGE, UTILE, bas_b + 5.5, GRAS, 13)

    # Colonnes : libellé | 3 moyennes | rang | appréciations du conseil
    l0 = UTILE * 0.21
    lm = UTILE * 0.105
    lr = UTILE * 0.14
    la = UTILE - l0 - 3 * lm - lr
    x0 = MARGE
    x1 = x0 + l0
    x2 = x1 + lm
    x3 = x2 + lm
    x4 = x3 + lm
    x5 = x4 + lr

    h1, h2, h3 = H_ANALYSES_L1, H_ANALYSES_L2, H_ANALYSES_L3
    total_h = h1 + h2 + 3 * h3
    bas = bas_b - total_h

    # Cadre général et colonne des appréciations, qui court sur tout le bloc.
    _cadre(pdf, MARGE, bas, UTILE, total_h, c["fonce"], white, 1.1)
    pdf.setStrokeColor(c["fonce"])
    pdf.setLineWidth(1.1)
    pdf.line(x5, bas, x5, bas_b)
    _centrer(pdf, "APPRECIATIONS DU CONSEIL", x5, la, bas_b - 12, GRAS, 8.6)
    appreciation_conseil = d.get("appreciation_conseil", "")
    if appreciation_conseil:
        _centrer(pdf, appreciation_conseil, x5, la, bas_b - 28, REG, 8.2)

    # Rangée 1 : titres
    y1 = bas_b - h1
    pdf.line(MARGE, y1, x5, y1)
    pdf.line(x1, y1, x1, bas_b)
    pdf.line(x4, y1, x4, bas_b)
    _centrer(pdf, "TOTAL COEF. S1", x0, l0, y1 + 5, GRAS, 8.6)
    _centrer(pdf, d.get("libelle_moyennes", "MOYENNES / 20"), x1, 3 * lm, y1 + 5, GRAS, 8.6)
    _centrer(pdf, d.get("libelle_rang", "RANG"), x4, lr, y1 - h2 / 2 + 2, GRAS, 8.6)

    # Rangée 2 : sous-titres des trois moyennes, et le total des coefficients
    y2 = y1 - h2
    pdf.line(x1, y2, x5, y2)
    for x in (x2, x3):
        pdf.line(x, y2, x, y1)
    for libelle, xi in (("Plus", x1), ("De", x2), ("Plus", x3)):
        _centrer(pdf, libelle, xi, lm, y1 - 8, GRAS, 7.4)
    for libelle, xi in (("élevée", x1), ("l'élève", x2), ("faible", x3)):
        _centrer(pdf, libelle, xi, lm, y1 - 16, GRAS, 7.4)

    # Le total des coefficients couvre les deux premières rangées : c'est un
    # chiffre unique, pas une colonne de valeurs par période.
    _centrer(pdf, _nombre(d.get("total_notes_coefficientees")), x0, l0, y2 + h2 / 2 - 2, GRAS, 13)

    # Rangées des périodes
    periodes = (d.get("periodes") or [])[:3]
    while len(periodes) < 3:
        periodes.append({})
    yc = y2
    for i, p in enumerate(periodes):
        bas_l = yc - h3
        if i < 2:
            pdf.line(MARGE, bas_l, x5, bas_l)
        for x in (x1, x2, x3, x4):
            pdf.line(x, bas_l, x, yc)
        _gauche(pdf, p.get("libelle", ""), x0 + 6, bas_l + 5, GRAS, 8.8, l0 - 10)
        _centrer(pdf, _nombre(p.get("plus_elevee")), x1, lm, bas_l + 5, GRAS, 8.6)
        _centrer(pdf, _nombre(p.get("moyenne")), x2, lm, bas_l + 5, GRAS, 8.6)
        _centrer(pdf, _nombre(p.get("plus_faible")), x3, lm, bas_l + 5, GRAS, 8.6)
        _centrer(pdf, _texte(p.get("rang")), x4, lr, bas_l + 5, GRAS, 8.6)
        yc = bas_l

    return bas


def _bloc_decision(pdf, d: dict, c: dict, y: float, hauteur: float) -> float:
    bas = y - hauteur
    _cadre(pdf, MARGE, bas, UTILE, hauteur, c["fonce"], white, 1.1)
    _gauche(pdf, "Décision de fin d'année :", MARGE + 6, y - 14, GRAS_ITAL, 11.5, UTILE * 0.5)
    decision = d.get("decision", "")
    if decision:
        _gauche(pdf, decision, MARGE + 6, y - 30, GRAS, 10, UTILE * 0.58)

    pdf.setFont(GRAS_ITAL, 11.5)
    pdf.setFillColor(black)
    pdf.drawRightString(LARGEUR - MARGE - 8, y - 14, d.get("fonction_chef", "Le Directeur"))
    pdf.setFont(GRAS, 11.5)
    pdf.drawRightString(LARGEUR - MARGE - 8, bas + 8, d.get("nom_chef", ""))
    return bas


def _bloc_pied(pdf, d: dict, c: dict, y: float) -> float:
    devise = d.get("devise", "")
    if not devise:
        return y
    pdf.setStrokeColor(c["fonce"])
    pdf.setLineWidth(1.6)
    pdf.line(MARGE, y - 8, LARGEUR - MARGE, y - 8)
    _centrer(pdf, devise, MARGE, UTILE, y - 24, GRAS_ITAL, 13, c["fonce"])
    return y - 30


# ════════════════════════════════════════════════════════════════════════
# ASSEMBLAGE
# ════════════════════════════════════════════════════════════════════════

def dessiner_bulletin_zenith(pdf, d: dict) -> None:
    """Dessine une feuille complète sur la page courante du canevas.

    **Un bulletin tient toujours sur une seule page.** Une feuille à cheval
    sur deux pages ne se distribue pas : on la plie, on en perd la moitié, et
    la signature se retrouve seule au dos. Les lignes du tableau se resserrent
    donc quand la classe a beaucoup de matières, et la case de décision — le
    seul espace qui existe pour être écrit à la main — absorbe ce qui reste.
    """
    # La couleur vient de la DISTINCTION, plus du cycle : c'est la récompense
    # qui se voit sur la feuille, pas le niveau de l'élève.
    c = couleurs_de_la_distinction(d.get("distinction"))

    y = HAUTEUR - MARGE
    y = _bloc_entete(pdf, d, c, y)
    y = _bloc_titre(pdf, d, c, y - 6)
    y = _bloc_identite(pdf, d, c, y)

    # Ce qu'il faut réserver sous le tableau, avant même de le dessiner.
    hauteur_pied = H_PIED if d.get("devise") else 0.0
    reserve = H_DISTINCTION + H_ABSENCES + H_ANALYSES + H_DECISION_MIN + hauteur_pied
    budget_tableau = y - MARGE - reserve

    # Les lignes respirent d'abord : une classe de six matières ne doit pas
    # produire un tableau tassé en haut suivi d'un grand blanc. Au-delà du
    # plafond, le tableau paraîtrait distendu, et c'est alors la case de
    # décision qui prend le reste — c'est le seul endroit fait pour l'écriture.
    nb = max(1, len(d.get("matieres") or []))
    h_ligne = min(H_LIGNE_NOTES_MAX,
                  max(H_LIGNE_NOTES_MIN,
                      (budget_tableau - H_ENTETE_NOTES - H_TOTAL_NOTES) / nb))

    y = _bloc_notes(pdf, d, c, y, h_ligne)
    y = _bloc_distinction(pdf, d, c, y)
    y = _bloc_analyses(pdf, d, c, y)

    hauteur_dispo = y - MARGE - hauteur_pied
    y = _bloc_decision(pdf, d, c, y, max(H_DECISION_MIN, hauteur_dispo))
    _bloc_pied(pdf, d, c, y)


def generer_pdf_zenith(d: dict) -> bytes:
    """Rend la feuille sous forme d'octets PDF."""
    import io
    tampon = io.BytesIO()
    pdf = canvas_mod.Canvas(tampon, pagesize=A4)
    pdf.setTitle(d.get("titre", "Bulletin"))
    dessiner_bulletin_zenith(pdf, d)
    pdf.showPage()
    pdf.save()
    return tampon.getvalue()


# ════════════════════════════════════════════════════════════════════════
# CONTRAT DE DONNÉES
#
# Ce dictionnaire documente chaque clé attendue ET sert de feuille d'essai :
# `python -m app.core.bulletin_zenith` en produit un exemplaire par cycle.
# ════════════════════════════════════════════════════════════════════════

FEUILLE_EXEMPLE = {
    "cycle": "LYCEE",                      # décide de la couleur, tout seul
    "cycle_libelle": "LYCEE",              # ce qui est imprimé après « Cycle : »
    "titre": "BULLETIN DE NOTES (PREMIER SEMESTRE 2025 - 2026)",
    # Chaîne administrative : PROPRE À CHAQUE ÉCOLE (sa région, sa commune,
    # sa circonscription). Saisie par l'école dans ses paramètres, jamais
    # écrite en dur — deux écoles de deux préfectures n'ont pas la même.
    "tutelle": ["MENA-ETFP", "IRE-CONAKRY", "DCE-LAMBANDJI", "DSEE-BANTOUNKA"],
    # Logo téléversé par l'école. Posé aux DEUX emplacements de la feuille.
    # Absent : un dessin de secours, pour que la feuille reste équilibrée.
    "logo_chemin": None,
    "ecole_nom": "NOM DE L'ÉCOLE",
    "ecole_cycles": "Maternelle-Primaire-Collège-Lycée",
    "ecole_tel": "Tél : 600 00 00 00 / 600 00 00 01",
    "ecole_contact": "Email : contact@ecole-exemple.gn / Quartier : Nom du quartier",
    "classe": "Terminale SS B",
    "effectif": 72,
    "matricule": "",
    "eleve": "MARIAMA DIALLO",            # prénom puis nom, en capitales
    # Adresse signée que le QR ouvre (app/core/verification_bulletin.py).
    # Sur l'exemple, le code est volontairement faux : scanner cet aperçu
    # affiche « non authentique », ce qui est exactement le comportement
    # attendu d'un bulletin qui n'en est pas un.
    "url_verification": "https://trxsmartschool.com/verifier-bulletin?b=0&c=XMPL-XMPL-XMPL",
    "matieres": [
        {"numero": 1, "matiere": "Français", "coefficient": 4, "note": 14.75,
         "note_coefficientee": 59.0, "rang": "1e", "appreciation": "TRES BON TRAVAIL",
         "enseignant": "M. KEÏTA"},
        {"numero": 2, "matiere": "Philosophie", "coefficient": 3, "note": 14.75,
         "note_coefficientee": 44.25, "rang": "4e", "appreciation": "TRES BON TRAVAIL",
         "enseignant": "A. BAMBA"},
        {"numero": 3, "matiere": "Anglais", "coefficient": 3, "note": 15.5,
         "note_coefficientee": 46.5, "rang": "13e", "appreciation": "TRES BON TRAVAIL",
         "enseignant": "A.M. SOUMAH"},
        {"numero": 4, "matiere": "Mathématiques", "coefficient": 2, "note": 14.0,
         "note_coefficientee": 28.0, "rang": "2e", "appreciation": "BON TRAVAIL",
         "enseignant": "A. CAMARA"},
        {"numero": 5, "matiere": "Economie", "coefficient": 2, "note": 16.75,
         "note_coefficientee": 33.5, "rang": "7e", "appreciation": "EXCELLENT TRAVAIL",
         "enseignant": "D. CAMARA"},
        {"numero": 6, "matiere": "Histoire", "coefficient": 2, "note": 14.5,
         "note_coefficientee": 29.0, "rang": "1e", "appreciation": "BON TRAVAIL",
         "enseignant": "B. BANGOURA"},
        {"numero": 7, "matiere": "Géographie", "coefficient": 2, "note": 12.75,
         "note_coefficientee": 25.5, "rang": "12e", "appreciation": "ASSEZ BON TRAVAIL",
         "enseignant": "M.M. DIALLO"},
        {"numero": 8, "matiere": "EPS", "coefficient": 1, "note": 16.0,
         "note_coefficientee": 16.0, "rang": "1e", "appreciation": "EXCELLENT TRAVAIL",
         "enseignant": "M. KEBE"},
        {"numero": 9, "matiere": "Conduite", "coefficient": 1, "note": 15.0,
         "note_coefficientee": 15.0, "rang": "17e", "appreciation": "BONNE CONDUITE",
         "enseignant": "L. SANOH"},
    ],
    "total_coefficients": 20,
    "total_notes": 134.0,
    "total_notes_coefficientees": 296.75,
    "distinction": "Tableau d'honneur + Encouragements",
    "absences": {"total": "", "justifiees": "", "non_justifiees": ""},
    "libelle_moyennes": "MOYENNES / 20",
    "libelle_rang": "RANG / 72",
    "periodes": [
        {"libelle": "Moy. Semestre 1", "plus_elevee": 14.84, "moyenne": 14.84,
         "plus_faible": 3.45, "rang": "1ère"},
        {"libelle": "Moy. Semestre 2"},
        {"libelle": "Moy. Annuelle"},
    ],
    "appreciation_conseil": "",
    "decision": "",
    "fonction_chef": "Le Proviseur",
    "nom_chef": "Nom du chef d'établissement",
    "devise": "ENSEMBLE, NOUS POUVONS ATTEINDRE LE ZENITH !",
}

# Le titre du chef d'établissement n'est pas le même d'un cycle à l'autre.
FONCTION_PAR_CYCLE = {
    "MATERNELLE": "La Directrice",
    "PRIMAIRE": "Le Directeur",
    "COLLEGE": "Le Principal",
    "LYCEE": "Le Proviseur",
}


def fonction_du_cycle(cycle: Optional[str], defaut: str = "Le Directeur") -> str:
    """Le titre du chef d'établissement pour ce cycle.

    Même normalisation que `couleurs_du_cycle`, et pour la même raison. Une
    école qui nomme son cycle « Collège » — l'orthographe normale — ne
    correspondait à aucune clé : la feuille signait « Le Directeur » là où
    elle devait signer « Le Principal ». Un titre faux au bas d'un document
    officiel ne passe pas inaperçu auprès d'une direction.
    """
    brut = (cycle or "").strip().upper()
    brut = brut.replace("É", "E").replace("È", "E").replace("Ê", "E")
    for cle in ("MATERNELLE", "PRIMAIRE", "COLLEGE", "LYCEE"):
        if brut.startswith(cle[:3]):
            return FONCTION_PAR_CYCLE[cle]
    return defaut


if __name__ == "__main__":
    import copy
    import os

    # Racine du dépôt : c'est là que le fondateur dépose et relit ses
    # modèles. Les aperçus ne sont pas versionnés (voir .gitignore).
    dossier = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    dossier = os.environ.get("DOSSIER_APERCUS", dossier)
    os.makedirs(dossier, exist_ok=True)
    # Une feuille par CYCLE : ce qui change encore avec lui, c'est l'échelle
    # de notation (sur 10 au primaire) et le titre du signataire.
    for cycle in ("MATERNELLE", "PRIMAIRE", "COLLEGE", "LYCEE"):
        feuille = copy.deepcopy(FEUILLE_EXEMPLE)
        feuille["cycle"] = cycle
        feuille["cycle_libelle"] = cycle
        feuille["fonction_chef"] = FONCTION_PAR_CYCLE[cycle]
        chemin = os.path.join(dossier, f"bulletin-zenith-{cycle.lower()}.pdf")
        with open(chemin, "wb") as f:
            f.write(generer_pdf_zenith(feuille))
        print(f"[OK] {chemin}")

    # Une feuille par DISTINCTION : c'est elle qui donne maintenant la couleur.
    # Quatre aperçus pour juger les quatre teintes côte à côte, le gris des
    # élèves sans mention compris — c'est la feuille la plus imprimée, et
    # celle qu'on oublie de regarder.
    distinctions = [
        ("felicitations",  "Tableau d'honneur + Félicitations"),
        ("encouragements", "Tableau d'honneur + Encouragements"),
        ("tableau",        "Tableau d'honneur"),
        ("refuse",         "Tableau d'honneur refusé pour mauvaise conduite"),
        ("sans-mention",   ""),
    ]
    for suffixe, texte in distinctions:
        feuille = copy.deepcopy(FEUILLE_EXEMPLE)
        feuille["distinction"] = texte
        chemin = os.path.join(dossier, f"bulletin-zenith-distinction-{suffixe}.pdf")
        with open(chemin, "wb") as f:
            f.write(generer_pdf_zenith(feuille))
        print(f"[OK] {chemin}")
