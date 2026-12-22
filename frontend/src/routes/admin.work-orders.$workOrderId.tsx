import { useEffect, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AlertTriangle, CheckCircle2, Loader2, Save, ShieldCheck, XCircle } from "lucide-react";
import { PageHeader } from "@/components/ui/page-header";
import { MetaItem, Section } from "@/components/ui/section";
import { StatePill, StatusBadge } from "@/components/ui/status-badge";
import { ErrorState, TableSkeleton } from "@/components/ui/states";
import { LifecycleTimeline } from "@/components/workorders/LifecycleTimeline";
import type { LifecycleStep, StepState } from "@/components/workorders/LifecycleTimeline";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { useContractors, useWorkOrder } from "@/hooks/useInfraData";
import { updateWorkOrder } from "@/api/workOrders";
import { formatDate, formatDateTime, riskLevel } from "@/utils/format";
import { seo } from "@/lib/seo";

export const Route = createFileRoute("/admin/work-orders/$workOrderId")({
  head: () =>
    seo(
      "Work order detail",
      "Lifecycle, assignment and repair verification for a maintenance work order.",
    ),
  component: WorkOrderDetailPage,
});

const STAGES = ["Pending", "Assigned", "In Progress", "Verification", "Completed"];

function distanceKm(lat1: number, lon1: number, lat2: number, lon2: number) {
  const radians = (degrees: number) => (degrees * Math.PI) / 180;
  const dLat = radians(lat2 - lat1);
  const dLon = radians(lon2 - lon1);
  const arc =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(radians(lat1)) * Math.cos(radians(lat2)) * Math.sin(dLon / 2) ** 2;
  return 6371 * 2 * Math.atan2(Math.sqrt(arc), Math.sqrt(1 - arc));
}

function WorkOrderDetailPage() {
  const { workOrderId } = Route.useParams();
  const queryClient = useQueryClient();
  const order = useWorkOrder(workOrderId);
  const contractors = useContractors();
  const [contractorId, setContractorId] = useState("");
  const [deadline, setDeadline] = useState("");
  const [priority, setPriority] = useState("Moderate");
  const [reviewReason, setReviewReason] = useState("");
  const [plannedQuantity, setPlannedQuantity] = useState("");
  const [plannedUnit, setPlannedUnit] = useState("");
  const [plannedMaterials, setPlannedMaterials] = useState("");
  const [quantityChecked, setQuantityChecked] = useState(false);
  const [materialsChecked, setMaterialsChecked] = useState(false);
  const [inspectionNote, setInspectionNote] = useState("");
  const [pending, setPending] = useState(false);

  useEffect(() => {
    if (!order.data) return;
    setContractorId(order.data.contractorId ?? "");
    setDeadline(order.data.deadline?.slice(0, 10) ?? "");
    setPriority(order.data.priority);
    setReviewReason(order.data.verificationReason ?? "");
    setPlannedQuantity(order.data.plannedQuantity?.toString() ?? "");
    setPlannedUnit(order.data.plannedUnit ?? "");
    setPlannedMaterials(order.data.plannedMaterials ?? "");
    setQuantityChecked(order.data.quantityChecked ?? false);
    setMaterialsChecked(order.data.materialsChecked ?? false);
    setInspectionNote(order.data.inspectionNote ?? "");
  }, [order.data]);

  async function refresh() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["work-order", workOrderId] }),
      queryClient.invalidateQueries({ queryKey: ["work-orders"] }),
      queryClient.invalidateQueries({ queryKey: ["complaints"] }),
      queryClient.invalidateQueries({ queryKey: ["assets"] }),
      queryClient.invalidateQueries({ queryKey: ["audit"] }),
    ]);
  }

  if (order.isError) return <ErrorState onRetry={() => void order.refetch()} />;
  if (order.isLoading || !order.data) return <TableSkeleton rows={4} cols={3} />;

  const w = order.data;
  const idx = Math.max(
    0,
    STAGES.indexOf(w.status === "Exception Review" ? "Verification" : w.status),
  );
  const steps: LifecycleStep[] = STAGES.map(
    (label, i) =>
      ({
        label,
        state: w.status === "Completed" || i < idx ? "done" : i === idx ? "current" : "todo",
      }) as {
        label: string;
        state: StepState;
      },
  );
  const needsReview = w.status === "Verification" || w.status === "Exception Review";

  async function saveAssignment(e: React.FormEvent) {
    e.preventDefault();
    setPending(true);
    try {
      await updateWorkOrder(w.id, {
        contractorId: contractorId || null,
        deadline: deadline || null,
        priority: priority as typeof w.priority,
        status: ["Pending", "Assigned"].includes(w.status)
          ? contractorId
            ? "Assigned"
            : "Pending"
          : undefined,
        plannedQuantity: plannedQuantity.trim() ? Number(plannedQuantity) : null,
        plannedUnit: plannedUnit.trim() || null,
        plannedMaterials: plannedMaterials.trim() || null,
      });
      await refresh();
      toast.success("Work order assignment saved");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not save assignment");
    } finally {
      setPending(false);
    }
  }

  async function review(decision: "Verified" | "Rejected") {
    if (decision === "Rejected" && reviewReason.trim().length < 5) {
      toast.error("Add a short reason so the contractor knows what needs correction.");
      return;
    }
    if (
      decision === "Verified" &&
      (!w.plannedQuantity ||
        !w.plannedUnit ||
        !w.plannedMaterials?.trim() ||
        !w.workQuantity ||
        !w.workUnit ||
        !w.actualMaterials?.trim())
    ) {
      toast.error(
        "Save the approved work scope and confirm the contractor reported quantity and materials first.",
      );
      return;
    }
    if (decision === "Verified" && (!quantityChecked || !materialsChecked)) {
      toast.error("Check the reported quantities and materials against the work order first.");
      return;
    }
    if (decision === "Verified" && w.inspectionRequired && w.inspectionStatus !== "Passed") {
      toast.error(
        "This sampled work order needs a passed independent site inspection before approval.",
      );
      return;
    }
    if (decision === "Verified" && reviewReason.trim().length < 10) {
      toast.error("Record the photo and site checks in a review note before approval.");
      return;
    }
    setPending(true);
    try {
      await updateWorkOrder(w.id, {
        verificationStatus: decision,
        verificationReason: reviewReason.trim(),
        quantityChecked,
        materialsChecked,
      });
      await refresh();
      toast.success(
        decision === "Verified"
          ? "Repair verified and case closed"
          : "Repair returned for corrective work",
      );
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not save verification decision");
    } finally {
      setPending(false);
    }
  }

  async function recordInspection(status: "Passed" | "Failed") {
    if (inspectionNote.trim().length < 10) {
      toast.error("Record what was checked at the site (at least 10 characters).");
      return;
    }
    setPending(true);
    try {
      await updateWorkOrder(w.id, {
        inspectionStatus: status,
        inspectionNote: inspectionNote.trim(),
      });
      await refresh();
      toast.success(
        status === "Passed"
          ? "Site inspection passed"
          : "Site inspection failed; payment remains on hold",
      );
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not record the inspection");
    } finally {
      setPending(false);
    }
  }

  async function reopen() {
    setPending(true);
    try {
      await updateWorkOrder(w.id, { status: "Exception Review" });
      await refresh();
      toast.success("Work order reopened for follow-up");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not reopen this work order");
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      <PageHeader
        title={`Work order ${w.id}`}
        subtitle={`${w.issue} · ${w.requiredAction}`}
        crumbs={[
          { label: "Admin", to: "/admin/dashboard" },
          { label: "Work Orders", to: "/admin/work-orders" },
          { label: w.id },
        ]}
        actions={
          <>
            <Button variant="outline" asChild>
              <Link to="/admin/assets/$assetId" params={{ assetId: w.assetId }}>
                View asset
              </Link>
            </Button>
            {w.contractorId && (
              <Button variant="outline" asChild>
                <Link
                  to="/admin/contractors/$contractorId"
                  params={{ contractorId: w.contractorId }}
                >
                  View contractor
                </Link>
              </Button>
            )}
            <Button asChild>
              <Link to="/contractor" search={{ workOrderId: w.id }}>
                Contractor view
              </Link>
            </Button>
          </>
        }
      />

      <div className="grid gap-5 xl:grid-cols-3">
        <Section title="Order details" className="xl:col-span-2" bodyClassName="space-y-4">
          <dl className="grid gap-4 sm:grid-cols-3">
            <MetaItem label="Asset" value={w.assetId} />
            <MetaItem label="Contractor" value={w.contractorId ?? "Unassigned"} />
            <MetaItem label="Priority" value={<StatePill>{w.priority}</StatePill>} />
            <MetaItem label="Created" value={formatDateTime(w.createdAt)} />
            <MetaItem label="Deadline" value={w.deadline ? formatDate(w.deadline) : "Not set"} />
            <MetaItem
              label="Risk"
              value={
                <StatusBadge
                  level={riskLevel(w.riskScore ?? 0)}
                  label={w.riskScore == null ? "—" : String(w.riskScore)}
                />
              }
            />
            <MetaItem label="Status" value={<StatePill>{w.status}</StatePill>} />
            <MetaItem label="AI verification" value={w.verificationStatus} />
            <MetaItem label="Officer review" value={w.verificationBy ?? "Not recorded"} />
            <MetaItem label="Payment readiness" value={w.paymentReadiness ?? "On hold"} />
            <MetaItem
              label="Site inspection"
              value={w.inspectionRequired ? w.inspectionStatus : "Not selected"}
            />
            <MetaItem
              label="AI confidence"
              value={w.verificationConfidence != null ? `${w.verificationConfidence}%` : "—"}
            />
          </dl>
          <p className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
            <span className="font-medium">Forensic screening: </span>Not configured. Upload hashes
            protect the stored file after receipt; they cannot establish that the photo was never
            edited before capture. Officer review and sampled site inspection remain required
            controls.
          </p>
          {w.verificationReason && (
            <p className="rounded-md bg-muted/50 p-3 text-sm">
              <span className="font-medium">Verification note: </span>
              {w.verificationReason}
            </p>
          )}
          {w.notes && (
            <p className="text-sm">
              <span className="text-muted-foreground">Contractor notes: </span>
              {w.notes}
            </p>
          )}
          {w.complaintId && (
            <p className="text-sm">
              <span className="text-muted-foreground">Originating complaint: </span>
              <Link
                to="/admin/complaints/$complaintId"
                params={{ complaintId: w.complaintId }}
                className="text-primary hover:underline"
              >
                {w.complaintId}
              </Link>
            </p>
          )}
        </Section>
        <Section title="Lifecycle">
          <LifecycleTimeline steps={steps} />
        </Section>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-2">
        <Section
          title="Assignment and deadline"
          description="Changes are recorded in the audit trail."
        >
          <form className="space-y-4" onSubmit={(e) => void saveAssignment(e)}>
            <div className="space-y-1.5">
              <Label htmlFor="contractor">Assigned contractor</Label>
              <Select
                value={contractorId || "unassigned"}
                onValueChange={(value) => setContractorId(value === "unassigned" ? "" : value)}
              >
                <SelectTrigger id="contractor">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="unassigned">Unassigned</SelectItem>
                  {(contractors.data ?? []).map((c) => (
                    <SelectItem
                      key={c.id}
                      value={c.id}
                      disabled={c.licenseStatus !== "ACTIVE" || !c.licenseNumber}
                    >
                      {c.name} · {c.district} · {c.licenseStatus}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="priority">Priority</Label>
                <Select value={priority} onValueChange={setPriority}>
                  <SelectTrigger id="priority">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {["Critical", "High", "Moderate", "Normal"].map((value) => (
                      <SelectItem key={value} value={value}>
                        {value}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="deadline">Target date</Label>
                <Input
                  id="deadline"
                  type="date"
                  value={deadline}
                  onChange={(e) => setDeadline(e.target.value)}
                />
              </div>
            </div>
            <div className="space-y-3 rounded-md border border-border p-3">
              <h3 className="text-sm font-semibold">Approved work scope for finance review</h3>
              <p className="text-xs text-muted-foreground">
                Set the quantity, unit and material specification that the contractor must report
                against this order.
              </p>
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="planned-quantity">Planned quantity</Label>
                  <Input
                    id="planned-quantity"
                    type="number"
                    min="0.01"
                    step="any"
                    value={plannedQuantity}
                    onChange={(event) => setPlannedQuantity(event.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="planned-unit">Unit</Label>
                  <Input
                    id="planned-unit"
                    value={plannedUnit}
                    onChange={(event) => setPlannedUnit(event.target.value)}
                    placeholder="m², tonnes, metres"
                    maxLength={50}
                  />
                </div>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="planned-materials">Approved materials / grade</Label>
                <Textarea
                  id="planned-materials"
                  rows={2}
                  value={plannedMaterials}
                  onChange={(event) => setPlannedMaterials(event.target.value)}
                  placeholder="Specify approved material and grade."
                />
              </div>
            </div>
            <Button
              type="submit"
              disabled={pending || contractors.isLoading || w.status === "Completed"}
            >
              {pending ? (
                <Loader2 className="mr-2 size-4 animate-spin" />
              ) : (
                <Save className="mr-2 size-4" />
              )}
              Save assignment and work scope
            </Button>
            {w.status === "Completed" && (
              <div className="space-y-2">
                <p className="text-xs text-muted-foreground">
                  This work order is closed. Reopen it if the repair needs follow-up.
                </p>
                <Button
                  type="button"
                  variant="outline"
                  disabled={pending}
                  onClick={() => void reopen()}
                >
                  Reopen for follow-up
                </Button>
              </div>
            )}
          </form>
        </Section>

        <Section
          title="Repair verification"
          description="AI results are advisory. An authorized officer makes the final decision."
        >
          {needsReview ? (
            <div className="space-y-4">
              <div className="rounded-md border border-border bg-muted/30 p-3 text-sm">
                <p className="font-medium">Review the evidence and AI recommendation</p>
                <p className="mt-1 text-muted-foreground">
                  The work order remains open until you approve the repair. Rejection returns it to
                  the contractor for corrective work. Compare the two scenes and check the reported
                  site distance; the AI and browser GPS are supporting signals, not proof of
                  authenticity.
                </p>
              </div>
              <div className="rounded-md border border-border p-3 text-sm">
                <h3 className="font-semibold">Reported scope and payment checks</h3>
                <dl className="mt-2 grid gap-2 sm:grid-cols-2">
                  <div>
                    <dt className="text-xs text-muted-foreground">Approved quantity</dt>
                    <dd>
                      {w.plannedQuantity ?? "Not set"} {w.plannedUnit ?? ""}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">Reported quantity</dt>
                    <dd>
                      {w.workQuantity ?? "Not submitted"} {w.workUnit ?? ""}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">Approved materials</dt>
                    <dd>{w.plannedMaterials ?? "Not set"}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">Reported materials</dt>
                    <dd>{w.actualMaterials ?? "Not submitted"}</dd>
                  </div>
                </dl>
                <div className="mt-3 space-y-2">
                  <label className="flex items-start gap-2">
                    <input
                      type="checkbox"
                      checked={quantityChecked}
                      onChange={(event) => setQuantityChecked(event.target.checked)}
                    />
                    <span>
                      Quantity and unit checked against approved scope / measurement record
                    </span>
                  </label>
                  <label className="flex items-start gap-2">
                    <input
                      type="checkbox"
                      checked={materialsChecked}
                      onChange={(event) => setMaterialsChecked(event.target.checked)}
                    />
                    <span>Materials and grade checked against approved scope and receipts</span>
                  </label>
                </div>
              </div>
              {w.inspectionRequired && (
                <div className="space-y-3 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm">
                  <p className="flex items-center gap-2 font-medium">
                    <ShieldCheck className="size-4" />
                    Random / risk-based independent site inspection required
                  </p>
                  <p className="text-xs">
                    Status: <strong>{w.inspectionStatus}</strong>
                    {w.inspectionBy ? ` · officer ${w.inspectionBy}` : ""}
                    {w.inspectionAt ? ` · ${formatDateTime(w.inspectionAt)}` : ""}A different
                    officer account must make the final approval after this pass.
                  </p>
                  <div className="space-y-1.5">
                    <Label htmlFor="inspection-note">Site visit note</Label>
                    <Textarea
                      id="inspection-note"
                      value={inspectionNote}
                      onChange={(event) => setInspectionNote(event.target.value)}
                      rows={3}
                      placeholder="Record what was physically inspected, measurements and any discrepancies."
                    />
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      disabled={pending || inspectionNote.trim().length < 10}
                      onClick={() => void recordInspection("Passed")}
                    >
                      Record inspection passed
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      disabled={pending || inspectionNote.trim().length < 10}
                      onClick={() => void recordInspection("Failed")}
                    >
                      <AlertTriangle className="mr-2 size-4" />
                      Record inspection failed
                    </Button>
                  </div>
                </div>
              )}
              <div className="space-y-1.5">
                <Label htmlFor="review-reason">Review note</Label>
                <Textarea
                  id="review-reason"
                  value={reviewReason}
                  onChange={(e) => setReviewReason(e.target.value)}
                  rows={3}
                  placeholder="For approval, describe the scene and site checks performed."
                />
              </div>
              <div className="flex flex-wrap gap-2">
                <Button
                  disabled={
                    pending ||
                    !w.beforeImage ||
                    !w.afterImage ||
                    !w.plannedQuantity ||
                    !w.plannedUnit ||
                    !w.plannedMaterials?.trim() ||
                    !w.workQuantity ||
                    !w.workUnit ||
                    !w.actualMaterials?.trim() ||
                    !quantityChecked ||
                    !materialsChecked ||
                    (w.inspectionRequired && w.inspectionStatus !== "Passed")
                  }
                  onClick={() => void review("Verified")}
                >
                  <CheckCircle2 className="mr-2 size-4" />
                  Approve repair
                </Button>
                <Button
                  variant="outline"
                  disabled={pending}
                  onClick={() => void review("Rejected")}
                >
                  <XCircle className="mr-2 size-4" />
                  Return for correction
                </Button>
              </div>
              {(!w.beforeImage || !w.afterImage) && (
                <p className="text-xs text-muted-foreground">
                  Both before and after photos are required to approve this work order.
                </p>
              )}
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">
              {w.status === "Completed"
                ? "This repair was verified and closed."
                : "Verification actions appear after the contractor submits repair evidence."}
            </p>
          )}
        </Section>
      </div>

      <Section
        className="mt-5"
        title="Repair evidence"
        description="Before and after photos submitted by the contractor."
      >
        <div className="grid gap-4 sm:grid-cols-2">
          {(["beforeImage", "afterImage"] as const).map((key) => (
            <figure key={key} className="rounded-lg border border-border p-3">
              <figcaption className="mb-2 text-xs font-medium tracking-wide text-muted-foreground uppercase">
                {key === "beforeImage" ? "Before" : "After"}
              </figcaption>
              {w[key] ? (
                <img
                  src={w[key]}
                  alt={`${key === "beforeImage" ? "Before" : "After"} repair evidence for ${w.id}`}
                  className="h-48 w-full rounded-md object-cover"
                  loading="lazy"
                />
              ) : (
                <div className="flex h-48 items-center justify-center rounded-md bg-muted text-sm text-muted-foreground">
                  Not submitted
                </div>
              )}
            </figure>
          ))}
        </div>
        {w.afterImage && (
          <p className="mt-3 rounded-md bg-muted/50 p-3 text-xs text-muted-foreground">
            {w.afterCapturedAt && w.afterLatitude != null && w.afterLongitude != null ? (
              <>
                Site capture recorded {formatDateTime(w.afterCapturedAt)} at{" "}
                {w.afterLatitude.toFixed(5)}, {w.afterLongitude.toFixed(5)}
                {w.afterAccuracyM != null
                  ? " (reported accuracy ±" + Math.round(w.afterAccuracyM) + " m)"
                  : ""}
                {w.assetLatitude != null && w.assetLongitude != null
                  ? "; " +
                    distanceKm(
                      w.afterLatitude,
                      w.afterLongitude,
                      w.assetLatitude,
                      w.assetLongitude,
                    ).toFixed(2) +
                    " km from registered asset point"
                  : ""}
                .{w.afterSha256 ? " SHA-256: " + w.afterSha256.slice(0, 16) + "…" : ""}
              </>
            ) : (
              "No device location or upload hash was recorded for this evidence. It predates the site-capture checks and needs direct officer review."
            )}
          </p>
        )}
      </Section>
    </>
  );
}
