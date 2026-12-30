// port of reminders.py
import { useEffect, useRef } from "react";
import type { Settings } from "./settings";

const ITEMS = {
    eyes: { minutes: 20, label: "Eye break: look away for 20 s"},
    stretch: { minutes: 45, label: "Get up and strecth" },
    water: { minutes: 60, label: "Time for some water" },
} as const;

export function useReminders(enabled: Settings["reminders"], notify: (text: string) => void) {
    const next = useRef<Partial<Record<keyof typeof ITEMS, number>>>({});
    const on = useRef(enabled);
    on.current = enabled;
    useEffect(() => {
        const id = setInterval(() => {
            const now = Date.now();
            for (const key of Object.keys(ITEMS) as (keyof typeof ITEMS)[]) {
                const item = ITEMS[key];
                if (!on.current[key]) delete next.current[key];
                else if (!next.current[key]) next.current[key] = now + item.minutes * 60000;
                else if (now >= next.current[key]!) {
                    notify(item.label);
                    next.current[key] = now + item.minutes * 60000;
                }
            }
        }, 1000);
        return () => clearInterval(id);
    }, [notify]);
}