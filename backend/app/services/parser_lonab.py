"""
Parseur spécialisé pour les programmes PMU Burkina Faso (LONAB).

Le journal hippique PMU'B contient typiquement :
- L'en-tête (date, hippodrome, réunion)
- Les fiches de courses (distance, conditions, allocation)
- Les fiches partants (numéro, nom, jockey, entraîneur, musique, cote)

Ce module gère le parsing de ces structures spécifiques.
"""
import re
import logging
from typing import Optional
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
# Structures de données
# ──────────────────────────────────────────────

@dataclass
class PartantPMU:
    numero: int
    nom_cheval: str
    jockey: Optional[str] = None
    entraineur: Optional[str] = None
    musique: Optional[str] = None
    cote: Optional[float] = None
    poids: Optional[float] = None
    age: Optional[int] = None
    sexe: Optional[str] = None
    proprietaire: Optional[str] = None


@dataclass
class CoursePMU:
    numero: int
    distance: Optional[int] = None
    conditions: Optional[str] = None
    allocation: Optional[float] = None
    type_piste: Optional[str] = "sable"
    type_pari: Optional[str] = None
    partants: list[PartantPMU] = field(default_factory=list)


def detecter_type_pari_et_nb(
    type_pari: Optional[str] = None,
    conditions: Optional[str] = None,
    arrivee_len: Optional[int] = None,
) -> tuple[str, int]:
    """
    Détermine le type de pari officiel LONAB ('TIERCE', 'QUARTE', 'QUINTE', '4+1')
    et le nombre exact de chevaux à prédire (3, 4 ou 5).
    """
    sources = " ".join(filter(None, [type_pari, conditions])).upper()
    if "TIERCE" in sources or "TIERCÉ" in sources:
        return "TIERCE", 3
    if "QUARTE" in sources or "QUARTÉ" in sources:
        return "QUARTE", 4
    if "QUINTE" in sources or "QUINTÉ" in sources:
        return "QUINTE", 5
    if "4+1" in sources or "RES41" in sources:
        return "4+1", 5

    if arrivee_len == 3:
        return "TIERCE", 3
    if arrivee_len == 4:
        return "QUARTE", 4
    return "4+1", 5


@dataclass
class ProgrammePMU:
    date: Optional[str] = None
    hippodrome: Optional[str] = None
    reunion: Optional[str] = None
    courses: list[CoursePMU] = field(default_factory=list)
    source_fichier: Optional[str] = None
    confiance: float = 0.0


# ──────────────────────────────────────────────
# Patterns de reconnaissance PMU Burkina Faso
# ──────────────────────────────────────────────

# Patterns de date
PATTERNS_DATE = [
    r"(\d{2})[/\-_](\d{2})[/\-_](\d{4})",
    r"(\d{1,2})\s+(janvier|f[eé]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|octobre|novembre|d[eé]cembre)\s+(\d{4})",
    r"(\d{4})[/\-_](\d{2})[/\-_](\d{2})",
]

MOIS_FR = {
    "janvier": "01", "février": "02", "fevrier": "02", "mars": "03", "avril": "04",
    "mai": "05", "juin": "06", "juillet": "07", "août": "08", "aout": "08",
    "septembre": "09", "octobre": "10", "novembre": "11", "décembre": "12", "decembre": "12",
}

# Hippodromes connus au Burkina Faso et hippodromes PMU internationaux
HIPPODROMES_BF = [
    "Ouagadougou", "Bobo-Dioulasso", "Bobo Dioulasso",
    "Koudougou", "Banfora", "Ouahigouya", "Dédougou",
    "Hippodrome de Ouagadougou", "Hippodrome Municipal",
    "Paris-Vincennes", "Vincennes", "Longchamp", "ParisLongchamp",
    "Chantilly", "Saint-Cloud", "Deauville", "Enghien", "Cagnes-sur-Mer",
    "Auteuil", "Compiègne", "Fontainebleau", "Lyon-Parilly", "Lyon-La Soie",
    "Toulouse", "Marseille-Borély", "Bordeaux-Le Bouscat", "Nantes", "Vichy",
    "Cabourg", "Laval", "Mauquenchy", "Craon", "Pau", "Argentan",
]

# Patterns numéro de course
PATTERN_COURSE = re.compile(
    r"(?:COURSE|Prix|PRIX|C\.?)\s*(?:N[°º]?\s*)?(\d+)\b",
    re.IGNORECASE,
)

# Pattern partant : "1 NOM DU CHEVAL"
PATTERN_PARTANT = re.compile(
    r"^\s*(\d{1,2})\s+([A-ZÀÂÉÈÊËÎÏÔÙÛÜ][A-ZÀÂÉÈÊËÎÏÔÙÛÜa-zàâéèêëîïôùûü\s'\-\.]{2,50}?)(?:\s{2,}|$)",
    re.MULTILINE,
)

# Pattern distance : "2100m", "2 100 m", "2.100 mètres", "2 850 METRES"
PATTERN_DISTANCE = re.compile(r"(\d[\d\s\.]{0,5})\s*(?:m(?:[eè]tres?)?)\b", re.IGNORECASE)

# Pattern cote : "4.5", "4/1", "4,5"
PATTERN_COTE = re.compile(r"(?:c[oô]te|cote|sp)?\s*(\d+)[.,/](\d+)", re.IGNORECASE)

# Pattern musique (ex: "1a3h5D0p" ou "3 1 2 0 4" ou "3.D.7.D.3")
PATTERN_MUSIQUE = re.compile(r"[0-9DA][a-zA-Z0-9.\s]{3,24}[a-zA-Z0-9]")

# Pattern allocation (dotation en FCFA ou €)
PATTERN_ALLOCATION = re.compile(
    r"(?:Alloc(?:ation)?|Dotation|Prix|Bourse)[:\s]*(\d[\d\s\.]{2,10})\s*(?:F\.?CFA|€|FCFA|francs?)?",
    re.IGNORECASE,
)


# ──────────────────────────────────────────────
# Fonctions d'extraction
# ──────────────────────────────────────────────

def _extraire_date(texte: str) -> Optional[str]:
    """Extrait et normalise la date au format YYYY-MM-DD."""
    for pattern in PATTERNS_DATE:
        match = re.search(pattern, texte, re.IGNORECASE)
        if not match:
            continue
        g = match.groups()
        try:
            if len(g) == 3:
                # Format JJ/MM/AAAA
                if g[0].isdigit() and g[1].isdigit() and g[2].isdigit():
                    if len(g[0]) == 4:  # AAAA-MM-JJ
                        return f"{g[0]}-{g[1]}-{g[2]}"
                    else:  # JJ/MM/AAAA
                        return f"{g[2]}-{g[1].zfill(2)}-{g[0].zfill(2)}"
                # Format JJ mois AAAA
                elif g[1].lower() in MOIS_FR:
                    mois = MOIS_FR[g[1].lower()]
                    return f"{g[2]}-{mois}-{int(g[0]):02d}"
        except Exception:
            continue
    return None


def _extraire_hippodrome(texte: str) -> Optional[str]:
    """Identifie l'hippodrome dans le texte."""
    for hippodrome in HIPPODROMES_BF:
        if hippodrome.lower() in texte.lower():
            return hippodrome
    # Chercher le mot "hippodrome" suivi d'un nom
    match = re.search(r"hippodrome\s+(?:de\s+)?([A-ZÀÂ][a-zàâéèêëîïôùûü\-]+)", texte, re.IGNORECASE)
    if match:
        return match.group(1)
    return None


def _extraire_distance(texte: str) -> Optional[int]:
    """Extrait la distance en mètres."""
    match = PATTERN_DISTANCE.search(texte)
    if match:
        valeur = match.group(1).replace(" ", "").replace(".", "")
        try:
            dist = int(valeur)
            if 400 <= dist <= 8000:  # Distances hippiques réalistes
                return dist
        except ValueError:
            pass
    return None


def _extraire_cote(texte: str) -> Optional[float]:
    """Extrait la cote d'un cheval."""
    match = PATTERN_COTE.search(texte)
    if match:
        try:
            entier = int(match.group(1))
            decimal = match.group(2)
            if "/" in match.group(0):
                # Format fraction 4/1 → 5.0
                return round(entier + 1, 2)
            return round(entier + int(decimal) / (10 ** len(decimal)), 2)
        except Exception:
            pass
    return None


def _parser_ligne_partant(ligne: str, numero: int) -> Optional[dict]:
    """
    Tente d'extraire les informations d'un partant depuis une ligne de texte.

    Structure typique d'une ligne PMU'B :
    N° NOM_CHEVAL  Jockey  Entraîneur  Musique  Cote
    1  DAKAR STAR  OUEDRAOGO  KABORE  2a1h3  4.5
    """
    parties = re.split(r"\s{2,}", ligne.strip())
    if len(parties) < 2:
        return None

    partant = {"numero": numero, "nom_cheval": None, "jockey": None,
               "entraineur": None, "musique": None, "cote": None}

    # Nom du cheval = 2ème champ (après le numéro) ou 1er si pas de numéro
    partant["nom_cheval"] = parties[0].strip().upper()

    if len(parties) >= 2:
        partant["jockey"] = parties[1].strip().title()
    if len(parties) >= 3:
        partant["entraineur"] = parties[2].strip().title()
    if len(parties) >= 4:
        # Musique ou cote
        val = parties[3].strip()
        cote = _extraire_cote(val)
        if cote:
            partant["cote"] = cote
        elif re.match(r"[0-9][a-zA-Z0-9]{2,}", val):
            partant["musique"] = val
    if len(parties) >= 5:
        cote = _extraire_cote(parties[4].strip())
        if cote:
            partant["cote"] = cote

    return partant


# ──────────────────────────────────────────────
# Parser principal
# ──────────────────────────────────────────────

def parser_programme_lonab(texte: str, source_fichier: Optional[str] = None) -> ProgrammePMU:
    """
    Parse le texte complet d'un programme PMU Burkina Faso (LONAB).

    Args:
        texte: Texte brut extrait du PDF ou du journal hippique
        source_fichier: Nom du fichier source (pour traçabilité)

    Returns:
        Instance ProgrammePMU avec toutes les données extraites
    """
    programme = ProgrammePMU(source_fichier=source_fichier)

    # ── En-tête du programme
    programme.date = _extraire_date(texte)
    programme.hippodrome = _extraire_hippodrome(texte)

    match_reunion = re.search(r"R[ÉEé]UNION\s*N?[°º]?\s*(\d+)|(?<!\w)R(\d)\b", texte, re.IGNORECASE)
    if match_reunion:
        num = match_reunion.group(1) or match_reunion.group(2)
        programme.reunion = f"R{num}"

    # ── Découpage en blocs de courses
    lignes = texte.split("\n")
    course_courante: Optional[CoursePMU] = None
    mode_partants = False
    compteur_partant = 0

    for i, ligne in enumerate(lignes):
        ligne_nettoyee = ligne.strip()
        if not ligne_nettoyee:
            continue

        # ── Détection d'un nouveau bloc de course
        match_course = PATTERN_COURSE.search(ligne_nettoyee)
        if match_course:
            numero_course = int(match_course.group(1))
            course_courante = CoursePMU(numero=numero_course)
            programme.courses.append(course_courante)
            mode_partants = False
            compteur_partant = 0

            # Distance dans la même ligne
            dist = _extraire_distance(ligne_nettoyee)
            if dist:
                course_courante.distance = dist

            # Allocation dans la même ligne
            match_alloc = PATTERN_ALLOCATION.search(ligne_nettoyee)
            if match_alloc:
                try:
                    val = match_alloc.group(1).replace(" ", "").replace(".", "")
                    course_courante.allocation = float(val)
                except ValueError:
                    pass
            continue

        if course_courante is None:
            continue

        # ── Distance si trouvée après la déclaration de course
        if not course_courante.distance:
            dist = _extraire_distance(ligne_nettoyee)
            if dist:
                course_courante.distance = dist

        # ── Détection du début de la liste des partants
        if re.match(r"^\s*(?:PARTANTS?|ENGAGÉS?|N[°º]\s+NOM)", ligne_nettoyee, re.IGNORECASE):
            mode_partants = True
            continue

        # ── Parsing des partants
        match_num = re.match(r"^\s*(\d{1,2})\s+(.+)", ligne_nettoyee)
        if match_num or mode_partants:
            if match_num:
                numero = int(match_num.group(1))
                if 1 <= numero <= 20:
                    mode_partants = True
                    reste = match_num.group(2)
                    info = _parser_ligne_partant(reste, numero)
                    if info and info["nom_cheval"]:
                        partant = PartantPMU(
                            numero=numero,
                            nom_cheval=info["nom_cheval"],
                            jockey=info.get("jockey"),
                            entraineur=info.get("entraineur"),
                            musique=info.get("musique"),
                            cote=info.get("cote"),
                        )
                        course_courante.partants.append(partant)
                        compteur_partant += 1

    # ── Calcul de la confiance d'extraction
    confiance = 0.0
    if programme.date:
        confiance += 25
    if programme.hippodrome:
        confiance += 15
    if programme.reunion:
        confiance += 15
    if programme.courses:
        confiance += 20
        nb_partants = sum(len(c.partants) for c in programme.courses)
        if nb_partants >= 8:
            confiance += 15
        if nb_partants >= 16:
            confiance += 10

    programme.confiance = confiance

    logger.info(
        f"Programme PMU'B parsé — Date: {programme.date}, "
        f"Hippodrome: {programme.hippodrome}, "
        f"{len(programme.courses)} course(s), "
        f"Confiance: {confiance:.0f}%"
    )
    return programme


def programme_vers_dict(programme: ProgrammePMU) -> dict:
    """Convertit un ProgrammePMU en dictionnaire JSON sérialisable."""
    return {
        "date": programme.date,
        "hippodrome": programme.hippodrome,
        "reunion": programme.reunion,
        "confiance": programme.confiance,
        "source": programme.source_fichier,
        "courses": [
            {
                "numero": c.numero,
                "distance": c.distance,
                "type_piste": c.type_piste,
                "type_pari": c.type_pari,
                "allocation": c.allocation,
                "conditions": c.conditions,
                "partants": [
                    {
                        "numero": p.numero,
                        "nom_cheval": p.nom_cheval,
                        "jockey": p.jockey,
                        "entraineur": p.entraineur,
                        "musique": p.musique,
                        "cote": p.cote,
                        "poids": p.poids,
                        "age": p.age,
                        "sexe": p.sexe,
                        "proprietaire": p.proprietaire,
                    }
                    for p in c.partants
                ],
            }
            for c in programme.courses
        ],
    }


# ──────────────────────────────────────────────
# Parseurs spécialisés PDF officiels LONAB
# ──────────────────────────────────────────────

def _nettoyer_unicode(texte: str) -> str:
    """Supprime les espaces spéciaux (hair space, nbsp, etc.) des PDFs LONAB."""
    return (
        texte.replace("\u200a", " ")
        .replace("\u202f", " ")
        .replace("\xa0", " ")
        .strip()
    )


def _extraire_entete_journal_lonab(texte_p1: str, nom_fichier: str = "") -> dict:
    """Extrait date, hippodrome, numéro de course, distance, allocation, discipline depuis la page 1."""
    texte = _nettoyer_unicode(texte_p1)
    lignes = [l.strip() for l in texte.split("\n") if l.strip()]

    # Priorité absolue : date dans les 6 premières lignes (en-tête) ou dans le nom du fichier,
    # pour éviter les dates de pied de page ("Information" / anciens rappels).
    entete_texte = "\n".join(lignes[:6])
    date_str = _extraire_date(entete_texte) or _extraire_date(nom_fichier) or _extraire_date(texte)
    hippodrome = _extraire_hippodrome(texte)
    conditions = None
    numero_course = 1
    distance = None
    allocation = None
    type_piste = "sable"
    type_pari = None

    # Détecter le type de pari dans les 6 premières lignes ("4+1", "QUARTE", "TIERCE", "QUINTE")
    entete_haut = " ".join(lignes[:6]).upper()
    if "TIERCE" in entete_haut or "TIERCÉ" in entete_haut:
        type_pari = "TIERCE"
    elif "QUARTE" in entete_haut or "QUARTÉ" in entete_haut:
        type_pari = "QUARTE"
    elif "QUINTE" in entete_haut or "QUINTÉ" in entete_haut:
        type_pari = "QUINTE"
    elif "4+1" in entete_haut:
        type_pari = "4+1"

    for ligne in lignes[:12]:
        # Ligne Prix / Hippodrome : ex "PARIS-VINCENNES NOCTURNE - PRIX AGLAJA"
        if "PRIX" in ligne.upper() and "-" in ligne:
            conditions = ligne
            if not hippodrome:
                hippodrome = ligne.split("- PRIX")[0].split("-")[0].strip().title()
        # Ligne "16 CONCURRENTS - 4ème COURSE - ATTELE"
        m_course = re.search(r"(\d+)\s*(?:[eè]re|[eè]me|e)?\s*COURSE", ligne, re.IGNORECASE)
        if m_course:
            numero_course = int(m_course.group(1))
            if any(k in ligne.upper() for k in ["PLAT", "HAIE", "STEEPLE", "OBSTACLE"]):
                type_piste = "herbe"
            elif "ATTELE" in ligne.upper() or "MONTE" in ligne.upper():
                type_piste = "sable"
        # Ligne distance + allocation : "56 000 EUROS (ENV. 36 500 000 F CFA) - 2 850 METRES"
        m_dist = re.search(r"(\d[\d\s]{1,5})\s*M[EÈ]TRES?", ligne, re.IGNORECASE)
        if m_dist and not distance:
            try:
                d = int(m_dist.group(1).replace(" ", ""))
                if 400 <= d <= 8000:
                    distance = d
            except ValueError:
                pass
        m_fcfa = re.search(r"([\d\s]{5,15})\s*F\.?\s*CFA", ligne, re.IGNORECASE)
        if m_fcfa and not allocation:
            try:
                allocation = float(m_fcfa.group(1).replace(" ", ""))
            except ValueError:
                pass

    return {
        "date": date_str,
        "hippodrome": hippodrome or "Hippodrome PMU'B",
        "conditions": conditions,
        "numero_course": numero_course,
        "distance": distance,
        "allocation": allocation,
        "type_piste": type_piste,
        "type_pari": type_pari,
    }


def _detecter_colonnes_page2(words: list) -> tuple[float, dict[str, tuple[float, float]]]:
    """
    Détecte dynamiquement les bornes X des colonnes sur la page 2 du Journal Hippique LONAB.
    Retourne (header_y, {nom_colonne: (x_min, x_max)}).
    """
    header_keywords = {
        "numero": ["N°", "NO"],
        "cheval": ["CHEVAUX", "CHEVAL"],
        "jockey": ["DRIVERS", "JOCKEYS", "DRIVER", "JOCKEY"],
        "entraineur": ["ENTRAINEURS", "ENTRAINEUR"],
        "proprietaire": ["PROPRIETAIRES", "PROPRIETAIRE"],
        "sexe_age": ["SEXE", "AGE"],
        "distance": ["DIST.", "DIST", "DISTANCE"],
        "chrono": ["CHRONO"],
        "musique": ["PERF.", "PERF"],
        "gains": ["GAINS"],
        "cote_pt": ["PARIS"],
        "cote_tm": ["TIERCE"],
    }

    trouves: dict[str, float] = {}
    header_y = 35.0
    for x0, y0, x1, y1, w, *_ in words:
        if y0 > 80 or x0 > 420:
            continue
        wu = _nettoyer_unicode(w).upper()
        for col, keys in header_keywords.items():
            if col not in trouves and wu in keys:
                trouves[col] = x0
                if col == "cheval":
                    header_y = max(header_y, y1)

    # Valeurs par défaut calibrées sur le modèle LONAB standard (bords gauches des données)
    defaults_x = {
        "numero": 25.0,
        "cheval": 35.0,
        "jockey": 89.0,
        "entraineur": 135.0,
        "proprietaire": 186.0,
        "sexe_age": 244.0,
        "distance": 262.0,
        "chrono": 286.0,
        "musique": 310.0,
        "gains": 338.0,
        "cote_pt": 364.0,
        "cote_tm": 388.0,
    }
    if len(trouves) < 4:
        starts = defaults_x
    else:
        # Utiliser le minimum entre l'en-tête détecté et le bord par défaut si l'en-tête est centré
        # (ex: CHEVAUX centré à x=46 alors que les noms commencent à x=36.5)
        starts = {}
        for k, v_def in defaults_x.items():
            if k in trouves and k in ("numero", "cheval", "jockey"):
                starts[k] = min(trouves[k], v_def)
            elif k in trouves:
                starts[k] = trouves[k]
            else:
                starts[k] = v_def

    # Construire des intervalles ordonnés sans chevauchement
    ordre = sorted(starts.items(), key=lambda kv: kv[1])
    colonnes: dict[str, tuple[float, float]] = {}
    for idx, (col, x_start) in enumerate(ordre):
        x_min = x_start - 2.0 if idx > 0 else 0.0
        x_max = ordre[idx + 1][1] - 2.0 if idx + 1 < len(ordre) else 425.0
        colonnes[col] = (x_min, x_max)

    return header_y, colonnes


def _parser_partants_page2_mots(page) -> list[PartantPMU]:
    """Extrait les partants depuis la page 2 en regroupant les mots par coordonnée Y et colonne X."""
    words = page.get_text("words")
    if not words:
        return []

    header_y, colonnes = _detecter_colonnes_page2(words)
    num_x_min, num_x_max = colonnes["numero"]

    # Trouver les numéros de partants (1..20) dans la colonne N° sous l'en-tête
    ancres_lignes: list[tuple[int, float]] = []
    numeros_vus: set[int] = set()
    for x0, y0, x1, y1, w, *_ in sorted(words, key=lambda item: item[1]):
        if y0 <= header_y - 2 or x0 > num_x_max + 2 or x0 < num_x_min:
            continue
        w_clean = _nettoyer_unicode(w)
        if w_clean.isdigit():
            num = int(w_clean)
            if 1 <= num <= 20 and num not in numeros_vus:
                ancres_lignes.append((num, (y0 + y1) / 2.0))
                numeros_vus.add(num)

    if not ancres_lignes:
        return []

    partants: list[PartantPMU] = []
    for num, y_centre in ancres_lignes:
        cellules: dict[str, list[str]] = {col: [] for col in colonnes}
        mots_ligne = [
            item for item in words
            if abs(((item[1] + item[3]) / 2.0) - y_centre) <= 4.5 and item[0] < 425.0
        ]
        mots_ligne.sort(key=lambda item: item[0])

        for x0, y0, x1, y1, w, *_ in mots_ligne:
            w_clean = _nettoyer_unicode(w)
            if not w_clean:
                continue
            for col, (cx_min, cx_max) in colonnes.items():
                if cx_min <= x0 < cx_max:
                    cellules[col].append(w_clean)
                    break

        nom_cheval = " ".join(cellules["cheval"]).strip().upper()
        if not nom_cheval:
            continue

        jockey = " ".join(cellules["jockey"]).strip().title() or None
        entraineur = " ".join(cellules["entraineur"]).strip().title() or None
        proprietaire = " ".join(cellules["proprietaire"]).strip() or None
        musique = " ".join(cellules["musique"]).strip() or None

        # Sexe & Âge (ex: "H.7", "F.6", "M.5")
        sexe, age = None, None
        sexe_age_txt = " ".join(cellules["sexe_age"]).strip().upper()
        m_sa = re.match(r"([MFHP])[.\s/]*(\d{1,2})", sexe_age_txt)
        if m_sa:
            sexe = m_sa.group(1)
            age = int(m_sa.group(2))

        # Cotes (ex: "32/1" dans PARIS TURF ou TIERCE MAGAZINE)
        cote = None
        cotes_vals = []
        for col_cote in ("cote_pt", "cote_tm"):
            txt_cote = " ".join(cellules[col_cote]).strip()
            c = _extraire_cote(txt_cote)
            if c and 1.0 <= c <= 300.0:
                cotes_vals.append(c)
        if cotes_vals:
            cote = round(sum(cotes_vals) / len(cotes_vals), 2)

        partants.append(
            PartantPMU(
                numero=num,
                nom_cheval=nom_cheval,
                jockey=jockey,
                entraineur=entraineur,
                musique=musique,
                cote=cote,
                age=age,
                sexe=sexe,
                proprietaire=proprietaire,
            )
        )

    return partants


def parser_journal_hippique_lonab_pdf(chemin_pdf: str) -> Optional[ProgrammePMU]:
    """
    Parse un PDF officiel Journal Hippique PMU'B (LONAB) en exploitant sa mise en page 2 pages.
    Retourne None si le PDF ne correspond pas au format Journal Hippique structuré.
    """
    try:
        import fitz
    except ImportError:
        return None

    try:
        doc = fitz.open(chemin_pdf)
        if len(doc) == 0:
            doc.close()
            return None

        texte_p1 = _nettoyer_unicode(doc[0].get_text("text"))
        if not texte_p1:
            doc.close()
            return None

        from pathlib import Path
        nom_fichier = Path(chemin_pdf).name
        meta = _extraire_entete_journal_lonab(texte_p1, nom_fichier=nom_fichier)

        partants: list[PartantPMU] = []
        if len(doc) >= 2:
            partants = _parser_partants_page2_mots(doc[1])

        # Fallback sur la page 1 si la page 2 n'a pas donné de partants ("1 - NOM : ...")
        if not partants:
            for m in re.finditer(
                r"(?:^|\n)\s*(\d{1,2})\s*[-–]\s*([A-ZÀÂÉÈÊËÎÏÔÙÛÜ0-9'\-\s]{2,40}?)\s*:",
                texte_p1,
            ):
                num = int(m.group(1))
                nom = _nettoyer_unicode(m.group(2)).upper()
                if 1 <= num <= 20 and nom and not any(p.numero == num for p in partants):
                    partants.append(PartantPMU(numero=num, nom_cheval=nom))

        doc.close()

        if not meta["date"] or len(partants) < 3:
            return None

        course = CoursePMU(
            numero=meta["numero_course"],
            distance=meta["distance"],
            conditions=meta["conditions"],
            allocation=meta["allocation"],
            type_piste=meta["type_piste"],
            type_pari=meta.get("type_pari"),
            partants=sorted(partants, key=lambda p: p.numero),
        )
        programme = ProgrammePMU(
            date=meta["date"],
            hippodrome=meta["hippodrome"],
            reunion="R1",
            courses=[course],
            source_fichier=nom_fichier,
            confiance=95.0 if len(partants) >= 8 else 75.0,
        )
        logger.info(
            f"Journal Hippique LONAB parsé : {programme.date} | {programme.hippodrome} | "
            f"C{course.numero} ({len(partants)} partants)"
        )
        return programme
    except Exception as e:
        logger.warning(f"Erreur parsing Journal Hippique PDF {chemin_pdf} : {e}")
        return None


def extraire_arrivee_banniere_texte(texte: str, nom_fichier: str = "") -> Optional[dict]:
    """
    Extrait une arrivée officielle depuis un texte LONAB (PDF Résultat ou bannière Page 1).
    Exemples supportés :
      - 'ARR : 12 - 10 - 11 - 6  NPO :00  NP: 15'
      - 'ARR: 10-2-15-3-14 / 10-2-15-14-3 NPO : 00 NP:00'
      - 'ARRIVEE DU "4+1" DU MERCREDI 02 DECEMBRE 2026 : 10 - 2 - 15 - 3 - 14'
    """
    t = _nettoyer_unicode(texte)

    # Cas 1 : bannière dans le Journal Hippique
    m_ban = re.search(
        r"ARRIV[EÉ]E\s+DU\s+[^\n:]*?(\d{1,2}\s+[A-ZÀ-Üa-zà-ü]+\s+\d{4})\s*:\s*([\d\s\-]{3,40})",
        t,
        re.IGNORECASE,
    )
    if m_ban:
        date_str = _extraire_date(m_ban.group(1))
        nums = [int(n) for n in re.findall(r"\b(\d{1,2})\b", m_ban.group(2)) if 1 <= int(n) <= 25]
        if date_str and len(nums) >= 3:
            return {"date": date_str, "arrivee_numeros": nums[:5], "non_partants": []}

    # Cas 2 : PDF résultat LONAB ("ARR : ...")
    m_arr = re.search(r"\bARR\s*:\s*([0-9\s\-]+)", t, re.IGNORECASE)
    if m_arr:
        date_str = _extraire_date(t) or _extraire_date(nom_fichier)
        nums = [int(n) for n in re.findall(r"\b(\d{1,2})\b", m_arr.group(1)) if 1 <= int(n) <= 25]
        nps: list[int] = []
        m_np = re.search(r"\bNP\s*:\s*([0-9\s,\-]+)", t, re.IGNORECASE)
        if m_np:
            nps = [
                int(n) for n in re.findall(r"\b(\d{1,2})\b", m_np.group(1))
                if 1 <= int(n) <= 25
            ]
        if date_str and len(nums) >= 3:
            return {"date": date_str, "arrivee_numeros": nums[:5], "non_partants": nps}

    return None


def parser_resultat_lonab_pdf(chemin_pdf: str) -> Optional[dict]:
    """Extrait la date, l'arrivée officielle (numéros) et les NP d'un PDF résultat LONAB."""
    try:
        import fitz
        from pathlib import Path

        doc = fitz.open(chemin_pdf)
        texte = "\n".join(page.get_text("text") for page in doc)
        doc.close()
        return extraire_arrivee_banniere_texte(texte, nom_fichier=Path(chemin_pdf).name)
    except Exception as e:
        logger.warning(f"Erreur parsing résultat PDF {chemin_pdf} : {e}")
        return None
