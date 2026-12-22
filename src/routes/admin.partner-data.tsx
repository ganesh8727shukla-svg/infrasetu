import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";
import { request } from "@/api/client";
import { PageHeader } from "@/components/ui/page-header";
import { Section } from "@/components/ui/section";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ErrorState, TableSkeleton } from "@/components/ui/states";

type Overview = {
  sources: { kind: string; source: string; records: number; updatedAt: string }[];
  fieldValidation: {
    samples: number; truePositive: number; falsePositive: number; trueNegative: number;
    falseNegative: number; accuracy: number | null; precision: number | null; recall: number | null;
  };
  licenses: { id: string; name: string; result: string; source?: string; validUntil?: string }[];
  districts: { district: string; assets: number; orders: number; completed: number;
    measuredCompletions: number; averageRepairDays: number | null }[];
  requestTimings: { route: string; samples: number; medianMs: number; p95Ms: number }[];
};
type FinanceOrder = {
  workOrderId: string; assetId: string; contractorId: string | null;
  quantity: number | null; unit: string | null; materials: string | null;
  handoff: { status: string; reference: string; note: string } | null;
};

export const Route = createFileRoute("/admin/partner-data")({ component: PartnerDataPage });

function FinanceRow({ order }: { order: FinanceOrder }) {
  const [reference, setReference] = useState("");
  const [note, setNote] = useState("");
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: (status: "Acknowledged" | "Returned") =>
      request(`/partner-data/finance/${order.workOrderId}`, {
        method: "PUT", json: { status, reference, note },
      }),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["partner-finance"] });
      await client.invalidateQueries({ queryKey: ["work-orders"] });
      toast.success("Finance handoff recorded");
    },
    onError: (error) => toast.error(error.message),
  });
  return (
    <div className="space-y-3 rounded-lg border border-border p-4">
      <Link to="/admin/work-orders/$workOrderId" params={{ workOrderId: order.workOrderId }}
        className="font-medium text-primary underline">{order.workOrderId}</Link>
      <p className="text-sm text-muted-foreground">
        {order.assetId} · {order.quantity ?? "No quantity"} {order.unit} · {order.materials}
      </p>
      {order.handoff ? (
        <p className="text-sm">{order.handoff.status} · {order.handoff.reference} · {order.handoff.note}</p>
      ) : (
        <>
          <div className="space-y-1"><Label htmlFor={`ref-${order.workOrderId}`}>Finance reference</Label>
            <Input id={`ref-${order.workOrderId}`} value={reference} onChange={(e) => setReference(e.target.value)} /></div>
          <div className="space-y-1"><Label htmlFor={`note-${order.workOrderId}`}>Handoff note</Label>
            <Textarea id={`note-${order.workOrderId}`} value={note} onChange={(e) => setNote(e.target.value)} /></div>
          <div className="flex flex-wrap gap-2">
            {(["Acknowledged", "Returned"] as const).map((status) => (
              <Button key={status} variant="outline" disabled={save.isPending || reference.trim().length < 3 || note.trim().length < 10}
                onClick={() => save.mutate(status)}>{status}</Button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

function PartnerDataPage() {
  const overview = useQuery({ queryKey: ["partner-overview"], queryFn: () => request<Overview>("/partner-data/overview") });
  const finance = useQuery({ queryKey: ["partner-finance"], queryFn: () => request<FinanceOrder[]>("/partner-data/finance") });
  if (overview.isError || finance.isError) return <ErrorState onRetry={() => { void overview.refetch(); void finance.refetch(); }} />;
  if (!overview.data || !finance.data) return <TableSkeleton rows={4} cols={3} />;
  const data = overview.data;
  const metric = (value: number | null) => value == null ? "Not available" : `${(value * 100).toFixed(1)}%`;
  return (
    <>
      <PageHeader title="Department data and pilot" subtitle="Review imported records, field results and finance handoffs."
        crumbs={[{ label: "Admin", to: "/admin/dashboard" }, { label: "Department data" }]} />
      <div className="grid gap-5 xl:grid-cols-2">
        <Section title="Data sources" description="Records imported from department supplied files.">
          {data.sources.length ? data.sources.map((s) => (
            <p key={s.kind + s.source} className="border-b border-border py-2 text-sm">{s.kind} · {s.source} · {s.records} records</p>
          )) : <p className="text-sm text-muted-foreground">No department files have been imported.</p>}
        </Section>
        <Section title="Field validation" description="Compare recorded defect predictions with inspector labels.">
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div>Samples <strong>{data.fieldValidation.samples}</strong></div>
            <div>Accuracy <strong>{metric(data.fieldValidation.accuracy)}</strong></div>
            <div>Precision <strong>{metric(data.fieldValidation.precision)}</strong></div>
            <div>Recall <strong>{metric(data.fieldValidation.recall)}</strong></div>
            <div>True positives {data.fieldValidation.truePositive}</div>
            <div>False positives {data.fieldValidation.falsePositive}</div>
            <div>True negatives {data.fieldValidation.trueNegative}</div>
            <div>False negatives {data.fieldValidation.falseNegative}</div>
          </dl>
        </Section>
        <Section title="Licence registry matches">
          {data.licenses.map((c) => (
            <p key={c.id} className="border-b border-border py-2 text-sm">
              <Link to="/admin/contractors/$contractorId" params={{ contractorId: c.id }} className="text-primary underline">{c.name}</Link>
              {" · "}{c.result}{c.source ? ` · ${c.source}` : ""}{c.validUntil ? ` · valid until ${c.validUntil}` : ""}
            </p>
          ))}
        </Section>
        <Section title="District pilot" description="Database totals and measured repair duration.">
          {data.districts.map((d) => (
            <p key={d.district} className="border-b border-border py-2 text-sm">
              {d.district} · {d.assets} assets · {d.completed}/{d.orders} orders completed ·
              {" "}{d.averageRepairDays ?? "No"} average repair days ({d.measuredCompletions} measured)
            </p>
          ))}
        </Section>
        <Section title="Recent API response times" description="Last 1,000 requests per route in this server process.">
          {data.requestTimings.length ? data.requestTimings.map((r) => (
            <p key={r.route} className="border-b border-border py-2 text-sm">{r.route} · {r.samples} requests · median {r.medianMs} ms · p95 {r.p95Ms} ms</p>
          )) : <p className="text-sm text-muted-foreground">No pilot requests recorded yet.</p>}
        </Section>
        <Section title="Finance handoff" description="Record the finance team's acknowledgement or return.">
          <div className="space-y-3">{finance.data.length ? finance.data.map((order) =>
            <FinanceRow key={order.workOrderId} order={order} />) :
            <p className="text-sm text-muted-foreground">No work orders are ready for finance review.</p>}</div>
        </Section>
      </div>
    </>
  );
}
