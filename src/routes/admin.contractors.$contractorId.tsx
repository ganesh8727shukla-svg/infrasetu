import { useEffect, useState } from "react";
import { Loader2, Save } from "lucide-react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { PageHeader } from "@/components/ui/page-header";
import { MetaItem, Section } from "@/components/ui/section";
import { StatePill } from "@/components/ui/status-badge";
import { ScoreMeter } from "@/components/ui/score-meter";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/ui/states";
import { useContractor, useWorkOrders } from "@/hooks/useInfraData";
import { reviewContractorLicense } from "@/api/contractors";
import { formatDate, healthLevel } from "@/utils/format";
import { seo } from "@/lib/seo";

export const Route = createFileRoute("/admin/contractors/$contractorId")({
  head: () =>
    seo(
      "Contractor profile",
      "Performance record and assigned work orders for an empanelled contractor.",
    ),
  component: ContractorDetailPage,
});

function ContractorDetailPage() {
  const { contractorId } = Route.useParams();
  const contractor = useContractor(contractorId);
  const workOrders = useWorkOrders();
  const queryClient = useQueryClient();
  const [licenseNumber, setLicenseNumber] = useState("");
  const [licenseStatus, setLicenseStatus] = useState<"ACTIVE" | "SUSPENDED" | "UNDER REVIEW">(
    "UNDER REVIEW",
  );
  const [licenseReviewNote, setLicenseReviewNote] = useState("");
  const [pending, setPending] = useState(false);

  useEffect(() => {
    const c = contractor.data;
    if (!c) return;
    setLicenseNumber(c.licenseNumber ?? "");
    setLicenseStatus(c.licenseStatus);
    setLicenseReviewNote(c.licenseReviewNote ?? "");
  }, [contractor.data]);

  if (contractor.isError) return <ErrorState onRetry={() => void contractor.refetch()} />;
  if (contractor.isLoading || !contractor.data) return <TableSkeleton rows={4} cols={3} />;

  const c = contractor.data;
  async function saveLicenseReview(event: React.FormEvent) {
    event.preventDefault();
    if (licenseReviewNote.trim().length < 10) {
      toast.error("Add at least 10 characters explaining the licence decision.");
      return;
    }
    setPending(true);
    try {
      await reviewContractorLicense(c.id, {
        licenseStatus,
        licenseNumber: licenseNumber.trim(),
        reviewNote: licenseReviewNote.trim(),
      });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["contractor", contractorId] }),
        queryClient.invalidateQueries({ queryKey: ["contractors"] }),
      ]);
      toast.success("Contractor licence review saved");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not save licence review");
    } finally {
      setPending(false);
    }
  }
  const orders = (workOrders.data ?? []).filter((w) => w.contractorId === c.id);

  return (
    <>
      <PageHeader
        title={c.name}
        subtitle={`${c.id} · ${c.district} district`}
        crumbs={[
          { label: "Admin", to: "/admin/dashboard" },
          { label: "Contractors", to: "/admin/contractors" },
          { label: c.id },
        ]}
      />

      <div className="grid gap-5 xl:grid-cols-3">
        <Section title="Performance" bodyClassName="space-y-5">
          <div className="flex justify-center">
            <ScoreMeter
              value={c.performanceScore}
              level={healthLevel(c.performanceScore)}
              label="Performance score"
            />
          </div>
          <p className="text-center text-xs text-muted-foreground">
            Score uses verified closures, deadline performance and repeat work within 90 days.
            Metrics refresh automatically.
          </p>
          <dl className="grid grid-cols-2 gap-4">
            <MetaItem label="Licence" value={<StatePill>{c.licenseStatus}</StatePill>} />
            <MetaItem label="Active orders" value={c.activeOrders} />
            <MetaItem label="Completed" value={c.completedOrders} />
            <MetaItem label="Avg. completion" value={`${c.averageCompletionDays} days`} />
            <MetaItem label="Verification rate" value={`${c.verificationRate}%`} />
            <MetaItem label="Repeat damage" value={`${c.repeatDamageRate}%`} />
          </dl>
          <form
            className="space-y-3 border-t border-border pt-4"
            onSubmit={(event) => void saveLicenseReview(event)}
          >
            <h3 className="text-sm font-semibold">Licence verification</h3>
            <p className="text-xs text-muted-foreground">
              Record the number checked against the issuing authority and explain the decision.
              Active contractors are eligible for work assignment.
            </p>
            <div className="space-y-1.5">
              <Label htmlFor="review-license-number">Registration / licence number</Label>
              <Input
                id="review-license-number"
                value={licenseNumber}
                onChange={(event) => setLicenseNumber(event.target.value)}
                required
                minLength={5}
                maxLength={100}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="license-status">Decision</Label>
              <select
                id="license-status"
                className="h-9 w-full rounded-md border border-input bg-transparent px-3 text-sm"
                value={licenseStatus}
                onChange={(event) => setLicenseStatus(event.target.value as typeof licenseStatus)}
              >
                <option value="UNDER REVIEW">Under review</option>
                <option value="ACTIVE">Verified and active</option>
                <option value="SUSPENDED">Suspended</option>
              </select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="license-review-note">Officer review note</Label>
              <Textarea
                id="license-review-note"
                value={licenseReviewNote}
                onChange={(event) => setLicenseReviewNote(event.target.value)}
                rows={3}
                minLength={10}
                required
              />
            </div>
            <Button
              type="submit"
              disabled={
                pending || licenseNumber.trim().length < 5 || licenseReviewNote.trim().length < 10
              }
            >
              {pending ? (
                <Loader2 className="mr-2 size-4 animate-spin" />
              ) : (
                <Save className="mr-2 size-4" />
              )}
              Save licence decision
            </Button>
          </form>
        </Section>

        <Section title="Assigned work orders" className="xl:col-span-2" bodyClassName="p-0 sm:p-0">
          {orders.length === 0 ? (
            <div className="p-4 sm:p-5">
              <EmptyState
                title="No assigned work"
                description="This contractor currently has no work orders in the system."
              />
            </div>
          ) : (
            <ul className="divide-y divide-border">
              {orders.map((w) => (
                <li
                  key={w.id}
                  className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 sm:px-5"
                >
                  <div>
                    <Link
                      to="/admin/work-orders/$workOrderId"
                      params={{ workOrderId: w.id }}
                      className="text-sm font-medium text-foreground hover:text-primary hover:underline"
                    >
                      {w.id} · {w.issue}
                    </Link>
                    <p className="text-xs text-muted-foreground">
                      {w.assetId} · due {w.deadline ? formatDate(w.deadline) : "not set"}
                    </p>
                  </div>
                  <StatePill>{w.status}</StatePill>
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>
    </>
  );
}
