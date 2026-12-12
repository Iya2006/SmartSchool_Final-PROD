"""
SMARTSCHOOL — Authenticité d'un bulletin.

POURQUOI
--------
Un bulletin sort de l'école et circule : on le présente à un autre
établissement qui inscrit l'élève, à un jury de bourse, à un employeur. Un
papier se refait sous Word en dix minutes — une moyenne retouchée, un rang
amélioré, un redoublement effacé. Le QR imprimé sur la feuille permet à
celui qui la reçoit de vérifier, sans compte et en quelques secondes, que ce
qu'il lit est bien ce que l'école a émis.

COMMENT
-------
Même mécanique que les reçus de paiement (`app/core/recu_paiement.py`), et
volontairement la même : un seul mécanisme d'authenticité à comprendre,
à auditer et à faire évoluer dans toute l'application.

Un code court est calculé par HMAC-SHA256 à partir d'une clé que seul le
serveur détient, sur un message qui reprend les informations qui comptent :
le bulletin, l'inscription, la période, la moyenne et le rang. Changer l'un
d'eux sur le papier rend le code invalide. Sans la clé, on ne peut pas
fabriquer un code valide pour une moyenne inventée : c'est ce qui rend le
bulletin infalsifiable, et non le QR lui-même, qui n'est qu'une façon
commode de transporter le code.

CE QUE LE CODE NE FAIT PAS
--------------------------
Il n'empêche pas de photocopier un vrai bulletin — rien ne le peut. Il
garantit que le contenu affiché n'a pas été modifié, ce qui est la fraude
réelle : on ne photocopie pas un bulletin pour le laisser tel quel.

POSTES HORS-LIGNE
-----------------
Un bulletin émis par un poste est signé avec la clé de ce poste, dérivée de
celle du cloud. Le cloud sait donc vérifier le bulletin de n'importe quel
poste sans stocker sa clé, et un poste volé ne peut signer que dans sa
propre plage d'identifiants.
"""
import base64
import hashlib
import hmac
from typing import Optional


def _cle_du_bulletin(bulletin) -> Optional[bytes]:
    """Clé qui signe ce bulletin : celle du cloud, ou celle du poste émetteur.

    Rend None sur un poste qui ne détient pas la clé de l'appareil émetteur
    (bulletin venu du cloud ou d'un autre poste) : on relit alors le code
    figé à l'émission plutôt que d'en recalculer un faux.
    """
    from sqlalchemy.orm import object_session

    from app.core.database import engine
    from app.core.recu_paiement import _cle_secrete, cle_signature_appareil
    from app.sync.identifiants import appareil_de, poste_de

    session = object_session(bulletin)
    poste = poste_de(session.get_bind() if session is not None else engine)
    numero = appareil_de(bulletin.bulletin_id)

    if poste is None:  # on est sur le cloud
        return _cle_secrete() if numero == 0 else cle_signature_appareil(numero).encode("utf-8")
    if numero == poste.numero:
        return poste.cle_signature.encode("utf-8")
    return None


def _code(cle: bytes, bulletin_id, inscription_id, trimestre_id,
          moyenne, rang, type_bulletin) -> str:
    """Le code lui-même : douze caractères, en trois groupes lisibles au
    téléphone. Base32 et non base64 : pas de confusion entre O et 0, ni
    entre I et l, pour quelqu'un qui le recopie à la main."""
    moy = f"{float(moyenne):.2f}" if moyenne not in (None, "") else ""
    message = (f"bulletin|{bulletin_id}|{inscription_id}|{trimestre_id or ''}"
               f"|{type_bulletin or ''}|{moy}|{rang if rang not in (None, '') else ''}")
    empreinte = hmac.new(cle, message.encode("utf-8"), hashlib.sha256).digest()
    brut = base64.b32encode(empreinte).decode("ascii")[:12]
    return f"{brut[0:4]}-{brut[4:8]}-{brut[8:12]}"


def code_verification(bulletin) -> str:
    """Code court, stable et infalsifiable sans la clé de l'appareil émetteur.

    Il couvre la moyenne générale et le rang : ce sont précisément les deux
    chiffres qu'on retoucherait sur un bulletin. Les modifier sur le papier
    rend la vérification négative.
    """
    cle = _cle_du_bulletin(bulletin)
    if cle is None:
        return getattr(bulletin, "code_verification", None) or ""
    return _code(cle, bulletin.bulletin_id, bulletin.inscription_id,
                 bulletin.trimestre_id, bulletin.moyenne_generale,
                 bulletin.rang, bulletin.type_bulletin)


def code_est_valide(bulletin, propose: str) -> bool:
    """Ne lève jamais, et compare en temps constant.

    `hmac.compare_digest` refuse une chaîne non ASCII : un code tapé avec un
    caractère accentué ferait sinon tomber la page publique en erreur 500
    au lieu de répondre « non authentique ». Le temps constant évite qu'on
    devine un code caractère par caractère en chronométrant les réponses.
    """
    propre = (propose or "").strip().upper()
    if not propre or not propre.isascii():
        return False
    attendu = code_verification(bulletin)
    if not attendu:
        return False
    return hmac.compare_digest(attendu, propre)


def url_verification(base: str, bulletin_id: int, code: str) -> str:
    """Adresse que le QR ouvre.

    L'identifiant seul ne donne rien : c'est le code qui désigne le bulletin
    ET prouve son authenticité. Deviner des identifiants ne permet donc pas
    de parcourir les résultats des élèves d'une école.
    """
    base = (base or "").rstrip("/")
    return f"{base}/verifier-bulletin?b={bulletin_id}&c={code}"
