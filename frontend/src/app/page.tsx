"use client";
/**
 * Tableau de bord principal — HIPPO ANALYTICS
 * Vue d'ensemble : stats, courses récentes/à venir, dernières prédictions, sync auto LONAB.
 */
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Gauge,
  Users,
  UserCheck,
  RefreshCw,
  TrendingUp,
  CalendarDays,
  Brain,
  Trophy,
} from "lucide-react";
import Link from "next/link";
import toast from "react-hot-toast";
import { statistiquesApi, coursesApi, syncApi } from "@/lib/api";
import { StatCard, SkeletonCard, BadgeStatut, MessageVide } from "@/components/ui";
import { formatDate, formatDateTime, libelleTypePari } from "@/lib/utils";
import type { StatistiquesGlobales, Course, SyncStatus } from "@/types";

export default function DashboardPage() {
  const queryClient = useQueryClient();

  const { data: statsData, isLoading: statsLoading } = useQuery<{ data: StatistiquesGlobales }>({
    queryKey: ["statistiques-globales"],
    queryFn: () => statistiquesApi.globales(),
    refetchInterval: 30_000,
  });

  const { data: coursesData, isLoading: coursesLoading } = useQuery<{ data: { courses: Course[] } }>({
    queryKey: ["courses-dashboard"],
    queryFn: () => coursesApi.lister({}),
    refetchInterval: 30_000,
  });

  const {
    data: syncData,
    isLoading: syncLoading,
    isError: syncError,
  } = useQuery<{ data: SyncStatus }>({
    queryKey: ["sync-status"],
    queryFn: () => syncApi.statut(),
    refetchInterval: 15_000,
  });

  const syncMutation = useMutation({
    mutationFn: () => syncApi.lancer(),
    onSuccess: () => {
      toast.success("Synchronisation LONAB lancée !");
      setTimeout(() => {
        queryClient.invalidateQueries({ queryKey: ["sync-status"] });
        queryClient.invalidateQueries({ queryKey: ["courses-dashboard"] });
        queryClient.invalidateQueries({ queryKey: ["statistiques-globales"] });
      }, 4000);
    },
    onError: () => toast.error("Impossible de joindre le backend"),
  });

  const stats = statsData?.data;
  const allCourses = coursesData?.data?.courses || [];
  const courses = allCourses.slice(0, 8);
  const sync = syncData?.data;

  const todayStr = new Date().toISOString().split("T")[0];
  const derniereArriveeCourse =
    allCourses.find((c) => c.date === todayStr && c.arrivee_numeros?.length) ||
    allCourses.find((c) => c.arrivee_numeros?.length);
  const prochainProgramme =
    allCourses.find((c) => c.date === todayStr && c.statut === "programmée") ||
    allCourses.find((c) => c.statut === "programmée") ||
    allCourses[0];

  return (
    <div className="space-y-6">
      {/* En-tête */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Tableau de bord</h1>
          <p className="text-gray-500 text-sm mt-1">
            {new Date().toLocaleDateString("fr-FR", {
              weekday: "long",
              day: "numeric",
              month: "long",
              year: "numeric",
            })}
          </p>
        </div>

        <button
          onClick={() => syncMutation.mutate()}
          disabled={syncMutation.isPending}
          className="btn-primary text-sm"
        >
          <RefreshCw size={15} className={syncMutation.isPending ? "animate-spin" : ""} />
          {syncMutation.isPending ? "Synchronisation..." : "Actualiser LONAB"}
        </button>
      </div>

      {/* Statistiques globales */}
      <section>
        <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-3">
          Aperçu général
        </h2>
        {statsLoading ? (
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            {[...Array(4)].map((_, i) => <SkeletonCard key={i} />)}
          </div>
        ) : (
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard
              titre="Chevaux enregistrés"
              valeur={stats?.base_de_donnees.total_chevaux ?? 0}
              icon={<Gauge size={18} />}
              couleur="blue"
            />
            <StatCard
              titre="Jockeys actifs"
              valeur={stats?.base_de_donnees.total_jockeys ?? 0}
              icon={<Users size={18} />}
              couleur="green"
            />
            <StatCard
              titre="Entraîneurs"
              valeur={stats?.base_de_donnees.total_entraineurs ?? 0}
              icon={<UserCheck size={18} />}
              couleur="yellow"
            />
            <StatCard
              titre="Pronostics générés"
              valeur={stats?.moteur_prediction.pronostics_generes ?? 0}
              icon={<Brain size={18} />}
              couleur="gray"
            />
          </div>
        )}
      </section>

      {/* Mise en avant : Arrivée du jour, Prédiction du jour & Programme */}
      {(derniereArriveeCourse || prochainProgramme) && (
        <section className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {derniereArriveeCourse && (
            <Link
              href={`/courses/${derniereArriveeCourse.id}`}
              className="card border-l-4 border-l-yellow-400 bg-yellow-50/40 hover:shadow-md transition-all"
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-yellow-700 flex items-center gap-1.5">
                  <Trophy size={14} />
                  {derniereArriveeCourse.date === todayStr
                    ? "Arrivée d'aujourd'hui"
                    : `Arrivée du ${formatDate(derniereArriveeCourse.date)}`}
                </span>
                <span className="text-xs text-hippo-600 font-medium">Détails →</span>
              </div>
              <p className="font-semibold text-gray-800 text-sm mb-2">
                {derniereArriveeCourse.hippodrome} · {derniereArriveeCourse.reunion} C{derniereArriveeCourse.numero}
              </p>
              <div className="flex items-center gap-1.5 flex-wrap">
                {derniereArriveeCourse.arrivee_numeros!.map((num, idx) => (
                  <span
                    key={`${num}-${idx}`}
                    className={`px-2.5 py-1 rounded-lg text-sm font-bold ${
                      idx === 0 ? "bg-yellow-400 text-yellow-950" :
                      idx === 1 ? "bg-gray-200 text-gray-800" :
                      idx === 2 ? "bg-orange-200 text-orange-900" :
                      "bg-white text-gray-800 border border-yellow-200"
                    }`}
                  >
                    {num}
                  </span>
                ))}
              </div>
            </Link>
          )}

          {prochainProgramme && prochainProgramme.top5_predit_numeros && (
            <Link
              href={`/courses/${prochainProgramme.id}`}
              className="card border-l-4 border-l-green-500 bg-green-50/30 hover:shadow-md transition-all"
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-green-700 flex items-center gap-1.5">
                  <Brain size={14} />
                  {libelleTypePari(prochainProgramme.type_pari, prochainProgramme.nb_places_pari)} — {prochainProgramme.date === todayStr ? "Aujourd'hui" : formatDate(prochainProgramme.date)}
                </span>
                <span className="text-xs text-hippo-600 font-medium">Analyse complète →</span>
              </div>
              <p className="font-semibold text-gray-800 text-sm mb-2">
                {prochainProgramme.hippodrome} · {prochainProgramme.reunion} C{prochainProgramme.numero}
              </p>
              <div className="flex items-center gap-1.5 flex-wrap">
                {prochainProgramme.top5_predit_numeros.map((num, idx) => (
                  <span
                    key={`pred-${num}-${idx}`}
                    className={`px-2.5 py-1 rounded-lg text-sm font-bold ${
                      idx === 0 ? "bg-green-600 text-white" :
                      "bg-white text-green-800 border border-green-200"
                    }`}
                  >
                    N°{num}
                  </span>
                ))}
              </div>
            </Link>
          )}

          {prochainProgramme && (
            <Link
              href="/programmes"
              className="card border-l-4 border-l-hippo-500 bg-blue-50/30 hover:shadow-md transition-all"
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-hippo-700 flex items-center gap-1.5">
                  <CalendarDays size={14} />
                  Programme {prochainProgramme.date === todayStr ? "du jour" : `du ${formatDate(prochainProgramme.date)}`}
                </span>
                <span className="text-xs text-hippo-600 font-medium">Voir les partants →</span>
              </div>
              <p className="font-semibold text-gray-900 text-sm">
                {prochainProgramme.hippodrome} — {prochainProgramme.reunion} C{prochainProgramme.numero}
              </p>
              <p className="text-xs text-gray-500 mt-2">
                {prochainProgramme.distance ? `${prochainProgramme.distance} m` : "Distance N/D"} ·{" "}
                {prochainProgramme.nombre_partants ?? "?"} partants
                {prochainProgramme.a_prediction ? " · Pronostic IA prêt ✓" : ""}
              </p>
            </Link>
          )}
        </section>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Courses LONAB récentes & à venir */}
        <div className="lg:col-span-2 card">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <CalendarDays size={18} className="text-hippo-600" />
              <h2 className="font-semibold text-gray-800">Courses récentes & à venir (LONAB)</h2>
            </div>
            <Link href="/courses" className="text-xs text-hippo-600 hover:underline">
              Voir toutes →
            </Link>
          </div>

          {coursesLoading ? (
            <div className="space-y-2">
              {[...Array(3)].map((_, i) => (
                <div key={i} className="h-12 bg-gray-100 animate-pulse rounded-lg" />
              ))}
            </div>
          ) : courses.length === 0 ? (
            <div className="py-4 text-center space-y-3">
              <MessageVide texte="Aucune course en base pour le moment — la synchronisation automatique récupère les programmes LONAB." />
              <button
                onClick={() => syncMutation.mutate()}
                disabled={syncMutation.isPending}
                className="btn-secondary text-xs"
              >
                Synchroniser maintenant
              </button>
            </div>
          ) : (
            <div className="space-y-2">
              {courses.map((course) => (
                <Link
                  key={course.id}
                  href={`/courses/${course.id}`}
                  className="flex items-center justify-between p-3 rounded-lg border border-gray-100 hover:bg-blue-50/50 transition-colors group"
                >
                  <div className="flex items-center gap-3">
                    <span className="w-8 h-8 rounded-full bg-hippo-100 text-hippo-700 text-xs font-bold flex items-center justify-center">
                      C{course.numero}
                    </span>
                    <div>
                      <p className="text-sm font-medium text-gray-800 group-hover:text-hippo-700">
                        {course.hippodrome}
                      </p>
                      <p className="text-xs text-gray-400">
                        {formatDate(course.date)} ·{" "}
                        {course.distance ? `${course.distance}m` : "Distance N/D"} ·{" "}
                        {course.nombre_partants ?? "?"} partants
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {course.arrivee_numeros && course.arrivee_numeros.length > 0 && (
                      <span className="text-[11px] bg-yellow-100 text-yellow-800 px-2 py-0.5 rounded-full font-bold">
                        ARR: {course.arrivee_numeros.join("-")}
                      </span>
                    )}
                    {course.top5_predit_numeros && course.top5_predit_numeros.length > 0 ? (
                      <span className="text-[11px] bg-green-50 text-green-700 px-2 py-0.5 rounded-full font-bold">
                        IA: {course.top5_predit_numeros.join("-")}
                      </span>
                    ) : course.a_prediction ? (
                      <span className="text-[11px] bg-green-50 text-green-700 px-2 py-0.5 rounded-full font-medium">
                        IA prête
                      </span>
                    ) : null}
                    <BadgeStatut statut={course.statut} />
                  </div>
                </Link>
              ))}
            </div>
          )}
        </div>

        {/* Panneau de droite : Sync + Performances */}
        <div className="space-y-4">
          {/* Synchronisation autonome */}
          <div className="card">
            <div className="flex items-center gap-2 mb-3">
              <RefreshCw size={16} className="text-hippo-600" />
              <h3 className="font-semibold text-gray-800 text-sm">Synchronisation LONAB</h3>
            </div>
            {syncLoading ? (
              <p className="text-xs text-gray-400">Connexion au backend...</p>
            ) : syncError ? (
              <p className="text-xs text-red-500">
                ⚠️ Backend inaccessible — vérifiez la connexion API.
              </p>
            ) : sync ? (
              <div className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <span className="text-gray-500">Statut</span>
                  <span className={
                    sync.statut === "succès" ? "text-green-600 font-medium" :
                    sync.statut === "en_cours" ? "text-hippo-600 font-medium" :
                    sync.statut === "source_indisponible" ? "text-orange-500" :
                    sync.statut === "jamais_executé" ? "text-gray-500" :
                    "text-red-500"
                  }>
                    {sync.statut === "en_cours" ? "🔄 En cours..." :
                     sync.statut === "jamais_executé" ? "Initialisation..." :
                     sync.statut === "succès" ? "✓ OK" :
                     sync.statut === "source_indisponible" ? "Source indisponible" :
                     sync.statut}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-500">Dernière sync</span>
                  <span className="text-gray-700 text-xs">
                    {sync.derniere_execution ? formatDateTime(sync.derniere_execution) : "—"}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-500">Fichiers récupérés</span>
                  <span className="text-gray-700">{sync.fichiers_recuperes}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-500">Intervalle</span>
                  <span className="text-gray-700">Toutes les {sync.intervalle_heures}h</span>
                </div>
                {sync.erreur && (
                  <p className="text-xs text-red-500 mt-1">⚠️ {sync.erreur}</p>
                )}
              </div>
            ) : null}
            <Link
              href="/synchronisation"
              className="mt-3 w-full btn-secondary text-xs py-1.5 justify-center"
            >
              Gérer la synchronisation
            </Link>
          </div>

          {/* Performance du modèle */}
          <div className="card">
            <div className="flex items-center gap-2 mb-3">
              <TrendingUp size={16} className="text-hippo-600" />
              <h3 className="font-semibold text-gray-800 text-sm">Performance du modèle</h3>
            </div>
            {stats?.moteur_prediction.courses_evaluables === 0 ? (
              <p className="text-xs text-gray-400">
                En attente de courses évaluées avec arrivées officielles LONAB.
              </p>
            ) : (
              <div className="text-sm space-y-1">
                <p className="text-gray-600">{stats?.moteur_prediction.precision}</p>
                <p className="text-xs text-gray-400">
                  {stats?.moteur_prediction.courses_evaluables} course(s) évaluée(s)
                </p>
              </div>
            )}
            <Link
              href="/statistiques"
              className="mt-3 w-full btn-secondary text-xs py-1.5 justify-center"
            >
              Voir les statistiques
            </Link>
          </div>
        </div>
      </div>

      {/* Liens rapides */}
      <section>
        <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-3">
          Actions rapides
        </h2>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          {[
            { label: "Prédictions automatiques", href: "/predictions", icon: "🎯", desc: "Monte Carlo + IA" },
            { label: "Voir les hypothèses", href: "/hypotheses", icon: "📋", desc: "Top 50 ordonnés" },
            { label: "Historique & Arrivées", href: "/historique", icon: "✅", desc: "Résultats officiels LONAB" },
            { label: "Synchronisation LONAB", href: "/synchronisation", icon: "🔄", desc: "Collecte auto 6h" },
          ].map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="card hover:border-hippo-200 hover:shadow-md transition-all group cursor-pointer"
            >
              <p className="text-2xl mb-2">{item.icon}</p>
              <p className="text-sm font-medium text-gray-800 group-hover:text-hippo-700">
                {item.label}
              </p>
              <p className="text-xs text-gray-400">{item.desc}</p>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
