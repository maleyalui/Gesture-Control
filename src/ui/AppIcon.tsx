import { useEffect, useState } from "react";
import { call } from "../native";

const cache = new Map<string, Promise<string | null>>();

export function AppIcon({ path, name, size = 36 }: { path: string; name: string; size?: number }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    if (!cache.has(path)) cache.set(path, call<string>("app_icon", { path }));
    void cache.get(path)!.then((s) => live && setSrc(s));
    return () => void (live = false);
  }, [path]);
  return src ? (
    <img src={src} alt="" width={size} height={size} draggable={false} />
  ) : (
    <span aria-hidden className="flex items-center justify-center rounded-lg bg-slate-500/30 font-bold" style={{ width: size, height: size }}>
      {name.slice(0, 2)}
    </span>
  );
}
