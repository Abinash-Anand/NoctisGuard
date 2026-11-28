export type SensorPin = {
  id: string;
  name: string;
  x: number;
  y: number;
  rssi: number | null;
};
export type SensorLayouts = Record<"house" | "flat", SensorPin[]>;
export const SENSOR_STORAGE_KEY = "sleepguardian.visual-preview.sensors.v1";
export function defaultSensors(): SensorPin[] {
  return [
    { id: "default-01", name: "B01", x: 76, y: 224, rssi: -56 },
    { id: "default-02", name: "B02", x: 565, y: 231, rssi: -49 },
    { id: "default-03", name: "B03", x: 245, y: 381, rssi: -68 },
    { id: "default-04", name: "B04", x: 706, y: 384, rssi: -61 },
  ];
}
export function readSensors(): SensorLayouts {
  const fallback = { house: defaultSensors(), flat: defaultSensors() };
  try {
    const value = JSON.parse(
      localStorage.getItem(SENSOR_STORAGE_KEY) || "null",
    );
    if (!value) return fallback;
    for (const layout of ["house", "flat"] as const) {
      const pins = value[layout];
      if (
        !Array.isArray(pins) ||
        pins.length > 24 ||
        !pins.every(
          (p) =>
            typeof p.id === "string" &&
            typeof p.name === "string" &&
            p.name.length <= 16 &&
            Number.isFinite(p.x) &&
            p.x >= 45 &&
            p.x <= 745 &&
            Number.isFinite(p.y) &&
            p.y >= 45 &&
            p.y <= 445 &&
            (p.rssi === null || Number.isFinite(p.rssi)),
        ) ||
        new Set(pins.map((p) => p.id)).size !== pins.length
      )
        return fallback;
    }
    return value as SensorLayouts;
  } catch {
    return fallback;
  }
}
