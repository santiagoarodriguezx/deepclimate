import type { Metadata } from "next";
import { PredictionsCenter } from "@/components/predictions/predictions-center";

export const metadata: Metadata = { title: "Predicciones ML" };

export default function PredictionsPage() {
  return <PredictionsCenter />;
}
