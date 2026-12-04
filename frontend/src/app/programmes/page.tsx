"use client";
/**
 * Page — Programme du jour & Programmes officiels LONAB
 */
import { useState, useEffect } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import toast from "react-hot-toast";
import { CalendarDays, RefreshCw, Trophy, Brain, ArrowRight } from "lucide-react";
import { coursesApi, syncApi } from "@/lib/api";
import { BadgeStatut, MessageVide, Skeleton } from "@/components/ui";
import { formatDate, formatCote, libelleTypePari } from "@/lib/utils";
import type { Course } from "@/types";

export default function ProgrammesPage() {
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<number | null>(null);

  const { data: listData, isLoading: listLoading } = useQuery<{ data: { courses: Course[] } }>({
    queryKey: ["courses-programmes"],
    queryFn: () => coursesApi.lister({}),
    refetchInterval: 30_000,
  });

  const courses = listData?.data?.courses ?? [];

  useEffect(() => {
    if (!selectedId && courses.length > 0) {
      const todayStr = new Date().toISOString().split("T")[0];
      const courseJour = courses.find((c) => c.date === todayStr);
      const prochain = courses.find((c) => c.statut === "programmée");
      setSelectedId((courseJour ?? prochain ?? courses[0]).id);
    }
  }, [courses, selectedId]);

  const { data: detailData, isLoading: detailLoading } = useQuery<{ data: Course }>({
    queryKey: ["course-detail-prog", selectedId],
    queryFn: () => coursesApi.detail(selectedId!),
    enabled: selectedId !== null,
  });

  const syncMutation = useMutation({
    mutationFn: () => syncApi.lancer(),
    onSuccess: () => {
      toast.success("Synchronisation LONAB lancée !");
      setTimeout(() => {
        queryClient.invalidateQueries({ queryKey: ["courses-programmes"] });
        queryClient.invalidateQueries({ queryKey: ["course-detail-prog"] });
      }, 4000);
    },
    onError: () => toast.error("Erreur lors de la synchronisation"),
  });

  const courseDetail = detailData?.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
            <CalendarDays size={24} className="text-hippo-600" /> Programmes officiels LONAB
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            Journaux hippiques PMU&apos;B, partants et arrivées collectés automatiquement sur lonab.bf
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

      {listLoading ? (
        <Skeleton className="h-40 rounded-xl" />
      ) : courses.length === 0 ? (
        <div className="card">
          <MessageVide texte="Aucun programme synchronisé pour l'instant. Cliquez sur « Synchroniser LONAB »." />
        </div>
      ) : (
        <>
          {/* Sélecteur de programme par date */}
          <div className="flex gap-2 overflow-x-auto pb-2">
            {courses.map((c) => {
              const actif = c.id === selectedId;
              return (
                <button
                  key={c.id}
                  onClick={() => setSelectedId(c.id)}
                  className={`px-3.5 py-2 rounded-xl border text-left shrink-0 transition-all ${
                    actif
                      ? "bg-hippo-700 text-white border-hippo-700 shadow-sm"
                      : "bg-white text-gray-700 border-gray-200 hover:border-hippo-300"
                  }`}
                >
                  <p className="text-xs font-bold">{formatDate(c.date)}</p>
                  <p className={`text-xs truncate max-w-[140px] ${actif ? "text-hippo-100" : "text-gray-500"}`}>
                    {c.hippodrome}
                  </p>
                  <p className={`text-[11px] mt-0.5 ${actif ? "text-hippo-200" : "text-gray-400"}`}>
                    {c.statut === "terminée" && c.arrivee_numeros?.length
                      ? `ARR: ${c.arrivee_numeros.join("-")}`
                      : `${c.nombre_partants ?? "?"} partants`}
                  </p>
                </button>
              );
            })}
          </div>

          {/* Détail du programme sélectionné */}
          {detailLoading ? (
            <Skeleton className="h-64 rounded-xl" />
          ) : courseDetail ? (
            <div className="space-y-4">
              <div className="card flex flex-wrap items-center justify-between gap-4">
                <div>
                  <div className="flex items-center gap-2 mb-1 flex-wrap">
                    <span className="text-lg font-bold text-hippo-700">
                      {formatDate(courseDetail.date)} — {courseDetail.reunion} C{courseDetail.numero}
                    </span>
                    <span className="text-xs bg-blue-50 text-blue-700 px-2.5 py-0.5 rounded-full font-semibold">
                      {libelleTypePari(courseDetail.type_pari, courseDetail.nb_places_pari)}
                    </span>
                    <BadgeStatut statut={courseDetail.statut} />
                  </div>
                  <h2 className="text-xl font-bold text-gray-900">{courseDetail.hippodrome}</h2>
                  <p className="text-sm text-gray-500 mt-1">
                    {courseDetail.distance ? `${courseDetail.distance} m` : "Distance N/D"} ·{" "}
                    {courseDetail.partants?.length ?? 0} partants
                    {courseDetail.conditions ? ` · ${courseDetail.conditions}` : ""}
                  </p>
                </div>

                <Link href={`/courses/${courseDetail.id}`} className="btn-primary text-sm">
                  <Brain size={15} />
                  Voir prédiction IA & hypothèses
                  <ArrowRight size={15} />
                </Link>
              </div>

              {/* Prédiction IA adaptée au type de pari */}
              {courseDetail.top5_predit_numeros && courseDetail.top5_predit_numeros.length > 0 && (
                <div className="card bg-green-50/50 border-green-200 flex flex-wrap items-center justify-between gap-4">
                  <div className="flex items-center gap-3">
                    <Brain size={22} className="text-green-600 shrink-0" />
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wider text-green-700">
                        Prédiction IA — {libelleTypePari(courseDetail.type_pari, courseDetail.nb_places_pari)}
                      </p>
                      <div className="flex items-center gap-1.5 mt-1 flex-wrap">
                        {courseDetail.top5_predit_numeros.map((num, idx) => (
                          <span key={`pr-${num}-${idx}`} className="inline-flex items-center gap-1">
                            <span className={`px-2.5 py-1 rounded-lg text-sm font-bold ${
                              idx === 0 ? "bg-green-600 text-white" : "bg-white text-green-800 border border-green-200"
                            }`}>
                              N°{num}
                            </span>
                            {idx < courseDetail.top5_predit_numeros!.length - 1 && (
                              <span className="text-green-600 font-bold">-</span>
                            )}
                          </span>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* Arrivée officielle si disponible */}
              {courseDetail.arrivee_numeros && courseDetail.arrivee_numeros.length > 0 && (
                <div className="card bg-yellow-50 border-yellow-200 flex flex-wrap items-center justify-between gap-4">
                  <div className="flex items-center gap-3">
                    <Trophy size={24} className="text-yellow-600 shrink-0" />
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wider text-yellow-700">
                        Arrivée officielle LONAB
                      </p>
                      <div className="flex items-center gap-1.5 mt-1 flex-wrap">
                        {courseDetail.arrivee_numeros.map((num, idx) => (
                          <span key={`${num}-${idx}`} className="inline-flex items-center gap-1">
                            <span className={`px-2.5 py-1 rounded-lg text-sm font-bold ${
                              idx === 0 ? "bg-yellow-400 text-yellow-950" :
                              idx === 1 ? "bg-gray-200 text-gray-800" :
                              idx === 2 ? "bg-orange-200 text-orange-900" :
                              "bg-white text-gray-800 border border-yellow-200"
                            }`}>
                              N°{num}
                            </span>
                            {idx < courseDetail.arrivee_numeros!.length - 1 && (
                              <span className="text-yellow-600 font-bold">-</span>
                            )}
                          </span>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* Tableau des partants du programme */}
              <div className="card p-0 overflow-hidden">
                <table className="table-hippo">
                  <thead>
                    <tr>
                      <th>N°</th>
                      <th>Cheval</th>
                      <th>Driver / Jockey</th>
                      <th>Entraîneur</th>
                      <th>Musique</th>
                      <th>Cote</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(courseDetail.partants ?? []).map((p) => (
                      <tr key={p.id} className={p.non_partant ? "opacity-40 line-through" : ""}>
                        <td className="font-bold text-hippo-700 w-10">{p.numero}</td>
                        <td className="font-semibold">{p.cheval ?? "—"}</td>
                        <td className="text-gray-600">{p.jockey ?? "—"}</td>
                        <td className="text-gray-500 text-xs">{p.entraineur ?? "—"}</td>
                        <td>
                          <code className="text-xs bg-gray-100 px-1.5 py-0.5 rounded font-mono">
                            {p.musique ?? "—"}
                          </code>
                        </td>
                        <td className="font-medium">{p.cote ? formatCote(p.cote) : "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}
        </>
      )}
    </div>
  );
}
