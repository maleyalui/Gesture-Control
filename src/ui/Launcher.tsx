import { useEffect, useRef, useState } from "react";
import { call, inTauri } from "../native";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { useSettings, type App } from "../settings";
import { AppIcon } from "./AppIcon";

export function Launcher() {
    const [apps, setApps] = useState<App[]>([]);
    const [query, setQuery] = useState("");
    const [settings, update] = useSettings();
    const input = useRef<HTMLInputElement>(null);
    const close = () => void call("show_launcher", { show: false });

    useEffect(() => {
        const load = async () => {
            setQuery("");
            input.current?.focus();
            setApps((await call<App[]>("list_apps")) ?? []);
        };
        void load()
        if (!inTauri) return;
        const un = getCurrentWindow().onFocusChanged(({ payload }) => (payload ? void load() : close()));
        return () => void un.then((f) => f());
    }, []);

    const found = apps.filter((a) => a.name.toLowerCase().includes(query.toLowerCase()));
    const open = (a: App) => { void call("launch_app", { path: a.path }); close(); };
    const pin = (a: App) => {
        const has = settings.pinned.some((p) => p.path === a.path);
        update({ pinned: has ? settings.pinned.filter((p) => p.path !== a.path) : [...settings.pinned, a].slice(0, 10) });
    };

    return (
        <div className="glass flex h-screen w-screen flex-col gap-3 rounded-[28px] p-4" onKeyDown={(e) => e.key === "Escape" && close()}>
            <input ref={input} value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search apps"
            placeholder="Search apps" className="tile h-11 px-4 text-[15px] outline-none"
            onKeyDown={(e) => e.key === "Enter" && found[0] && open(found[0])} />
            <p className="m-0 px-1 text=[12px]">Right-click an app to pin it to the dock.</p>
            <div className="grid flex-1 grid-cols-5 content-start gap-1 overflow-y-auto">
                {found.map((a) => (
                    <button key={a.path} onClick={() => open(a)} onContextMenu={(e) => { e.preventDefault(); pin(a); }}
                    className="flex h-24 flex-col items-center justify-center gap-2 rounded-2xl px-1 text-[12px] hover:bg-slate-500/20">
                        <AppIcon path={a.path} name={a.name} size={44} />
                        <span className="w-full truncate">{settings.pinned.some((p) => p.path === a.path) ? "pin ": ""}{a.name}</span>
                    </button>
                ))}
            </div>
        </div>
    )
}