import { useEffect, useState } from "react";
import { BeatDetector } from "../beat";
import { call } from "../native";

/** Bars that move with whatever the PC is playing. */
export function Equalizer() {
  const [level, setLevel] = useState<[number, number]>([0, 0]);
  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const detector = new BeatDetector();
    const id = setInterval(async () => {
      const peak = await call<number>("audio_peak");
      if (peak !== null) setLevel(detector.feed(peak, performance.now() / 1000));
    }, 66);
    return () => clearInterval(id);
  }, []);
  const [music, pulse] = level;
  return (
    <span aria-hidden className="flex h-4 shrink-0 items-center gap-[3px]">
      {[0.6, 1, 0.75, 0.9].map((k, i) => (
        <span key={i} className="w-[3px] rounded-full bg-sky-400" style={{ height: 3 + 13 * Math.min(1, k * (music * 0.7 + pulse)) }} />
      ))}
    </span>
  );
}
