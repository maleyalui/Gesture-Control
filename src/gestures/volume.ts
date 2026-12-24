import { config as defaults, type Config } from "./config";
import type { Hand, Point } from "./types";

export type VolumeResult = {
    active: boolean;
    volume: number;
    message: string;
    pinchLive: number | null;
};

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
const median = (xs: number[]) => {
    const s = [...xs].sort((a, b) => a -b);
    const m = s.length >> 1;
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};

export class VolumeGesture {
    aspect = 4 / 3;
    active = false;
    private activationStarted: number | null = null;
    private controlStarted = 0;
    private lastSeen: number | null = null;
    private current: number;
    private target: number;
    private smoothed: number;
    private engaged = false;
    private takeoverDiff: number | null = null;
    private history: number[] = [];
    private lastUpdate: number | null = null;
    private range: [number, number] | null = null;

    constructor(private cfg: Config = defaults, initial = 50) {
        this.current = this.smoothed = initial;
        this.target = Math.round(initial);
    }

    setRange(low: number, high: number): boolean {
        if (!(high - low >= this.cfg.pinchMinSpan)) return false;
        this.range = [low, high];
        return true;
    }

    clearRange() {
        this.range = null;
    }

    reset() {
        this.active = false;
        this.activationStarted = null;
        this.history = [];
    }

    private dist(a: Point, b: Point) {
        return Math.hypot((a.x - b.x) * this.aspect, a.y - b.y);
    }

    private result(active: boolean, message: string, pinchLive: number | null = null): VolumeResult {
        return { active, message, pinchLive, volume: active ? this.target : Math. round(this.current) };
    }

    private begin(now: number, systemVolume: number | null) {
        this.active = true;
        this.controlStarted = now;
        this.history = [];
        if (systemVolume !== null) this.current = clamp(systemVolume, 0, 100);
        this.engaged = false;
        this.takeoverDiff = null
        this.smoothed = this.current;
        this.target = Math.round(this.current);   
    }

    process(hand: Hand | null, systemVolume: number | null, now:number): VolumeResult {
        const c = this.cfg;
        const dt = this.lastUpdate === null ? 0 : Math.min(now - this.lastUpdate, 0.1);
        this.lastUpdate = now;

        const palm = hand ? this.dist(hand[5], hand[17]) : 0;
        if (!hand || palm < 0.001) {
            // A short tracking dropout must not end an active session.
            if (this.active && this.lastSeen !== null && now - this.lastSeen <= c.lostGrace)
                return this.result(true, "Tracking…");
            this.reset();
            return this.result(false, hand ? "Adjust your hand" : "How your hand");
        }
        this.lastSeen= now;

        const wrist = hand[0];
        const pinchLive = this.dist(hand[4], hand[8]) / palm;
        const pinky = this.dist(hand[20], wrist) / Math.max(this.dist(hand[17], wrist), 0.001);
        const index = this.dist(hand[8], wrist) / Math.max(this.dist(hand[5], wrist), 0.001);

        if (pinky < c.pinkyFoldBelow || index <= c.indexOpenAbove) {
            this.reset();
        } else if (pinky > c.pinkyRaiseAbove && !this.active) {
            if (this.activationStarted === null) this.activationStarted = now;
            else if (now - this.activationStarted >= c.activationHold) this.begin(now, systemVolume);
        }

        if (!this.active)
            return this.result(
            false,
            this.activationStarted !== null ? "Hold your pinky." : "Raise your pinky",
            pinchLive,
        );

        this.history = [...this.history, pinchLive].slice(-5);
        const stable = median(this.history);
        const [rawLow, rawHigh] = this.range ?? [c.pinchMin, c.pinchMax];
        const margin = (rawHigh - rawLow) * c.endMargin;
        const low = rawLow + margin;
        const desired = clamp((stable - low) / (rawHigh - margin - low), 0, 1) * 100;

        //soft takeover: no change until your pinch meets the current volume.
        if (!this.engaged) {
            const diff = desired - this.current;
            const crossed = this.takeoverDiff !== null && this.takeoverDiff * diff < 0;
            this.takeoverDiff = diff;
            if (Math.abs(diff) <=  c.takeoverTolerance || crossed) this.engaged = true;
            else {
                this.smoothed = this.current;
                return this.result(true, `Match ${Math.round(this.current)}%`, pinchLive);
            }
        }

        if (now - this.controlStarted >= c.settle) {
            const alpha = 1 - Math.exp(-dt / Math.max(c.smoothing, 0.01));
            this.smoothed += alpha * (desired - this.smoothed);
                const diff = this.smoothed - this.current;
                const max = (diff > 0 ? c.maxRate : c.maxRateDown) * dt;
                this.current = clamp(this.current + clamp(diff, -max, max), 0, 100);
        }

        if (this.current <= 0.5) this.target = 0;
        else if (this.current >= 99.5) this.target = 100;
        else if (Math.abs(this.current - this.target) >= Math.max(c.step, 1))
            this.target = Math.round(this.current);

        return this.result(true, "Active", pinchLive)
    }
}