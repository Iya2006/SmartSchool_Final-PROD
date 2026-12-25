"""
SMARTSCHOOL — Le satisfecit, récompense du Tableau d'honneur.

CE QUE C'EST
------------
Une feuille remise à l'élève qui a obtenu le Tableau d'honneur sur la
période. Elle se garde, se montre à la maison, s'affiche au mur. Ce n'est
pas un bulletin : pas de notes matière par matière — un nom, une
distinction, une date.

POURQUOI UN VRAI CERTIFICAT, ET PAS UN CADRE SOBRE
---------------------------------------------------
Un satisfecit qui ressemble à une note de service ne se garde pas. Celui-ci
reprend les codes du diplôme — vagues de couleur, médaille, nom en grand,
double signature — parce que c'est ce qui lui donne sa valeur aux yeux de
l'enfant et de sa famille. La mise en page suit le modèle de certificat
validé par l'école.

LA MÊME COULEUR QUE LE BULLETIN ZÉNITH
--------------------------------------
Décision de l'école : le satisfecit porte exactement la teinte du bulletin
qu'il accompagne, c'est-à-dire celle de la DISTINCTION obtenue (or pour les
Félicitations, vert pour les Encouragements, bleu pour le Tableau d'honneur
seul). Remis ensemble, les deux documents se reconnaissent comme une paire.
La même fonction (`couleurs_de_la_distinction`) colore les deux : ils ne
peuvent pas diverger. Les filets dorés du diplôme, eux, ne bougent pas.

L'ÉLIGIBILITÉ NE SE DÉCIDE PAS ICI
-----------------------------------
Ce module dessine. C'est `satisfecit_donnees.py` qui juge qui y a droit, et
l'API qui refuse — côté serveur, jamais par un bouton masqué.
"""
import math
from typing import Optional

from reportlab.lib.colors import Color, HexColor, black, white
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas as canvas_mod

from app.core.bulletin_zenith import (
    COULEURS_DISTINCTION,
    _image_logo,
    _tronquer,
    couleurs_de_la_distinction,
)

LARGEUR, HAUTEUR = landscape(A4)

# ── Polices ────────────────────────────────────────────────────────────
# ReportLab n'embarque aucune anglaise. Times en italique gras est la plus
# proche d'une écriture de diplôme parmi les polices toujours disponibles :
# mieux vaut un serif élégant partout qu'une anglaise qui manquerait sur le
# serveur et ferait sortir le nom de l'élève en caractères de secours.
TITRE = "Times-Bold"
NOM_ELEVE = "Times-BoldItalic"
CORPS = "Helvetica"
CORPS_GRAS = "Helvetica-Bold"
CORPS_ITAL = "Helvetica-Oblique"

# ── Or ─────────────────────────────────────────────────────────────────
OR = HexColor("#C8942A")
OR_CLAIR = HexColor("#E8C068")
OR_SOMBRE = HexColor("#8A6118")
TRAME = HexColor("#F0F2F5")       # le guillochage du fond
GRIS_TEXTE = HexColor("#3C4654")


def _centre(pdf, texte: str, x: float, largeur: float, y: float,
            police: str, taille: float, couleur=black) -> None:
    pdf.setFont(police, taille)
    pdf.setFillColor(couleur)
    pdf.drawCentredString(x + largeur / 2, y,
                          _tronquer(pdf, texte or "", police, taille, largeur - 6))


def _taille_qui_tient(texte: str, police: str, taille: float, largeur: float,
                      minimum: float = 4.6) -> float:
    """La plus grande taille, jusqu'à `taille`, qui tienne dans `largeur`.

    Réduire plutôt que tronquer : sur une médaille, « TABLEAU D'HONN… »
    serait pire qu'un mot un peu plus petit.
    """
    from reportlab.pdfbase.pdfmetrics import stringWidth

    while taille > minimum and stringWidth(texte, police, taille) > largeur:
        taille -= 0.2
    return round(taille, 2)


def _corde_du_disque(rayon: float, decalage_y: float, taille_police: float) -> float:
    """Largeur réellement disponible dans un disque, à la hauteur d'un texte.

    Un disque se rétrécit dès qu'on s'écarte de son centre. Mesurer la
    largeur au centre, comme je l'avais d'abord fait, donne trop de place à
    une ligne placée plus haut — et le mot déborde sur le métal. On mesure
    donc au bord le plus défavorable de la ligne : le haut des majuscules
    pour une ligne au-dessus du centre, le bas sinon.
    """
    hauteur_majuscule = taille_police * 0.72
    extreme = (decalage_y + hauteur_majuscule) if decalage_y >= 0 else decalage_y
    if abs(extreme) >= rayon:
        return 0.0
    return 2.0 * math.sqrt(rayon * rayon - extreme * extreme)


def _espace(pdf, texte: str, x: float, y: float, police: str, taille: float,
            couleur, espacement: float, ancrage: str = "gauche") -> None:
    """Texte avec de l'interlettrage — le détail qui fait le diplôme.

    L'espacement se règle sur l'objet texte et non sur le canevas : celui-ci
    n'a pas de `setCharSpace`, et l'oubli fait tomber la génération. Pour
    aligner à droite, on calcule la largeur à la main, puisque l'objet texte
    ne sait pas le faire.
    """
    from reportlab.pdfbase.pdfmetrics import stringWidth

    texte = texte or ""
    if ancrage == "droite":
        x -= stringWidth(texte, police, taille) + espacement * max(0, len(texte) - 1)
    objet = pdf.beginText(x, y)
    objet.setFont(police, taille)
    objet.setFillColor(couleur)
    objet.setCharSpace(espacement)
    objet.textOut(texte)
    pdf.drawText(objet)


def _fond_guilloche(pdf) -> None:
    """Le fond moiré d'un diplôme : des ondes très pâles, à peine visibles.

    Elles ne sont pas décoratives seulement — un fond uni se photocopie
    sans qu'on voie la différence, une trame fine beaucoup moins bien.
    """
    pdf.saveState()
    pdf.setStrokeColor(TRAME)
    pdf.setLineWidth(0.5)
    for i in range(34):
        y = 70 + i * 14
        chemin = pdf.beginPath()
        chemin.moveTo(60, y)
        for x in range(60, int(LARGEUR) - 40, 40):
            chemin.curveTo(x + 10, y + 6, x + 30, y - 6, x + 40, y)
        pdf.drawPath(chemin, stroke=1, fill=0)
    pdf.restoreState()


def _vague_cycle(pdf, c: dict) -> None:
    """La grande vague de couleur, en haut à gauche."""
    h = HAUTEUR
    chemin = pdf.beginPath()
    chemin.moveTo(22, h - 22)
    chemin.lineTo(640, h - 22)
    chemin.curveTo(570, h - 100, 430, h - 88, 345, h - 138)
    chemin.curveTo(250, h - 193, 165, h - 222, 22, h - 210)
    chemin.close()
    pdf.setFillColor(c["fonce"])
    pdf.drawPath(chemin, stroke=0, fill=1)

    # Un reflet plus clair, qui évite l'aplat mort.
    reflet = pdf.beginPath()
    reflet.moveTo(360, h - 22)
    reflet.lineTo(640, h - 22)
    reflet.curveTo(575, h - 95, 450, h - 86, 368, h - 132)
    reflet.curveTo(420, h - 90, 400, h - 50, 360, h - 22)
    reflet.close()
    pdf.setFillColor(Color(1, 1, 1, alpha=0.10))
    pdf.drawPath(reflet, stroke=0, fill=1)


def _vague_or(pdf) -> None:
    """Le ruban doré qui balaie le haut à droite, par-dessus la couleur."""
    h = HAUTEUR
    for largeur_trait, couleur, decalage in ((11, OR, 0), (4, OR_CLAIR, -14)):
        chemin = pdf.beginPath()
        chemin.moveTo(820, h - 52 + decalage)
        chemin.curveTo(700, h - 108 + decalage, 580, h - 96 + decalage,
                       470, h - 146 + decalage)
        chemin.curveTo(410, h - 172 + decalage, 370, h - 182 + decalage,
                       330, h - 186 + decalage)
        pdf.setStrokeColor(couleur)
        pdf.setLineWidth(largeur_trait)
        pdf.setLineCap(1)
        pdf.drawPath(chemin, stroke=1, fill=0)


def _bandeau_gauche(pdf, c: dict) -> float:
    """Le bandeau vertical qui porte la médaille. Rend son centre en x."""
    x, largeur = 74.0, 52.0
    bas, haut = 86.0, HAUTEUR - 196.0
    pdf.setFillColor(c["fonce"])
    pdf.rect(x, bas, largeur, haut - bas, stroke=0, fill=1)
    pdf.setStrokeColor(OR)
    pdf.setLineWidth(1.6)
    pdf.line(x - 5, bas, x - 5, haut)
    pdf.line(x + largeur + 5, bas, x + largeur + 5, haut)
    return x + largeur / 2


def _medaille(pdf, c: dict, cx: float, cy: float, rayon: float, annee: str) -> None:
    """La médaille : rubans, couronne dentelée, disque, texte."""
    # Rubans, dessinés avant le disque pour passer dessous.
    pdf.setFillColor(c["fonce"])
    for sens in (-1, 1):
        ruban = pdf.beginPath()
        ruban.moveTo(cx + sens * rayon * 0.42, cy - rayon * 0.55)
        ruban.lineTo(cx + sens * rayon * 0.95, cy - rayon * 2.25)
        ruban.lineTo(cx + sens * rayon * 0.38, cy - rayon * 1.95)
        ruban.lineTo(cx + sens * rayon * 0.05, cy - rayon * 2.35)
        ruban.lineTo(cx - sens * rayon * 0.05, cy - rayon * 1.05)
        ruban.close()
        pdf.drawPath(ruban, stroke=0, fill=1)

    # Couronne dentelée : deux rayons alternés, comme un sceau.
    dents = pdf.beginPath()
    pointes = 28
    for i in range(pointes * 2 + 1):
        angle = math.pi * i / pointes
        r = rayon * (1.0 if i % 2 == 0 else 0.86)
        px, py = cx + r * math.cos(angle * 2), cy + r * math.sin(angle * 2)
        dents.moveTo(cx, cy) if i == 0 else None
        if i == 0:
            dents.moveTo(px, py)
        else:
            dents.lineTo(px, py)
    dents.close()
    pdf.setFillColor(OR)
    pdf.drawPath(dents, stroke=0, fill=1)

    pdf.setFillColor(OR_CLAIR)
    pdf.circle(cx, cy, rayon * 0.82, stroke=0, fill=1)
    pdf.setFillColor(c["fonce"])
    pdf.circle(cx, cy, rayon * 0.71, stroke=0, fill=1)
    pdf.setStrokeColor(OR)
    pdf.setLineWidth(1.1)
    pdf.circle(cx, cy, rayon * 0.63, stroke=1, fill=0)

    # L'ANNÉE SEULE, et rien d'autre.
    #
    # « TABLEAU D'HONNEUR » y figurait d'abord, sur deux lignes. Dix-sept
    # caractères dans un disque de soixante points : même réduits jusqu'à
    # tenir, les mots étouffaient le métal — et la mention est déjà écrite
    # en toutes lettres sous le titre, la répéter n'apprenait rien.
    #
    # Une médaille porte une date, comme sur le modèle d'origine. La taille
    # reste ajustée à la largeur du disque À LA HAUTEUR du texte, et non au
    # diamètre : un cercle se resserre dès qu'on quitte son centre. Ce
    # calcul protège l'année d'une école qui noterait « 2026-2027 ».
    if annee:
        rayon_utile = rayon * 0.63
        place = _corde_du_disque(rayon_utile, 0.0, 15.0) * 0.74
        taille = _taille_qui_tient(annee, CORPS_GRAS, 15.0, place)
        _centre(pdf, annee, cx - rayon, rayon * 2, cy - taille * 0.34,
                CORPS_GRAS, taille, OR_CLAIR)


def _cadre(pdf, c: dict) -> None:
    pdf.setStrokeColor(OR)
    pdf.setLineWidth(2.2)
    pdf.rect(16, 16, LARGEUR - 32, HAUTEUR - 32, stroke=1, fill=0)
    pdf.setStrokeColor(OR_SOMBRE)
    pdf.setLineWidth(0.6)
    pdf.rect(22, 22, LARGEUR - 44, HAUTEUR - 44, stroke=1, fill=0)


def dessiner_satisfecit(pdf, d: dict) -> None:
    """Une feuille complète, à l'italienne."""
    # La teinte du bulletin Zénith, tirée de la même distinction.
    c = couleurs_de_la_distinction(d.get("distinction"))
    h = HAUTEUR
    # Sur la vague or des Félicitations, le titre doré se perdrait : il passe
    # à l'or clair pour rester lisible.
    or_titre = OR_CLAIR if c is COULEURS_DISTINCTION["FELICITATIONS"] else OR

    pdf.setFillColor(white)
    pdf.rect(0, 0, LARGEUR, HAUTEUR, stroke=0, fill=1)
    _fond_guilloche(pdf)
    _cadre(pdf, c)
    _vague_cycle(pdf, c)
    _vague_or(pdf)

    # ── Titre, posé sur la vague ──
    _espace(pdf, "SATISFECIT", 62, h - 92, TITRE, 44, or_titre, 1.5)
    _espace(pdf, "TABLEAU D'HONNEUR", 66, h - 115, CORPS_GRAS, 12.5, white, 2.4)

    # L'école, discrètement, en haut à droite sur la vague.
    pdf.setFont(CORPS_GRAS, 10.5)
    pdf.setFillColor(white)
    pdf.drawRightString(LARGEUR - 56, h - 52, d.get("ecole_nom", ""))
    if d.get("tutelle_ligne"):
        pdf.setFont(CORPS, 7.4)
        pdf.drawRightString(LARGEUR - 56, h - 65, d["tutelle_ligne"])

    # ── Bandeau et médaille ──
    cx = _bandeau_gauche(pdf, c)
    _medaille(pdf, c, cx, h - 300, 48, d.get("annee_courte", ""))
    # Logo de l'école sous la médaille, s'il existe.
    _image_logo(pdf, d.get("logo_chemin"), cx - 21, 108, 42)

    # ── Bloc de droite ──
    gauche, droite = 196.0, LARGEUR - 56.0
    largeur = droite - gauche

    y = h - 212
    _espace(pdf, "LE PRÉSENT SATISFECIT EST DÉCERNÉ", droite, y,
            CORPS, 11.5, GRIS_TEXTE, 1.2, ancrage="droite")
    _espace(pdf, "POUR LES RÉSULTATS OBTENUS À", droite, y - 17,
            CORPS, 11.5, GRIS_TEXTE, 1.2, ancrage="droite")

    # Le nom, la ligne la plus grande de la feuille : c'est lui qu'on
    # cherche des yeux quand le diplôme est affiché au mur.
    _centre(pdf, d.get("eleve", ""), gauche, largeur, y - 68, NOM_ELEVE, 31, c["fonce"])
    pdf.setStrokeColor(HexColor("#1F2733"))
    pdf.setLineWidth(1.1)
    pdf.line(gauche + 10, y - 82, droite, y - 82)

    _centre(pdf, d.get("distinction", "Tableau d'honneur"),
            gauche, largeur, y - 108, CORPS_GRAS, 15, c["fonce"])

    # Classe, période, puis moyenne et rang : deux lignes, pas un pavé.
    ligne_classe = " — ".join(x for x in (d.get("classe"), d.get("periode")) if x)
    if ligne_classe:
        _centre(pdf, ligne_classe, gauche, largeur, y - 128, CORPS, 11, GRIS_TEXTE)

    if d.get("moyenne") is not None:
        moyenne = f"{float(d['moyenne']):.2f}".replace(".", ",")
        echelle = d.get("echelle", 20)
        detail = f"Moyenne générale : {moyenne} / {echelle:g}"
        if d.get("rang") and d.get("effectif"):
            detail += f"   •   Rang : {d['rang']} sur {d['effectif']}"
        _centre(pdf, detail, gauche, largeur, y - 146, CORPS_GRAS, 11, GRIS_TEXTE)

    # ── Signatures ──
    # Deux emplacements, comme sur le modèle. Le cachet se pose à la main
    # après impression : on réserve la place, on ne l'imprime pas.
    bas = 104.0
    for x_debut, x_fin, libelle in (
        (gauche + 10, gauche + 160, "Cachet de l'établissement"),
        (droite - 150, droite, d.get("fonction_chef", "Le Directeur")),
    ):
        pdf.setStrokeColor(HexColor("#5B6572"))
        pdf.setLineWidth(0.9)
        pdf.line(x_debut, bas, x_fin, bas)
        _centre(pdf, libelle, x_debut, x_fin - x_debut, bas - 13, CORPS_ITAL, 9.5, GRIS_TEXTE)

    nom_chef = d.get("nom_chef") or ""
    if nom_chef:
        _centre(pdf, nom_chef, droite - 150, 150, bas + 7, CORPS_GRAS, 10.5, GRIS_TEXTE)

    lieu_date = d.get("lieu_date", "")
    if lieu_date:
        _centre(pdf, lieu_date, gauche + 10, 150, bas + 7, CORPS, 9.5, GRIS_TEXTE)

    # ── Devise ──
    if d.get("devise"):
        _centre(pdf, d["devise"], 60, LARGEUR - 120, 48, CORPS_ITAL, 10, c["fonce"])


def generer_pdf_satisfecits(feuilles: list) -> bytes:
    """Un PDF, une page par satisfecit.

    L'impression groupée d'une classe sort ainsi en un seul document : le
    secrétariat lance une impression, pas trente.
    """
    import io
    tampon = io.BytesIO()
    pdf = canvas_mod.Canvas(tampon, pagesize=landscape(A4))
    pdf.setTitle("Satisfecit")
    for feuille in feuilles:
        dessiner_satisfecit(pdf, feuille)
        pdf.showPage()
    pdf.save()
    return tampon.getvalue()
