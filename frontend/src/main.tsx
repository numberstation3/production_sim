import { Component, type ReactNode, StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { connect } from "./store";
import "./style.css";

/** Shows the error instead of an empty page. */
class Guard extends Component<{ children: ReactNode }, { error: Error | null }> {
  override state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  override render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="crashed">
        <h1>Die Oberfläche hat einen Fehler</h1>
        <p>Das Projekt ist davon nicht betroffen, jede Änderung ist schon gespeichert.</p>
        <pre>{this.state.error.message}</pre>
        <button type="button" className="button primary" onClick={() => location.reload()}>
          Neu laden
        </button>
      </div>
    );
  }
}

connect();
createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <Guard>
      <App />
    </Guard>
  </StrictMode>,
);
