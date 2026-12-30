// Port of BeatDetector
const SILENCE = 0.003;

export class BeatDetector {
    private last: number | null = null;
    private ref = 0.05;
    private avg = 0;
    private pulse = 0;
    private music = 0;
    private loudSince: number | null = null;
    private lastBeat = -9;

    feed(input: number, now: number): [music:number, pulse: number] {
        const dt = this.last === null ? 0.066 : Math.min(Math.max(now - this.last, 0.001), 0.2);
        this.last = now;
        const peak = Math.max(0, Math.min(1, input));
        this.ref = Math.max(peak, this.avg) * (1 - Math.exp(-dt / 0.6), 0.02);
        const norm = peak > SILENCE ? Math.min(1, peak / this.ref) : 0;
        this.avg += (norm - this.avg) * (1 - Math.exp(-dt / 0.6));
        this.pulse *= Math.exp(-dt / 0.16);
        if (norm > 0.25 && norm > this.avg * 1.3 + 0.05 && now - this.lastBeat > 0.2) {
            this.lastBeat = now;
            this.pulse = Math.max(this.pulse, Math.min(1, (norm - this.avg) * 2.5 + 0.35));
        }
        if (peak > SILENCE) this.loudSince ??= now;
        else this.loudSince = null;
        const playing = this.loudSince !== null && now - this.loudSince > 0.4;
        const target = playing ? 0.4 + 0.6 * this.avg : 0;
        this.music += (target - this.music) * (1 - Math.exp(-dt  / 0.5));
        return [this.music, this.pulse];
    }
}