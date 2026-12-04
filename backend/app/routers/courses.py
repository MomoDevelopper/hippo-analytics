"""
Routes API — Courses hippiques.
"""
from typing import Optional
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.course import Course
from app.models.partant import Partant
from app.models.pronostic import Pronostic
from app.models.arrivee import Arrivee

router = APIRouter(prefix="/courses", tags=["Courses"])


def _extraire_numeros_arrivee(arrivee: Optional[Arrivee], partants_by_cheval: Optional[dict[int, int]] = None) -> Optional[list[int]]:
    """Retourne la liste ordonnée des numéros de partants de l'arrivée officielle."""
    if not arrivee:
        return None
    if arrivee.classement_detaille:
        nums = [
            int(item["numero"])
            for item in sorted(arrivee.classement_detaille, key=lambda x: x.get("place", 99))
            if isinstance(item, dict) and item.get("numero") is not None
        ]
        if nums:
            return nums
    if arrivee.classement_officiel and partants_by_cheval:
        nums = [partants_by_cheval[cid] for cid in arrivee.classement_officiel if cid in partants_by_cheval]
        if nums:
            return nums
    return None


@router.get("", include_in_schema=False)
@router.get("/", summary="Liste des courses")
def lister_courses(
    date_course: Optional[date] = Query(None),
    statut: Optional[str] = Query(None, description="programmée | en_cours | terminée | annulée"),
    hippodrome: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Retourne la liste des courses avec filtres optionnels."""
    query = db.query(Course)
    if date_course:
        query = query.filter(Course.date_course == date_course)
    if statut:
        query = query.filter(Course.statut == statut)
    if hippodrome:
        query = query.filter(Course.hippodrome.ilike(f"%{hippodrome}%"))

    courses = query.order_by(Course.date_course.desc(), Course.numero_course).limit(limit).all()
    course_ids = [c.id for c in courses]
    pronos_par_course: dict[int, Pronostic] = {}
    arrivees_par_course: dict[int, Arrivee] = {}
    partants_map: dict[int, dict[int, int]] = {}
    if course_ids:
        for pr in (
            db.query(Pronostic)
            .filter(Pronostic.course_id.in_(course_ids))
            .order_by(Pronostic.date_generation.desc())
            .all()
        ):
            if pr.course_id not in pronos_par_course:
                pronos_par_course[pr.course_id] = pr
        for arr in db.query(Arrivee).filter(Arrivee.course_id.in_(course_ids)).all():
            arrivees_par_course[arr.course_id] = arr
        for cid, chid, num in (
            db.query(Partant.course_id, Partant.cheval_id, Partant.numero_partant)
            .filter(Partant.course_id.in_(course_ids))
            .all()
        ):
            partants_map.setdefault(cid, {})[chid] = num

    def _top5_numeros(course_id: int) -> Optional[list[int]]:
        pr = pronos_par_course.get(course_id)
        if not pr or not pr.top5_predit:
            return None
        pmap = partants_map.get(course_id, {})
        nums = [pmap[cid] for cid in pr.top5_predit if cid in pmap]
        return nums or None

    from app.services.parser_lonab import detecter_type_pari_et_nb

    def _type_pari_course(course: Course, arrivee: Optional[Arrivee]) -> tuple[str, int]:
        arr_len = len(arrivee.classement_officiel) if arrivee and arrivee.classement_officiel else None
        return detecter_type_pari_et_nb(course.type_pari, course.conditions, arr_len)

    return {
        "courses": [
            {
                "id": c.id,
                "date": str(c.date_course),
                "reunion": c.reunion,
                "numero": c.numero_course,
                "hippodrome": c.hippodrome,
                "distance": c.distance,
                "statut": c.statut,
                "type_pari": _type_pari_course(c, arrivees_par_course.get(c.id))[0],
                "nb_places_pari": _type_pari_course(c, arrivees_par_course.get(c.id))[1],
                "nombre_partants": c.nombre_partants,
                "partants": c.nombre_partants,
                "a_prediction": c.id in pronos_par_course,
                "top5_predit_numeros": _top5_numeros(c.id),
                "arrivee_numeros": _extraire_numeros_arrivee(
                    arrivees_par_course.get(c.id),
                    partants_map.get(c.id),
                ),
            }
            for c in courses
        ],
        "total": len(courses),
    }


@router.get("/{course_id}", summary="Détail d'une course")
def detail_course(course_id: int, db: Session = Depends(get_db)):
    """Retourne les détails d'une course avec ses partants."""
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course introuvable")

    partants = (
        db.query(Partant)
        .filter(Partant.course_id == course_id)
        .order_by(Partant.numero_partant)
        .all()
    )
    arrivee = db.query(Arrivee).filter(Arrivee.course_id == course_id).first()
    prono = (
        db.query(Pronostic)
        .filter(Pronostic.course_id == course_id)
        .order_by(Pronostic.date_generation.desc())
        .first()
    )
    partants_by_cheval = {p.cheval_id: p.numero_partant for p in partants}
    from app.services.parser_lonab import detecter_type_pari_et_nb
    arr_len = len(arrivee.classement_officiel) if arrivee and arrivee.classement_officiel else None
    type_pari, nb_places_pari = detecter_type_pari_et_nb(course.type_pari, course.conditions, arr_len)
    top5_nums = (
        [partants_by_cheval[cid] for cid in prono.top5_predit if cid in partants_by_cheval]
        if prono and prono.top5_predit else None
    )

    return {
        "id": course.id,
        "date": str(course.date_course),
        "reunion": course.reunion,
        "numero": course.numero_course,
        "hippodrome": course.hippodrome,
        "distance": course.distance,
        "type_piste": course.type_piste,
        "type_pari": type_pari,
        "nb_places_pari": nb_places_pari,
        "conditions": course.conditions,
        "statut": course.statut,
        "top5_predit_numeros": top5_nums,
        "arrivee_numeros": _extraire_numeros_arrivee(arrivee, partants_by_cheval),
        "partants": [
            {
                "id": p.id,
                "cheval_id": p.cheval_id,
                "numero": p.numero_partant,
                "cheval": p.cheval.nom if p.cheval else None,
                "jockey": (
                    " ".join(filter(None, [p.jockey.prenom, p.jockey.nom]))
                    if p.jockey else None
                ),
                "entraineur": (
                    " ".join(filter(None, [p.cheval.entraineur.prenom, p.cheval.entraineur.nom]))
                    if p.cheval and p.cheval.entraineur else None
                ),
                "musique": p.musique,
                "cote": p.cote_depart,
                "non_partant": p.non_partant,
            }
            for p in partants
        ],
    }


@router.get("/{course_id}/partants", summary="Partants d'une course")
def partants_course(course_id: int, db: Session = Depends(get_db)):
    """Retourne uniquement la liste des partants d'une course."""
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course introuvable")

    partants = (
        db.query(Partant)
        .filter(Partant.course_id == course_id, Partant.non_partant == False)
        .order_by(Partant.numero_partant)
        .all()
    )

    return {
        "course_id": course_id,
        "date": str(course.date_course),
        "partants_actifs": len(partants),
        "partants": [
            {
                "id": p.id,
                "numero": p.numero_partant,
                "cheval_id": p.cheval_id,
                "cheval": p.cheval.nom if p.cheval else None,
                "jockey_id": p.jockey_id,
                "jockey": f"{p.jockey.nom}" if p.jockey else None,
                "cote": p.cote_depart,
            }
            for p in partants
        ],
    }
