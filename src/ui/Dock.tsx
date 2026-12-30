import { useEffect, useState } from "react";
import { call } from "../native";
import { useSettings } from "../settings";
import { AppIcon } from "./AppIcon";
import { useFit } from "./useFit";
import { useWindows } from "./useWindows";

const tile = "flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl hover:bg-slate-500/20";

export function Dock() {
  const [settings, update] = useSettings();
  const ref = useFit<HTMLDivElement>();
  const windows = useWindows();
  const [battery, setBattery] = useState<number | null>(null);
  useEffect(() => {
    const poll = async () => setBattery(await call<number | null>("battery_percent"));
    void poll();
    const id = setInterval(poll, 30000);
    return () => clearInterval(id);
  }, []);

  // One dock entry per running program.
  const running = [...new Map(windows.map((w) => [w.exe || w.id, w])).values()].slice(0, 8);
  const today = new Date().toDateString();
  const ml = settings.water.day === today ? settings.water.ml : 0;

  return (
    <div ref={ref} className="inline-block w-max p-1">
      <nav aria-label="Dock" className="glass flex items-center gap-1.5 rounded-[28px] p-2 text-[13px]">
        <button className={`${tile} text-2xl`} aria-label="All apps" onClick={() => void call("show_launcher", { show: true })}>⠿</button>
        {settings.pinned.map((app) => (
          <button
            key={app.path} className={tile} title={`${app.name} (right-click to unpin)`} aria-label={app.name}
            onClick={() => void call("launch_app", { path: app.path })}
            onContextMenu={(e) => {
              e.preventDefault();
              update({ pinned: settings.pinned.filter((p) => p.path !== app.path) });
            }}
          >
            <AppIcon path={app.path} name={app.name} />
          </button>
        ))}
        {running.length > 0 && <span className="h-10 w-px bg-slate-400/60" />}
        {running.map((w) => (
          <button key={w.id} className={tile} title={w.title} aria-label={w.title} onClick={() => void call("focus_window", { id: w.id })}>
            <AppIcon path={w.exe} name={w.title} />
          </button>
        ))}
        <span className="h-10 w-px bg-slate-400/60" />
        <button className={tile} aria-label="Previous track" onClick={() => void call("media_key", { action: "prev" })}>⏮</button>
        <button className={tile} aria-label="Play or pause" onClick={() => void call("media_key", { action: "playpause" })}>⏯</button>
        <button className={tile} aria-label="Next track" onClick={() => void call("media_key", { action: "next" })}>⏭</button>
        {battery !== null && (
          <span role="img" aria-label={`Battery ${battery} percent`} className="flex h-14 w-14 items-center justify-center rounded-full"
            style={{ background: `conic-gradient(#1fa85c ${battery}%, #94a3b855 0)` }}>
            <span className="tile flex h-11 w-11 items-center justify-center !rounded-full font-bold">{battery}</span>
          </span>
        )}
        <button
          className="h-14 rounded-2xl bg-[#0a66d6] px-4 font-bold whitespace-nowrap text-white"
          title="Click: +250 ml. Right-click: reset" aria-label="Add a glass of water"
          onClick={() => update({ water: { day: today, ml: ml + 250 } })}
          onContextMenu={(e) => { e.preventDefault(); update({ water: { day: today, ml: 0 } }); }}
        >
          {(ml / 1000).toFixed(2)} L +
        </button>
      </nav>
    </div>
  );
}
