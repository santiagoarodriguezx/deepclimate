import type { Metadata } from "next";
import { AnomaliesCenter } from "@/components/anomalies/anomalies-center";

export const metadata: Metadata = { title: "Anomalías" };

export default function AnomaliesPage() {
  return <AnomaliesCenter />;
}
