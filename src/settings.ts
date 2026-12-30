import { useCallback, useEffect, useState } from "react";

export type App = { name: string; path: string };
export type Settings = {
    musicGestures: boolean;
    idleMinutes: number;
    calibration: [number, number]  | null;
    dock: boolean;
    widgets: boolean;
    switcher: boolean;
    hideTaskbar: boolean; // off unless you turn it on
    pinned: App[];
    water: { day: string; ml: number };
    reminders: { eyes: boolean; stretch: boolean; water: boolean };
    place: { name: string; lat: number; lon: number };
    autoLocation: boolean; // falls back to place when windows location is off
    autoHide: boolean;
    depth: Depth;
};

export type Depth = {
    on: boolean;
    wallpaper: "nairobi" | "ridge" | "tide" | "photo";
    x: number;
    y: number;
    size: number;
    photoVersion: number;
}

const KEY = "wavvy.settings";
const defaults: Settings = { 
    musicGestures: true, idleMinutes: 2, calibration: null,
    dock: true, widgets: true, switcher: true, hideTaskbar: false,
    pinned: [], water: { day: "", ml: 0 },
    reminders: { eyes: false, stretch: false, water: false },
    place: { name: "Nairobi", lat: -1.2864, lon: 36.8172 },
    autoLocation: true,
    autoHide: false,
    depth: { on:false, wallpaper: "nairobi", x:0.5, y:0.3, size: 0.3, photoVersion: 0 },
 };

export function loadSettings(): Settings {
    try {
        return { ...defaults, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") };
    } catch {
        return { ...defaults };
    }
}

export function useSettings() {
    const [settings, set] = useState<Settings>(loadSettings);

    useEffect(() => {
        const sync = () => set(loadSettings());
        window.addEventListener("storage", sync);
        window.addEventListener("wavvy-settings", sync);
        return () => {
            window.removeEventListener("storage", sync)
            window.removeEventListener("wavvy-settings", sync);
        };
    }, []);

    const update = useCallback((patch: Partial<Settings>) => {
        try {
            localStorage.setItem(KEY, JSON.stringify({ ...loadSettings(), ...patch }));
            window.dispatchEvent(new Event("wavvy-settings"));
        } catch (e) {
            console.error("Could not save settings", e);
        }
    }, []);

    return [settings, update] as const;
}
