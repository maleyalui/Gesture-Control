// port for safety.py
export class CameraGuard {
    private started = 0;
    private last = 0;
    private warned = false;

    constructor(public idle = 120, public max = 3600) {}

    start(now: number) {
        this.started = this.last = now;
        this.warned = false;
    }

    activity(now: number) {
        this.last = now;
        this.warned = false;
    }

    check(now: number, locked = false, gap = 0): { stop:boolean; text: string } | null {
        if (gap > 20) return { stop: true, text: "Camera off: computer was asleep" };
        if (locked) return { stop: true, text: "Camera off: screen locked" };
        if (now - this.started >= this.max) return { stop: true, text: "Camera off: time limit reached" };
        const left = this.idle - (now - this.last);
        if (left <= 0) return { stop: true, text: "Camera off: not in use" };
        if (left <= 15 && !this.warned) {
            this.warned = true;
            return { stop: false, text: `Camera off in ${Math.ceil(left)}s, raise your pinky` };
        }
        return null;
    }
}