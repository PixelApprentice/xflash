import { XButton } from "@/components/x/Button";
import { useCallback, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { Camera, Maximize, Pause, Play, RotateCcw, Square, Volume2 } from "lucide-react";
import { toast } from "sonner";
import { useXflash } from "@/lib/xflash";
import { DataRows, ExpertOnly, PageHeader, Panel, QuickCheckRecorder, StationNav, StatusBadge } from "@/components/x/ui";

const SCREEN_COLORS = [
  ["Black", "#000000"],
  ["White", "#ffffff"],
  ["Red", "#ff0000"],
  ["Green", "#00ff00"],
  ["Blue", "#0000ff"],
  ["Yellow", "#ffff00"],
  ["Magenta", "#ff00ff"],
  ["Cyan", "#00ffff"],
] as const;

export function ScreenStudio() {
  const { session, probed } = useXflash();
  const [active, setActive] = useState<number | null>(null);
  const overlay = useRef<HTMLDivElement>(null);
  const activeColor = active === null ? undefined : SCREEN_COLORS[active];
  const displayInfo = session?.snapshot.display ?? probed?.display ?? null;
  const sysExt = session?.snapshot.system_extended ?? probed?.system_extended ?? null;

  const close = useCallback(() => {
    setActive(null);
    if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
  }, []);

  useEffect(() => {
    if (active === null) return;
    const keys = (event: KeyboardEvent) => {
      if (event.key === "Escape") close();
      if (event.key === " " || event.key === "ArrowRight") {
        event.preventDefault();
        setActive((value) => (value === null ? 0 : (value + 1) % SCREEN_COLORS.length));
      }
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        setActive((value) => (value === null ? 0 : (value - 1 + SCREEN_COLORS.length) % SCREEN_COLORS.length));
      }
    };
    window.addEventListener("keydown", keys);
    return () => window.removeEventListener("keydown", keys);
  }, [active, close]);

  useEffect(() => {
    if (active !== 0 || !overlay.current) return;
    void overlay.current.requestFullscreen?.().catch(() => undefined);
  }, [active]);

  return (
    <main className="x-main" id="main-content">
      <PageHeader
        title="Screen Studio"
        description="Inspect pixels, grayscale steps, sharpness, and motion. These are visual checks, not automated panel certification."
      />
      <QuickCheckRecorder checkId="display_pixels" />
      <div className="x-tool-grid">
        <Panel
          title="Dead & stuck pixel cycler"
          description="Cycle solid colors and inspect the whole panel for bright spots, dead subpixels, and backlight bleed."
        >
          <div className="x-color-chips" aria-label="Test colors">
            {SCREEN_COLORS.map(([name, color]) => (
              <span key={name} title={name} style={{ backgroundColor: color }} />
            ))}
          </div>
          <XButton id="launchScreenTestBtn" className="x-btn x-btn-p x-btn-block" onClick={() => setActive(0)}>
            <Maximize />
            Launch fullscreen test
          </XButton>
          <p className="x-form-note">Click or press Space for the next color. Arrow keys navigate; Escape exits.</p>
        </Panel>
        <Panel title="16-step grayscale" description="Confirm that adjacent steps remain distinguishable from black through white.">
          <div className="x-contrast" aria-label="16-step grayscale ramp">
            {Array.from({ length: 16 }, (_, index) => {
              const shade = Math.round((index / 15) * 255);
              return (
                <span
                  key={index}
                  className="x-contrast-step"
                  style={{ backgroundColor: `rgb(${shade} ${shade} ${shade})` }}
                  aria-label={`Step ${index + 1}`}
                />
              );
            })}
          </div>
        </Panel>
        <Panel title="1px sharpness grid" description="Look for scaling artifacts and uneven lines. Text should remain clean at each size.">
          <div id="checkerboardCanvas" className="x-checkerboard" aria-label="One pixel checkerboard pattern" />
          <div className="x-type-samples">
            <p className="text-[10px]">10px · The quick brown fox jumps over the lazy dog. 1234567890</p>
            <p className="text-xs">12px · Clean typography indicates even scaling.</p>
            <p className="text-sm font-bold">14px bold · Check edges and subpixel alignment.</p>
          </div>
        </Panel>
        <RefreshRateTest />
        <ExpertOnly>
          <Panel title="Display & EDID panel metadata" description="Reported by DRM/EDID or Windows WMI when available." className="x-span-full">
            <DataRows
              data={{
                ...(displayInfo ?? {}),
                backlight_type_hint: sysExt?.backlight_type ?? "Not queried",
              }}
            />
          </Panel>
        </ExpertOnly>
      </div>
      <StationNav previous={{ id: "ports", label: "Ports" }} next={{ id: "audio", label: "Next: Audio & camera" }} />
      {active !== null && activeColor && (
        <div
          id="screenTestOverlay"
          ref={overlay}
          className="x-screen-overlay"
          style={{ backgroundColor: activeColor[1] }}
          onClick={() => setActive((active + 1) % SCREEN_COLORS.length)}
          role="button"
          tabIndex={0}
          aria-label={`${activeColor[0]} screen test. Click for next color; Escape to exit.`}
        >
          <span>{activeColor[0]} · click for next · Esc to exit</span>
        </div>
      )}
    </main>
  );
}

function RefreshRateTest() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [running, setRunning] = useState(true);
  const [hz, setHz] = useState(0);
  const [frameTime, setFrameTime] = useState(0);
  useEffect(() => {
    if (!running) return;
    let frame = 0;
    const start = performance.now();
    let last = start;
    let count = 0;
    const tick = (now: number) => {
      const element = canvas.current;
      const context = element?.getContext("2d");
      if (element && context) {
        const styles = getComputedStyle(document.documentElement);
        context.clearRect(0, 0, element.width, element.height);
        const x = (((now - start) / 5) % (element.width + 80)) - 40;
        context.fillStyle = styles.getPropertyValue("--x-warn");
        context.fillRect(x, 38, 54, 30);
        context.fillStyle = styles.getPropertyValue("--x-text");
        context.fillRect(x + 12, 30, 30, 8);
      }
      count += 1;
      if (now - last >= 750) {
        setHz(Math.round(((count * 1000) / (now - start)) * 10) / 10);
        setFrameTime(Math.round(((now - start) / count) * 10) / 10);
        last = now;
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [running]);
  return (
    <Panel title="Motion & refresh estimate" description="Watch for duplicated trails or uneven motion. Estimated from browser frame callbacks.">
      <canvas id="ufoCanvas" ref={canvas} className="x-ufo" width="480" height="110" aria-label="Moving refresh-rate test object" />
      <div className="x-metric-row">
        <span id="ufoHzText">
          <strong>{hz || "—"} Hz</strong> measured
        </span>
        <ExpertOnly>
          <span>
            <strong>{frameTime || "—"} ms</strong> average frame time
          </span>
        </ExpertOnly>
      </div>
      <XButton className="x-btn" onClick={() => setRunning(!running)}>
        {running ? <Pause /> : <Play />}
        {running ? "Pause animation" : "Resume animation"}
      </XButton>
    </Panel>
  );
}

export function AudioStudio() {
  const audioContext = useRef<AudioContext | null>(null);
  const oscillator = useRef<OscillatorNode | null>(null);
  const [frequency, setFrequency] = useState(440);
  const [playing, setPlaying] = useState(false);
  const [audioMeta, setAudioMeta] = useState<{ sampleRate: number; channels: number } | null>(null);

  const stopTone = useCallback(() => {
    try {
      oscillator.current?.stop();
    } catch {
      /* Already stopped. */
    }
    oscillator.current?.disconnect();
    oscillator.current = null;
    setPlaying(false);
  }, []);

  const startTone = (pan = 0, sweep = false) => {
    stopTone();
    const Context = window.AudioContext;
    const context = audioContext.current ?? new Context();
    audioContext.current = context;
    setAudioMeta({ sampleRate: context.sampleRate, channels: context.destination.maxChannelCount });
    void context.resume();
    const osc = context.createOscillator();
    const volume = context.createGain();
    const panner = context.createStereoPanner();
    osc.type = "sine";
    osc.frequency.setValueAtTime(frequency, context.currentTime);
    volume.gain.setValueAtTime(0.12, context.currentTime);
    panner.pan.value = pan;
    if (sweep) {
      osc.frequency.setValueAtTime(20, context.currentTime);
      osc.frequency.exponentialRampToValueAtTime(8000, context.currentTime + 5);
      osc.stop(context.currentTime + 5);
      osc.onended = () => setPlaying(false);
    }
    osc.connect(volume).connect(panner).connect(context.destination);
    osc.start();
    oscillator.current = osc;
    setPlaying(true);
  };

  useEffect(() => {
    if (oscillator.current && audioContext.current) {
      oscillator.current.frequency.setValueAtTime(frequency, audioContext.current.currentTime);
    }
  }, [frequency]);

  useEffect(
    () => () => {
      try {
        oscillator.current?.stop();
      } catch {
        /* Already stopped. */
      }
      void audioContext.current?.close();
    },
    [],
  );

  return (
    <main className="x-main" id="main-content">
      <PageHeader
        title="Audio & Camera"
        description="Test stereo channels, speaker rattles, camera image, and microphone input. Camera and mic start only with your permission."
      />
      <QuickCheckRecorder checkId="speakers_audio" />
      <QuickCheckRecorder checkId="webcam_mic" />
      <div className="x-tool-grid x-two-col">
        <Panel title="Speaker & frequency test" description="Start quietly. Listen for buzzing, distortion, or a missing stereo channel.">
          <ExpertOnly>
            <label className="x-slider-label">
              Frequency <output id="audioFreqVal">{frequency} Hz</output>
              <input
                type="range"
                min="20"
                max="8000"
                step="10"
                value={frequency}
                onChange={(event) => setFrequency(Number(event.target.value))}
              />
            </label>
          </ExpertOnly>
          <div className="x-button-row">
            <XButton id="playToneBtn" className="x-btn x-btn-p" onClick={() => (playing ? stopTone() : startTone())}>
              {playing ? <Square /> : <Volume2 />}
              {playing ? "Stop tone" : "Play tone"}
            </XButton>
            <XButton className="x-btn" onClick={() => startTone(0, true)}>
              5s frequency sweep
            </XButton>
          </div>
          <div className="x-button-row">
            <XButton className="x-btn" onClick={() => startTone(-1)}>
              Left speaker
            </XButton>
            <XButton className="x-btn" onClick={() => startTone(1)}>
              Right speaker
            </XButton>
          </div>
          <ExpertOnly>
            {audioMeta && (
              <p className="x-form-note">
                AudioContext: {audioMeta.sampleRate} Hz · max channels {audioMeta.channels}
              </p>
            )}
          </ExpertOnly>
        </Panel>
        <CameraTest />
      </div>
      <StationNav previous={{ id: "screen", label: "Screen" }} next={{ id: "input", label: "Next: Input & trackpad" }} />
    </main>
  );
}

function CameraTest() {
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const audioContext = useRef<AudioContext | null>(null);
  const animation = useRef<number | null>(null);
  const [active, setActive] = useState(false);
  const [starting, setStarting] = useState(false);
  const requestId = useRef(0);
  const [level, setLevel] = useState(0);
  const [trackMeta, setTrackMeta] = useState<Record<string, unknown> | null>(null);

  const stop = useCallback(() => {
    requestId.current += 1;
    stream.current?.getTracks().forEach((track) => track.stop());
    stream.current = null;
    if (video.current) video.current.srcObject = null;
    if (animation.current) cancelAnimationFrame(animation.current);
    void audioContext.current?.close();
    audioContext.current = null;
    setActive(false);
    setStarting(false);
    setLevel(0);
    setTrackMeta(null);
  }, []);

  const start = async () => {
    if (starting) return;
    const id = ++requestId.current;
    setStarting(true);
    try {
      const media = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
      if (id !== requestId.current) {
        media.getTracks().forEach((track) => track.stop());
        return;
      }
      stream.current = media;
      if (video.current) video.current.srcObject = media;

      const vTrack = media.getVideoTracks()[0];
      const aTrack = media.getAudioTracks()[0];
      const vSettings = vTrack?.getSettings();
      setTrackMeta({
        video_label: vTrack?.label,
        video_resolution: vSettings?.width && vSettings?.height ? `${vSettings.width}x${vSettings.height}` : undefined,
        video_fps: vSettings?.frameRate,
        audio_label: aTrack?.label,
      });

      const context = new AudioContext();
      audioContext.current = context;
      const analyser = context.createAnalyser();
      analyser.fftSize = 256;
      context.createMediaStreamSource(media).connect(analyser);
      const samples = new Uint8Array(analyser.frequencyBinCount);
      const poll = () => {
        analyser.getByteTimeDomainData(samples);
        const peak = samples.reduce((max, sample) => Math.max(max, Math.abs(sample - 128)), 0);
        setLevel(Math.min(100, Math.round((peak / 128) * 180)));
        animation.current = requestAnimationFrame(poll);
      };
      poll();
      setActive(true);
    } catch (error) {
      if (id !== requestId.current) return;
      stop();
      toast.error(error instanceof Error ? `Camera or microphone unavailable: ${error.message}` : "Camera or microphone permission was not available.");
    } finally {
      if (id === requestId.current) setStarting(false);
    }
  };

  useEffect(
    () => () => {
      requestId.current += 1;
      stream.current?.getTracks().forEach((track) => track.stop());
      if (animation.current) cancelAnimationFrame(animation.current);
      void audioContext.current?.close();
    },
    [],
  );

  return (
    <Panel
      title="Webcam & microphone"
      description="Inspect clarity and tint, then speak to see the microphone level move. Media stays in this browser tab."
      action={<StatusBadge status={active ? "connected" : "not_run"}>{active ? "Active" : "Inactive"}</StatusBadge>}
    >
      <div className="x-camera">
        <video ref={video} autoPlay playsInline muted aria-label="Live webcam preview" />
        {!active && <Camera aria-hidden="true" />}
      </div>
      <div className="x-mic">
        <span>Microphone level</span>
        <div>
          <i style={{ transform: `scaleX(${Math.max(0, Math.min(1, level / 100))})` }} />
        </div>
        <output>{active ? `${level}%` : "Inactive"}</output>
      </div>
      <XButton className={`x-btn ${active ? "" : "x-btn-p"}`} disabled={starting} onClick={active ? stop : () => void start()}>
        {active ? <Square /> : <Camera />}
        {starting ? "Waiting for permission…" : active ? "Stop camera & mic" : "Start camera & mic"}
      </XButton>
      <ExpertOnly>{trackMeta && <DataRows data={trackMeta} />}</ExpertOnly>
    </Panel>
  );
}

const KEY_ROWS = [
  [["Escape", "Esc"], ["F1", "F1"], ["F2", "F2"], ["F3", "F3"], ["F4", "F4"], ["F5", "F5"], ["F6", "F6"], ["F7", "F7"], ["F8", "F8"], ["F9", "F9"], ["F10", "F10"], ["F11", "F11"], ["F12", "F12"]],
  [["Backquote", "`"], ...Array.from({ length: 10 }, (_, i) => [`Digit${(i + 1) % 10}`, String((i + 1) % 10)]), ["Minus", "-"], ["Equal", "="], ["Backspace", "Backspace"]],
  [["Tab", "Tab"], ..."QWERTYUIOP".split("").map((key) => [`Key${key}`, key]), ["BracketLeft", "["], ["BracketRight", "]"], ["Backslash", "\\"]],
  [["CapsLock", "Caps"], ..."ASDFGHJKL".split("").map((key) => [`Key${key}`, key]), ["Semicolon", ";"], ["Quote", "'"], ["Enter", "Enter"]],
  [["ShiftLeft", "Shift"], ..."ZXCVBNM".split("").map((key) => [`Key${key}`, key]), ["Comma", ","], ["Period", "."], ["Slash", "/"], ["ShiftRight", "Shift"]],
  [["ControlLeft", "Ctrl"], ["MetaLeft", "OS"], ["AltLeft", "Alt"], ["Space", "Space"], ["AltRight", "Alt"], ["ArrowLeft", "←"], ["ArrowUp", "↑"], ["ArrowDown", "↓"], ["ArrowRight", "→"]],
] as const;

export function InputStudio() {
  const { lens } = useXflash();
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [chatterLog, setChatterLog] = useState<Array<{ code: string; deltaMs: number }>>([]);
  const [lastKey, setLastKey] = useState("Press any key to begin");
  const lastTimes = useRef<Record<string, number>>({});

  useEffect(() => {
    const down = (event: KeyboardEvent) => {
      if ((event.target as HTMLElement)?.closest("input, textarea, select, [contenteditable=true]")) return;
      const now = performance.now();
      const previous = lastTimes.current[event.code];
      if (previous !== undefined && now - previous < 35 && !event.repeat) {
        const deltaMs = Math.round((now - previous) * 10) / 10;
        setChatterLog((current) => [...current.slice(-19), { code: event.code, deltaMs }]);
      }
      lastTimes.current[event.code] = now;
      setCounts((current) => ({ ...current, [event.code]: (current[event.code] ?? 0) + 1 }));
      setLastKey(`${event.key === " " ? "Space" : event.key} · ${event.code}`);
    };
    window.addEventListener("keydown", down);
    return () => window.removeEventListener("keydown", down);
  }, []);

  const reset = () => {
    setCounts({});
    setChatterLog([]);
    setLastKey("Press any key to begin");
    lastTimes.current = {};
  };

  const testedCount = Object.keys(counts).length;
  const chatterCodes = new Set(chatterLog.map((c) => c.code));

  return (
    <main className="x-main" id="main-content">
      <PageHeader
        title="Input & Trackpad"
        description="Exercise every key and all nine trackpad zones. Rapid repeats under 35 ms are flagged for review, not declared failures."
      />
      <QuickCheckRecorder checkId="trackpad_gestures" />
      <QuickCheckRecorder checkId="keyboard_response" />
      <TrackpadTest />
      <Panel
        title="Keyboard matrix"
        description="Click this page, then press each key. Global shortcuts still work."
        action={
          <XButton id="kbResetBtn" className="x-btn" onClick={reset}>
            <RotateCcw />
            Reset
          </XButton>
        }
      >
        <div className="x-keyboard-status">
          <strong>{lastKey}</strong>
          <StatusBadge status={chatterCodes.size ? "warning" : testedCount ? "passed" : "not_run"}>
            <span id="kbVerifiedCount">{testedCount}</span> keys tested · {chatterCodes.size} bounce flags
          </StatusBadge>
        </div>
        <div className="x-keyboard" aria-label="Keyboard test matrix">
          {KEY_ROWS.map((row, rowIndex) => (
            <div className="x-key-row" key={rowIndex}>
              {row.map(([code, label]) => {
                const count = counts[code] ?? 0;
                const heat = count >= 5 ? "heat-hot" : count >= 2 ? "heat-mid" : "";
                return (
                  <div
                    key={code}
                    id={`kb-${code}`}
                    className={`x-key ${count > 0 ? "tested" : ""} ${heat} ${chatterCodes.has(code) ? "chatter" : ""} ${code === "Space" ? "space" : ""}`}
                  >
                    {label}
                    {lens === "expert" && count > 0 && <span className="x-key-count">{count}</span>}
                  </div>
                );
              })}
            </div>
          ))}
        </div>
        {chatterCodes.size > 0 && (
          <p className="x-warning-text">
            Review rapid repeat detections on: {[...chatterCodes].join(", ")}. Repeat slowly to distinguish switch bounce from intentional typing.
          </p>
        )}
        <ExpertOnly>
          {chatterLog.length > 0 && (
            <div className="x-form-note">
              Bounce timing log (&lt;35 ms): {chatterLog.map((item) => `${item.code} (${item.deltaMs} ms)`).join(" · ")}
            </div>
          )}
        </ExpertOnly>
      </Panel>
      <StationNav previous={{ id: "audio", label: "Audio" }} next={{ id: "cooling", label: "Next: Cooling pulse" }} />
    </main>
  );
}

function TrackpadTest() {
  const area = useRef<HTMLDivElement>(null);
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const [zones, setZones] = useState<Set<number>>(new Set());
  const [fingers, setFingers] = useState(0);
  const [pressure, setPressure] = useState(0);
  const [pointerType, setPointerType] = useState("none");
  const [lastEvent, setLastEvent] = useState("Click, draw, or use multiple fingers");

  const track = (event: ReactPointerEvent<HTMLDivElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const x = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
    const y = Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height));
    pointers.current.set(event.pointerId, { x, y });
    setFingers(pointers.current.size);
    setPressure(Math.round(event.pressure * 100));
    setPointerType(event.pointerType || "mouse");
    const zone = Math.min(2, Math.floor(y * 3)) * 3 + Math.min(2, Math.floor(x * 3));
    setZones((current) => new Set(current).add(zone));
    setLastEvent(`${event.type} at ${Math.round(x * 100)}%, ${Math.round(y * 100)}%`);
  };

  const release = (event: ReactPointerEvent<HTMLDivElement>) => {
    pointers.current.delete(event.pointerId);
    setFingers(pointers.current.size);
    if (pointers.current.size === 0) setPressure(0);
  };

  return (
    <Panel
      title="Trackpad & multi-touch canvas"
      description="Cover the entire surface. Each visited region turns green; pointer telemetry is recorded below."
      action={
        <XButton className="x-btn" onClick={() => setZones(new Set())}>
          <RotateCcw />
          Clear zones
        </XButton>
      }
    >
      <div
        id="trackpadCanvas"
        ref={area}
        className="x-trackpad"
        onPointerDown={(event) => {
          try {
            event.currentTarget.setPointerCapture(event.pointerId);
          } catch {
            /* Synthetic click without active pointer capture. */
          }
          track(event);
        }}
        onPointerMove={(event) => {
          if (event.buttons || event.pointerType === "touch") track(event);
        }}
        onPointerUp={release}
        onPointerCancel={release}
        role="application"
        aria-label="Trackpad gesture test area"
      >
        <div className="x-trackpad-zones">
          {Array.from({ length: 9 }, (_, zone) => (
            <span key={zone} className={zones.has(zone) ? "active" : ""}>
              {zones.has(zone) ? "Detected" : `Zone ${zone + 1}`}
            </span>
          ))}
        </div>
      </div>
      <div className="x-metric-row">
        <ExpertOnly>
          <span>
            Active pointers: <strong>{fingers}</strong>
          </span>
          <span>
            Pointer type: <strong>{pointerType}</strong>
          </span>
          <span>
            Reported pressure: <strong>{pressure}%</strong>
          </span>
        </ExpertOnly>
        <span>{zones.size}/9 zones</span>
      </div>
      <p id="trackpadLastEvent" className="x-muted" role="status">
        {lastEvent}
      </p>
    </Panel>
  );
}
