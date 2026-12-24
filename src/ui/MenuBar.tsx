import { useEffect, useState } from "react";
import { call, send }  from "../native";
import { useClock } from "./useClock";

export function MenuBar() {
    const now = useClock();
    const [app, setApp] = useState("");
    const [battery, setBattery] = useState<number | null>(null);

    useEffect(() => {
        const poll = async () => {
            const title = await call<string>("active_window_title");
            if (title) setApp(title);
            setBattery(await call<number | null>("battery_percent"));
        };
        void poll();
        const id = setInterval(poll, 1000);
        return () => clearInterval(id);
    }, []);

    return (
        <header className="glass flex h-screen w-screen items-center justify-between !border-0 px-4 text-[13px]">
            <div className="flex min-w-0 gap-4">
                <strong>Wavvy</strong>
                <span className="max-w-[30w] truncate">{app}</span>
            </div>
            <div className="flex items-center gap-4">
                {battery !== null && <span>{battery}%</span>}
                <button className="h-full px-2" onClick={() => void send("toggle-panel")}>Control center</button>
                <span>{now.date} {now.time}</span>
            </div>
        </header>
    );
}