import { useEffect, useState } from "react";
import { call } from "../native";
import { useFit } from "./useFit";
import { useClock } from "./useClock";
import { useSettings } from "../settings";
import { parseWeather, Weather } from "../weather";

export function Widgets() {
    const ref = useFit<HTMLDivElement>();
    const now = useClock();
    const [settings, update] = useSettings();
    const [found, setFound] = useState<[number, number] | null>(null);
    const auto = settings.autoLocation && found !== null;
    const name = auto ? "Your location" : settings.place.name;
    const [lat, lon] = auto ? found : [settings.place.lat, settings.place.lon];
    const [weather, setWeather] = useState<Weather | null>(null);
    const [editing, setEditing] = useState(false);
    const today = new Date().toDateString();
    const ml = settings.water.day === today ? settings.water.ml : 0;

    // Ask windows where we are, for 30 mins
    useEffect(() => {
        if (!settings.autoLocation) return;
        let live = true;
        const locate = async () => {
            const at = await call<[number, number] | null>("location");
            if (live && at) setFound(at);
        };
        void locate();
        const id = setInterval(locate, 30 * 60000);
        return () => { live = false; clearInterval(id); };
    }, [settings.autoLocation]);

    useEffect(() => {
        let live = true;
        setWeather(null);
        const load = async () => {
            const raw = await call<string>("weather", { lat, lon });
            const next = raw ? parseWeather(raw) : null;
            if (live && next) setWeather(next);
        };
        void load();
        const id = setInterval(load, 15 * 60000);
        return () => { live  = false; clearInterval(id); };
    }, [lat, lon]);

    return (
        <div ref={ref} className="inline-flex w-[260px] flex-col gap-3 p-1">
            {!settings.depth.on && (
                <div className="glass rounded-[26px] p-5">
                    <div className="text-[14px] font-semibold">{now.date}</div>
                    <div className="text-[46px] leading-tight font-light whitespace-nowrap">{now.time}</div>
                </div>
            )}
            <div className="glass flex items-center justify-between rounded-[26px] p-2 text-lg">
                {([["prev", "Previous track", "⏮"], ["playpause", "Play or pause", "⏯"], ["next", "Next track", "⏭"]] as const).map(([action, label, icon]) => (
                    <button key={action} aria-label={label} className="h-11 flex-1 rounded-2xl" onClick={() => void call("media_key", { action })}>{icon}</button>
                ))}
            </div>

            <div className="glass rounded-[26px] p-5 text-[13px]">
            <div className="text-[13px]"><div className="text-[24px] font-semibold">{(ml / 1000).toFixed(2)} L</div>water today</div>
            <div className="flex gap-2">
                <button className="h-11 rounded-2xl px-3  text-[13px" onClick={() => update({ water: { day: today, ml: 0 }})}>Reset</button>
                <button aria-label="Add a glass of water" className="h-11 w-11 rounded-full bg-[#0a66d6] text-xl text-white" onClick={() => update({ water: { day: today, ml: + 250 } })}>+</button>
            </div>
        </div>

        <div className="glass rounded-[26px] p-5 text-[13px]">
            <button className="font-semibold underline" onClick={() => setEditing(!editing)}>{name}</button>
            <div className="text-[48px] font-light">{weather ? `${weather.temp}°` : "-"}</div>
            <div>{weather?.sky ?? "Loading weather"}</div>
            <div className="mt-1 text-[11px] opacity-70">Weather data by Open-Meteo.com</div>
            {editing && (
                <form className="mt-3 flex flex-col gap-2" onSubmit={(e) => {
                    e.preventDefault();
                    const f = new FormData(e.currentTarget);
                    const next = { name: String(f.get("name")), lat: Number(f.get("lat")), lon: Number(f.get("lon")) };
                    if (Math.abs(next.lat) <= 90 && Math.abs(next.lon) <= 180) { update({ place: next, autoLocation: false }); setEditing(false); }
                }}>
                    {([["name", "Place", settings.place.name], ["lat", "Latitude", settings.place.lat], ["lon" , "Longitude", settings.place.lon]] as const).map(([key, label, value]) => (
                        <label key={key} className="flex items-center justify justify-between gap-2">
                            {label}
                            <input name={key} required defaultValue={value} className="tile h-9 w-32 px-2" />
                            </label>
                    ))}
                    <button className="h-10 rounded-xl bg-[#0a66d6] font semibold text-white">Save</button>
                    <button type="button" className="tile h-10" onClick={() => { update({ autoLocation: true }); setEditing(false); }}>Use my location</button>
                    </form>
            )}
        </div>
    </div>
    );
}