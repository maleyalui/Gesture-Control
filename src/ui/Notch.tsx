import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { useWavvy } from "../useWavvy";
import { call, on } from "../native";
import { useClock } from "./useClock";

export function Notch() {
    const w = useWavvy();
    const [open, setOpen] = useState(false);
    const now = useClock();
    const root = useRef<HTMLDivElement>(null);
    const cameraOn = w.camera !== "off";
    const wide = w.active || w.music || w.camera === "reconnecting";

    useEffect(() => on("toggle-panel", () => setOpen((o) => !o)), []);

    // The window is only as big as what is drawn, so it never blocks clicks elsewhere.
    useLayoutEffect(() => {
        const el = root.current!;
        const fit = () => void call("fit_notch", { width: el.offsetWidth, height:el.offsetHeight });
        const observer = new ResizeObserver(fit);
        observer.observe(el);
        return () => observer.disconnect();
    }, []);

    return (
        <div ref={root} className="inline-flex w-max flex-col items-center gap-2 pb-1">
            <button
            onClick={() => setOpen(!open)}
            aria-expanded={open}
            aria-label="Open or close control center"
            className={`flex h-10 items-center justify-between gap-3 rounded-b-[20px] bg-[#07090d] px-5 text-[13px] font-semibold text-white transition-[width] duration-300 ${wide ? "w-[380px]" : "w-[250px]"}`}
            >
                <span aria-hidden className={`h-2 w-2 shrink-0 rounded-full ${cameraOn ? "bg-amber-400" : "bg-slate-600"}`} />
                {w.active ? (
                    <span className="h-2 flex-1 overflow-hidden rounded-full bg-slate-700">
                        <span className="block h-2 rounded-full bg-sky-400" style={{ width: `${w.volume}%` }} />
                    </span>
                ) : (
                    <span className="truncate">{cameraOn ? w.status : now.time}</span>
                )}
                <span className="shrink-0 text-emarals-300">{w.volume}%</span>
            </button>

            {open && (
                <section className="glass flex w-[340px] flex-col gap-2.5 rounded-[28px] p-3.5 teext-[13px]">
                    <div className="grid grid-cols-2 gap-2.5">
                        <Toggle on={cameraOn} onClick={() => (cameraOn ? w.stop() : void.start())}>
                            Camera {cameraOn ? "on" : "off"}
                        </Toggle>
                        <Toggle on={w.settings.musicGestures} onClick={() => w.update({ musicGestures: !w.settings.musicGestures })}>
                            Music gestures
                        </Toggle>
                    </div>

                    <div className="tile p-3.5">
                        <label htmlFor="volume" className="font-semibold">
                            Volume {w.volume}%
                        </label>
                        <input
                            id="volume" type="range" min={0} max={100} value={w.volume}
                            onChange={(e) => w.setVolume(Number(e.target.value))}
                            className="mt-2 h-7 w-full accent-[#0a66d6]"
                            />
                    </div>

                    <div className="tile flex items-center justify-between p-2">
                        <Media action="prev" label="Previous track">⏮</Media>
                        <Media action="playpause" label="Play or pause">⏯</Media>
                        <Media action="next" label="Next track">⏭</Media>
                    </div>

                    <div className="tile flex flex-col gap-2 p-3.5">
                        <p role="status" className="m-0 font-semibold">{w.status}</p>
                        <div className="flex gap-2">
                            <button className="h-11 flex-1 rounded-xl bg-slate-500/20" onClick={w.calibrate}>Calibrate</button>
                            <button className="h-11 flex-1 rounded-xl bg-slate-500/20" onClick={w.resetCalibration}>Reset</button>
                        </div>
                        <label className="flex items-center justify-between">
                            Camera off.
                            <select
                            value={w.settings.idleMinutes}
                            onChange={(e) => w.update({ idleMinutes: Number(e.target.value) })}
                            className="h-9 rounded-lg bg-slate-500/20 px-2 text-inherit"
                            >
                                {[1, 2, 5, 10, 30].map((m) => <option key={m} value={m} className="text-black">{m} min</option>)}
                            </select>
                        </label>
                    </div>

                    <p className="m-0 px-1.5 text-[12px] leading-relaxed">
                        Raise pinky, then pinch: volume<br />
                        Two fingers, music mode on or off<br />
                        In music mode, fist: play or pause; swipe: next or previous
                    </p>
                </section>
            )}
        </div>
    );
}

function Toggle({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
    return (
        <button
        aria-pressed={on}
        onClick={onClick}
        className={`h-14 rounded-[18px] font-semibold ${on ? "bg-[#0a66d6] text-white" : "tile"}`}
        >
            {children}
        </button>
    );
}

function Media({ action, label, children }: { action: string; label: string; children: ReactNode }) {
    return (
        <button aria-label={label} className="h-11 flex-1 rounded-xl" onClick={() => void call("media_key", { action })}>
            {children}
        </button>
    );
}
