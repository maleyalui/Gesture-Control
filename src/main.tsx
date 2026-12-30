import { createRoot } from "react-dom/client";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { Notch } from "./ui/Notch";
import { MenuBar } from "./ui/MenuBar";
import { Dock } from "./ui/Dock";
import { Switcher } from "./ui/Switcher";
import { Launcher } from "./ui/Launcher";
import { Widgets } from "./ui/Widgets";
import "./styles.css";

const views = { notch: Notch, menubar: MenuBar, dock: Dock, switcher: Switcher, launcher: Launcher, widgets: Widgets };
// In a plain browser, ?view=dock previous on piece.
const label = "__TAURI_INTERNALS__" in window
    ? getCurrentWindow().label
    : (new URLSearchParams(location.search).get("view") ?? "notch");
const View = views[label as keyof typeof views] ?? Notch;

createRoot(document.getElementById("root")!).render(<View />);