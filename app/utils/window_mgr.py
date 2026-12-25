def _window_alive(win) -> bool:
    if win is None:
        return False
    try:
        return bool(win.winfo_exists())
    except Exception:
        return False


def bring_to_front(win, parent=None, set_transient=True):
    """
    Reliably raises a CustomTkinter window above its parent on Windows.
    CustomTkinter schedules an internal ~200ms titlebar hook on CTkToplevel creation
    that can drop popups behind their parent; a 250ms re-lift + temporary -topmost pulse
    keeps dialogs in front without permanently covering unrelated desktop apps.
    """
    if not _window_alive(win):
        return

    if set_transient and parent is not None:
        try:
            top = parent.winfo_toplevel()
            if top is not None and top is not win:
                win.transient(top)
        except Exception:
            pass

    def _raise_now():
        if not _window_alive(win):
            return
        try:
            win.deiconify()
        except Exception:
            pass
        try:
            win.lift()
            win.attributes("-topmost", True)
            win.focus_force()
        except Exception:
            pass

    def _settle_z_order():
        if not _window_alive(win):
            return
        try:
            win.lift()
            win.attributes("-topmost", False)
            win.focus_force()
        except Exception:
            pass

    _raise_now()
    try:
        win.after(250, _settle_z_order)
    except Exception:
        try:
            win.attributes("-topmost", False)
        except Exception:
            pass


def open_singleton_window(owner, key: str, factory, replace_if_tag_differs=None, set_transient=True):
    """
    Ensures only ONE window is open per `key` on `owner`, and always brings it to front.
    - If a window is already open with the same tag, raises it and returns (win, False).
    - If `replace_if_tag_differs` is set and differs from the stored tag, closes the old window
      and creates a new one, returning (win, True).
    - Otherwise calls `factory()`, tracks it under `owner._singleton_windows[key]`, raises it,
      and returns (win, True).
    """
    registry = getattr(owner, "_singleton_windows", None)
    if not isinstance(registry, dict):
        registry = {}
        owner._singleton_windows = registry

    existing = registry.get(key)
    if existing:
        win, old_tag = existing
        if _window_alive(win):
            if replace_if_tag_differs is not None and old_tag != replace_if_tag_differs:
                try:
                    win.destroy()
                except Exception:
                    pass
            else:
                bring_to_front(win, parent=owner, set_transient=set_transient)
                return win, False
        registry.pop(key, None)

    win = factory()
    registry[key] = (win, replace_if_tag_differs)
    bring_to_front(win, parent=owner, set_transient=set_transient)
    return win, True
