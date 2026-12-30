import { useEffect, useState } from "react";
import { call } from "../native";

export type OpenWindow = { id: string; title: string; exe: string }

export function useWindows() {
    const [windows, setWindows] = useState<OpenWindow[]>([]);
    useEffect(() => {
        const poll = async () => setWindows((await call<OpenWindow[]>("list_windows")) ?? []);
        void poll();
        const id = setInterval(poll, 1500);
        return () => clearInterval(id);
    }, []);
    return windows;
}