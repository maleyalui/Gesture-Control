import { resolve } from "@tauri-apps/api/path";

// the wallpaper ad the cut out
export type Layer = "photo" | "cutout";

function store(mode: IDBTransactionMode): Promise<IDBObjectStore> {
    return new Promise((resolve, reject) => {
        const open = indexedDB.open("wavvy", 1);
        open.onupgradeneeded = () => open.result.createObjectStore("layers");
        open.onsuccess = () => resolve(open.result.transaction("layers", mode).objectStore("layers"));
        open.onerror = () => reject(open.error);
    });
}

export async function saveLayer(layer: Layer, file: Blob) {
    const s = await store("readwrite");
    await new Promise((resolve, reject) => {
        const request = s.put(file, layer);
        request.onsuccess = resolve;
        request.onerror = () => reject(request.error);
    });
}

export async function loadLayer(layer: Layer): Promise<Blob | null> {
    const s = await store("readonly");
    return new Promise((resolve, reject) => {
        const request = s.get(layer);
        request.onsuccess = () => resolve((request.result as Blob) ?? null);
        request.onerror = () => reject(request.error);
    })
}