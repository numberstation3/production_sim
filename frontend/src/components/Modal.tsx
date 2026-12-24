import { type ReactNode, useEffect, useRef } from "react";
import { set } from "../store";
import { Button } from "./fields";
import { Icon, type IconName } from "./icons";

export const closeDialog = () => set({ dialog: null });

interface ModalProps {
  title: string;
  icon?: IconName;
  children: ReactNode;
  footer?: ReactNode;
  wide?: boolean;
}

export function Modal(p: ModalProps) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => ref.current?.showModal(), []);
  return (
    <dialog ref={ref} className={p.wide ? "wide" : ""} onClose={closeDialog} aria-label={p.title}>
      <header>
        {p.icon && <Icon name={p.icon} size={18} />}
        <h2>{p.title}</h2>
        <Button look="quiet" icon="close" title="Schließen (Esc)" onClick={closeDialog} />
      </header>
      <div className="body">{p.children}</div>
      {p.footer && <footer>{p.footer}</footer>}
    </dialog>
  );
}
