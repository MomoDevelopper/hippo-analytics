"use client";
/**
 * Page — Liste des courses hippiques (synchronisées automatiquement depuis LONAB)
 */
import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import toast from "react-hot-toast";
import { CalendarDays, Filter, RefreshCw } from "lucide-react";
import { coursesApi, syncApi } from "@/lib/api";
import { BadgeStatut, MessageVide, Skeleton } from "@/components/ui";
import { formatDate, libelleTypePari } from "@/lib/utils";
import type { Course } from "@/types";

export default function CoursesPage() {
  const [dateFiltre, setDateFiltre] = useState("");
  const [statutFiltre, setStatutFiltre] = useState("");
  const queryClient = useQueryClient();

  const { data, isLoading } = useQuery<{ data: { courses: Course[]; total: number } }>({
    queryKey: ["courses", dateFiltre, statutFiltre],
    queryFn: () => coursesApi.lister({
      date_course: dateFiltre || undefined,
      statut: statutFiltre || undefined,
    }),
    refetchInterval: 30_000,
  });

  const syncMutation = useMutation({
    mutationFn: () => syncApi.lancer(),
    onSuccess: () => {
      toast.success("Synchronisation LONAB lancée !");
      setTimeout(() => {
        queryClient.invalidateQueries({ queryKey: ["courses"] });
      }, 4000);
    },
    onError: () => toast.error("Erreur lors de la synchronisation"),
  });

  const courses = data?.data?.courses ?? [];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Courses</h1>
          <p className="text-gray-500 text-sm mt-1">
            {data?.data?.total ?? 0} course(s) synchronisée(s) depuis LONAB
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

      {/* Filtres */}
      <div className="card flex flex-wrap gap-4">
        <div className="flex items-center gap-2">
          <CalendarDays size={16} className="text-gray-400" />
          <input
            type="date"
            value={dateFiltre}
            onChange={(e) => setDateFiltre(e.target.value)}
            className="text-sm border border-gray-200 rounded-lg px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-hippo-300"
          />
        </div>
        <div className="flex items-center gap-2">
          <Filter size={16} className="text-gray-400" />
          <select
            value={statutFiltre}
            onChange={(e) => setStatutFiltre(e.target.value)}
            className="text-sm border border-gray-200 rounded-lg px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-hippo-300"
          >
            <option value="">Tous les statuts</option>
            <option value="programmée">Programmée</option>
            <option value="en_cours">En cours</option>
            <option value="terminée">Terminée</option>
            <option value="annulée">Annulée</option>
          </select>
        </div>
        <button
          onClick={() => { setDateFiltre(""); setStatutFiltre(""); }}
          className="btn-secondary text-xs py-1.5"
        >
          Réinitialiser
        </button>
      </div>

      {/* Tableau des courses */}
      <div className="card p-0 overflow-hidden">
        {isLoading ? (
          <div className="p-6 space-y-3">
            {[...Array(5)].map((_, i) => <Skeleton key={i} className="h-14 w-full" />)}
          </div>
        ) : courses.length === 0 ? (
          <div className="p-6">
            <MessageVide texte="Aucune course trouvée pour ces filtres. Cliquez sur « Synchroniser LONAB » pour récupérer les dernières courses." />
          </div>
        ) : (
          <table className="table-hippo">
            <thead>
              <tr>
                <th>N°</th>
                <th>Date</th>
                <th>Hippodrome</th>
                <th>Réunion</th>
                <th>Distance</th>
                <th>Pari</th>
                <th>Partants</th>
                <th>Statut</th>
                <th>Arrivée</th>
                <th>IA</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {courses.map((course) => (
                <tr key={course.id}>
                  <td className="font-bold text-hippo-700">C{course.numero}</td>
                  <td>{formatDate(course.date)}</td>
                  <td className="font-medium">{course.hippodrome}</td>
                  <td>{course.reunion}</td>
                  <td>{course.distance ? `${course.distance} m` : "—"}</td>
                  <td>
                    <span className="text-xs bg-blue-50 text-blue-700 px-2 py-0.5 rounded-full font-medium">
                      {libelleTypePari(course.type_pari, course.nb_places_pari)}
                    </span>
                  </td>
                  <td>{course.nombre_partants ?? "—"}</td>
                  <td><BadgeStatut statut={course.statut} /></td>
                  <td>
                    {course.arrivee_numeros && course.arrivee_numeros.length > 0 ? (
                      <span className="text-xs font-bold bg-yellow-100 text-yellow-800 px-2 py-0.5 rounded-md">
                        {course.arrivee_numeros.join("-")}
                      </span>
                    ) : (
                      <span className="text-xs text-gray-400">—</span>
                    )}
                  </td>
                  <td>
                    {course.top5_predit_numeros && course.top5_predit_numeros.length > 0 ? (
                      <span className="text-xs text-green-700 bg-green-50 px-2 py-0.5 rounded-full font-bold">
                        {course.top5_predit_numeros.join("-")}
                      </span>
                    ) : course.a_prediction ? (
                      <span className="text-xs text-green-700 bg-green-50 px-2 py-0.5 rounded-full font-medium">
                        Prête
                      </span>
                    ) : (
                      <span className="text-xs text-gray-400">—</span>
                    )}
                  </td>
                  <td>
                    <Link
                      href={`/courses/${course.id}`}
                      className="text-xs text-hippo-600 hover:underline font-medium"
                    >
                      Voir →
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
