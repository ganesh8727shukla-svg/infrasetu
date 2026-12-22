import type { AiDetection, Alert, RiskScore } from "@/types";
import { store } from "@/data/store";
import { riskLevel } from "@/utils/format";
import { getToken, isMock, mockResponse, request } from "./client";

export type ReportImageValidation = {
  status: "relevant" | "needs_review" | "not_relevant";
  message: string;
  detectedDefects: { detectionType: string; confidence: number }[];
};

export async function validateReportImage(
  file: File,
  issueType: string,
): Promise<ReportImageValidation> {
  if (isMock()) {
    return mockResponse({
      status: "needs_review",
      message: "Demo mode cannot inspect photos. An officer should review the image.",
      detectedDefects: [],
    });
  }

  const formData = new FormData();
  formData.append("file", file);
  formData.append("issueType", issueType);
  const baseUrl = (import.meta.env["VITE_API_BASE_URL"] as string | undefined) ?? "/api";
  const token = getToken();
  const response = await fetch(`${baseUrl.replace(/\/$/, "")}/ai/validate-report-image`, {
    method: "POST",
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: formData,
  });

  if (!response.ok) {
    let message = "Could not check this photo.";
    try {
      const data = await response.json();
      if (data?.detail) message = String(data.detail);
    } catch {
      // The API can return plain text when unavailable.
    }
    throw new Error(message);
  }

  return response.json();
}

export async function analyzeImage(payload: { assetId: string; imageUrl?: string }) {
  if (isMock()) {
    return mockResponse(
      {
        detectionType: "Pothole",
        confidence: 94,
        severity: "critical" as const,
      },
      1200,
    );
  }

  return request<{
    detections: AiDetection[];
    totalDetections: number;
  }>("/ai/analyze", {
    method: "POST",
    json: payload,
  });
}

export async function getDetections(assetId: string): Promise<AiDetection[]> {
  if (isMock()) {
    return mockResponse(store.getState().detections.filter((d) => d.assetId === assetId));
  }

  return request<AiDetection[]>(`/ai/detections/${assetId}`);
}

export async function getRisk(assetId: string): Promise<RiskScore> {
  if (isMock()) {
    const asset = store.getState().assets.find((a) => a.id === assetId);
    const score = asset?.riskScore ?? 0;

    return mockResponse({
      assetId,
      score,
      level: riskLevel(score),
      factors: [
        { label: "AI severity", value: "91" },
        { label: "Traffic exposure", value: "High" },
        {
          label: "Asset age",
          value: `${asset ? 2026 - asset.constructionYear : 0} years`,
        },
        { label: "Complaint volume", value: "14" },
      ],
      calculatedAt: new Date().toISOString(),
    });
  }

  return request<RiskScore>(`/risk/${assetId}`);
}

export async function getCriticalAlerts(): Promise<Alert[]> {
  if (isMock()) {
    return mockResponse(store.getState().alerts);
  }

  return request<Alert[]>("/risk/critical");
}
