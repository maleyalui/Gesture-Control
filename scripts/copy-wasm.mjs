// MediaPipe's runtime ships inside the app, so hand tracking works offline
import { cpSync } from "node:fs";
cpSync("node_modules/@mediapipe/tasks-vision/wasm", "public/wasm", { recursive: true });