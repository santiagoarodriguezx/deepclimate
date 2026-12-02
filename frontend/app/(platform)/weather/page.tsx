import type { Metadata } from "next";
import { WeatherCenter } from "@/components/weather/weather-center";

export const metadata: Metadata = { title: "Meteorología" };

export default function WeatherPage() {
  return <WeatherCenter />;
}
