import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { jsonInit, request } from "./client";
import type { AppStatus, ScoreBand } from "./types";

export interface Stats {
  total: number;
  average_match_rate: number;
  best_match_rate: number;
  by_status: Record<AppStatus, number>;
  by_band: Record<ScoreBand, number>;
}

export interface LineageItem {
  id: string;
  created_at: string;
  match_rate: number;
  band: ScoreBand;
}

export interface PurgeRequest {
  orphan_resumes: boolean;
  scans_older_than_days: number | null;
}

export interface PurgeResult {
  deleted_resumes: number;
  deleted_scans: number;
  freed_bytes: number;
}

export function getStats(): Promise<Stats> {
  return request<Stats>("/scans/stats");
}

export async function getLineage(id: string): Promise<LineageItem[]> {
  const r = await request<{ items: LineageItem[] }>(`/scans/${encodeURIComponent(id)}/lineage`);
  return r.items;
}

export function purge(body: PurgeRequest): Promise<PurgeResult> {
  return request<PurgeResult>("/maintenance/purge", jsonInit("POST", body));
}

// Keys start with "scans" so that invalidating ["scans"] refreshes them too.
export function useStats() {
  return useQuery({ queryKey: ["scans", "stats"], queryFn: getStats, staleTime: 30_000 });
}

export function useLineage(id: string, enabled: boolean) {
  return useQuery({
    queryKey: ["scans", "lineage", id],
    queryFn: () => getLineage(id),
    enabled,
    staleTime: 30_000,
  });
}

export function usePurge() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: purge,
    retry: false,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["scans"] });
      void qc.invalidateQueries({ queryKey: ["resumes"] });
    },
  });
}
