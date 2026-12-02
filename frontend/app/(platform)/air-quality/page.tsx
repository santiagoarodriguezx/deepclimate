import type { Metadata } from "next";
import { AirQualityCenter } from "@/components/air-quality/air-quality-center";

export const metadata: Metadata = { title: "Calidad del aire" };

export default function AirQualityPage() {
  return <AirQualityCenter />;
}
