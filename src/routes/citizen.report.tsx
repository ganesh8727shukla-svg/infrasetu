import { useEffect, useRef, useState } from "react";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { toast } from "sonner";
import { Camera, Image, Loader2, MapPin } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Section } from "@/components/ui/section";
import { ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { useAssets } from "@/hooks/useInfraData";
import { runPipeline, submitComplaint, uploadImage } from "@/api/complaints";
import { validateReportImage, type ReportImageValidation } from "@/api/ai";
import type { Asset, IssueType } from "@/types";
import { seo } from "@/lib/seo";

export const Route = createFileRoute("/citizen/report")({
  head: () =>
    seo(
      "Report an issue",
      "Submit a geo-tagged infrastructure issue for automated AI detection and risk scoring.",
    ),
  component: ReportPage,
});

const MAX_DESCRIPTION_WORDS = 150;
const MAX_ASSET_MATCH_DISTANCE_KM = 5;
const ASSET_TYPE_ORDER: readonly string[] = [
  "Road",
  "Highway",
  "Bridge",
  "Flyover",
  "Tunnel",
  "Culvert",
];
const ASSET_TYPE_LABELS: Record<string, string> = {
  Road: "Roads / highways",
  Highway: "Highways",
  Bridge: "Bridges",
  Flyover: "Flyovers",
  Culvert: "Culverts",
  Tunnel: "Tunnels",
};
const ASSET_TYPE_NAMES: Record<string, string> = {
  Road: "road",
  Highway: "highway",
  Bridge: "bridge",
  Flyover: "flyover",
  Culvert: "culvert",
  Tunnel: "tunnel",
};

function countWords(value: string) {
  return value.trim() ? value.trim().split(/\s+/u).length : 0;
}

function distanceKm(
  point: { lat: number; lng: number },
  asset: Pick<Asset, "latitude" | "longitude">,
) {
  const radians = (degrees: number) => (degrees * Math.PI) / 180;
  const latDifference = radians(asset.latitude - point.lat);
  const lngDifference = radians(asset.longitude - point.lng);
  const arc =
    Math.sin(latDifference / 2) ** 2 +
    Math.cos(radians(point.lat)) *
      Math.cos(radians(asset.latitude)) *
      Math.sin(lngDifference / 2) ** 2;
  return 6371 * 2 * Math.atan2(Math.sqrt(arc), Math.sqrt(1 - arc));
}

function nearestAssetToLocation(
  assets: Asset[],
  point: { lat: number; lng: number },
): { asset: Asset; distanceKm: number } | null {
  let nearest: { asset: Asset; distanceKm: number } | null = null;
  for (const asset of assets) {
    const distance = distanceKm(point, asset);
    if (!nearest || distance < nearest.distanceKm) {
      nearest = { asset, distanceKm: distance };
    }
  }
  return nearest;
}

const ISSUE_TYPES: IssueType[] = [
  "Pothole",
  "Crack",
  "Waterlogging",
  "Damaged barrier",
  "Road surface damage",
  "Other",
];

function ReportPage() {
  const navigate = useNavigate();
  const assets = useAssets();

  const [assetType, setAssetType] = useState<Asset["type"] | "">("");
  const [issueType, setIssueType] = useState<IssueType>("Pothole");
  const [description, setDescription] = useState("");
  const [descriptionError, setDescriptionError] = useState<string | null>(null);
  const [imageUrl, setImageUrl] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [imageValidation, setImageValidation] = useState<ReportImageValidation | null>(null);
  const [photoRejection, setPhotoRejection] = useState<{ title: string; message: string } | null>(
    null,
  );
  const [assetCorrection, setAssetCorrection] = useState<{
    requestedType: string;
    actualType: string;
    distanceKm: number | null;
    updated: boolean;
  } | null>(null);

  const [uploading, setUploading] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const [coords, setCoords] = useState<{
    lat: number;
    lng: number;
  } | null>(null);

  const [cameraOpen, setCameraOpen] = useState(false);
  const [gettingLocation, setGettingLocation] = useState(false);
  const [locationError, setLocationError] = useState<string | null>(null);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const descriptionRef = useRef<HTMLTextAreaElement | null>(null);

  const streamRef = useRef<MediaStream | null>(null);

  const assetsByType = new Map<string, Asset[]>();
  for (const item of assets.data ?? []) {
    const group = assetsByType.get(item.type) ?? [];
    group.push(item);
    assetsByType.set(item.type, group);
  }
  const orderedAssetTypes = [
    ...ASSET_TYPE_ORDER.filter((type) => assetsByType.has(type)),
    ...[...assetsByType.keys()].filter((type) => !ASSET_TYPE_ORDER.includes(type)).sort(),
  ];
  const candidates = assetType ? (assetsByType.get(assetType) ?? []) : [];
  const nearestAsset =
    coords && candidates.length > 0
      ? candidates.reduce((nearest, candidate) =>
          distanceKm(coords, candidate) < distanceKm(coords, nearest) ? candidate : nearest,
        )
      : null;
  const nearestAssetDistanceKm = coords && nearestAsset ? distanceKm(coords, nearestAsset) : null;

  function applyLocationTypeMatch(
    requestedType: Asset["type"] | "",
    point: { lat: number; lng: number },
  ) {
    const match = nearestAssetToLocation(assets.data ?? [], point);
    if (!match) {
      setAssetCorrection({
        requestedType: requestedType
          ? (ASSET_TYPE_NAMES[requestedType] ?? requestedType.toLowerCase())
          : "",
        actualType: "",
        distanceKm: null,
        updated: false,
      });
      return;
    }

    const actualType = ASSET_TYPE_NAMES[match.asset.type] ?? match.asset.type.toLowerCase();
    if (match.distanceKm > MAX_ASSET_MATCH_DISTANCE_KM) {
      setAssetCorrection({
        requestedType: requestedType
          ? (ASSET_TYPE_NAMES[requestedType] ?? requestedType.toLowerCase())
          : "",
        actualType,
        distanceKm: match.distanceKm,
        updated: false,
      });
      return;
    }

    if (!requestedType) {
      setAssetType(match.asset.type);
      setAssetCorrection(null);
      return;
    }

    if (requestedType === match.asset.type) {
      setAssetType(requestedType);
      setAssetCorrection(null);
      return;
    }

    setAssetType(match.asset.type);
    setAssetCorrection({
      requestedType: ASSET_TYPE_NAMES[requestedType] ?? requestedType.toLowerCase(),
      actualType,
      distanceKm: match.distanceKm,
      updated: true,
    });
  }

  function useDeviceLocation() {
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      const message = "This browser does not provide location services.";
      setLocationError(message);
      toast.error(message);
      return;
    }

    if (typeof window !== "undefined" && !window.isSecureContext) {
      const message = "Location requires a secure page. Open this site on localhost or HTTPS.";
      setLocationError(message);
      toast.error(message);
      return;
    }

    setLocationError(null);
    setGettingLocation(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const point = { lat: pos.coords.latitude, lng: pos.coords.longitude };
        setCoords(point);
        setLocationError(null);
        setGettingLocation(false);
        applyLocationTypeMatch(assetType, point);
        toast.success("Current location captured.");
      },
      (error) => {
        const message =
          error.code === 1
            ? "Location access is blocked. Allow Location for this site in your browser settings, then try again."
            : error.code === 2
              ? "Your device could not determine a location. Turn on Location Services and Wi-Fi, then retry."
              : error.code === 3
                ? "Location lookup timed out. Check your connection and try again."
                : "Could not read your location. Check this site's location permission and retry.";
        setLocationError(message);
        setGettingLocation(false);
        toast.error(message);
      },
      { enableHighAccuracy: false, timeout: 20000, maximumAge: 0 },
    );
  }

  async function handleSelectedPhoto(file: File) {
    const allowedTypes = ["image/jpeg", "image/png", "image/webp"];
    if (!allowedTypes.includes(file.type)) {
      toast.error("Please select a JPG, PNG, or WebP image.");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      toast.error("Image must be smaller than 10 MB.");
      return;
    }

    setSelectedFile(null);
    setImageUrl("");
    setImageValidation(null);
    setPhotoRejection(null);
    setUploading(true);
    try {
      const validation = await validateReportImage(file, issueType);
      setImageValidation(validation);
      if (validation.status === "not_relevant") {
        setPhotoRejection({
          title: "Photo does not match this report",
          message: validation.message,
        });
        return;
      }

      const uploaded = await uploadImage(file);
      setSelectedFile(file);
      setImageUrl(uploaded.url);
      if (validation.status === "needs_review") {
        toast.message("Photo saved for officer review", { description: validation.message });
      } else {
        toast.success("Photo checked and uploaded.");
      }
    } catch (error) {
      setSelectedFile(null);
      setImageUrl("");
      setImageValidation(null);
      toast.error(error instanceof Error ? error.message : "Photo validation or upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) await handleSelectedPhoto(file);
    e.target.value = "";
  }

  async function openCamera() {
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      toast.error("Camera access is not supported on this device/browser.");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: {
            ideal: "environment",
          },
        },
        audio: false,
      });

      streamRef.current = stream;

      setCameraOpen(true);

      requestAnimationFrame(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
        }
      });
    } catch (error) {
      console.error(error);

      toast.error(
        "Camera access was denied or unavailable. Please allow camera access and try again.",
      );
    }
  }

  function stopCamera() {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => {
        track.stop();
      });

      streamRef.current = null;
    }

    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }

    setCameraOpen(false);
  }

  async function capturePhoto() {
    const video = videoRef.current;
    if (!video) {
      toast.error("Camera is not ready yet.");
      return;
    }
    if (video.videoWidth === 0 || video.videoHeight === 0) {
      toast.error("Camera is still starting. Please try again.");
      return;
    }

    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext("2d");
    if (!context) {
      toast.error("Unable to capture the photo.");
      return;
    }

    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      async (blob) => {
        if (!blob) {
          toast.error("Unable to create the image.");
          return;
        }
        const file = new File([blob], `road-photo-${Date.now()}.jpg`, { type: "image/jpeg" });
        stopCamera();
        await handleSelectedPhoto(file);
      },
      "image/jpeg",
      0.9,
    );
  }

  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => {
          track.stop();
        });
      }
    };
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();

    if (!assetType) {
      toast.error("Select an infrastructure type.");
      return;
    }

    if (countWords(description) < 2) {
      setDescriptionError("Please describe the issue in at least 2 words.");
      descriptionRef.current?.focus();
      return;
    }
    if (countWords(description) > MAX_DESCRIPTION_WORDS) {
      setDescriptionError("Keep the description within " + MAX_DESCRIPTION_WORDS + " words.");
      descriptionRef.current?.focus();
      return;
    }

    if (!selectedFile || !imageUrl) {
      setPhotoRejection({
        title: "Photo required",
        message: "Attach a clear photo of the affected area before submitting this report.",
      });
      return;
    }

    if (!coords) {
      toast.error("Capture your current location before submitting the report.");
      return;
    }

    if (
      !nearestAsset ||
      nearestAssetDistanceKm === null ||
      nearestAssetDistanceKm > MAX_ASSET_MATCH_DISTANCE_KM
    ) {
      applyLocationTypeMatch(assetType, coords);
      return;
    }

    if (uploading) {
      toast.error("Please wait for the image upload to finish.");
      return;
    }

    const point = coords;

    setSubmitting(true);

    try {
      if (selectedFile && imageUrl) {
        const validation = await validateReportImage(selectedFile, issueType);
        setImageValidation(validation);
        if (validation.status === "not_relevant") {
          setSelectedFile(null);
          setImageUrl("");
          setPhotoRejection({
            title: "Photo does not match this report",
            message: validation.message,
          });
          return;
        }
      }

      const complaint = await submitComplaint({
        assetId: nearestAsset.id,
        issueType,
        description: description.trim(),
        latitude: point.lat,
        longitude: point.lng,
        imageUrl,
      });

      toast.success("Report submitted", {
        description: "AI analysis and risk scoring have started.",
      });

      void runPipeline(complaint.id).then(() =>
        toast.success("AI analysis complete", {
          description: "A risk score has been assigned to your report.",
        }),
      );

      void navigate({
        to: "/citizen/complaints/$complaintId",
        params: {
          complaintId: complaint.id,
        },
      });
    } catch (error) {
      console.error(error);

      toast.error("Submission failed. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  if (assets.isError) {
    return <ErrorState onRetry={() => void assets.refetch()} />;
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-foreground">Report an issue</h1>

        <p className="mt-1 text-sm text-muted-foreground">
          Geo-tagged reports are analysed automatically and escalated by risk.
        </p>
      </div>

      <Section title="Issue details">
        {assets.isLoading ? (
          <div className="space-y-3">
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
            <Skeleton className="h-24" />
          </div>
        ) : (
          <form className="space-y-4" onSubmit={(e) => void handleSubmit(e)}>
            <div className="space-y-1.5">
              <Label htmlFor="asset">Affected asset</Label>

              <Select
                value={assetType}
                disabled={gettingLocation}
                onValueChange={(value) => {
                  const selectedType = value as Asset["type"];
                  if (coords) {
                    applyLocationTypeMatch(selectedType, coords);
                  } else {
                    setAssetType(selectedType);
                    setAssetCorrection(null);
                  }
                }}
              >
                <SelectTrigger id="asset">
                  <SelectValue placeholder="Select road, highway, bridge, flyover or tunnel" />
                </SelectTrigger>

                <SelectContent>
                  {orderedAssetTypes.length > 0 ? (
                    orderedAssetTypes.map((type) => (
                      <SelectItem key={type} value={type}>
                        {ASSET_TYPE_LABELS[type] ?? type}
                      </SelectItem>
                    ))
                  ) : (
                    <SelectItem value="__no-assets" disabled>
                      No registered infrastructure types
                    </SelectItem>
                  )}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="issue">Issue type</Label>

              <Select
                value={issueType}
                onValueChange={(v) => {
                  setIssueType(v as IssueType);
                  setImageValidation(null);
                }}
              >
                <SelectTrigger id="issue">
                  <SelectValue />
                </SelectTrigger>

                <SelectContent>
                  {ISSUE_TYPES.map((t) => (
                    <SelectItem key={t} value={t}>
                      {t}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="description">Description</Label>

              <Textarea
                ref={descriptionRef}
                id="description"
                rows={4}
                value={description}
                onChange={(e) => {
                  const next = e.target.value;
                  if (countWords(next) <= MAX_DESCRIPTION_WORDS) {
                    setDescription(next);
                  } else {
                    const words = next.trim().split(/\s+/u).slice(0, MAX_DESCRIPTION_WORDS);
                    setDescription(words.join(" "));
                  }
                  setDescriptionError(null);
                }}
                aria-describedby={
                  descriptionError ? "description-help description-error" : "description-help"
                }
                placeholder="Describe what you observed, e.g. a deep pothole in the left lane causing vehicles to swerve."
              />
              <div
                id="description-help"
                className="flex items-start justify-between gap-3 text-xs text-muted-foreground"
              >
                <p>Describe what happened and any immediate safety risk.</p>
                <p className="shrink-0 tabular-nums" aria-live="polite">
                  {countWords(description)} / {MAX_DESCRIPTION_WORDS} words
                </p>
              </div>
              {descriptionError && (
                <p id="description-error" role="alert" className="text-xs text-destructive">
                  {descriptionError}
                </p>
              )}
            </div>

            {/* Road image */}
            <div className="space-y-3">
              <Label>Affected asset photo</Label>

              <div className="grid gap-3 sm:grid-cols-2">
                <Button
                  type="button"
                  variant="outline"
                  className="h-12"
                  onClick={() => void openCamera()}
                  disabled={uploading || submitting}
                >
                  <Camera className="mr-2 size-5" />
                  Take photo
                </Button>

                <label
                  htmlFor="gallery-photo"
                  className={`flex h-12 cursor-pointer items-center justify-center rounded-md border border-input bg-background px-4 text-sm font-medium transition hover:bg-accent hover:text-accent-foreground ${
                    uploading || submitting ? "pointer-events-none opacity-50" : ""
                  }`}
                >
                  <Image className="mr-2 size-5" />
                  Choose from gallery
                </label>

                <input
                  id="gallery-photo"
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  className="hidden"
                  onChange={(e) => void handleFileChange(e)}
                  disabled={uploading || submitting}
                />
              </div>

              {/* Webcam preview */}
              {cameraOpen && (
                <div className="space-y-3 rounded-lg border border-border bg-muted/30 p-3">
                  <video
                    ref={videoRef}
                    autoPlay
                    playsInline
                    muted
                    className="aspect-video w-full rounded-lg bg-black object-cover"
                  />

                  <div className="flex gap-2">
                    <Button
                      type="button"
                      onClick={() => void capturePhoto()}
                      disabled={uploading || submitting}
                      className="flex-1"
                    >
                      <Camera className="mr-2 size-4" />
                      Capture photo
                    </Button>

                    <Button
                      type="button"
                      variant="outline"
                      onClick={stopCamera}
                      disabled={uploading || submitting}
                    >
                      Cancel
                    </Button>
                  </div>
                </div>
              )}

              <p className="text-xs text-muted-foreground">
                The current model checks potholes and road cracks. Other issue types go to officer
                review. Photo checks cannot verify the exact asset or GPS location.
              </p>

              {selectedFile && (
                <p className="text-xs text-muted-foreground">Selected: {selectedFile.name}</p>
              )}

              {uploading && (
                <p className="flex items-center gap-2 text-xs text-muted-foreground">
                  <Loader2 className="size-3 animate-spin" />
                  Checking photo and uploading...
                </p>
              )}

              {selectedFile && imageUrl && imageValidation && !uploading && (
                <p
                  className={`text-xs ${imageValidation.status === "relevant" ? "text-green-700" : "text-amber-700"}`}
                >
                  {imageValidation.message}
                </p>
              )}
            </div>

            {/* Location */}
            <div className="space-y-2 rounded-lg border border-border p-3">
              <p className="flex items-center gap-1.5 text-sm font-medium text-foreground">
                <MapPin className="size-4 text-primary" aria-hidden="true" />
                Location
              </p>

              <p className="text-xs text-muted-foreground">
                {coords
                  ? `${coords.lat.toFixed(5)}, ${coords.lng.toFixed(5)}`
                  : "Capture your current location to match the nearest registered asset."}
              </p>

              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={useDeviceLocation}
                disabled={gettingLocation || submitting}
              >
                {gettingLocation
                  ? "Getting location…"
                  : coords
                    ? "Refresh my location"
                    : "Use my location"}
              </Button>
              {locationError && (
                <p role="alert" className="text-xs text-destructive">
                  {locationError}
                </p>
              )}
              {coords && assetType && nearestAssetDistanceKm !== null && (
                <p className="text-xs text-muted-foreground">
                  {nearestAssetDistanceKm <= MAX_ASSET_MATCH_DISTANCE_KM
                    ? "Nearest registered " +
                      assetType.toLowerCase() +
                      " selected automatically" +
                      (nearestAssetDistanceKm < 0.1
                        ? "."
                        : " (" + nearestAssetDistanceKm.toFixed(1) + " km away).")
                    : "No registered " +
                      assetType.toLowerCase() +
                      " is within " +
                      MAX_ASSET_MATCH_DISTANCE_KM +
                      " km."}
                </p>
              )}
            </div>

            {/* Submit */}
            <Button type="submit" className="w-full" disabled={submitting || uploading}>
              {submitting ? (
                <Loader2 className="size-4 animate-spin" aria-hidden="true" />
              ) : (
                <Camera className="size-4" aria-hidden="true" />
              )}

              {submitting ? "Submitting..." : uploading ? "Uploading..." : "Submit report"}
            </Button>
          </form>
        )}
      </Section>

      <AlertDialog
        open={assetCorrection !== null}
        onOpenChange={(open) => {
          if (!open) setAssetCorrection(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {assetCorrection?.updated
                ? "Infrastructure type updated for this location"
                : "No nearby registered asset"}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {assetCorrection?.updated ? (
                <>
                  There is no nearby registered {assetCorrection.requestedType} asset. A{" "}
                  {assetCorrection.actualType} is registered{" "}
                  {assetCorrection.distanceKm?.toFixed(1)} km away, so the selection was updated to{" "}
                  {ASSET_TYPE_LABELS[assetType] ?? assetType}.
                </>
              ) : assetCorrection?.actualType ? (
                <>
                  No registered asset is within {MAX_ASSET_MATCH_DISTANCE_KM} km. The closest record
                  is a {assetCorrection.actualType} {assetCorrection.distanceKm?.toFixed(1)} km
                  away, so the selected type was left unchanged. Check the pin or contact the
                  authority to add the missing asset record.
                </>
              ) : (
                <>
                  No registered asset could be matched to this location. Check the pin and try
                  again.
                </>
              )}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogAction onClick={() => setAssetCorrection(null)}>
              {assetCorrection?.updated
                ? "Continue with " + (ASSET_TYPE_LABELS[assetType] ?? assetType)
                : "Review location"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <AlertDialog
        open={photoRejection !== null}
        onOpenChange={(open) => {
          if (!open) setPhotoRejection(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{photoRejection?.title}</AlertDialogTitle>
            <AlertDialogDescription>{photoRejection?.message}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogAction onClick={() => setPhotoRejection(null)}>
              Choose another photo
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
