"use client";
/**
 * Page — Prédictions automatiques (générées depuis les programmes et arrivées LONAB)
 */
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import toast from "react-hot-toast";
import { Brain, ArrowRight, RefreshCw, CheckCircle2 } from "lucide-react";
import { coursesApi, syncApi } from "@/lib/api";
import { BadgeStatut, MessageVide, Skeleton } from "@/components/ui";
import { formatDate } from "@/lib/utils";
import type { Course } from "@/types";

export default function PredictionsPage() {
  const queryClient = useQueryClient();

  const { data, isLoading } = useQuery<{ data: { courses: Course[] } }>({
    queryKey: ["courses-predictions"],
    queryFn: () => coursesApi.lister({}),
    refetchInterval: 30_000,
  });

  const syncMutation = useMutation({
    mutationFn: () => syncApi.lancer(),
    onSuccess: () => {
      toast.success("Synchronisation LONAB + génération auto lancées !");
      setTimeout(() => {
        queryClient.invalidateQueries({ queryKey: ["courses-predictions"] });
        queryClient.invalidateQueries({ queryKey: ["sync-status"] });
      }, 4000);
    },
    onError: () => toast.error("Erreur de connexion au backend"),
  });

  const courses = data?.data?.courses ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
            <Brain size={24} className="text-hippo-600" /> Prédictions IA
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            Prédictions générées automatiquement à partir des programmes et arrivées officielles de LONAB
          </p>
        </div>

        <button
          onClick={() => syncMutation.mutate()}
          disabled={syncMutation.isPending}
          className="btn-primary text-sm"
        >
          <RefreshCw size={15} className={syncMutation.isPending ? "animate-spin" : ""} />
          {syncMutation.isPending ? "Synchronisation..." : "Synchroniser LONAB"}
        </button>
      </div>

      <div className="p-4 bg-hippo-50 rounded-xl border border-hippo-100 text-sm text-hippo-700">
        <p className="font-medium mb-1">🎯 Pipeline 100% automatique (aucun import requis)</p>
        <ol className="list-decimal list-inside space-y-1 text-hippo-600">
          <li>Collecte automatique des journaux hippiques et résultats officiels sur <strong>lonab.bf</strong></li>
          <li>Scoring des partants : performances historiques, musique, cote, jockey, entraîneur</li>
          <li>100 000 arrivées simulées automatiquement (Monte Carlo — modèle Plackett-Luce)</li>
          <li>Classement des meilleures hypothèses disponibles directement sur chaque course</li>
        </ol>
      </div>

      {isLoading ? (
        <div className="space-y-3">
          {[...Array(5)].map((_, i) => <Skeleton key={i} className="h-20 rounded-xl" />)}
        </div>
      ) : courses.length === 0 ? (
        <div className="card text-center py-6 space-y-4">
          <MessageVide texte="Aucune course synchronisée pour le moment. Cliquez ci-dessous pour récupérer les derniers programmes et arrivées depuis LONAB." />
          <div>
            <button
              onClick={() => syncMutation.mutate()}
              disabled={syncMutation.isPending}
              className="btn-primary"
            >
              <RefreshCw size={16} className={syncMutation.isPending ? "animate-spin" : ""} />
              Synchroniser avec LONAB maintenant
            </button>
          </div>
        </div>
      ) : (
        <div className="grid gap-3">
          {courses.map((course) => (
            <Link
              key={course.id}
              href={`/courses/${course.id}`}
              className="card hover:shadow-md hover:border-hippo-200 transition-all group flex items-center gap-4"
            >
              <div className="w-12 h-12 rounded-xl bg-hippo-100 text-hippo-700 flex items-center justify-center font-bold text-lg shrink-0">
                C{course.numero}
              </div>
              <div className="flex-1">
                <div className="flex flex-wrap items-center gap-2 mb-0.5">
                  <p className="font-semibold text-gray-800 group-hover:text-hippo-700">
                    {course.hippodrome}
                  </p>
                  <BadgeStatut statut={course.statut} />
                  {course.a_prediction && (
                    <span className="inline-flex items-center gap-1 text-xs bg-green-50 text-green-700 px-2 py-0.5 rounded-full font-medium">
                      <CheckCircle2 size={12} /> Prédiction prête
                    </span>
                  )}
                </div>
                <p className="text-sm text-gray-500">
                  {formatDate(course.date)} · {course.reunion} ·{" "}
                  {course.distance ? `${course.distance}m` : "Distance N/D"} ·{" "}
                  {course.nombre_partants ?? "?"} partants
                </p>
                {(course.top5_predit_numeros?.length || course.arrivee_numeros?.length) ? (
                  <div className="flex flex-wrap items-center gap-3 mt-2 text-xs">
                    {course.top5_predit_numeros && course.top5_predit_numeros.length > 0 && (
                      <div className="flex items-center gap-1">
                        <span className="font-medium text-green-700">Top 5 IA :</span>
                        {course.top5_predit_numeros.map((n, idx) => (
                          <span key={`p-${n}-${idx}`} className="px-1.5 py-0.5 rounded bg-green-100 text-green-800 font-bold">
                            {n}
                          </span>
                        ))}
                      </div>
                    )}
                    {course.arrivee_numeros && course.arrivee_numeros.length > 0 && (
                      <div className="flex items-center gap-1">
                        <span className="font-medium text-yellow-700">Arrivée :</span>
                        {course.arrivee_numeros.map((n, idx) => (
                          <span key={`a-${n}-${idx}`} className="px-1.5 py-0.5 rounded bg-yellow-100 text-yellow-800 font-bold">
                            {n}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ) : null}
              </div>
              <div className="flex items-center gap-2 text-hippo-600 text-sm font-medium">
                <Brain size={16} />
                {course.a_prediction ? "Voir la prédiction" : "Analyser"}
                <ArrowRight size={16} className="group-hover:translate-x-1 transition-transform" />
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
