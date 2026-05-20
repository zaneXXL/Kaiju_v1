export function bindKeybindings(handlers) {
  const onKeyDown = (event) => {
    if (event.target instanceof HTMLElement) {
      const tag = event.target.tagName.toLowerCase();
      if ((tag === "input" || tag === "textarea" || tag === "select") && !event.ctrlKey && !event.metaKey) {
        if (event.key !== "Escape") {
          return;
        }
      }
    }

    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "j") {
      event.preventDefault();
      handlers.focusAiBar?.();
      return;
    }

    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "e") {
      event.preventDefault();
      handlers.focusExport?.();
      return;
    }

    if (event.key.toLowerCase() === "f") {
      event.preventDefault();
      handlers.fitScene?.();
      return;
    }

    if (event.key.toLowerCase() === "g") {
      event.preventDefault();
      handlers.toggleGrid?.();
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
