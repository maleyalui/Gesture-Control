import { createRoot } from "react-dom/client";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { Notch } from "./ui/Notch";
import { MenuBar } from "./ui/MenuBar";
import "./styles.css";

const inTauri = "__TAURI_INTERNALS__" in window;
const label = inTauri ? getCurrentWindow().label : "notch";

createRoot(document.getElementById("root")!).render(label === "menubar" ? <MenuBar /> : <Notch />);