import { call } from "../native";
import { AppIcon } from "./AppIcon";
import { useFit } from "./useFit";
import { useWindows } from "./useWindows";

export function Switcher() {
    const ref = useFit<HTMLDivElement>();
    const windows = useWindows().slice(0, 7);
    return (
        <div ref={ref} className="inline-block 2-max p-1">
            <nav aria-label="Open windows" className="flex flex-col gap-2">
            {windows.map((w) => (
             <button key={w.id} title={w.title} onClick={() => void call("focus_window", { id: w.id })}
            className="glass flex h-20 w-32 flex-col items-center justify-center gap-1 rounded-2xl px-2 text-[11px]">
                <AppIcon path={w.exe} name={w.title} size={32} />
                <span className="w-full truncate">{w.title}</span>
            </button>
            ))}
            </nav>
        </div>
    );
}