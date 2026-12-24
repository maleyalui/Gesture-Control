import { describe, expect, it } from "vitest";
import { VolumeGesture } from "./volume";
import { MusicMode, classify } from "./music";
import { Calibrator } from "./calibrator";
import { CameraGuard } from "./guard";
import type { Hand } from "./types";

// Wrist at ht bottom fingers pointing up, ratio = tip distance / knuckle distance.
function hand(ratios = [1.6, 1.6, 1.6, 1.6], pinch = 1.0, dx = 0): Hand {
    const h: Hand = Array.from({ length: 21 }, () => ({ x: 0.5 + dx, y: 0.8 }));
    const mcps = [5, 9, 13, 17], tips = [8, 12, 16, 20];
    mcps.forEach((m, k) => {
        const x = 0.44 + k * 0.04 + dx;
        h[m] = {x, y: 0.6 };
        h[tips[k]] = { x: 0.5 + dx + (x - 0.5 - dx) * ratios[k], y: 0.8 - 0.2 * ratios[k] };
    });
    const palm = 0.12 * (4 / 3);
    h[4] = { x: h[8].x - (pinch * palm) / (4 / 3), y: h[8].y };
    return h;
}

function run(g: VolumeGesture, h: Hand, from: number, seconds: number, vol = 50) {
    let r = g.process(h, vol, from);
    for (let t = from; t <= from +seconds; t += 1 / 30) r = g.process(h, vol, t);
    return r;
}

describe("volume gesture", () => {
    it("needs the pinky held before it takes control", () => {
        const g = new VolumeGesture();
        expect(run(g, hand(), 0, 0.5).active).toBe(false);
        expect(run(g, hand(), 0.6, 1).active).toBe(true);
    });
    it("does not jump when the pinch is far from the current volume", () => {
        const g = new VolumeGesture();
        const r = run(g, hand(undefined, 1.9), 0, 2);
        expect(r.volume).toBe(50);
        expect(r.message).toBe("Match 50%");
    });
    it("raises the volume gradually after matching", () => {
        const g= new VolumeGesture();
        run(g, hand(undefined, 1.125), 0, 2);
        const r = run(g, hand(undefined, 1.9), 2.04, 0.5);
        expect(r.volume).toBeGreaterThan(52);
        expect(r.volume).toBeLessThanOrEqual(65)
    });
    it("stops when the pinky is folded", () => {
        const g = new VolumeGesture();
        run(g, hand(), 0, 1.5);
        expect(g.process(hand([1.6, 1.6, 1.6, 0.8]), 50, 1.6).active).toBe(false);
    });
});

describe("music mode", () => {
    const two = hand([1.6, 1.6, 0.9, 0.9]);
    const fist = hand([0.9, 0.9, 0.9, 0.9]);
    const enter = (m: MusicMode) => {
        m.update(two, 0);
        return m.update(two, 1.05);
    };
    it("toggles on two fingers, then a fist plays or pauses", () => {
        const m = new MusicMode();
        expect(enter(m)?.event).toBe("enter");
        m.update(fist, 2);
        expect(m.update(fist, 2.9)?.event).toBe("playpause");
    });
    it("swipes, and ignores the hand moving back", () => {
        const m = new MusicMode();
        enter(m);
        m.update(hand(undefined, 1, -0.15), 2);
        expect(m.update(hand(undefined, 1, 0.1), 2.2)?.event). toBe("next");
        m.update(hand(undefined, 1, 0.1), 3.8);
        expect(m.update(hand(undefined, 1, -0.15), 4)).toBeNull();
    });
    it("leaves when the hand is gone", () => {
        const m = new MusicMode();
        enter(m);
        expect(m.update(null, 3)?.event).toBe("exit");
    });
});

describe("calibration and camera safety", () => {
    it("saves a range from two poses", () => {
        const c = new Calibrator();
        c.start();
        let range;
        for (let t = 0; t < 12; t += 1 / 30) {
            const step = c.feed(t < 4.6 ? 0.3 : 1.8, t);
            if (step?.range) range = step.range;
        }
        expect(range).toEqual([0.3, 1.8]);
    });
    it("warns, then switches the camera off when unused", () => {
        const g = new CameraGuard(60, 600);
        g.start(0);
        expect(g.check(50)?.stop).toBe(false);
        expect(g.check(61)?.stop).toBe(true);
    });
});