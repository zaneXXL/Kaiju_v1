export function bindKeybindings(handlers) {
  const onKeyDown = (event) => {
    if (event.target instanceof HTMLElement) {
      const tag = event.target.tagName.toLowerCase();
      const isEditable = tag === "input" || tag === "textarea" || tag === "select" || event.target.isContentEditable;
      const key = event.key.toLowerCase();

      if (isEditable && (event.ctrlKey || event.metaKey) && (key === "z" || key === "y")) {
        return;
      }

      if (isEditable && !event.ctrlKey && !event.metaKey && event.key !== "Escape") {
        return;
      }
    }

    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "j") {
      event.preventDefault();
      handlers.focusAiBar?.();
      return;
    }

    if (event.key === "?" || (event.shiftKey && event.key === "/")) {
      event.preventDefault();
      handlers.showShortcuts?.();
      return;
    }

    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "e") {
      event.preventDefault();
      handlers.focusExport?.();
      return;
    }

    if ((event.ctrlKey || event.metaKey) && event.shiftKey && event.key.toLowerCase() === "m") {
      event.preventDefault();
      handlers.focusSectors?.();
      return;
    }

    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z") {
      event.preventDefault();
      handlers.undo?.();
      return;
    }

    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "y") {
      event.preventDefault();
      handlers.redo?.();
      return;
    }

    if (event.shiftKey && event.key.toLowerCase() === "g") {
      event.preventDefault();
      handlers.toggleGrid?.();
      return;
    }

    if (event.key.toLowerCase() === "g") {
      event.preventDefault();
      handlers.setManipulatorMode?.("translate");
      return;
    }

    if (event.key.toLowerCase() === "r") {
      event.preventDefault();
      handlers.setManipulatorMode?.("rotate");
      return;
    }

    if (event.key.toLowerCase() === "s") {
      event.preventDefault();
      handlers.setManipulatorMode?.("scale");
      return;
    }

    if (event.key.toLowerCase() === "e") {
      event.preventDefault();
      handlers.setManipulatorMode?.("extrude");
      return;
    }

    if (event.key.toLowerCase() === "f") {
      event.preventDefault();
      handlers.setManipulatorMode?.("fillet");
      return;
    }

    if (event.key.toLowerCase() === "m") {
      event.preventDefault();
      handlers.measureSelected?.();
      return;
    }

    if (event.key.toLowerCase() === "d") {
      event.preventDefault();
      handlers.setManipulatorMode?.("dimension");
      return;
    }

    if (event.key.toLowerCase() === "x") {
      event.preventDefault();
      handlers.setManipulatorMode?.("section");
      return;
    }

    if (event.shiftKey && event.key.toLowerCase() === "t") {
      event.preventDefault();
      handlers.toggleTheme?.();
      return;
    }

    if (event.key === "1") {
      handlers.alignCamera?.({ x: 1, y: 0.25, z: 0.15 });
    } else if (event.key === "2") {
      handlers.alignCamera?.({ x: 0.2, y: 1, z: 0.1 });
    } else if (event.key === "3") {
      handlers.alignCamera?.({ x: 0.2, y: 0.25, z: 1 });
    }
  };

  window.addEventListener("keydown", onKeyDown);

  return () => {
    window.removeEventListener("keydown", onKeyDown);
  };
}
