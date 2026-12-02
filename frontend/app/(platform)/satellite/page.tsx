import type { Metadata } from "next";
import { useStations } from "@/lib/hooks/use-siata";
import { SatellitePageView } from "@/components/satellite/satellite-page-view";

export const metadata: Metadata = { title: "Explorador satelital" };

export default function SatellitePage() {
  return <SatellitePageView />;
}
