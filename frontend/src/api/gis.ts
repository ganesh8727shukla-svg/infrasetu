import type { FeatureCollection } from "geojson";
import { request } from "./client";

export interface MapExtent {
  west: number;
  south: number;
  east: number;
  north: number;
}

export type OfficialRoadCollection = FeatureCollection & {
  source: string;
  sourceUrl: string;
  truncated: boolean;
};

export async function getOfficialRoadNetwork(extent: MapExtent): Promise<OfficialRoadCollection> {
  const params = new URLSearchParams({
    west: String(extent.west),
    south: String(extent.south),
    east: String(extent.east),
    north: String(extent.north),
  });
  return request<OfficialRoadCollection>(`/gis/roads?${params}`);
}
