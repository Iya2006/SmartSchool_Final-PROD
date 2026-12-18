import os
import unicodedata
from functools import lru_cache

from dotenv import load_dotenv
load_dotenv()
from sqlalchemy import create_engine, event
from sqlalchemy.dialects.sqlite.base import SQLiteCompiler
from sqlalchemy.orm import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy.sql import operators, sqltypes
from sqlalchemy.sql.compiler import OPERATORS
from sqlalchemy.sql.elements import UnaryExpression

# Configure la base de données PostgreSQL
# À partir du docker-compose : postgres / admin / admin / mydb / 15433 (port hôte)
# Port 15433 (au lieu de 5433) : Windows/Hyper-V réserve dynamiquement des
# plages de ports (netsh int ipv4 show excludedportrange) qui incluaient 5433,
# rendant le bind Docker impossible ("access forbidden by its permissions").
SQLALCHEMY_DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+pg8000://admin:admin@localhost:15433/mydb"
)

# pool_pre_ping : vérifie qu'une connexion du pool est toujours vivante avant
# de l'utiliser — nécessaire avec un Postgres managé distant (Supabase) qui
# peut fermer une connexion inactive côté serveur ; sans ça, la première
# requête après une période d'inactivité échoue avec "server closed the
# connection unexpectedly" au lieu d'ouvrir silencieusement une nouvelle
# connexion. pool_recycle=300 referme proactivement toute connexion de plus
# de 5 min (marge sous les délais habituels des poolers managés).
#
# pool_size/max_overflow sont spécifiques à QueuePool (Postgres) — SQLite
# (utilisé par les tests, voir tests/conftest.py) utilise SingletonThreadPool
# par défaut, qui ne les accepte pas (TypeError à l'import de ce module,
# donc à la collecte de TOUS les tests — vérifié réellement). D'où le
# dialecte testé explicitement plutôt que de les passer inconditionnellement.
#
# COMBIEN DE PERSONNES EN MÊME TEMPS ?
# ------------------------------------
# Le pool valait 5 + 5, soit DIX connexions par processus. Or FastAPI exécute
# les routes synchrones (toutes les nôtres) dans un pool de fils d'exécution
# qui en accepte QUARANTE simultanément. Trente requêtes se battaient donc pour
# dix connexions ; passé `pool_timeout` (30 s par défaut), elles ne
# s'affichaient pas lentement — elles tombaient en erreur 500.
#
# Le mur n'était donc pas à un million d'élèves : il était à une dizaine de
# personnes qui cliquent en même temps sur un même processus. Une rentrée dans
# une seule école suffisait à l'atteindre.
#
# LA RÈGLE À NE JAMAIS PERDRE DE VUE
#     nombre de processus × (pool_size + max_overflow) ≤ max_connections
#
# PostgreSQL accepte 100 connexions par défaut et en réserve 3 pour
# l'administration. Avec les 4 processus lancés par Dockerfile.prod :
#
#     4 × (15 + 5) = 80 connexions
#     + le worker de tâches, les migrations, une session psql d'urgence
#     ────────────────────────────────────────────────────────────────
#     ≈ 90, sous la limite de 97 réellement disponibles.
#
# Ces valeurs se règlent par variables d'environnement : un hébergement qui
# autorise davantage de connexions n'a qu'à les relever. Mais l'inégalité
# ci-dessus doit être revérifiée à chaque fois — la dépasser ne dégrade pas
# les performances, elle fait échouer l'ouverture de connexion, donc la
# requête.
#
# `main.py` aligne le pool de fils d'exécution sur cette capacité au démarrage :
# une requête attend alors son tour DANS l'application, sans détenir de
# connexion, plutôt que d'expirer sur le pool de la base.
#
# Au-delà, ça ne se règle plus ici : il faudra un répartiteur de connexions
# (PgBouncer) et des serveurs de lecture séparés. C'est de l'hébergement, et ça
# ne se décide qu'une fois que le code a cessé de gaspiller ce qu'il a.
def _entier_env(nom: str, defaut: int) -> int:
    try:
        valeur = int(os.getenv(nom, defaut))
    except (TypeError, ValueError):
        return defaut
    return valeur if valeur > 0 else defaut


DB_POOL_SIZE = _entier_env("DB_POOL_SIZE", 15)
DB_MAX_OVERFLOW = _entier_env("DB_MAX_OVERFLOW", 5)
# Capacité totale d'un processus : ce que `main.py` recopie sur le pool de fils.
DB_CAPACITE = DB_POOL_SIZE + DB_MAX_OVERFLOW

# pool_size/max_overflow sont spécifiques à QueuePool (Postgres) — SQLite
# (utilisé par les tests, voir tests/conftest.py) utilise SingletonThreadPool
# par défaut, qui ne les accepte pas (TypeError à l'import de ce module, donc à
# la collecte de TOUS les tests — vérifié réellement). D'où le dialecte testé
# explicitement plutôt que de les passer inconditionnellement.
_pool_kwargs = {"pool_pre_ping": True, "pool_recycle": 300}
if not SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
    _pool_kwargs["pool_size"] = DB_POOL_SIZE
    _pool_kwargs["max_overflow"] = DB_MAX_OVERFLOW
    # Attendre trente secondes une connexion, c'est faire patienter quelqu'un
    # devant un écran figé pour lui servir une erreur au bout du compte. Dix
    # secondes suffisent : au-delà, la charge dépasse la capacité et il vaut
    # mieux le dire tout de suite que de laisser la file s'allonger.
    _pool_kwargs["pool_timeout"] = _entier_env("DB_POOL_TIMEOUT", 10)

EST_SQLITE = SQLALCHEMY_DATABASE_URL.startswith("sqlite")
if EST_SQLITE:
    # Poste local (offline-first) et tests. Les routes s'exécutent dans un pool
    # de fils : la connexion doit pouvoir changer de fil, et une écriture
    # attend son tour (30 s) au lieu d'échouer en « database is locked ».
    _pool_kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}


# ── Base chiffrée d'un poste installé ──────────────────────────────────────
# Un ordinateur volé ne doit pas livrer l'école. Sur un poste, l'application
# installée fournit une clé de 256 bits (SMARTSCHOOL_CLE_BASE, protégée par le
# compte Windows, voir desktop/main.js) : la base est chiffrée par SQLCipher,
# illisible sans elle. Sans clé (tests, développement), rien ne change.

def _chemin_sqlite(url: str) -> str:
    return url.split(":///", 1)[1] if ":///" in url else url


def connexion_chiffree(chemin: str, cle_hex: str):
    """Ouvre la base chiffrée. La clé brute (64 caractères hexadécimaux) est
    passée telle quelle : pas de dérivation à chaque ouverture."""
    import sqlcipher3.dbapi2 as sqlcipher

    connexion = sqlcipher.connect(chemin, check_same_thread=False, timeout=30)
    connexion.execute(f"PRAGMA key = \"x'{cle_hex}'\"")
    return connexion


def moteur_chiffre(chemin: str, cle_hex: str, **options):
    """Moteur SQLAlchemy sur une base SQLCipher. Le module de SQLCipher est
    déclaré comme pilote : sans cela, ses erreurs (doublon, clé étrangère) ne
    seraient pas reconnues comme telles par SQLAlchemy.

    Le pool est imposé (QueuePool, comme pour un fichier SQLite ordinaire) :
    avec l'adresse « sqlite:// », SQLAlchemy croirait à une base en mémoire et
    prendrait un SingletonThreadPool, qui ne garde que cinq fils et ferme la
    connexion des autres pendant qu'ils s'en servent. Le moteur en sert
    quarante à la fois : le poste s'arrêtait net, sans aucune trace, au premier
    afflux de requêtes (constaté sur l'application installée)."""
    import sqlcipher3.dbapi2 as sqlcipher
    from sqlalchemy.pool import QueuePool

    options.setdefault("poolclass", QueuePool)
    options.setdefault("pool_size", DB_POOL_SIZE)
    options.setdefault("max_overflow", DB_MAX_OVERFLOW)
    return create_engine("sqlite://", creator=lambda: connexion_chiffree(chemin, cle_hex),
                         module=sqlcipher, **options)


def chiffrer_base_en_clair(chemin: str, cle_hex: str) -> bool:
    """Convertit, une seule fois, une base de poste encore en clair (installée
    avant le chiffrement). Rend True si une conversion a eu lieu. Le fichier
    n'est remplacé qu'une fois la copie chiffrée complète."""
    import sqlcipher3.dbapi2 as sqlcipher

    if not os.path.exists(chemin):
        return False
    with open(chemin, "rb") as f:
        if f.read(16) != b"SQLite format 3\x00":
            return False  # déjà chiffrée (ou vide)
    provisoire = chemin + ".chiffrement"
    if os.path.exists(provisoire):
        os.remove(provisoire)
    en_clair = sqlcipher.connect(chemin)
    try:
        en_clair.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        chemin_sql = provisoire.replace("'", "''")
        en_clair.execute(f"ATTACH DATABASE '{chemin_sql}' AS chiffree KEY \"x'{cle_hex}'\"")
        en_clair.execute("SELECT sqlcipher_export('chiffree')")
        en_clair.execute("DETACH DATABASE chiffree")
    finally:
        en_clair.close()
    for suffixe in ("-wal", "-shm"):
        if os.path.exists(chemin + suffixe):
            os.remove(chemin + suffixe)
    os.replace(provisoire, chemin)
    return True


CLE_BASE = (os.getenv("SMARTSCHOOL_CLE_BASE") or "").strip()
if EST_SQLITE and CLE_BASE:
    _chemin_base = _chemin_sqlite(SQLALCHEMY_DATABASE_URL)
    chiffrer_base_en_clair(_chemin_base, CLE_BASE)
    _pool_kwargs.pop("connect_args", None)
    engine = moteur_chiffre(_chemin_base, CLE_BASE, **_pool_kwargs)
else:
    engine = create_engine(SQLALCHEMY_DATABASE_URL, **_pool_kwargs)


def _minuscules(texte):
    return texte.lower() if isinstance(texte, str) else texte


def _majuscules(texte):
    return texte.upper() if isinstance(texte, str) else texte


def _traduire(texte, de, vers):
    """`translate()` de PostgreSQL, que SQLite ne connaît pas.

    Remplace caractère par caractère : `translate('Traoré', 'é', 'e')` rend
    « Traore ». Mêmes règles que PostgreSQL — un caractère de `de` sans
    correspondant dans `vers` est SUPPRIMÉ, pas conservé.

    POURQUOI CETTE FONCTION EXISTE
    ------------------------------
    La recherche sans accent (app/core/recherche.py) empilait 27 `replace()`
    imbriqués par colonne, sur cinq colonnes : 135 appels dans une seule
    clause WHERE. SQLite refusait carrément la requête (« parser stack
    overflow ») et PostgreSQL l'exécutait en évaluant 135 opérations de
    chaîne sur chaque ligne du join. Un seul `translate()` fait le même
    travail des deux côtés.
    """
    if not isinstance(texte, str):
        return texte
    de = de or ""
    vers = vers or ""
    table = {ord(c): (vers[i] if i < len(vers) else None) for i, c in enumerate(de)}
    return texte.translate(table)


def enregistrer_fonctions_portables(connexion_dbapi) -> None:
    """Pose sur une connexion SQLite les fonctions que PostgreSQL offre déjà.

    Appelée pour un poste hors-ligne ET pour la base des tests : sans elle, la
    base de test ne se comporte pas comme la production, et un défaut ne se
    découvre qu'une fois en ligne.
    """
    # Comme PostgreSQL : lower() et upper() traitent toutes les lettres. Celles
    # de SQLite ne connaissent que l'ASCII — lower('TRAORÉ') y vaut 'traorÉ' —
    # et la recherche sans accents ratait, sur un poste seulement, les noms
    # saisis en majuscules accentuées.
    connexion_dbapi.create_function("lower", 1, _minuscules, deterministic=True)
    connexion_dbapi.create_function("upper", 1, _majuscules, deterministic=True)
    connexion_dbapi.create_function("translate", 3, _traduire, deterministic=True)


# ── L'ordre alphabétique d'un poste, identique à celui du cloud ────────────
# PostgreSQL (en ligne, collation en_US.UTF-8) trie selon la langue :
# « Éducation physique » avec les E, « Aïcha » avant « Aissata ». SQLite (poste)
# trie octet par octet : « Éducation physique » après « Zoologie ». Une même
# liste ne sortait donc pas dans le même ordre sur le poste et en ligne.
#
# Sur un poste, chaque tri sur une colonne de texte passe par la collation
# ci-dessous (CompilateurPoste). Sa clé imite la collation du cloud : d'abord
# les lettres et chiffres sans accent ni casse (espaces et ponctuation
# ignorés), puis les accents, puis la casse (minuscule d'abord), enfin les
# octets — l'ordre est total : deux textes ne sont égaux que s'ils sont
# identiques. Vérifié contre PostgreSQL sur toutes les valeurs triées de l'école
# de test (noms, prénoms, libellés, codes, clés de paramètres) : même ordre.
COLLATION_ALPHABETIQUE = "alphabetique"
_LIGATURES = str.maketrans({"œ": "oe", "Œ": "OE", "æ": "ae", "Æ": "AE"})


@lru_cache(maxsize=200_000)
def cle_alphabetique(texte: str) -> tuple:
    texte = texte.translate(_LIGATURES)
    signes = [c for c in texte if c.isalnum()]
    lettres = "".join(
        c for c in unicodedata.normalize("NFD", "".join(signes)) if not unicodedata.combining(c)
    ).casefold()
    accents = tuple(unicodedata.normalize("NFD", c)[1:] for c in signes)
    casse = tuple(0 if c.islower() else 1 for c in signes)
    return (lettres, accents, casse, texte)


def _comparer_alphabetiquement(a: str, b: str) -> int:
    if a == b:
        return 0
    return -1 if cle_alphabetique(a) < cle_alphabetique(b) else 1


_MODIFICATEURS_DE_TRI = frozenset({operators.asc_op, operators.desc_op,
                                   operators.nulls_first_op, operators.nulls_last_op})


def _trier_alphabetiquement(clause):
    """`clause` triée selon la collation alphabétique si c'est un texte."""
    if isinstance(clause, UnaryExpression) and clause.modifier in _MODIFICATEURS_DE_TRI:
        return UnaryExpression(_trier_alphabetiquement(clause.element), modifier=clause.modifier,
                               wraps_column_expression=False)
    if isinstance(getattr(clause, "type", None), sqltypes.String):
        return clause.collate(COLLATION_ALPHABETIQUE)
    return clause


class CompilateurPoste(SQLiteCompiler):
    """SQLite, avec les tris de texte dans l'ordre alphabétique du cloud. Seul
    l'ORDER BY change : ni les tables, ni les index, ni les comparaisons."""

    def order_by_clause(self, select, **kw):
        tri = self._generate_delimited_list(
            [_trier_alphabetiquement(c) for c in select._order_by_clauses], OPERATORS[operators.comma_op], **kw
        )
        return " ORDER BY " + tri if tri else ""


def mettre_a_jour_les_statistiques(moteur) -> None:
    """Statistiques de SQLite sur la base du poste (ANALYZE).

    PostgreSQL entretient les siennes tout seul ; SQLite n'en a aucune tant
    qu'on ne les lui demande pas, et choisit alors mal ses index. La liste des
    élèves parcourait, pour CHAQUE élève, toutes les inscriptions de l'année :
    1,8 s sur un poste contre 0,3 s en ligne ; 4 ms une fois les statistiques
    calculées. À faire quand les données changent beaucoup — fin d'installation
    — puis à chaque démarrage. `analysis_limit` borne le coût sur une grosse
    base : les statistiques sont estimées sur un échantillon."""
    with moteur.connect() as cx:
        cx.exec_driver_sql("PRAGMA analysis_limit=1000")
        cx.exec_driver_sql("ANALYZE")
        cx.commit()


def regler_sqlite(moteur) -> None:
    """Réglages d'un moteur SQLite de poste : ceux de chaque connexion
    (_reglages_sqlite) et l'ordre alphabétique de ses tris."""
    event.listen(moteur, "connect", _reglages_sqlite)
    moteur.dialect.statement_compiler = CompilateurPoste


def _reglages_sqlite(connexion_dbapi, _enregistrement):
    """Réglages de chaque connexion SQLite, en clair ou chiffrée."""
    enregistrer_fonctions_portables(connexion_dbapi)
    connexion_dbapi.create_collation(COLLATION_ALPHABETIQUE, _comparer_alphabetiquement)
    curseur = connexion_dbapi.cursor()
    # LIKE distingue majuscules et minuscules, comme sous PostgreSQL (ILIKE,
    # traduit en lower(...) LIKE lower(...), reste insensible à la casse).
    curseur.execute("PRAGMA case_sensitive_like=ON")
    # WAL : on peut lire pendant qu'une écriture est en cours.
    curseur.execute("PRAGMA journal_mode=WAL")
    curseur.execute("PRAGMA synchronous=NORMAL")
    # SQLite n'applique pas les clés étrangères par défaut, PostgreSQL si :
    # sans ce réglage, le poste accepterait hors-ligne une donnée que le
    # cloud refuserait ensuite à la synchronisation.
    curseur.execute("PRAGMA foreign_keys=ON")
    curseur.close()


if EST_SQLITE:
    regler_sqlite(engine)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Même principe pour la longueur des textes : SQLite l'ignore, PostgreSQL la
# refuse. Un texte trop long saisi sur un poste bloquait ensuite tout son envoi
# au cloud (app/core/valeurs_refusees.py). Vérifié avant chaque écriture de
# l'ORM sur une base SQLite ; sans effet sur PostgreSQL, qui l'applique déjà.
from sqlalchemy.orm import Session as _Session  # noqa: E402
from app.core.valeurs_refusees import verifier_longueurs  # noqa: E402

if not event.contains(_Session, "before_flush", verifier_longueurs):
    event.listen(_Session, "before_flush", verifier_longueurs)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
