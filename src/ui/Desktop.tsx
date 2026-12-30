import { useEffect, useRef, useState } from "react";
import { listen } from "@tauri-apps/api/event";
import { useSettings, type Depth } from "../settings";
import { useClock } from "./useClock";
import { call, inTauri } from "../native";
import { loadLayer, saveLayer, type Layer } from "../photo";
import { wallpapers } from "./wallpapers";

export function Desktop() {
    const [settings, update] = useSettings();
    const depth = settings.depth;
    const now = useClock();
    const [editing, setEditing] = useState(!inTauri && location.search.includes("edit"));
    const [spot, setSpot] = useState<{ x: number; y: number } | null>(null); // while dragging
    const [photo, setPhoto] = useState<{ photo?: string; cutout?: string }>({});
    const grab = useRef<{ dx: number; dy: number } | null>(null);

    const change = (patch: Partial<Depth>) => update({ depth: { ...depth, ...patch } });
    const done = () => void call("desktop_edit", { editing: false });

    useEffect(() => {
        if (!inTauri) return;
        const un = listen<boolean>("desktop-edit", (e) => setEditing(e.payload));
        return () => void un.then((f) => f());
    }, []);

    useEffect(() => {
        const urls: string[] = [];
        let live = true;
        void Promise.all([loadLayer("photo"), loadLayer("cutout")]).then(([a, b]) => {
            if (!live) return;
            const url = (blob: Blob | null) => {
                if (!blob) return undefined;
                const u = URL.createObjectURL(blob);
                urls.push(u);
                return u;
            };
            setPhoto({ photo: url(a), cutout: url(b) });
        });
        return () => { live = false; urls.forEach(URL.revokeObjectURL); };
    }, [depth.photoVersion]);

    const pick = async (layer: Layer, file?: File) => {
        if (!file) return;
        await saveLayer(layer, file);
        // A new photo makes the old cut-out wrong.
        if (layer === "photo") await saveLayer("cutout", new Blob());
        change({ wallpaper: "photo", photoVersion: Date.now() });
    };

    const art = depth.wallpaper === "photo" ? null : wallpapers[depth.wallpaper];
    const at = spot ?? depth;
    const [hour] = now.time.split(" ");
    const image = "pointer-events-none absolute inset-0 h-full w-full object-cover";

    return (
        <main className="relative h-screen w-screen overflow-hidden bg-slate-900" onKeyDown={(e) => e.key === "Escape" && done()}>
            {art ? art.back : photo.photo && <img src={photo.photo} alt="" className={image} />}

            <div
                role={editing ? "slider" : undefined}
                aria-label={editing ? "Clock position. Drag it, or use the arrow keys" : undefined}
                aria-valuetext={editing ? `${Math.round(at.x * 100)}% across, ${Math.round(at.y * 100)}% down` : undefined}
                tabIndex={editing ? 0 : -1}
                className={`absolute -translate-x-1/2 -translate-y-1/2 touch-none text-center whitespace-nowrap text-white ${editing ? "cursor-grab rounded-3xl outline-2 outline-dashed outline-white/80" : ""}`}
                style={{ left: `${at.x * 100}%`, top: `${at.y * 100}%`, textShadow: "0 1px 12px rgb(0 0 0 / 0.18)" }}
                onPointerDown={(e) => {
                    if (!editing) return;
                    e.currentTarget.setPointerCapture(e.pointerId);
                    grab.current = { dx: e.clientX / innerWidth - depth.x, dy: e.clientY / innerHeight - depth.y };
                }}
                onPointerMove={(e) => {
                    if (!grab.current) return;
                    const clamp = (v: number) => Math.min(0.95, Math.max(0.05, v));
                    setSpot({ x: clamp(e.clientX / innerWidth - grab.current.dx), y: clamp(e.clientY / innerHeight - grab.current.dy) });
                }}
                onKeyDown={(e) => {
                    const step = { ArrowLeft: [-0.01, 0], ArrowRight: [0.01, 0], ArrowUp: [0, -0.01], ArrowDown: [0, 0.01] }[e.key];
                    if (editing && step) change({ x: depth.x + step[0], y: depth.y + step[1] });
                }}
            >
                <div style={{ fontSize: `${depth.size * 14}vh` }} className="font-semibold">{now.date}</div>
                <div style={{ fontSize: `${depth.size * 100}vh`, lineHeight: 1 }} className="font-bold tracking-tight">{hour}</div>
            </div>

            {art ? art.front : photo.cutout && <img src={photo.cutout} alt="" className={image} onError={(e) => (e.currentTarget.hidden = true)} />}

            {editing && (
                <div className="glass absolute bottom-28 left-1/2 flex -translate-x-1/2 items-center gap-3 rounded-3xl p-3 text-[13px] whitespace-nowrap">
                    {(["nairobi", "ridge", "tide"] as const).map((key) => (
                        <button
                            key={key}
                            aria-pressed={depth.wallpaper === key}
                            onClick={() => change({ wallpaper: key })}
                            className={`h-11 rounded-2xl px-4 ${depth.wallpaper === key ? "bg-[#0a66d6] text-white" : "tile"}`}
                        >
                            {wallpapers[key].name}
                        </button>
                    ))}
                    <label className="tile flex h-11 cursor-pointer items-center !rounded-2xl px-4">
                        My photo
                        <input type="file" accept="image/*" className="sr-only" onChange={(e) => void pick("photo", e.target.files?.[0])} />
                    </label>

                    <label className="tile flex h-11 cursor-pointer items-center !rounded-2xl px-4" title="A transparent PNG of the front of your photo, same size">
                        My cut-out PNG
                        <input type="file" accept="image/png" className="sr-only" onChange={(e) => void pick("cutout", e.target.files?.[0])} />
                    </label>

                    <label className="flex items-center gap-2">
                        Size
                        <input type="range" min={0.12} max={0.55} step={0.01} value={depth.size} onChange={(e) => change({ size: Number(e.target.value) })} />
                    </label>

                    <button className="h-11 rounded-2xl bg-[#0a66d6] px-5 font-semibold text-white" onClick={done}>Done</button>
                </div>
            )}
        </main>
    );
}