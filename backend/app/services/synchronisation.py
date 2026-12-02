"""
Service de synchronisation autonome avec LONAB / PMU Burkina Faso.

Ce service tourne en arrière-plan (via APScheduler) :
  1. Collecte automatiquement les journaux hippiques (programmes) sur lonab.bf
  2. Collecte automatiquement les arrivées et résultats officiels PMU'B
  3. Parse et enregistre les courses, partants, résultats et performances en base
  4. Génère automatiquement les prédictions Monte Carlo pour chaque course programmée
"""
import os
import re
import logging
import hashlib
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import unquote

import requests
from bs4 import BeautifulSoup

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

_sync_lock = threading.Lock()

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "fr-FR,fr;q=0.9",
}

# Historique de synchronisation en mémoire
_sync_history = {
    "derniere_execution": None,
    "statut": "jamais_executé",
    "fichiers_recuperes": 0,
    "programmes_importes": 0,
    "resultats_importes": 0,
    "predictions_generees": 0,
    "erreur": None,
    "executions_totales": 0,
}


def _env_or_setting(name: str, default: str) -> str:
    val = os.environ.get(name)
    return val.strip() if val and val.strip() else default


def get_sync_status() -> dict:
    """Retourne l'état courant de la synchronisation autonome."""
    intervalle = int(_env_or_setting("SYNC_INTERVAL_HOURS", str(settings.SYNC_INTERVAL_HOURS)))
    base_url = _env_or_setting("LONAB_BASE_URL", settings.LONAB_BASE_URL)
    return {
        **_sync_history,
        "intervalle_heures": intervalle,
        "source": base_url,
    }


def _rechercher_liens_pdf(html: str, base_url: str) -> list[str]:
    """Extrait et dédoublonne les liens vers des fichiers PDF depuis le HTML LONAB."""
    soup = BeautifulSoup(html, "html.parser")
    liens: list[str] = []
    vus: set[str] = set()

    for tag in soup.find_all("a", href=True):
        href: str = tag["href"].strip()
        if ".pdf" not in href.lower():
            continue
        if href.startswith("http"):
            url_abs = href
        elif href.startswith("/"):
            url_abs = f"{base_url.rstrip('/')}{href}"
        else:
            url_abs = f"{base_url.rstrip('/')}/{href}"

        if url_abs not in vus:
            vus.add(url_abs)
            liens.append(url_abs)

    return liens


def _telecharger_pdf(url: str, repertoire: Path, prefixe: str = "doc") -> Optional[Path]:
    """
    Télécharge un fichier PDF depuis une URL et le sauvegarde localement.
    Gère le fallback si l'URL contient un double-encodage (%2527).
    """
    candidats = [url]
    if "%25" in url:
        candidats.append(unquote(url))

    for candidat in candidats:
        try:
            response = requests.get(candidat, headers=_HEADERS, timeout=30)
            if response.status_code == 404:
                continue
            response.raise_for_status()

            contenu = response.content
            if not contenu or len(contenu) < 500:
                continue

            nom_url = unquote(candidat.split("/")[-1].split("?")[0])
            nom_propre = re.sub(r"[^\w\-.]", "_", nom_url)
            if not nom_propre.lower().endswith(".pdf"):
                hash_md5 = hashlib.md5(contenu).hexdigest()[:10]
                nom_propre = f"{prefixe}_{hash_md5}.pdf"

            chemin = repertoire / nom_propre
            if chemin.exists() and chemin.stat().st_size == len(contenu):
                return chemin

            chemin.write_bytes(contenu)
            logger.info(f"PDF téléchargé : {nom_propre} ({len(contenu)} octets)")
            return chemin

        except requests.exceptions.ConnectionError:
            logger.warning(f"Connexion impossible : {candidat}")
            return None
        except requests.exceptions.Timeout:
            logger.warning(f"Délai dépassé : {candidat}")
            return None
        except requests.exceptions.HTTPError as e:
            logger.warning(f"Erreur HTTP {e.response.status_code} pour : {candidat}")
        except Exception as e:
            logger.error(f"Erreur inattendue téléchargement {candidat} : {e}")

    return None


def _collecter_liens_pagines(base_url: str, path: str, nb_pages: int = 2) -> tuple[list[str], Optional[str]]:
    """Collecte les liens PDF sur les premières pages d'une rubrique LONAB."""
    liens_totaux: list[str] = []
    vus: set[str] = set()
    erreur_reseau: Optional[str] = None

    for page_idx in range(nb_pages):
        suffix = f"?page={page_idx}" if page_idx > 0 else ""
        url_page = f"{base_url.rstrip('/')}/{path.lstrip('/')}{suffix}"
        try:
            logger.info(f"Connexion à : {url_page}")
            resp = requests.get(url_page, headers=_HEADERS, timeout=20)
            if resp.status_code == 404 and page_idx > 0:
                break
            resp.raise_for_status()
            for lien in _rechercher_liens_pdf(resp.text, base_url):
                if lien not in vus:
                    vus.add(lien)
                    liens_totaux.append(lien)
        except requests.exceptions.ConnectionError:
            erreur_reseau = f"Impossible de joindre {base_url}"
            break
        except requests.exceptions.Timeout:
            erreur_reseau = "Délai de connexion dépassé"
            break
        except requests.exceptions.HTTPError as e:
            if page_idx == 0:
                erreur_reseau = f"HTTP {e.response.status_code}"
            break
        except Exception as e:
            if page_idx == 0:
                erreur_reseau = str(e)
            break

    return liens_totaux, erreur_reseau


def _generer_predictions_manquantes(db) -> int:
    """
    Génère automatiquement les prédictions pour toutes les courses programmées
    (ou récentes avec partants) qui n'ont pas encore de pronostic en base.
    """
    from app.models.course import Course
    from app.models.partant import Partant
    from app.models.pronostic import Pronostic
    from app.services.prediction import predire_course

    courses = db.query(Course).order_by(Course.date_course.desc()).limit(30).all()
    nb_generees = 0
    n_runs = int(_env_or_setting("SIMULATION_RUNS", str(settings.SIMULATION_RUNS)))

    for course in courses:
        deja_predite = (
            db.query(Pronostic.id)
            .filter(Pronostic.course_id == course.id)
            .first()
        )
        if deja_predite:
            continue

        nb_partants = (
            db.query(Partant.id)
            .filter(Partant.course_id == course.id, Partant.non_partant == False)
            .count()
        )
        if nb_partants < 3:
            continue

        try:
            resultat = predire_course(course_id=course.id, db=db, n_runs=n_runs)
            pronostic = Pronostic(
                course_id=course.id,
                top5_predit=resultat["top5_predit"],
                ordre_predit=[ev["cheval_id"] for ev in resultat["classement"]],
                probabilites={
                    str(ev["cheval_id"]): ev.get("probabilite_victoire", 0)
                    for ev in resultat["classement"]
                },
                top_hypotheses=resultat["top_hypotheses"][:50],
                methode_utilisee=resultat["methode"],
                version_modele="1.0.0",
            )
            db.add(pronostic)
            db.commit()
            nb_generees += 1
            logger.info(f"Prédiction auto générée : course {course.id} ({course.date_course})")
        except Exception as e:
            db.rollback()
            logger.warning(f"Échec prédiction auto course {course.id} : {e}")

    return nb_generees


def sync_programmes() -> dict:
    """
    Synchronisation complète et autonome avec LONAB / PMU Burkina Faso :
      1. Récupère les programmes PDF (/programme-pmub)
      2. Parse et sauvegarde courses + partants en base
      3. Récupère les résultats officiels PDF (/resultats-gains-pmub + bannières)
      4. Enregistre les arrivées, verrouille les pronostics et crée l'historique performances
      5. Génère automatiquement les prédictions pour toutes les courses sans pronostic
    """
    global _sync_history

    if not _sync_lock.acquire(blocking=False):
        logger.info("Synchronisation déjà en cours — appel ignoré")
        return {"statut": "en_cours", "fichiers_recuperes": 0, "erreur": None}

    _sync_history["statut"] = "en_cours"
    _sync_history["erreur"] = None

    base_url = _env_or_setting("LONAB_BASE_URL", settings.LONAB_BASE_URL)
    pmu_path = _env_or_setting("LONAB_PMU_PATH", settings.LONAB_PMU_PATH)
    res_path = _env_or_setting("LONAB_RESULTATS_PATH", settings.LONAB_RESULTATS_PATH)

    logger.info("=" * 60)
    logger.info("HIPPO ANALYTICS — Synchronisation autonome démarrée")
    logger.info(f"Source : {base_url} | Heure : {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
    logger.info("=" * 60)

    upload_dir = _env_or_setting("UPLOAD_DIR", settings.UPLOAD_DIR)
    rep_prog = Path(upload_dir) / "programmes"
    rep_res = Path(upload_dir) / "resultats"
    rep_prog.mkdir(parents=True, exist_ok=True)
    rep_res.mkdir(parents=True, exist_ok=True)

    fichiers_recuperes = 0
    programmes_importes = 0
    resultats_importes = 0
    predictions_generees = 0
    erreur: Optional[str] = None
    statut = "succès"

    from app.database import _get_session_local
    from app.services.importation import importer_pdf_complet, enregistrer_resultat_lonab
    from app.services.extraction import extraire_texte_pdf
    from app.services.parser_lonab import (
        extraire_arrivee_banniere_texte,
        parser_resultat_lonab_pdf,
    )

    SessionLocal = _get_session_local()
    db = SessionLocal()

    try:
        # ── 1. Collecte des programmes PMU'B ──────────────────
        liens_prog, err_prog = _collecter_liens_pagines(base_url, pmu_path, nb_pages=2)
        if err_prog and not liens_prog:
            logger.warning(f"Alerte collecte programmes : {err_prog}")
            erreur = err_prog
            statut = "source_indisponible" if "joindre" in err_prog else "erreur_http"

        chemins_prog: list[Path] = []
        for url_pdf in liens_prog[:15]:
            deja_present = any(
                (rep_prog / re.sub(r"[^\w\-.]", "_", unquote(url_pdf.split("/")[-1].split("?")[0]))).exists()
                for _ in [0]
            )
            chemin = _telecharger_pdf(url_pdf, rep_prog, prefixe="programme")
            if chemin:
                chemins_prog.append(chemin)
                if not deja_present:
                    fichiers_recuperes += 1

        # Importer les programmes PDF en base + extraire éventuelles bannières d'arrivée
        bannieres_arrivees: list[dict] = []
        for chemin in sorted(rep_prog.glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)[:15]:
            try:
                res_imp = importer_pdf_complet(str(chemin), db)
                imp_base = res_imp.get("import_base") or {}
                programmes_importes += imp_base.get("courses_creees", 0)

                texte_p1 = extraire_texte_pdf(str(chemin))
                if texte_p1:
                    ban = extraire_arrivee_banniere_texte(texte_p1, nom_fichier=chemin.name)
                    if ban:
                        bannieres_arrivees.append(ban)
            except Exception as e:
                db.rollback()
                logger.warning(f"Import programme {chemin.name} ignoré : {e}")

        # ── 2. Collecte des résultats officiels PMU'B ─────────
        liens_res, err_res = _collecter_liens_pagines(base_url, res_path, nb_pages=2)
        if err_res and not liens_res:
            logger.warning(f"Alerte collecte résultats : {err_res}")

        for url_pdf in liens_res[:15]:
            nom_candidat = re.sub(r"[^\w\-.]", "_", unquote(url_pdf.split("/")[-1].split("?")[0]))
            deja_present = (rep_res / nom_candidat).exists()
            chemin = _telecharger_pdf(url_pdf, rep_res, prefixe="resultat")
            if chemin and not deja_present:
                fichiers_recuperes += 1

        # Enregistrer les arrivées (PDF résultats + bannières)
        for chemin in sorted(rep_res.glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)[:15]:
            try:
                res_data = parser_resultat_lonab_pdf(str(chemin))
                if res_data:
                    resultats_importes += enregistrer_resultat_lonab(res_data, db, source="lonab_pdf")
            except Exception as e:
                db.rollback()
                logger.warning(f"Parsing résultat {chemin.name} ignoré : {e}")

        for ban in bannieres_arrivees:
            try:
                resultats_importes += enregistrer_resultat_lonab(ban, db, source="lonab_banniere")
            except Exception as e:
                db.rollback()
                logger.warning(f"Arrivée bannière ignorée : {e}")

        # ── 3. Génération automatique des prédictions ─────────
        predictions_generees = _generer_predictions_manquantes(db)

        if not erreur:
            statut = "succès"
        logger.info(
            f"Sync terminée : {fichiers_recuperes} PDF(s), "
            f"{programmes_importes} course(s), "
            f"{resultats_importes} arrivée(s), "
            f"{predictions_generees} prédiction(s) auto"
        )

    except Exception as e:
        statut = "erreur"
        erreur = str(e)
        logger.error(f"Erreur inattendue lors de la synchronisation : {e}", exc_info=True)
    finally:
        db.close()
        _sync_history.update(
            {
                "derniere_execution": datetime.now().isoformat(),
                "statut": statut,
                "fichiers_recuperes": _sync_history["fichiers_recuperes"] + fichiers_recuperes,
                "programmes_importes": _sync_history["programmes_importes"] + programmes_importes,
                "resultats_importes": _sync_history["resultats_importes"] + resultats_importes,
                "predictions_generees": _sync_history["predictions_generees"] + predictions_generees,
                "erreur": erreur,
                "executions_totales": _sync_history["executions_totales"] + 1,
            }
        )
        _sync_lock.release()

    return {
        "statut": statut,
        "fichiers_recuperes": fichiers_recuperes,
        "programmes_importes": programmes_importes,
        "resultats_importes": resultats_importes,
        "predictions_generees": predictions_generees,
        "erreur": erreur,
    }
