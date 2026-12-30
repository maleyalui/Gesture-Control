import { useLayoutEffect, useRef } from "react";
import { call } from "../native";

// Keeps the window exactly as big as its contents
export function useFit<T extends HTMLElement>() {
    const ref = useRef<T>(null)
    useLayoutEffect(() => {
        const el = ref.current!;
        const observer = new ResizeObserver(() =>
        void call("fit_panel", { width: el.offsetWidth, height: el?.offsetHeight }),
    );
    observer.observe(el);
    return () => observer.disconnect();
    }, []);
    return ref; 
}