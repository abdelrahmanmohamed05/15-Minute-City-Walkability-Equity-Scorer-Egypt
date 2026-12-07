export const env = {
  apiUrl: process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000",
  mapStyleUrl: process.env.NEXT_PUBLIC_MAP_STYLE_URL?.trim() || "",
};
