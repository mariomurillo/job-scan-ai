import { jsonInit, request } from "./client";
import type { ScanCreate, ScanList, ScanListParams, ScanPatch, ScanReport } from "./types";

export function createScan(body: ScanCreate): Promise<ScanReport> {
  return request<ScanReport>("/scans", jsonInit("POST", body));
}

export function getScan(id: string): Promise<ScanReport> {
  return request<ScanReport>(`/scans/${encodeURIComponent(id)}`);
}

export function listScans(params: ScanListParams = {}): Promise<ScanList> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== "") qs.set(k, String(v));
  }
  const s = qs.toString();
  return request<ScanList>("/scans" + (s ? `?${s}` : ""));
}

export function patchScan(id: string, body: ScanPatch): Promise<ScanReport> {
  return request<ScanReport>(`/scans/${encodeURIComponent(id)}`, jsonInit("PATCH", body));
}

export function deleteScan(id: string): Promise<void> {
  return request<void>(`/scans/${encodeURIComponent(id)}`, { method: "DELETE" });
}
