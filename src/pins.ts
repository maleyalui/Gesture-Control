import type { App } from "./settings";

export const MAX_PINNED = 16;

/** A dock entry for a program or shortcut path */
export function appFromPath(path: string): App | null {
    const found = /([^\\/]+)\.(exe|lnk)$/i.exec(path);
    return found ? { name: found[1], path } : null;
}

export function pin(pinned: App[], added: (App | null)[]): App [] {
    const list = [...pinned];
    for (const app of added) {
        if (app && !list.some((p) => p.path.toLowerCase() === app.path.toLowerCase())) list.push(app);
    }
    return list.slice(0, MAX_PINNED);
}