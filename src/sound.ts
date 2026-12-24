// the soft cues from control.py, played with webAudio.
const NOTES = {
    activate: [[130.81, 0.12], [164.81, 0.16]],
    deactivate: [[164.81, 0.12], [110, 0.18]],
    limit: [[220, 0.1]],
    success: [[130.81, 0.1], [164.81, 0.1], [196, 0.16]],
    fail: [[110, 0.12], [82.41, 0.16]],
} as const;

let ctx: AudioContext | null = null;

export function play(name: keyof typeof NOTES) {
    ctx ??= new AudioContext();
    let at = ctx.currentTime;
    for (const [freq, dur] of NOTES[name]) {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.frequency.value = freq;
        gain.gain.setValueAtTime(0, at);
        gain.gain.linearRampToValueAtTime(0.16, at + 0.025);
        gain.gain.linearRampToValueAtTime(0, at + dur);
        osc.connect(gain).connect(ctx.destination);
        osc.start(at);
        osc.stop(at + dur);
        at += dur + 0.008;
    }
}
