import { useState } from "react";
import { loadProjectFile, saveProjectFile } from "../actions";
import { api } from "../api";
import { when } from "../dates";
import { useLoaded } from "../hooks";
import { run, toast, useStore } from "../store";
import { Button, FileButton } from "./fields";
import { Icon } from "./icons";
import { closeDialog, Modal } from "./Modal";

const DEMOS = [
  { kind: "montage", name: "Demo-Zelle", text: "Roboter und Linearachse bauen ein kleines Gerät zusammen." },
  {
    kind: "umsetzen",
    name: "Links nach rechts",
    text: "Ein Roboter setzt sechs Teile um. Zwei Kameras sehen zu, eine fest und eine am Greifer.",
  },
];

/** What the name in the form is for: a new project, or a copy or a new name of this one. */
interface Task {
  kind: "new" | "copy" | "rename";
  of: string;
}

const NEW: Task = { kind: "new", of: "" };

const TASKS: Record<Task["kind"], { label: (of: string) => string; button: string }> = {
  new: { label: () => "Neues Projekt", button: "Anlegen" },
  copy: { label: (of) => `Kopie von „${of}“`, button: "Kopieren" },
  rename: { label: (of) => `Neuer Name für „${of}“`, button: "Umbenennen" },
};

export function Projects() {
  const current = useStore((s) => s.project);
  const [changes, setChanges] = useState(0);
  const { projects, folder } = useLoaded(api.projects, { projects: [], folder: "" }, [current, changes]);
  const [task, setTask] = useState(NEW);
  const [name, setName] = useState("");
  const [doomed, setDoomed] = useState(""); // the user has to confirm it
  const [busy, setBusy] = useState(""); // what takes a while

  /** Do something and tell whether it worked. */
  const work = async (what: string, action: Promise<unknown>) => {
    setBusy(what);
    const done = (await action) !== undefined;
    setBusy("");
    return done;
  };
  /** All of these open a project. */
  const open = async (action: Promise<unknown>, what = "open") => {
    if (await work(what, run(action))) closeDialog();
  };
  const ask = (next: Task, proposal = "") => {
    setTask(next);
    setName(proposal);
  };
  const submit = async () => {
    if (!name.trim()) return;
    if (task.kind === "new") open(api.createProject(name));
    else if (task.kind === "copy") open(api.copyProject(task.of, name));
    else if (await work("rename", run(api.renameProject(task.of, name)))) {
      ask(NEW);
      setChanges(changes + 1);
    }
  };
  const remove = async (p: string) => {
    setDoomed("");
    if (!(await work("delete", run(api.deleteProject(p))))) return;
    if (task.of === p) ask(NEW);
    setChanges(changes + 1);
    toast(`„${p}“ liegt jetzt im Ordner Papierkorb`);
  };

  return (
    <Modal title="Projekte" icon="folder">
      <p className="hint">Jede Änderung wird sofort im Projekt gespeichert. Ein Klick öffnet es wieder, wie es zuletzt war.</p>
      <fieldset disabled={busy !== ""}>
        {projects.length > 0 && (
          <ul className="projects">
            {projects.map((p) =>
              p.name === doomed ? (
                <li key={p.name}>
                  <span className="text">„{p.name}“ in den Papierkorb legen?</span>
                  <Button look="danger" onClick={() => remove(p.name)}>
                    Löschen
                  </Button>
                  <Button onClick={() => setDoomed("")}>Abbrechen</Button>
                </li>
              ) : (
                <li key={p.name} className={p.name === current ? "current" : ""}>
                  <button
                    type="button"
                    className="text"
                    title={p.name === current ? "Weiter bearbeiten" : `„${p.name}“ öffnen`}
                    onClick={() => (p.name === current ? closeDialog() : open(api.openProject(p.name)))}
                  >
                    <Icon name="folder" />
                    <span className="name">{p.name}</span>
                    <span className="muted">
                      {p.name === current && "geöffnet, "}gespeichert {when(p.saved)}
                    </span>
                  </button>
                  <Button
                    look="quiet"
                    icon="pencil"
                    title={`„${p.name}“ umbenennen`}
                    onClick={() => ask({ kind: "rename", of: p.name }, p.name)}
                  />
                  <Button
                    look="quiet"
                    icon="copy"
                    title={`Kopie von „${p.name}“ anlegen`}
                    onClick={() => ask({ kind: "copy", of: p.name }, `${p.name} Kopie`)}
                  />
                  <Button look="quiet" icon="trash" title={`„${p.name}“ löschen`} onClick={() => setDoomed(p.name)} />
                </li>
              ),
            )}
          </ul>
        )}
        <form
          className="line"
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <div className="field">
            <label htmlFor="project-name">{TASKS[task.kind].label(task.of)}</label>
            <input
              id="project-name"
              key={task.kind + task.of} // take the focus when a name is wanted
              autoFocus={task.kind !== "new"}
              value={name}
              placeholder="Name"
              onChange={(e) => setName(e.target.value)}
              onFocus={(e) => e.target.select()}
            />
          </div>
          <Button look="primary" disabled={!name.trim()} onClick={submit}>
            {TASKS[task.kind].button}
          </Button>
          {task.kind !== "new" && <Button onClick={() => ask(NEW)}>Abbrechen</Button>}
        </form>
        <section className="file">
          <h3>Als Datei</h3>
          <p className="hint">
            Zum Sichern eines Stands oder zum Weitergeben: der ganze Aufbau mit allen CAD-Teilen, ohne Aufzeichnungen.
          </p>
          <div>
            {current && (
              <Button
                icon="download"
                title={`„${current}“ als Datei speichern, wie es jetzt ist`}
                onClick={() => work("save", saveProjectFile(current))}
              >
                {busy === "save" ? "Wird gepackt …" : "Als Datei speichern"}
              </Button>
            )}
            <FileButton
              icon="upload"
              accept=".zip"
              title="Eine gespeicherte Datei als neues Projekt öffnen"
              onFile={async (file) => (await work("load", loadProjectFile(file))) && closeDialog()}
            >
              {busy === "load" ? "Wird geladen …" : "Aus Datei laden"}
            </FileButton>
          </div>
        </section>
        <div className="offers">
          <h3>Beispiele</h3>
          <p className="hint">Eine nachgebildete Steuerung fährt den Ablauf, TwinCAT ist dafür nicht nötig.</p>
          {DEMOS.map(({ kind, name, text }) => (
            <div className="offer" key={kind}>
              <div>
                <strong>{name}</strong>
                <p className="hint">{text}</p>
              </div>
              <Button
                icon="play"
                look={projects.length ? undefined : "primary"}
                title={`Beispiel „${name}“ öffnen und starten`}
                onClick={() => open(api.openDemo(kind), kind)}
              >
                {busy === kind ? "Wird geladen …" : "Starten"}
              </Button>
            </div>
          ))}
        </div>
      </fieldset>
      {folder && <p className="hint">Alle Projekte liegen in {folder}</p>}
    </Modal>
  );
}
