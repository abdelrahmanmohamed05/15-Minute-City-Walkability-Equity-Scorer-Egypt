import { redirect } from "next/navigation";

export default async function EquityPage({
  searchParams,
}: {
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>;
}) {
  const area = (await searchParams).area;
  const areaId = Array.isArray(area) ? area[0] : area;
  redirect(areaId ? `/city-insights?area=${encodeURIComponent(areaId)}` : "/city-insights");
}
