import type { WorkOrder } from "@/types";
import { store, submitRepairEvidence, updateWorkOrderRecord } from "@/data/store";
import { isMock, mockResponse, request } from "./client";

export async function listWorkOrders(
  filters: { contractorId?: string } = {},
): Promise<WorkOrder[]> {
  if (isMock()) {
    const rows = store.getState().workOrders;
    return mockResponse(
      filters.contractorId ? rows.filter((w) => w.contractorId === filters.contractorId) : rows,
    );
  }
  const params = new URLSearchParams();
  if (filters.contractorId) params.set("contractorId", filters.contractorId);
  return request<WorkOrder[]>(`/work-orders${params.size ? `?${params}` : ""}`);
}

export async function getWorkOrder(id: string): Promise<WorkOrder> {
  if (isMock()) {
    const wo = store.getState().workOrders.find((w) => w.id === id);
    if (!wo) throw new Error("Work order not found");
    return mockResponse(wo);
  }
  return request<WorkOrder>(`/work-orders/${id}`);
}

export async function createWorkOrder(payload: Partial<WorkOrder>): Promise<WorkOrder | null> {
  if (isMock()) return mockResponse(null);
  return request<WorkOrder>("/work-orders", { method: "POST", json: payload });
}

export async function updateWorkOrder(id: string, payload: Partial<WorkOrder>): Promise<WorkOrder> {
  if (isMock()) {
    return mockResponse(updateWorkOrderRecord(id, payload));
  }
  return request<WorkOrder>(`/work-orders/${id}`, { method: "PUT", json: payload });
}

export async function beginWork(id: string) {
  return updateWorkOrder(id, { status: "In Progress" });
}

export async function submitEvidence(
  id: string,
  payload: {
    afterImage: string;
    afterLatitude: number;
    afterLongitude: number;
    afterAccuracyM: number;
    workQuantity: number;
    workUnit: string;
    actualMaterials: string;
    notes?: string | undefined;
  },
) {
  if (isMock()) {
    submitRepairEvidence(id, payload);
    const updated = store.getState().workOrders.find((w) => w.id === id);
    if (!updated) throw new Error("Work order not found");
    return mockResponse(updated);
  }
  return updateWorkOrder(id, payload);
}

export async function finaliseVerification(
  id: string,
  decision: "Verified" | "Rejected",
  reason = "",
) {
  return updateWorkOrder(id, { verificationStatus: decision, verificationReason: reason });
}
