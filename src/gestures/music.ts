// port of media.py
// fist play/pause, swipe right = next, swipe left = previous
import { config as defaults, type Config } from "./config";
import type { Hand } from "./types";

export type MediaAction = "playpause" | "next" | "prev";
export type MusicEvent = { event: "enter" | "exit" | MediaAction; text: string };
type Pose = "fist" | "two" | null;

export function classify(hand: Hand, c: Config = defaults): Pose {
    const w = hand[0];
    const d = (i: number) => Math.hypot(hand[i].x - w.x, hand[i].y - w.y);
    const [i, m, r, p] = [[8, 5], [12, 9], [16, 13], [20, 17]].map
    (([tip, mcp]) => d(tip) / Math.max(d(mcp), 1e-6),
);
if (Math.max(i, m, r, p) < c.fingerFoldedBelow) return "fist";
if (i > c.fingerExtendedAbove && m > c.fingerExtendedAbove &&
    r < c.fingerFoldedBelow && p < c.fingerFoldedBelow) return "two";
    return null;
}

export class MusicMode {
    active = false;
    holding = false;
    private pose: Pose = null;
    private poseSince = 0;
    private fired = false;
    private xs: [ number, number][] = []
    private coolUntil = 0;
    private toggleUntil = 0;
    private lock: { dir: MediaAction | null; until: number } = { dir: null, until: 0};
    private lastActivity = 0;
    private lastSeen = 0;

    constructor(private cfg: Config = defaults) {}

    reset() {
        this.active = this.holding = this.fired = false;
        this.pose = null;
        this.xs = [];
        this.coolUntil = this.toggleUntil = 0;
        this.lock = { dir: null, until: 0};
    }

    private leave(now: number): MusicEvent {
        this.active = false;
        this.xs = [];
        this.toggleUntil = now + 1;
        return { event: "exit", text: "Music mode off"};
    }

    update(hand: Hand | null, now: number, allowed = true): MusicEvent | null {
        const c = this.cfg;
        if (!allowed) {
            if (this.active || this.holding) this.reset();
            return null;
        }
        if (!hand) {
            this.pose = null;
            this.holding = false;
            this.xs = [];
            return this.active && now - this.lastSeen > c.musicLostSeconds ? this.leave(now) : null;
        }
        this.lastSeen = now;

        const pose = classify(hand, c);
        if (pose !== this.pose) {
            this.pose = pose;
            this.poseSince = now;
            this.fired = false;
        }
        const held = now - this.poseSince;
        this.holding = pose === "two" && !this.fired && now >= this.toggleUntil;

        if (this.holding && held >= c.musicToggleHold) {
            this.fired = true;
            this.holding = false;
            this.xs = [];
            this.toggleUntil = now + 1;
            this.coolUntil = now + 0.4;
            this.lastActivity = now;
            this.active = !this.active;
            return this.active
            ? { event: "enter", text: "Music mode" }
            : { event: "exit", text: "Music mode off" };

        }

        if (!this.active) return null;
        if (now - this.lastActivity > c.musicIdleSeconds) return this.leave(now);

        if (pose === "fist") {
            this.xs = [];
            if (!this.fired && now >= this.coolUntil && held >= c.mediaHold) {
                this.fired = true;
                this.coolUntil = now + c.mediaCooldown;
                this.lastActivity = now;
                return { event: "playpause", text: "Play / Pause" };
            }
            return null;
        }

        const x = hand[9].x;
        this.xs.push([now, x]);
        this.xs = this.xs.filter(([t]) => now - t <= c.mediaSwipeWindow);
        if (now < this.coolUntil) return null;
        const values = this.xs.map(([, v]) => v);
        const right = x - Math.min(...values);
        const left = Math.max(...values) - x;
        const dir: MediaAction | null =
            right >= c.mediaSwipeDistance && right >= left ? "next"
            :left >= c.mediaSwipeDistance ? "prev" : null;
        if (!dir) return null;
        if (this.lock.dir && dir !== this.lock.dir && now < this.lock.until) return null;
        this.xs = [];
        this.lock = { dir, until: now + c.mediaSwipreLockout };
        this.coolUntil = now + c.mediaCooldown;
        this.lastActivity = now;
        return { event: dir, text: dir === "next" ? "Next track" : "Previous track" };
    }
}