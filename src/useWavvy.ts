// This is the engine
import { useCallback, useEffect, useRef, useState } from "react";
import { FilesetResolver, HandLandmarker } from "@mediapipe/tasks-vision";
import { VolumeGesture } from "./gestures/volume";
import { MusicMode } from "./gestures/music";
import { Calibrator } from "./gestures/calibrator";
import { CameraGuard } from "./gestures/guard";
import { config } from "./gestures/config";
import { loadSettings, saveSettings, type Settings } from  "./settings";
import { call, on } from "./native";
import { play } from "./sound"; 

export type CameraState = "off" | "starting" | "on" | "reconnecting";

const clock = () => performance.now() / 1000;

async function createTracker() {
    const files = await FilesetResolver.forVisionTasks("/wasm");
    const options = (delegate: "GPU" | "CPU") => ({
        baseOptions: { modelAssetPath: "/models/hand_landmarker.task", delegate },
        runningMode: "VIDEO" as const,
        numHands: 1,
        minHandDetectionConfidence: 0.55,
        minHandPresenceConfidence: 0.55,
        minTrackingConfidence: 0.55,
    });
    try {
        return await HandLandmarker.createFromOptions(files, options("GPU"));
    } catch {
        return await HandLandmarker.createFromOptions(files, options("CPU"));
    }
}

export function useWavvy() {
    const [camera, setCamera] = useState<CameraState>("off");
    const [status, setStatus] = useState("Camera off");
    const [volume, setVolumeState] = useState(50);
    const [active, setActive] = useState(false);
    const [music, setMusic] = useState(false);
    const [settings, setSettings] = useState<Settings>(loadSettings);

    const settingsRef = useRef(settings);
    settingsRef.current = settings;
    const volumeRef = useRef(volume);
    const session = useRef(0);
    const stopRef = useRef<() => void>(() => {});
    const calibrator = useRef(new Calibrator());
    const hold = useRef(0);

    const say = useCallback((text: string, seconds = 0) => {
        setStatus(text);
        hold.current = clock() + seconds;
    }, []);

    const showVolume = useCallback((v: number) => {
        volumeRef.current = v;
        setVolumeState(v);
    }, []);

    const setVolume = useCallback((v: number) => {
        showVolume(v);
        void call("set_volume", { percent: v });
    }, [showVolume]);

    const update = useCallback((patch: Partial<Settings>) => {
        setSettings((old) => {
            const next = { ...old, ...patch};
            saveSettings(next);
            return next;
        });
    }, []);

    const stop = useCallback((reason = "Camera off") => {
        session.current++;
        stopRef.current();
        stopRef.current = () => {};
        calibrator.current.cancel();
        setCamera("off");
        setActive(false);
        setMusic(false);
        say(reason);
        void call("set_camera_indicator", { on: false });
    }, [say])

    const start = useCallback(async () => {
        const id = ++session.current;
        setCamera("starting");
        say("starting camera..");

        const volumeGesture = new VolumeGesture(config, volumeRef.current);
        const musicMode = new MusicMode();
        const guard = new CameraGuard(settingsRef.current.idleMinutes * 60);
        const video = document.createElement("video");
        video.muted = true;
        let stream: MediaStream | null = null;
        let tracker: HandLandmarker | null = null;
        let timer: number | undefined;
        let watchdog: number | undefined;
        const release = () => {
            clearTimeout(timer);
            clearInterval(watchdog);
            stream?.getTracks().forEach((t) => t.stop());
            tracker?.close();
            stream = null;
            tracker = null;
        };
        stopRef.current = release;
        const stale = () => session.current !== id;

        const openCamera = async () => {
            stream = await navigator.mediaDevices.getUserMedia({
                video: {width: 640, height: 480},
                audio: false,
            });
            video.srcObject = stream;
            await video.play()
            volumeGesture.aspect = video.videoWidth / video.videoHeight || 4 / 3;
        };

        try {
            tracker = await createTracker();
            if (stale()) return release();
            await openCamera();
            if (stale()) return release();
        } catch (e) {
            console.error(e);
            release();
            if (!stale()) stop("Camera error: check Windows camera permission");
            return;
        }

        setCamera("on");
        say("Raise you pinky");
        void call("set_camera_indicator", { on: true });
        guard.start(clock());

        let lastWall = Date.now();
        watchdog = window.setInterval(async () => {
            const gap = (Date.now() - lastWall) / 1000;
            lastWall = Date.now();
            const locked = (await call<boolean>("session_locked")) ?? false;
            if (stale()) return;
            guard.idle = settingsRef.current.idleMinutes * 60;
            const verdict = guard.check(clock(), locked, gap);
            if (!verdict) return;
            if (verdict.stop) {
                play("deactivate");
                stop(verdict.text);
            } else say(verdict.text, 4);
        }, 1000);

        let wasActive = false;
        let lastSent: number | null = null;
        let lastFrame = -1;

        const reconnect = async () => {
            setCamera("reconnecting");
            setActive(false);
            say("Camera lost · reconnecting…");
            volumeGesture.reset();
            musicMode.reset();
            calibrator.current.cancel();
            for (let wait = 1; !stale(); wait = Math.min(wait * 1.5, 5)) {
                await new Promise((r) => setTimeout(r, wait * 1000));
                if (stale()) return;
                try {
                    await openCamera();
                    if (stale()) return release();
                    setCamera("on");
                    say("Camera restored", 1.5);
                    return;
                } catch {
                    // Try again
                }
            }
        };

        const loop = async () => {
            if (stale()) return;
            const began = performance.now();
            const track = stream?.getVideoTracks()[0];
            if (!track || track.readyState === "ended") {
                await reconnect();
            } else if (tracker && video.readyState >= 2 && video.currentTime !== lastFrame) {
                lastFrame = video.currentTime;
                try {
                    const found = tracker.detectForVideo(video, began).landmarks[0];
                    // Mirror, so that moving your hand right means right.
                    const hand = found ? found.map((p) => ({x: 1 - p.x, y: p.y })) : null;
                    frame(hand, clock());
                } catch (e) {
                    console.error("Tracking error", e);
                }
            }
            if (!stale()) timer = window.setTimeout(loop, Math.max(1, 33 - (performance.now() - began)));
        };

        const frame = (hand: { x: number; y: number } [] | null, now: number) => {
            const calibrating = calibrator.current.running;
            const allowed = settingsRef.current.musicGestures && !wasActive && !calibrating;
            const hit = musicMode.update(hand, now, allowed);
            const result = volumeGesture.process(musicMode.active ? null : hand, volumeRef.current, now);
            setMusic(musicMode.active);

            if (calibrating) {
                const step = calibrator.current.feed(result.pinchLive, now);
                volumeGesture.reset();
                setActive(false);
                guard.activity(now);
                if (step) say(step.message, step.done ? 2 : 0);
                if (step?.range) {
                    update({ calibration: step.range });
                    play("success");
                } else if (step?.done) play("fail");
                return;
            }

            const saved = settingsRef.current.calibration;
            if (saved) volumeGesture.setRange(...saved);
            else volumeGesture.clearRange();

            if (hit) {
                say(hit.text, 1.5);
                play(hit.event === "enter" ? "activate" : hit.event === "exit" ? "deactivate" : "limit")
                if (hit.event !== "enter" && hit.event !== "exit") void call("media_key", { action: hit.event });
            }

            if (result.active && !wasActive) {
                lastSent = null;
                play("activate");
            } else if (!result.active && wasActive) play("deactivate");

            if (result.active && result.volume !== lastSent) {
                // Skip  the first report
                if (lastSent !== null) {
                    setVolume(result.volume);
                    if (result.volume === 0 || result.volume === 100) play("limit");
                }
                lastSent = result.volume;
            }

            wasActive = result.active;
            setActive(result.active);
            if (result.active || musicMode.active) guard.activity(now);
            if (now >= hold.current)
                setStatus(
                musicMode.active ? "Music mode . swipre or fist"
                : musicMode.holding ? "Hold for music mode…"
                : result.message,
            );
        };

        void loop();
    }, [say, stop, setVolume, update]);

    const calibrate = useCallback(() => {
        if (camera !== "on") return say("Start the camera first", 2);
        if (calibrator. current.running) {
            calibrator.current.cancel();
            say("Calibration cancelled", 1.5);
        } else calibrator.current.start();
    }, [camera, say]);

    // Keep the slider in step with the real Windows volume.
    useEffect(() => {
        const id = window.setInterval(async () => {
            const v = await call<number>("get_volume");
            if (v !== null && v !== volumeRef.current) showVolume(v);
        }, 500);
        return () => clearInterval(id);
    }, [showVolume]);

    // first run carries over the calibration saved by the python version
    useEffect(() => {
        if (settingsRef.current.calibration) return;
        void call<[number, number] | null>("legacy_calibration").then((range) => {
            if (range) update({ calibration: range });
        });
    }, [update]);

    useEffect(() => on("stop-camera", () => stop()), [stop]);
    useEffect(() => () => stopRef.current(), []);

    return {
        camera, status, volume, active, music, settings,
        start, stop, calibrate, setVolume, update,
        resetCalibration: () => {
            calibrator.current.cancel();
            update({ calibration: null });
            say("Calibration reset", 1.5);
        },
    };
}