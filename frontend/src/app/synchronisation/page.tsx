"use client";
/**
 * Page — Synchronisation autonome LONAB (programmes, arrivées & prédictions auto)
 */
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { RefreshCw, Wifi, WifiOff, Clock, Download, Server } from "lucide-react";
import { syncApi } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import { Spinner } from "@/components/ui";
import type { SyncStatus } from "@/types";

export default function SynchronisationPage() {
  const queryClient = useQueryClient();

  const { data, isError, refetch } = useQuery<{ data: SyncStatus }>({
    queryKey: ["sync-status"],
    queryFn: () => syncApi.statut(),
    refetchInterval: 10_000,
  });

  const mutation = useMutation({
    mutationFn: () => syncApi.lancer(),
    onSuccess: () => {
      toast.success("Synchronisation lancée ! Programmes, résultats et prédictions en cours...");
      setTimeout(() => {
        refetch();
        queryClient.invalidateQueries({ queryKey: ["courses"] });
        queryClient.invalidateQueries({ queryKey: ["statistiques-globales"] });
      }, 4000);
    },
    onError: () => toast.error("Erreur lors du lancement de la synchronisation"),
  });

  const sync = data?.data;
  const estOk = sync?.statut === "succès";
  const estEnCours = sync?.statut === "en_cours";
  const estIndisponible = sync?.statut === "source_indisponible";

  return (
    <div className="space-y-6 max-w-3xl mx-auto">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
          <RefreshCw size={24} className="text-hippo-600" /> Synchronisation autonome
        </h1>
        <p className="text-gray-500 text-sm mt-1">
          Le système collecte automatiquement les programmes, les arrivées officielles LONAB
          et génère les prédictions sans import manuel.
        </p>
      </div>

      {/* Statut principal */}
      <div className={`card border-l-4 ${
        isError ? "border-l-red-500 bg-red-50" :
        estOk ? "border-l-green-500 bg-green-50" :
        estEnCours ? "border-l-hippo-500 bg-blue-50" :
        estIndisponible ? "border-l-orange-400 bg-orange-50" :
        sync?.statut === "jamais_executé" ? "border-l-gray-300 bg-gray-50" :
        "border-l-red-400 bg-red-50"
      }`}>
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            {isError ? (
              <WifiOff size={28} className="text-red-500" />
            ) : estEnCours ? (
              <RefreshCw size={28} className="text-hippo-600 animate-spin" />
            ) : estOk ? (
              <Wifi size={28} className="text-green-500" />
            ) : (
              <WifiOff size={28} className={estIndisponible ? "text-orange-400" : "text-red-400"} />
            )}
            <div>
              <p className="font-semibold text-gray-800 text-lg">
                {isError ? "Impossible de joindre le backend" :
                 estEnCours ? "Synchronisation en cours..." :
                 sync?.statut === "jamais_executé" ? "Synchronisation initiale programmée..." :
                 estOk ? "Synchronisation active ✓" :
                 estIndisponible ? "Source LONAB temporairement indisponible" :
                 `Statut : ${sync?.statut ?? "inconnu"}`}
              </p>
              {sync?.erreur && (
                <p className="text-sm text-red-600 mt-0.5">⚠️ {sync.erreur}</p>
              )}
            </div>
          </div>
          <button
            onClick={() => mutation.mutate()}
            disabled={mutation.isPending || estEnCours}
            className="btn-primary shrink-0"
          >
            {mutation.isPending || estEnCours ? (
              <><Spinner size={16} /> En cours...</>
            ) : (
              <><RefreshCw size={16} /> Synchroniser maintenant</>
            )}
          </button>
        </div>
      </div>

      {/* Détails de synchronisation */}
      {sync && (
        <div className="grid grid-cols-2 lg:grid-cols-3 gap-4">
          <div className="card">
            <div className="flex items-center gap-2 text-gray-500 mb-2">
              <Clock size={16} />
              <span className="text-sm font-medium">Dernière exécution</span>
            </div>
            <p className="text-lg font-bold text-gray-800">
              {sync.derniere_execution ? formatDateTime(sync.derniere_execution) : "En cours"}
            </p>
          </div>
          <div className="card">
            <div className="flex items-center gap-2 text-gray-500 mb-2">
              <Download size={16} />
              <span className="text-sm font-medium">Fichiers récupérés</span>
            </div>
            <p className="text-lg font-bold text-gray-800">{sync.fichiers_recuperes}</p>
            <p className="text-xs text-gray-400">programmes & résultats LONAB</p>
          </div>
          <div className="card">
            <div className="flex items-center gap-2 text-gray-500 mb-2">
              <RefreshCw size={16} />
              <span className="text-sm font-medium">Prédictions auto</span>
            </div>
            <p className="text-lg font-bold text-gray-800">{sync.predictions_generees ?? 0}</p>
            <p className="text-xs text-gray-400">générées automatiquement</p>
          </div>
          <div className="card">
            <div className="flex items-center gap-2 text-gray-500 mb-2">
              <Download size={16} />
              <span className="text-sm font-medium">Courses importées</span>
            </div>
            <p className="text-lg font-bold text-gray-800">{sync.programmes_importes ?? 0}</p>
          </div>
          <div className="card">
            <div className="flex items-center gap-2 text-gray-500 mb-2">
              <Download size={16} />
              <span className="text-sm font-medium">Arrivées enregistrées</span>
            </div>
            <p className="text-lg font-bold text-gray-800">{sync.resultats_importes ?? 0}</p>
          </div>
          <div className="card">
            <div className="flex items-center gap-2 text-gray-500 mb-2">
              <Clock size={16} />
              <span className="text-sm font-medium">Intervalle de sync</span>
            </div>
            <p className="text-lg font-bold text-gray-800">Toutes les {sync.intervalle_heures}h</p>
          </div>
        </div>
      )}

      {/* Source */}
      <div className="card">
        <div className="flex items-center gap-2 mb-3">
          <Server size={18} className="text-hippo-600" />
          <h2 className="font-semibold text-gray-800">Source de données</h2>
        </div>
        <div className="space-y-2 text-sm">
          <div className="flex justify-between py-2 border-b border-gray-100">
            <span className="text-gray-500">URL principale</span>
            <a href="https://www.lonab.bf/programme-pmub" target="_blank" rel="noopener noreferrer"
               className="text-hippo-600 hover:underline font-medium">
              www.lonab.bf/programme-pmub
            </a>
          </div>
          <div className="flex justify-between py-2 border-b border-gray-100">
            <span className="text-gray-500">Résultats officiels</span>
            <a href="https://www.lonab.bf/resultats-gains-pmub" target="_blank" rel="noopener noreferrer"
               className="text-hippo-600 hover:underline font-medium">
              www.lonab.bf/resultats-gains-pmub
            </a>
          </div>
          <div className="flex justify-between py-2">
            <span className="text-gray-500">Type de collecte</span>
            <span className="text-gray-700">Programmes + Arrivées + Prédictions automatiques</span>
          </div>
        </div>
      </div>

      {/* Explication du mode autonome */}
      <div className="card bg-blue-50 border-blue-100">
        <h3 className="font-semibold text-blue-800 mb-2">🔄 Mode 100% autonome</h3>
        <p className="text-sm text-blue-700 mb-3">
          Même si vous ne vous connectez pas pendant plusieurs jours, le système exécute automatiquement :
        </p>
        <ul className="text-sm text-blue-700 space-y-1.5">
          <li>✅ Collecte des nouveaux programmes PMU'B sur lonab.bf</li>
          <li>✅ Collecte des arrivées et résultats officiels pour alimenter l'historique</li>
          <li>✅ Génération automatique des prédictions Monte Carlo sur chaque course</li>
          <li>✅ Verrouillage automatique des pronostics dès la publication des résultats</li>
        </ul>
      </div>
    </div>
  );
}
