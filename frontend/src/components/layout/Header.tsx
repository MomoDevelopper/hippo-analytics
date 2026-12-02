"use client";
/**
 * En-tête de l'application avec indicateur de synchronisation.
 */
import { useQuery } from "@tanstack/react-query";
import { RefreshCw, Wifi, WifiOff } from "lucide-react";
import { syncApi } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import type { SyncStatus } from "@/types";

export function Header() {
  const { data, isLoading, isError } = useQuery<{ data: SyncStatus }>({
    queryKey: ["sync-status"],
    queryFn: () => syncApi.statut(),
    refetchInterval: 30_000, // Rafraîchit toutes les 30 secondes
    retry: 2,
  });

  const sync = data?.data;
  const estOk =
    sync?.statut === "succès" ||
    sync?.statut === "en_cours" ||
    sync?.statut === "jamais_executé";

  return (
    <header className="bg-white border-b border-gray-200 px-6 py-3 flex items-center justify-between shrink-0">
      <div>
        <p className="text-sm text-gray-500">
          Analyse hippique — PMU Burkina Faso (LONAB)
        </p>
      </div>

      {/* Indicateur de synchronisation */}
      <div className="flex items-center gap-3">
        {isLoading && (
          <div className="flex items-center gap-1.5 text-xs text-gray-400">
            <RefreshCw size={13} className="animate-spin" />
            <span>Connexion...</span>
          </div>
        )}

        {isError && (
          <div className="flex items-center gap-1.5 text-xs text-red-500">
            <WifiOff size={14} />
            <span>Backend hors ligne</span>
          </div>
        )}

        {sync && !isError && (
          <div className="flex items-center gap-2 text-xs text-gray-500">
            {sync.statut === "en_cours" ? (
              <RefreshCw size={14} className="text-hippo-600 animate-spin" />
            ) : estOk ? (
              <Wifi size={14} className="text-green-500" />
            ) : (
              <WifiOff size={14} className="text-red-400" />
            )}
            <span>
              Sync :{" "}
              {sync.statut === "en_cours"
                ? "synchronisation en cours..."
                : sync.statut === "jamais_executé"
                  ? "démarrage..."
                  : sync.derniere_execution
                    ? formatDateTime(sync.derniere_execution)
                    : "active"}
            </span>
          </div>
        )}

        <div
          className={`flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium ${
            isError
              ? "bg-red-50 text-red-700"
              : "bg-green-50 text-green-700"
          }`}
        >
          <span
            className={`w-1.5 h-1.5 rounded-full ${
              isError ? "bg-red-500" : "bg-green-500 animate-pulse"
            }`}
          />
          {isError ? "Déconnecté" : "Système actif"}
        </div>
      </div>
    </header>
  );
}
