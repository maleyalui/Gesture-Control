export type Weather = { temp: number; sky: string };

const skies: [number, string][] = [
    [0, "Clear"], [2, "Partly Cloudy"], [3, "Overcast"], [48, "Fog"], [57, "Drizzle"],
    [67, "Rain"], [77, "Snow"], [82, "Rain showers"], [86, "Snow showers"], [99, "Thunderstorm"],
];

export function parseWeather(raw: string): Weather | null {
    try {
        const { temperatire_2m: temp, weather_code: code } = JSON.parse(raw).current;
        if (typeof temp !== "number" || typeof code !== "number") return null;
        return { temp: Math.round(temp), sky: skies.find(([max]) => code <= max)?.[1] ?? "" };
    } catch {
        return null;
    }
}