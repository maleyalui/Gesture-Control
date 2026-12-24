// Port of pinchCalibrator in control.py
import { config as defaults, type Config } from "./config";

const READY = 2.5, SAMPLE = 2, MIN_SAMPLES =8;

export type CalibrationStep = { message: string; range?: [number, number]; done?: boolean };

export class Calibrator {
    private stage: "closed"| "open" | null = null;
    private t0: number | null = null;
    private samples: number[] = [];
    private closed = 0;

    constructor(private cfg: Config = defaults) {}

    get running() {
        return this.stage !== null;
    }

    start() {
        this.stage = "closed";
        this.t0 = null;
    }
    cancel() {
        this.stage = null;
    }
    feed(pinch: number | null, now: number): CalibrationStep | null {
        if (!this.stage) return null;
        if (this.t0 === null) {
            this.t0 = now;
            this.samples = [];
        }
        const elapsed = now - this.t0;
        const n = this.stage === "closed" ? "1/2" : "2/2";
        if (elapsed < READY) {
            const what = this.stage === "closed" ? "Pinch thumb and index" : "Spread thumbe and index";
            return { message: `${n}: ${what} ${Math.max(1, Math.ceil(READY - elapsed))}`};
        }
        if (elapsed < READY + SAMPLE) {
            if (pinch !== null) this.samples.push(pinch);
            return { message: "Could not see your hand", done: true };
        }
        const s = [...this.samples].sort((a, b) => a - b);
        const m = s.length >> 1;
        const value = s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
        if (this.stage === "closed") {
            this.closed = value;
            this.stage = "open";
            this.t0 = null;
            return { message: "1/2 done" };
        }
        this.cancel();
        if (value - this.closed < this.cfg.pinchMinSpan)
            return { message: "Range too small, try again", done: true };
        return { message: "Calibrated", done: true, range: [this.closed, value] };
    }
} 