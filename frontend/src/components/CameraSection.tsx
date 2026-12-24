import { useEffect, useRef, useState } from "react";
import { cameraToView } from "../actions";
import { address, focal, LARGEST_RTSP, view, withFocal, withPixel, withSize } from "../camera";
import { useStore } from "../store";
import type { Camera, Obj } from "../types";
import { Button, Check, copyText, format, NumberField, Section } from "./fields";
import { Icon } from "./icons";

type Vec5 = Camera["distortion"];

const RETRY = 2000; // ms
const PREVIEW = 10; // pictures per second are enough here

export function CameraSection({ o, patch }: { o: Obj; patch: (changes: object) => Promise<unknown> }) {
  const c = o.camera as Camera;
  const change = (camera: Partial<Camera>) => patch({ camera });
  const seen = view(c);
  return (
    <Section
      title="Kamera"
      onRemove={() => patch({ camera: null })}
      hint="Die Blickrichtung ist Z. Im Bild zeigt X nach rechts und Y nach unten, wie in OpenCV und HALCON."
    >
      <Preview o={o} />
      <Button
        icon="target"
        title="Setzt die Kamera dorthin, von wo aus die 3D-Ansicht gerade schaut"
        onClick={() => cameraToView(o)}
      >
        Blick der 3D-Ansicht übernehmen
      </Button>
      <div className="grid3">
        <NumberField label="Breite" unit="px" min={64} max={5120} step={8} value={c.width} onChange={(v) => change(withSize(c, "width", v))} />
        <NumberField label="Höhe" unit="px" min={64} max={5120} step={8} value={c.height} onChange={(v) => change(withSize(c, "height", v))} />
        <NumberField label="Bilder/s" min={0.1} max={60} value={c.fps} onChange={(fps) => change({ fps })} />
        <NumberField label="Brennweite" unit="mm" min={0.1} title="aus dem Datenblatt des Objektivs" value={focal(c)} onChange={(v) => change(withFocal(c, v))} />
        <NumberField label="Pixelgröße" unit="µm" min={0.1} step={0.1} title="aus dem Datenblatt der Kamera" value={c.pixel} onChange={(v) => change(withPixel(c, v))} />
        <NumberField label="Abstand" unit="mm" min={1} step={10} title="Arbeitsabstand: bis hierhin wird das Sichtfeld gezeichnet, und dafür gelten die Angaben darunter" value={c.distance} onChange={(distance) => change({ distance })} />
      </div>
      <p className="reading">
        Sichtfeld im Arbeitsabstand: {format(seen.width, 1)} × {format(seen.height, 1)} mm, {format(seen.pixel, 3)} mm je
        Pixel, Bildwinkel {format(seen.angle, 1)}°
      </p>
      {Math.max(c.width, c.height) > LARGEST_RTSP && (
        <p className="hint">
          Über {LARGEST_RTSP} Pixel kann RTSP nur noch von GStreamer gelesen werden. Über HTTP geht jede Größe.
        </p>
      )}
      <Check value={c.mono} onChange={(mono) => change({ mono })}>
        Graustufen
      </Check>
      <details>
        <summary>Kameramatrix und Verzeichnung</summary>
        <Lens c={c} change={change} />
      </details>
      <details>
        <summary>Licht und Rauschen</summary>
        <div className="grid3">
          <NumberField label="Helligkeit" min={0.01} max={100} step={0.1} title="wie die Belichtungszeit, 1 = normal" value={c.exposure} onChange={(exposure) => change({ exposure })} />
          <NumberField label="Ringlicht" min={0} max={100} step={0.1} title="Licht rund um das Objektiv. 1 = im Arbeitsabstand so hell wie das Hauptlicht" value={c.light} onChange={(light) => change({ light })} />
          <NumberField label="Rauschen" min={0} max={100} title="Standardabweichung in Grauwerten von 0 bis 255" value={c.noise} onChange={(noise) => change({ noise })} />
        </div>
      </details>
      <NumberField label="Port für HTTP und RTSP" min={1024} max={65535} value={c.port} onChange={(v) => change({ port: Math.round(v) })} />
    </Section>
  );
}

const MATRIX = ["fx", "fy", "cx", "cy"] as const;
const DISTORTION = ["k1", "k2", "p1", "p2", "k3"];

/** The values of a calibration. */
function Lens({ c, change }: { c: Camera; change: (camera: Partial<Camera>) => void }) {
  return (
    <>
      <div className="grid2">
        {MATRIX.map((k) => (
          <NumberField key={k} label={k} unit="px" min={k[0] === "f" ? 1 : undefined} value={c[k]} onChange={(v) => change({ [k]: v })} />
        ))}
      </div>
      <div className="grid3">
        {DISTORTION.map((name, k) => (
          <NumberField
            key={name}
            label={name}
            digits={6}
            step={0.01}
            value={c.distortion[k] as number}
            onChange={(v) => change({ distortion: c.distortion.map((d, n) => (n === k ? v : d)) as Vec5 })}
          />
        ))}
      </div>
      <p className="hint">Wie in OpenCV. So lassen sich die Werte einer echten, kalibrierten Kamera eintragen.</p>
    </>
  );
}

/** Live picture, it comes from the process of the cameras. */
export function Preview({ o }: { o: Obj }) {
  const c = o.camera as Camera;
  const state = useStore((s) => s.status.cameras[o.id]);
  const note = useStore((s) => s.status.camera_note);
  const [attempt, setAttempt] = useState(0);
  const [lost, setLost] = useState(false);
  const image = useRef<HTMLImageElement>(null);
  const page = address(c, "http");
  const problem = state ? state.error : note;
  const shown = state !== undefined && !problem && !lost;

  useEffect(() => {
    if (!shown) return;
    const img = image.current;
    // otherwise the browser goes on loading the pictures
    return () => {
      if (img) img.src = "";
    };
  }, [shown, page, attempt]);

  useEffect(() => {
    if (!lost) return;
    const timer = setTimeout(() => {
      setAttempt((k) => k + 1);
      setLost(false);
    }, RETRY);
    return () => clearTimeout(timer);
  }, [lost]);

  return (
    <div className="preview">
      <div className="picture" style={{ aspectRatio: `${c.width} / ${c.height}` }}>
        {shown ? (
          <a href={page} target="_blank" rel="noreferrer" title="In einem eigenen Fenster öffnen">
            <img
              key={`${page} ${attempt}`}
              ref={image}
              src={`${page}stream.mjpg?fps=${PREVIEW}`}
              alt={`Livebild von ${o.name}`}
              onError={() => setLost(true)}
            />
          </a>
        ) : (
          <p className={problem || lost ? "bad" : "muted"}>
            {problem || (lost ? `Kein Bild von ${page}. Ist der Port in der Firewall frei?` : "Die Kamera startet …")}
          </p>
        )}
      </div>
      <div className="buttons">
        <a className="button" href={page} target="_blank" rel="noreferrer">
          <Icon name="globe" />
          {page.replace("http://", "").replace("/", "")}
        </a>
        <Button icon="copy" title={address(c, "rtsp")} onClick={() => copyText(address(c, "rtsp"))}>
          RTSP-Adresse
        </Button>
        {shown && state.fps > 0 && <span className="muted">{state.fps} Bilder/s</span>}
      </div>
    </div>
  );
}
