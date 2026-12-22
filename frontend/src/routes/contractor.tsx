import { useEffect, useMemo, useRef, useState } from "react";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  ArrowLeft,
  Camera,
  CheckCircle2,
  Clock3,
  HardHat,
  Loader2,
  LogOut,
  MapPin,
  Upload,
  Wrench,
} from "lucide-react";
import { RoleGate } from "@/components/auth/RoleGate";
import { BrandMark } from "@/components/layout/Header";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Section } from "@/components/ui/section";
import { StatePill } from "@/components/ui/status-badge";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/ui/states";
import { Textarea } from "@/components/ui/textarea";
import { me, logout } from "@/api/auth";
import { uploadImage } from "@/api/complaints";
import { beginWork, submitEvidence } from "@/api/workOrders";
import { getContractor } from "@/api/contractors";
import { useWorkOrders } from "@/hooks/useInfraData";
import type { AppUser, WorkOrder } from "@/types";
import { formatDate } from "@/utils/format";
import { APP_NAME } from "@/config";

export const Route = createFileRoute("/contractor")({
  validateSearch: (search: Record<string, unknown>) => ({
    ...(typeof search["workOrderId"] === "string" ? { workOrderId: search["workOrderId"] } : {}),
  }),
  component: ContractorPage,
});

function ContractorPage() {
  return (
    <RoleGate role="contractor">
      <ContractorWorkspace />
    </RoleGate>
  );
}

function ContractorWorkspace() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { workOrderId } = Route.useSearch();
  const orders = useWorkOrders();
  const [user, setUser] = useState<AppUser | null>(null);
  const [licenseStatus, setLicenseStatus] = useState<
    "ACTIVE" | "SUSPENDED" | "UNDER REVIEW" | null
  >(null);
  const [afterFile, setAfterFile] = useState<File | null>(null);
  const [afterPreviewUrl, setAfterPreviewUrl] = useState<string | null>(null);
  const [captureLocation, setCaptureLocation] = useState<{
    latitude: number;
    longitude: number;
    accuracyM: number;
  } | null>(null);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [notes, setNotes] = useState("");
  const [workQuantity, setWorkQuantity] = useState("");
  const [workUnit, setWorkUnit] = useState("");
  const [actualMaterials, setActualMaterials] = useState("");
  const [pending, setPending] = useState(false);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  useEffect(() => {
    if (cameraOpen && videoRef.current && streamRef.current) {
      videoRef.current.srcObject = streamRef.current;
      void videoRef.current.play().catch(() => undefined);
    }
  }, [cameraOpen]);

  useEffect(
    () => () => {
      streamRef.current?.getTracks().forEach((track) => track.stop());
      if (afterPreviewUrl) URL.revokeObjectURL(afterPreviewUrl);
    },
    [afterPreviewUrl],
  );

  useEffect(() => {
    void me().then(async (profile) => {
      setUser(profile);
      try {
        const contractor = await getContractor(profile.id);
        setLicenseStatus(contractor.licenseStatus);
      } catch {
        setLicenseStatus(null);
      }
    });
  }, []);

  const rows = useMemo(() => {
    const all = orders.data ?? [];
    return user ? all.filter((w) => w.contractorId === user.id) : all;
  }, [orders.data, user]);
  const selected = rows.find((w) => w.id === workOrderId);

  async function refresh() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["work-orders"] }),
      queryClient.invalidateQueries({ queryKey: ["work-order", workOrderId] }),
    ]);
  }

  async function start(order: WorkOrder) {
    setPending(true);
    try {
      await beginWork(order.id);
      await refresh();
      toast.success("Work order started");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not start this work order");
    } finally {
      setPending(false);
    }
  }

  function stopCamera() {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    setCameraOpen(false);
  }

  async function openAfterCamera() {
    if (!navigator.geolocation || !navigator.mediaDevices?.getUserMedia) {
      toast.error(
        "This device must support location and camera access to capture repair evidence.",
      );
      return;
    }
    setPending(true);
    try {
      const position = await new Promise<GeolocationPosition>((resolve, reject) =>
        navigator.geolocation.getCurrentPosition(resolve, reject, {
          enableHighAccuracy: true,
          timeout: 30000,
          maximumAge: 0,
        }),
      );
      if (position.coords.accuracy > 250) {
        throw new Error(
          "Location accuracy is too low. Move outside or enable precise location, then retry.",
        );
      }
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" } },
        audio: false,
      });
      streamRef.current = stream;
      setCaptureLocation({
        latitude: position.coords.latitude,
        longitude: position.coords.longitude,
        accuracyM: position.coords.accuracy,
      });
      setCameraOpen(true);
    } catch (error) {
      const message =
        error instanceof Error && error.message
          ? error.message
          : "Allow camera and precise location access, then try the site capture again.";
      toast.error(message);
    } finally {
      setPending(false);
    }
  }

  async function captureAfterPhoto() {
    try {
      const position = await new Promise<GeolocationPosition>((resolve, reject) =>
        navigator.geolocation.getCurrentPosition(resolve, reject, {
          enableHighAccuracy: true,
          timeout: 30000,
          maximumAge: 0,
        }),
      );
      if (position.coords.accuracy > 250) {
        throw new Error(
          "Location accuracy is too low. Move outside or enable precise location, then retry.",
        );
      }
      setCaptureLocation({
        latitude: position.coords.latitude,
        longitude: position.coords.longitude,
        accuracyM: position.coords.accuracy,
      });
    } catch (error) {
      toast.error(
        error instanceof Error && error.message
          ? error.message
          : "Could not refresh your site location. Retry the camera capture.",
      );
      return;
    }
    const video = videoRef.current;
    if (!video || !video.videoWidth || !video.videoHeight) {
      toast.error("The camera is not ready yet.");
      return;
    }
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext("2d");
    if (!context) {
      toast.error("Could not capture the camera image.");
      return;
    }
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (!blob) {
          toast.error("Could not capture the camera image.");
          return;
        }
        const file = new File([blob], "after-evidence-" + Date.now() + ".jpg", {
          type: "image/jpeg",
        });
        if (afterPreviewUrl) URL.revokeObjectURL(afterPreviewUrl);
        setAfterFile(file);
        setAfterPreviewUrl(URL.createObjectURL(file));
        stopCamera();
      },
      "image/jpeg",
      0.92,
    );
  }

  async function complete(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!selected?.beforeImage) {
      toast.error(
        "The system has no original before-repair evidence for this work order. Ask an officer to review the assignment.",
      );
      return;
    }
    if (!selected || !afterFile || !captureLocation) {
      toast.error("Capture the after photo at the assigned site before submitting.");
      return;
    }
    setPending(true);
    try {
      const after = await uploadImage(afterFile);
      await submitEvidence(selected.id, {
        afterImage: after.url,
        afterLatitude: captureLocation.latitude,
        afterLongitude: captureLocation.longitude,
        afterAccuracyM: captureLocation.accuracyM,
        workQuantity: Number(workQuantity),
        workUnit: workUnit.trim(),
        actualMaterials: actualMaterials.trim(),
        notes: notes.trim() || undefined,
      });
      await refresh();
      setAfterFile(null);
      setCaptureLocation(null);
      setAfterPreviewUrl(null);
      setNotes("");
      setWorkQuantity("");
      setWorkUnit("");
      setActualMaterials("");
      toast.success("Repair evidence submitted", {
        description:
          "The system checked the site location and stored the evidence for officer review.",
      });
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not submit repair evidence");
    } finally {
      setPending(false);
    }
  }

  async function signOut() {
    await logout();
    await navigate({ to: "/login", search: { role: "contractor" } });
  }

  return (
    <div className="min-h-screen bg-background">
      <header className="sticky top-0 z-40 border-b border-border bg-card">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
          <Link to="/landing" aria-label="InfraSetu home">
            <BrandMark />
          </Link>
          <div className="flex items-center gap-3">
            <span className="hidden text-right sm:block">
              <span className="block text-sm font-medium">{user?.name ?? "Contractor"}</span>
              <span className="block text-xs text-muted-foreground">Assigned work orders</span>
            </span>
            <Button
              variant="ghost"
              size="icon"
              onClick={() => void signOut()}
              aria-label="Sign out"
            >
              <LogOut className="size-4" />
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              <HardHat className="size-4" /> Contractor portal
            </p>
            <h1 className="mt-2 text-2xl font-semibold tracking-tight">Your repair work orders</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Update field progress and submit evidence for an independent review.
            </p>
          </div>
          <div className="rounded-lg border border-border bg-card px-4 py-3 text-sm">
            <span className="text-muted-foreground">Assigned to </span>
            <strong>{user?.name ?? "your account"}</strong>
          </div>
        </div>

        {licenseStatus && licenseStatus !== "ACTIVE" && (
          <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
            Your registration is <strong>{licenseStatus.toLowerCase()}</strong>. An officer must
            verify your registration number before work orders can be assigned or started.
          </div>
        )}
        {orders.isError ? (
          <ErrorState onRetry={() => void orders.refetch()} />
        ) : orders.isLoading ? (
          <TableSkeleton rows={4} cols={4} />
        ) : rows.length === 0 ? (
          <EmptyState
            title="No work orders assigned"
            description="New assignments from the municipality will appear here."
          />
        ) : (
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(340px,0.85fr)]">
            <Section
              title="Assigned orders"
              description={`${rows.length} work order${rows.length === 1 ? "" : "s"}`}
              bodyClassName="space-y-3"
            >
              {rows.map((order) => (
                <Link
                  key={order.id}
                  to="/contractor"
                  search={{ workOrderId: order.id }}
                  className={`block rounded-lg border p-4 transition hover:border-primary/50 ${selected?.id === order.id ? "border-primary bg-primary/5" : "border-border"}`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold">{order.id}</span>
                    <StatePill>{order.status}</StatePill>
                  </div>
                  <p className="mt-2 text-sm font-medium">
                    {order.issue} · {order.requiredAction}
                  </p>
                  <p className="mt-2 flex items-center gap-1 text-xs text-muted-foreground">
                    <MapPin className="size-3.5" /> Asset {order.assetId} · Due{" "}
                    {order.deadline ? formatDate(order.deadline) : "Not set"}
                  </p>
                  <div className="mt-3 flex items-center gap-3 text-xs text-muted-foreground">
                    <span>{order.priority} priority</span>
                    <span>•</span>
                    <span>Verification: {order.verificationStatus}</span>
                  </div>
                </Link>
              ))}
            </Section>

            <Section
              title={selected ? `Work order ${selected.id}` : "Field actions"}
              description={
                selected
                  ? `${selected.issue} · ${selected.requiredAction}`
                  : "Choose an assigned work order to view its details."
              }
            >
              {!selected ? (
                <EmptyState
                  title="Select a work order"
                  description="The work order details and available actions will appear here."
                />
              ) : (
                <div className="space-y-5">
                  <div className="grid grid-cols-2 gap-3 text-sm">
                    <div className="rounded-md bg-muted/50 p-3">
                      <p className="text-xs text-muted-foreground">Priority</p>
                      <p className="mt-1 font-medium">{selected.priority}</p>
                    </div>
                    <div className="rounded-md bg-muted/50 p-3">
                      <p className="text-xs text-muted-foreground">Deadline</p>
                      <p className="mt-1 font-medium">
                        {selected.deadline ? formatDate(selected.deadline) : "Not set"}
                      </p>
                    </div>
                  </div>
                  <div className="rounded-lg border border-border p-4">
                    <p className="text-sm font-medium">Current status</p>
                    <div className="mt-2 flex items-center gap-2 text-sm text-muted-foreground">
                      <Clock3 className="size-4" /> {selected.status} ·{" "}
                      {selected.verificationStatus}
                    </div>
                    {selected.verificationReason && (
                      <p className="mt-2 text-sm text-muted-foreground">
                        {selected.verificationReason}
                      </p>
                    )}
                  </div>
                  {(selected.status === "Assigned" || selected.status === "Exception Review") && (
                    <Button
                      disabled={pending || licenseStatus !== "ACTIVE"}
                      onClick={() => void start(selected)}
                    >
                      <Wrench className="mr-2 size-4" />
                      {selected.status === "Exception Review"
                        ? "Resume corrective work"
                        : "Start work"}
                    </Button>
                  )}
                  {selected.status === "In Progress" && (
                    <form className="space-y-4" onSubmit={(e) => void complete(e)}>
                      <p className="text-sm text-muted-foreground">
                        The original before photo is taken from the work order record. Capture the
                        after photo here at the assigned site; gallery uploads are unavailable. An
                        officer reviews the result.
                      </p>
                      {selected.beforeImage ? (
                        <figure>
                          <figcaption className="mb-1 text-xs text-muted-foreground">
                            Stored before evidence
                          </figcaption>
                          <img
                            src={selected.beforeImage}
                            alt="Stored before-repair evidence"
                            className="h-40 w-full rounded-md border border-border object-cover"
                          />
                        </figure>
                      ) : (
                        <div className="rounded-md border border-destructive/30 bg-destructive/5 p-3 text-sm">
                          Original before evidence is missing. Submission is disabled until an
                          officer resolves the work order record.
                        </div>
                      )}
                      <div className="space-y-3">
                        {cameraOpen ? (
                          <div className="space-y-3">
                            <video
                              ref={videoRef}
                              autoPlay
                              playsInline
                              muted
                              className="max-h-80 w-full rounded-md bg-black object-contain"
                              aria-label="Live site camera"
                            />
                            <div className="flex flex-wrap gap-2">
                              <Button type="button" onClick={captureAfterPhoto}>
                                <Camera className="mr-2 size-4" />
                                Capture after photo
                              </Button>
                              <Button type="button" variant="outline" onClick={stopCamera}>
                                Cancel camera
                              </Button>
                            </div>
                          </div>
                        ) : (
                          <Button
                            type="button"
                            variant="outline"
                            onClick={() => void openAfterCamera()}
                            disabled={pending || !selected.beforeImage}
                          >
                            <Camera className="mr-2 size-4" />
                            {afterFile ? "Retake after photo" : "Open camera at site"}
                          </Button>
                        )}
                        {afterPreviewUrl && (
                          <figure>
                            <figcaption className="mb-1 text-xs text-muted-foreground">
                              Captured after evidence
                            </figcaption>
                            <img
                              src={afterPreviewUrl}
                              alt="Captured after-repair evidence"
                              className="h-40 w-full rounded-md border border-border object-cover"
                            />
                          </figure>
                        )}
                        {captureLocation && (
                          <p className="text-xs text-muted-foreground">
                            Location captured with ±{Math.round(captureLocation.accuracyM)} m
                            reported accuracy. The server checks it against the assigned asset.
                          </p>
                        )}
                        <p className="text-xs text-muted-foreground">
                          Camera capture and GPS checks reduce substitution risk. Image hashes
                          preserve uploaded bytes after receipt; they cannot prove that an image was
                          never edited before capture.
                        </p>
                      </div>
                      <div className="grid gap-3 sm:grid-cols-2">
                        <div className="space-y-1.5">
                          <Label htmlFor="work-quantity">Completed quantity</Label>
                          <Input
                            id="work-quantity"
                            type="number"
                            min="0.01"
                            step="any"
                            value={workQuantity}
                            onChange={(event) => setWorkQuantity(event.target.value)}
                            required
                          />
                        </div>
                        <div className="space-y-1.5">
                          <Label htmlFor="work-unit">Unit</Label>
                          <Input
                            id="work-unit"
                            value={workUnit}
                            onChange={(event) => setWorkUnit(event.target.value)}
                            placeholder="m², tonnes, metres"
                            required
                            maxLength={50}
                          />
                        </div>
                      </div>
                      <div className="space-y-1.5">
                        <Label htmlFor="actual-materials">Materials used</Label>
                        <Textarea
                          id="actual-materials"
                          value={actualMaterials}
                          onChange={(event) => setActualMaterials(event.target.value)}
                          placeholder="List material type, grade and quantity used."
                          rows={3}
                          minLength={5}
                          required
                        />
                      </div>
                      <div className="space-y-1.5">
                        <Label htmlFor="notes">Repair notes</Label>
                        <Textarea
                          id="notes"
                          value={notes}
                          onChange={(e) => setNotes(e.target.value)}
                          placeholder="Describe the repair carried out and any materials used."
                          rows={3}
                        />
                      </div>
                      <Button
                        type="submit"
                        disabled={
                          pending ||
                          !afterFile ||
                          !captureLocation ||
                          !selected.beforeImage ||
                          Number(workQuantity) <= 0 ||
                          !workUnit.trim() ||
                          actualMaterials.trim().length < 5
                        }
                      >
                        {pending ? (
                          <Loader2 className="mr-2 size-4 animate-spin" />
                        ) : (
                          <Upload className="mr-2 size-4" />
                        )}
                        Submit for verification
                      </Button>
                    </form>
                  )}
                  {selected.beforeImage && selected.afterImage && (
                    <div className="grid gap-3 sm:grid-cols-2">
                      {(
                        [
                          ["Before", selected.beforeImage],
                          ["After", selected.afterImage],
                        ] as const
                      ).map(([label, url]) => (
                        <figure key={label}>
                          <figcaption className="mb-1 text-xs text-muted-foreground">
                            {label} evidence
                          </figcaption>
                          <img
                            src={url}
                            alt={`${label} repair evidence`}
                            className="h-40 w-full rounded-md border border-border object-cover"
                          />
                        </figure>
                      ))}
                    </div>
                  )}
                  {selected.status === "Verification" && (
                    <div className="rounded-lg border border-primary/20 bg-primary/5 p-4 text-sm">
                      <p className="flex items-center gap-2 font-medium">
                        <CheckCircle2 className="size-4" /> Submitted for officer review
                      </p>
                      <p className="mt-1 text-muted-foreground">
                        The system's image analysis is advisory. Work is closed only after an
                        authorized reviewer confirms it.
                      </p>
                    </div>
                  )}
                  {selected.status === "Completed" && (
                    <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
                      <p className="flex items-center gap-2 font-medium">
                        <CheckCircle2 className="size-4" /> Verified and closed
                      </p>
                    </div>
                  )}
                  <Button variant="outline" asChild>
                    <Link to="/contractor">
                      <ArrowLeft className="mr-2 size-4" />
                      Back to all orders
                    </Link>
                  </Button>
                </div>
              )}
            </Section>
          </div>
        )}

        <footer className="border-t border-border pt-4 text-xs text-muted-foreground">
          {APP_NAME} · Contractor work order activity is recorded in the audit trail.
        </footer>
      </main>
    </div>
  );
}
