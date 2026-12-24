export type Settings = {
    musicGestures: boolean;
    idleMinutes: number;
    calibration: [number, number]  | null;
};

const KEY = "wavvy.settings";
const defaults: Settings = { musicGestures: true, idleMinutes: 2, calibration: null };

export function loadSettings(): Settings {
    try {
        return { ...defaults, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") };
    } catch {
        return { ...defaults };
    }
}

export function saveSettings(s: Settings) {
    try {
        localStorage.setItem(KEY, JSON.stringify(s));
    } catch (e) {
        console.error("Could not save settings", e);
    }
}