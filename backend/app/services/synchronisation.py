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


def _collecter_liens_pagines(
    base_url: str, path: str, start_page: int = 0, nb_pages: int = 2
) -> tuple[list[str], Optional[str]]:
    """Collecte les liens PDF sur une plage de pages d'une rubrique LONAB."""
    liens_totaux: list[str] = []
    vus: set[str] = set()
    erreur_reseau: Optional[str] = None

    for page_idx in range(start_page, start_page + nb_pages):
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
            if page_idx == start_page:
                erreur_reseau = f"HTTP {e.response.status_code}"
            break
        except Exception as e:
            if page_idx == start_page:
                erreur_reseau = str(e)
            break

    return liens_totaux, erreur_reseau


def _generer_predictions_manquantes(db, rafraichir_programmees: bool = False) -> int:
    """
    Génère automatiquement les prédictions pour toutes les courses sans pronostic.
    Si rafraichir_programmees=True (après entraînement XGBoost), recalcule les courses programmées non verrouillées.
    """
    from app.models.course import Course
    from app.models.partant import Partant
    from app.models.pronostic import Pronostic
    from app.services.prediction import predire_course
    from app.services.parser_lonab import detecter_type_pari_et_nb

    courses = db.query(Course).order_by(Course.date_course.desc()).limit(100).all()
    nb_generees = 0
    n_runs = int(_env_or_setting("SIMULATION_RUNS", str(settings.SIMULATION_RUNS)))

    for course in courses:
        _, nb_places_cible = detecter_type_pari_et_nb(course.type_pari, course.conditions)
        prono_existant = (
            db.query(Pronostic)
            .filter(Pronostic.course_id == course.id)
            .order_by(Pronostic.date_generation.desc())
            .first()
        )
        if prono_existant:
            taille_actuelle = len(prono_existant.top5_predit or [])
            mauvaise_taille = taille_actuelle != nb_places_cible
            recalcul_xgb = rafraichir_programmees and course.statut == "programmée" and not prono_existant.verrouille
            if not (mauvaise_taille or recalcul_xgb):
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


def _traiter_lot_pages(
    db,
    base_url: str,
    pmu_path: str,
    res_path: str,
    rep_prog: Path,
    rep_res: Path,
    start_page: int,
    nb_pages: int,
) -> tuple[int, int, int, Optional[str], str]:
    """Télécharge, parse et enregistre programmes et résultats d'une tranche de pages LONAB."""
    from app.services.importation import importer_pdf_complet, enregistrer_resultat_lonab
    from app.services.extraction import extraire_texte_pdf
    from app.services.parser_lonab import (
        extraire_arrivee_banniere_texte,
        parser_resultat_lonab_pdf,
    )

    fichiers_rec = 0
    progs_imp = 0
    res_imp = 0
    erreur: Optional[str] = None
    statut = "succès"

    liens_prog, err_prog = _collecter_liens_pagines(base_url, pmu_path, start_page=start_page, nb_pages=nb_pages)
    if err_prog and not liens_prog:
        erreur = err_prog
        statut = "source_indisponible" if "joindre" in err_prog else "erreur_http"

    bannieres_arrivees: list[dict] = []
    for url_pdf in liens_prog:
        nom_candidat = re.sub(r"[^\w\-.]", "_", unquote(url_pdf.split("/")[-1].split("?")[0]))
        deja_present = (rep_prog / nom_candidat).exists()
        chemin = _telecharger_pdf(url_pdf, rep_prog, prefixe="programme")
        if not chemin:
            continue
        if not deja_present:
            fichiers_rec += 1
        try:
            res_imp_doc = importer_pdf_complet(str(chemin), db)
            imp_base = res_imp_doc.get("import_base") or {}
            progs_imp += imp_base.get("courses_creees", 0)

            texte_p1 = extraire_texte_pdf(str(chemin))
            if texte_p1:
                ban = extraire_arrivee_banniere_texte(texte_p1, nom_fichier=chemin.name)
                if ban:
                    bannieres_arrivees.append(ban)
        except Exception as e:
            db.rollback()
            logger.warning(f"Import programme {chemin.name} ignoré : {e}")

    liens_res, _ = _collecter_liens_pagines(base_url, res_path, start_page=start_page, nb_pages=nb_pages)
    for url_pdf in liens_res:
        nom_candidat = re.sub(r"[^\w\-.]", "_", unquote(url_pdf.split("/")[-1].split("?")[0]))
        deja_present = (rep_res / nom_candidat).exists()
        chemin = _telecharger_pdf(url_pdf, rep_res, prefixe="resultat")
        if not chemin:
            continue
        if not deja_present:
            fichiers_rec += 1
        try:
            res_data = parser_resultat_lonab_pdf(str(chemin))
            if res_data:
                res_imp += enregistrer_resultat_lonab(res_data, db, source="lonab_pdf")
        except Exception as e:
            db.rollback()
            logger.warning(f"Parsing résultat {chemin.name} ignoré : {e}")

    for ban in bannieres_arrivees:
        try:
            res_imp += enregistrer_resultat_lonab(ban, db, source="lonab_banniere")
        except Exception as e:
            db.rollback()
            logger.warning(f"Arrivée bannière ignorée : {e}")

    return fichiers_rec, progs_imp, res_imp, erreur, statut


def sync_programmes() -> dict:
    """
    Synchronisation complète et autonome avec LONAB / PMU Burkina Faso :
      1. Récupère et importe les 2 premières pages (programmes + arrivées du jour)
      2. Génère immédiatement les prédictions manquantes
      3. Si l'historique en base < 45 courses terminées ou modèle absent,
         collecte les pages historiques supplémentaires sur lonab.bf et entraîne XGBoost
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
    from app.models.arrivee import Arrivee
    from app.services.modele_ia import MODEL_PATH, entrainer_modele

    SessionLocal = _get_session_local()
    db = SessionLocal()

    try:
        # ── 1. Collecte rapide des pages récentes (0..1) ──────
        f1, p1, r1, err1, st1 = _traiter_lot_pages(
            db, base_url, pmu_path, res_path, rep_prog, rep_res, start_page=0, nb_pages=2
        )
        fichiers_recuperes += f1
        programmes_importes += p1
        resultats_importes += r1
        if err1:
            erreur = err1
            statut = st1

        # Prédictions immédiates sur les courses récentes/à venir
        predictions_generees += _generer_predictions_manquantes(db)

        # ── 2. Backfill historique LONAB + Entraînement XGBoost ──
        nb_arrivees_db = db.query(Arrivee).count()
        if not erreur and (nb_arrivees_db < 45 or not MODEL_PATH.exists()):
            logger.info(
                f"Historique actuel ({nb_arrivees_db} arrivées) — "
                "collecte de l'historique LONAB (pages 2..7) pour entraîner XGBoost..."
            )
            f2, p2, r2, _, _ = _traiter_lot_pages(
                db, base_url, pmu_path, res_path, rep_prog, rep_res, start_page=2, nb_pages=6
            )
            fichiers_recuperes += f2
            programmes_importes += p2
            resultats_importes += r2

            predictions_generees += _generer_predictions_manquantes(db)

            nb_arrivees_apres = db.query(Arrivee).count()
            if nb_arrivees_apres >= 15:
                try:
                    res_ia = entrainer_modele(db, nb_jours_historique=365)
                    logger.info(f"Entraînement XGBoost auto : {res_ia}")
                    if res_ia.get("succes"):
                        # Mettre à jour les courses à venir avec le modèle XGBoost fraîchement entraîné
                        predictions_generees += _generer_predictions_manquantes(db, rafraichir_programmees=True)
                except Exception as e:
                    logger.warning(f"Entraînement XGBoost auto ignoré : {e}")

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
