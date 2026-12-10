# Gesture Volume Control

**Control your Windows PC volume using natural hand gestures.**
Gesture Volume Control is a lightweight desktop application that uses your webcam and real-time hand tracking to control system volume. Adjust your volume by pinchind and spreading your thumb and index finger

##  Features
- **Gesture-based volume control:** Adjust master volume using thumb and index finger movements.
- **Hand tracking:** Powered by MediaPipe.
- **Custom calibration:** Personalize the pinch range to suit you hand and movement.
- **Smooth volume transitions:** Filtering and rate limiting help prevent sudden volume spike.
- **Animated desktop interface:** A animated orb provides visual feedback and quick controls.
- **Automatic camera recovery:** Attempts to reconnect if the webcam temporarily disconnects.
- **Sound feedback:** Audio cues indicate activation, deactivation and calibration events.
- **Persistent calibration:** Your calibration settings are saved locally.

## System Requirements
- Windows 10 or Windows 11 (64-bit).
- A working webcam.
- Internet connection for the initial download.
- Sufficient permissions to access your webcam and control Windows audio.

**Platform availability:** The current release is designed for Windows. macOS support is planned for a future release.

## Installation
1. Download the application.
2. Run `GestureVolume.exe`.
3. Allow webcam access when Windows requests permission.
5. Wait for the application to initialize.

On its first camera startup, the application downloads the required models if it is not available.

## How to Use

### 1. Launch the application

The application starts as a compact floating desktop orb.

### 2. Expand the interface

Move your mouse over the orb to reveal its controls.

### 3. Start hand tracking

Click on start camera to activate the webcam and begin hand tracking.

### 4. Activate gesture control

Raise your pinky while keeping your index finger extended.

Hold the gesture for approximately one second to activate volume control.

### 5. Adjust volume

Move your thumb and index finger:

- Pinch them closer together to decrease volume.
- Spread the apart to increase volume.

### 6. Stop Controlling volume

Lower or fold your pinky to deactivate gesture control.

### 7. Calibrate

Use the calibration control to personalize your gesture range.

Follow the two calibration stages:

1. Pinch your thumb and index finger together.
2. Spread your thumb and index finger comfortably apart.

The calibration is saved automatically.

**Tip:**Right-click the calibration control to reset the saved calibration and return to the default range.

## Interface Controls

| Control | Function |
|---|---|
| Play | Starts webcam tracking |
| Stop | Stops webcam tracking |
| Calibration | Starts or cancels calibration |
| Close | Exits the application |
| Right-click Calibration | Resets calibration |

Press `ESC` to close the application

## Configure and Storage

The application stores calibration data in a writable per-user directory.

On Windows:

```text
%APPDATA%\GestureVolume\calibration.json
```

This allows calibration settings to survive application updates and reinstallions, provided the user data directory is preserved.

The MediaPipe hand-tracking model is stored sparately in the application's assets directory.

## Troubleshooting
|Problem | Possible soultion |
|---|---|
| Webcam does not start | Check Windows camera permisiions. |
| Camera is already in use | Close other applications using the webcam.|
| Hand tracking is unreliable | Improve lighting and keep your hand visible. |
|Volume control feels inconsistent | Run the calibration process again.|
|Initial startup takes longer | Allow time for the hand-tracking model download.|
|Application cannot control volume | Check your Windows audio output device.|
|Application fails to launch | Check Windows security settings and the application installation.|

## Development

Gesture Volume Control is built using :
- Python
- OpenCV
- MediaPipe Tasks
- NumPy
- Tkinter
- Pillow
- Pycaw
- Comtyoes
- PyInstaller

## Updates

Development:

- macOS support
- Expanded gesture control.
- Additional desktop settings.
- Improved customization.
- Enhanced application packaging and distribution.


## License
Gesture Volume Control is distributed under a proprietary end-user license.

Purchasing the application grants a license to use the software, not ownership of its source code or intellectual property.

See `TERMS.md` for the applicable terms and conditions.

---

**Gesture Volume Control**

*Your hands. Your volume. Your control.*
:::
