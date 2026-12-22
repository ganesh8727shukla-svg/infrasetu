export type AssetType = "Road" | "Highway" | "Bridge" | "Flyover" | "Tunnel" | "Culvert";

export type RiskLevel = "healthy" | "moderate" | "high" | "critical";

export type AssetStatus =
  | "Operational"
  | "Under Observation"
  | "Repair Active"
  | "Awaiting Verification"
  | "Exception Review";

export interface Asset {
  id: string;
  assetCode: string;
  type: AssetType;
  name: string;
  location: string;
  latitude: number;
  longitude: number;
  district: string;
  constructionYear: number;
  lengthKm: number;
  contractorId: string;
  projectCost: string;
  healthScore: number;
  riskScore: number;
  status: AssetStatus;
  lastInspection: string;
}

export type ComplaintStatus =
  | "Reported"
  | "Under Assessment"
  | "AI Analysing"
  | "AI Analysed"
  | "Risk Assigned"
  | "Work Order Created"
  | "Resolved"
  | "Rejected";

export type IssueType =
  "Pothole" | "Crack" | "Waterlogging" | "Damaged barrier" | "Road surface damage" | "Other";

export interface Complaint {
  id: string;
  assetId: string;
  citizenId: string;
  imageUrl?: string | undefined;
  latitude: number;
  longitude: number;
  issueType: IssueType;
  description: string;
  aiStatus: "Pending" | "Analysing" | "Completed";
  riskScore: number | null;
  status: ComplaintStatus;
  submittedBy: string;
  createdAt: string;
  workOrderId?: string | undefined;
}

export interface AiDetection {
  id: string;
  assetId: string;
  imageUrl?: string | undefined;
  detectionType: string;
  confidence: number;
  severity: RiskLevel;
  createdAt: string;
}

export interface RiskScore {
  assetId: string;
  score: number;
  level: RiskLevel;
  factors: { label: string; value: string }[];
  calculatedAt: string;
}

export type WorkOrderStatus =
  "Pending" | "Assigned" | "In Progress" | "Verification" | "Completed" | "Exception Review";

export type Priority = "Critical" | "High" | "Moderate" | "Normal";

export interface WorkOrder {
  id: string;
  assetId: string;
  complaintId?: string | undefined;
  contractorId: string | null;
  issue: string;
  requiredAction: string;
  priority: Priority;
  status: WorkOrderStatus;
  riskScore: number | null;
  createdAt: string;
  deadline: string | null;
  beforeImage?: string | undefined;
  afterImage?: string | undefined;
  afterLatitude?: number | undefined;
  afterLongitude?: number | undefined;
  afterAccuracyM?: number | undefined;
  afterCapturedAt?: string | null | undefined;
  afterSha256?: string | null | undefined;
  plannedQuantity?: number | null | undefined;
  plannedUnit?: string | null | undefined;
  plannedMaterials?: string | null | undefined;
  workQuantity?: number | null | undefined;
  workUnit?: string | null | undefined;
  actualMaterials?: string | null | undefined;
  quantityChecked?: boolean | undefined;
  materialsChecked?: boolean | undefined;
  inspectionRequired?: boolean | undefined;
  inspectionStatus?: "Required" | "Passed" | "Failed" | "Not selected" | undefined;
  inspectionNote?: string | null | undefined;
  inspectionBy?: string | null | undefined;
  inspectionAt?: string | null | undefined;
  paymentReadiness?: "On hold" | "Ready for finance review" | undefined;
  startedAt?: string | null | undefined;
  completedAt?: string | null | undefined;
  assetLatitude?: number | undefined;
  assetLongitude?: number | undefined;
  notes?: string | undefined;
  verificationStatus:
    "Not started" | "Analysing" | "Verified" | "Rejected" | "Needs Review" | "Failed";
  verificationConfidence?: number | undefined;
  verificationReason?: string | null | undefined;
  verificationBy?: string | null | undefined;
  verifiedAt?: string | null | undefined;
}

export interface Contractor {
  id: string;
  name: string;
  licenseStatus: "ACTIVE" | "SUSPENDED" | "UNDER REVIEW";
  licenseNumber?: string | null | undefined;
  licenseReviewedAt?: string | null | undefined;
  licenseReviewedBy?: string | null | undefined;
  licenseReviewNote?: string | null | undefined;
  district: string;
  activeOrders: number;
  completedOrders: number;
  averageCompletionDays: number;
  performanceScore: number;
  verificationRate: number;
  repeatDamageRate: number;
}

export interface AuditLog {
  id: string;
  timestamp: string;
  assetId: string;
  actorType: "AUTOMATED SYSTEM" | "SYSTEM" | "CITIZEN" | "CONTRACTOR" | "OFFICER";
  actorId: string;
  eventType: string;
  description: string;
  systemDecision: string;
  metadata?:
    | {
        inputs?: { label: string; value: string }[] | undefined;
        outputs?: { label: string; value: string }[] | undefined;
        policy?: string | undefined;
        action?: string | undefined;
      }
    | undefined;
}

export interface SatelliteObservation {
  year: string;
  label: string;
  note: string;
  source?: string | undefined;
  imageryUrl?: string | undefined;
}

export interface SatelliteRecord {
  source?: string | null | undefined;
  isDemo?: boolean | undefined;
  assetId: string;
  developmentStatus: string | null;
  changeDetection: "Low" | "Moderate" | "High" | null;
  environmentalRisk: "Low" | "Moderate" | "High" | null;
  lastObservation: string | null;
  timeline: SatelliteObservation[];
}

export interface Alert {
  id: string;
  assetId: string;
  level: RiskLevel;
  riskScore: number;
  issue: string;
  aiConfidence: number;
  recommendedAction: string;
  createdAt: string;
  resolved: boolean;
  workOrderId?: string | undefined;
}

export interface MaintenanceEntry {
  assetId: string;
  date: string;
  type: string;
  detail: string;
}

export type UserRole = "admin" | "citizen" | "contractor";

export interface AppUser {
  id: string;
  name: string;
  role: UserRole;
  organisation: string;
}
