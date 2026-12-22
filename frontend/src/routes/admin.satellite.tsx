import { useEffect, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { ExternalLink, Satellite, TriangleAlert } from "lucide-react";
import { PageHeader } from "@/components/ui/page-header";
import { Section, MetaItem } from "@/components/ui/section";
import { Button } from "@/components/ui/button";
import { CardSkeleton, EmptyState, ErrorState } from "@/components/ui/states";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useAssets, useSatellite } from "@/hooks/useInfraData";
import { formatDate } from "@/utils/format";
import { seo } from "@/lib/seo";

export const Route = createFileRoute("/admin/satellite")({
  head: () =>
    seo(
      "Satellite Intelligence",
      "Asset-linked Earth observation records and satellite provider status.",
    ),
  component: SatelliteIntelligencePage,
});

function SatelliteIntelligencePage() {
  const assets = useAssets();
  const [selectedAssetId, setSelectedAssetId] = useState("");

  useEffect(() => {
    if (!selectedAssetId && assets.data?.[0]) setSelectedAssetId(assets.data[0].id);
  }, [assets.data, selectedAssetId]);

  const selectedAsset = assets.data?.find((asset) => asset.id === selectedAssetId);
  const satellite = useSatellite(selectedAssetId);

  if (assets.isError) {
    return (
      <>
        <PageHeader
          title="Satellite intelligence"
          crumbs={[{ label: "Admin", to: "/admin/dashboard" }, { label: "Satellite Intelligence" }]}
        />
        <ErrorState onRetry={() => void assets.refetch()} />
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="Satellite intelligence"
        subtitle="Asset-linked Earth observation records, source status and review history."
        crumbs={[{ label: "Admin", to: "/admin/dashboard" }, { label: "Satellite Intelligence" }]}
      />

      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-300 bg-amber-50 p-4 text-amber-950 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-100">
          <div className="flex items-start gap-3">
            <TriangleAlert className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">{satellite.data?.isDemo === false ? "Imported Earth observation records" : "No live Earth-observation provider is configured"}</p>
              <p className="mt-1 text-sm leading-5 opacity-90">
                {satellite.data?.isDemo === false
                  ? `Source: ${satellite.data.source}. Open the provider links in the history for imagery.`
                  : "Local development records may contain simulated observations."}
              </p>
            </div>
          </div>
          <a
            className="inline-flex items-center gap-1.5 text-sm font-medium underline underline-offset-4"
            href="https://bhuvan.nrsc.gov.in/wiki/index.php/Information_for_Developers"
            target="_blank"
            rel="noreferrer"
          >
            Bhuvan service documentation <ExternalLink className="size-3.5" aria-hidden="true" />
          </a>
        </div>

        {assets.isLoading ? (
          <CardSkeleton className="h-24" />
        ) : !selectedAsset ? (
          <EmptyState
            icon={<Satellite className="size-5" aria-hidden="true" />}
            title="No infrastructure assets available"
            description="Import an authorized asset dataset before viewing asset-linked observations."
          />
        ) : (
          <>
            <Section
              title="Asset observation record"
              description="Select an asset to review its current database record and observation timeline."
              actions={
                <Button variant="outline" size="sm" asChild>
                  <Link to="/admin/assets/$assetId" params={{ assetId: selectedAsset.id }}>
                    Open asset passport
                  </Link>
                </Button>
              }
            >
              <div className="grid gap-5 lg:grid-cols-[minmax(240px,1fr)_2fr]">
                <div className="space-y-4">
                  <label
                    className="block space-y-1.5 text-sm font-medium"
                    htmlFor="satellite-asset"
                  >
                    Infrastructure asset
                    <Select value={selectedAssetId} onValueChange={setSelectedAssetId}>
                      <SelectTrigger id="satellite-asset" aria-label="Select infrastructure asset">
                        <SelectValue placeholder="Select an asset" />
                      </SelectTrigger>
                      <SelectContent>
                        {(assets.data ?? []).map((asset) => (
                          <SelectItem key={asset.id} value={asset.id}>
                            {asset.assetCode} · {asset.name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </label>
                  <div className="rounded-md border border-border bg-muted/20 p-3">
                    <p className="text-sm font-semibold">{selectedAsset.name}</p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {selectedAsset.location} · {selectedAsset.assetCode}
                    </p>
                    <p className="mt-2 text-xs text-muted-foreground">
                      Record source: {satellite.data?.source ?? "development database"}
                    </p>
                  </div>
                </div>

                {satellite.isError ? (
                  <ErrorState onRetry={() => void satellite.refetch()} />
                ) : satellite.isLoading || !satellite.data ? (
                  <CardSkeleton className="h-40" />
                ) : (
                  <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                    <Metric
                      label="Development status"
                      value={satellite.data.developmentStatus ?? "Not reported"}
                    />
                    <Metric
                      label="Change detection"
                      value={satellite.data.changeDetection ?? "Not reported"}
                    />
                    <Metric
                      label="Environmental risk"
                      value={satellite.data.environmentalRisk ?? "Not reported"}
                    />
                    <Metric
                      label="Last observation date"
                      value={
                        satellite.data.lastObservation
                          ? formatDate(satellite.data.lastObservation)
                          : "Not reported"
                      }
                    />
                  </div>
                )}
              </div>
            </Section>

            <Section
              title="Observation history"
              description="Review the dates, notes and source links for each observation."
            >
              {satellite.isLoading ? (
                <CardSkeleton className="h-40" />
              ) : satellite.data?.timeline.length ? (
                <ol className="space-y-3">
                  {satellite.data.timeline.map((observation, index) => (
                    <li
                      key={`${observation.year}-${index}`}
                      className="flex gap-3 rounded-md border border-border p-4"
                    >
                      <span className="min-w-14 text-sm font-semibold">{observation.year}</span>
                      <div>
                        <p className="text-sm font-medium">{observation.label}</p>
                        <p className="mt-1 text-sm text-muted-foreground">{observation.note}</p>
                        {observation.source && <p className="mt-1 text-xs">Source: {observation.source}</p>}
                        {observation.imageryUrl && (
                          <a href={observation.imageryUrl} target="_blank" rel="noreferrer" className="text-sm text-primary underline">
                            Open provider imagery
                          </a>
                        )}
                      </div>
                    </li>
                  ))}
                </ol>
              ) : (
                <EmptyState
                  icon={<Satellite className="size-5" aria-hidden="true" />}
                  title="No observation records"
                  description="No satellite history is stored for this asset."
                />
              )}
            </Section>
          </>
        )}
      </div>
    </>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-border bg-background p-3">
      <MetaItem label={label} value={value} />
    </div>
  );
}
