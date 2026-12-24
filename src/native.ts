// Every call into windows goes through here
import { invoke } from "@tauri-apps/api/core";
import { emit, listen } from "@tauri-apps/api/event";

export const inTauri = "__TAURI_INTERNALS__" in window;

export async function call<T>(cmd: string, args?: Record<string, unknown>): Promise<T | null> {
    if (!inTauri) return null;
    try {
        return await invoke<T>(cmd, args);
    } catch (e) {
        console.error(cmd, e);
        return null;
    }
}

export function on(event: string, handler: () => void): () => void {
    if (!inTauri) return () => {};
    const un = listen(event, handler);
    return () => void un.then((f) => f());
}

export const send = (event: string) => (inTauri ? emit(event) : Promise.resolve());