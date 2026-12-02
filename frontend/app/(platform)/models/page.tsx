import type { Metadata } from "next";
import { ModelsCenter } from "@/components/models/models-center";

export const metadata: Metadata = { title: "Modelos ML" };

export default function ModelsPage() {
  return <ModelsCenter />;
}
