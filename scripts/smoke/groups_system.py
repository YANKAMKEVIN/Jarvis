"""Smoke scenarios: system, volume, safe mode, clipboard, files, mouse, screenshot, apps."""

import asyncio
import json

from smoke.core import (
    SMOKE_TEXT,
    Context,
    Skipped,
    _check_png,
    app_running,
    call,
    call_ok,
    expect,
    osascript,
    pbcopy,
    pbpaste,
    system_volume,
    wait_until,
)

# --- scenarios --------------------------------------------------------------


def group_system(ctx: Context, step) -> None:
    step("get_battery_status", lambda: call_ok(ctx, "get_battery_status"))
    step("get_system_info", lambda: call_ok(ctx, "get_system_info"))


def group_volume(ctx: Context, step) -> None:
    original = system_volume()
    target = original - 7 if original >= 50 else original + 7

    def read():
        result = call_ok(ctx, "get_volume")
        expect(
            abs(int(result.get("volume", -1)) - original) <= 1,
            f"get_volume={result.get('volume')} mais le systeme dit {original}",
        )

    def set_and_verify():
        call_ok(ctx, "set_volume", target)
        actual = system_volume()
        expect(abs(actual - target) <= 1, f"volume systeme {actual}, attendu {target}")

    try:
        step("get_volume", read)
        step(f"set_volume {original}->{target}", set_and_verify)
    finally:
        osascript(f"set volume output volume {original}", check=False)


def group_safe_mode(ctx: Context, step) -> None:
    # Prove the global read-only guard on the real tool path: a blocked outward
    # action must refuse with read_only_mode AND leave the system untouched,
    # while a read still works. Uses volume because it is independently
    # observable; the volume is never actually changed here.
    original = system_volume()
    target = original - 7 if original >= 50 else original + 7

    def enable():
        result = call_ok(ctx, "enable_safe_mode")
        expect(result.get("read_only_mode") is True, "enable_safe_mode sans read_only_mode")

    def blocked_action_changes_nothing():
        result = call(ctx, "set_volume", target)
        expect(result.get("ok") is False, "set_volume aurait du etre refuse en mode securite")
        expect(
            result.get("error_code") == "read_only_mode",
            f"error_code={result.get('error_code')}, attendu read_only_mode",
        )
        actual = system_volume()
        expect(
            abs(actual - original) <= 1,
            f"le volume systeme a change ({actual}) alors que l'action etait bloquee",
        )

    def read_still_works():
        call_ok(ctx, "get_volume")

    def disable():
        result = call_ok(ctx, "disable_safe_mode")
        expect(result.get("read_only_mode") is False, "disable_safe_mode laisse read_only_mode")

    try:
        step("enable_safe_mode", enable)
        step("set_volume bloque (systeme inchange)", blocked_action_changes_nothing)
        step("get_volume (lecture autorisee)", read_still_works)
        step("disable_safe_mode", disable)
    finally:
        # Never leave the session stuck in safe mode if a step raised.
        call(ctx, "disable_safe_mode")


def group_clipboard(ctx: Context, step) -> None:
    original = pbpaste()

    def set_and_verify():
        call_ok(ctx, "set_clipboard_text", SMOKE_TEXT)
        expect(pbpaste() == SMOKE_TEXT, f"pbpaste={pbpaste()!r}")

    def read():
        result = call_ok(ctx, "get_clipboard_text")
        expect(SMOKE_TEXT in json.dumps(result, ensure_ascii=False), "texte absent du resultat")

    def clear():
        call_ok(ctx, "clear_clipboard")
        expect(pbpaste() == "", f"presse-papiers non vide : {pbpaste()!r}")

    try:
        step("set_clipboard_text", set_and_verify)
        step("get_clipboard_text", read)
        step("clear_clipboard", clear)
    finally:
        pbcopy(original)


def group_files(ctx: Context, step) -> None:
    base = ctx.workdir / "files"
    renamed = ctx.workdir / "files-renamed"
    dest_parent = ctx.workdir / "dest"

    def create():
        call_ok(ctx, "create_folder", str(base))
        expect(base.is_dir(), f"{base} n'existe pas")
        (base / "hello.txt").write_text("hello")

    def list_():
        result = call_ok(ctx, "list_files", str(base))
        expect("hello.txt" in json.dumps(result), "hello.txt absent du listing")

    def info():
        call_ok(ctx, "get_file_info", str(base / "hello.txt"))

    def rename():
        call_ok(ctx, "rename_file", str(base), renamed.name)
        expect(renamed.is_dir() and not base.exists(), "renommage non constate sur disque")

    def move():
        dest_parent.mkdir(exist_ok=True)
        call_ok(ctx, "move_file", str(renamed), str(dest_parent / renamed.name))
        expect((dest_parent / renamed.name / "hello.txt").exists(), "deplacement non constate")

    def move_into_folder():
        # Destination given as an existing folder: item goes inside it.
        moved = dest_parent / renamed.name / "hello.txt"
        call_ok(ctx, "move_file", str(moved), str(ctx.workdir))
        expect(
            (ctx.workdir / "hello.txt").exists() and not moved.exists(),
            "deplacement dans le dossier non constate",
        )

    step("create_folder", create, critical=True)
    step("list_files", list_)
    step("get_file_info", info)
    step("rename_file", rename)
    step("move_file (chemin complet)", move)
    step("move_file (vers un dossier)", move_into_folder)


def group_mouse(ctx: Context, step) -> None:
    start = call_ok(ctx, "get_mouse_position")
    x0, y0 = int(start["x"]), int(start["y"])
    tx, ty = x0 + 25, y0 + 25

    def move():
        call_ok(ctx, "move_mouse", tx, ty)
        pos = call_ok(ctx, "get_mouse_position")
        expect(
            abs(int(pos["x"]) - tx) <= 2 and abs(int(pos["y"]) - ty) <= 2,
            f"pointeur en {pos['x']},{pos['y']}, attendu {tx},{ty}",
        )

    try:
        step(f"move_mouse ({x0},{y0})->({tx},{ty})", move)
    finally:
        asyncio.run(ctx.tools["move_mouse"](x0, y0))


def group_screenshot(ctx: Context, step) -> None:
    def screen():
        path = ctx.workdir / "screen.png"
        call_ok(ctx, "capture_screen", str(path))
        _check_png(path)

    def region():
        path = ctx.workdir / "region.png"
        call_ok(ctx, "capture_region", 0, 0, 300, 200, str(path))
        _check_png(path)

    step("capture_screen", screen)
    step("capture_region", region)


def group_apps(ctx: Context, step) -> None:
    app = "Calculator"
    if app_running(app):
        step(
            "open/close Calculator",
            lambda: (_ for _ in ()).throw(Skipped("Calculator deja ouverte, je n'y touche pas")),
        )
        return

    def open_():
        call_ok(ctx, "open_app", app)
        expect(wait_until(lambda: app_running(app)), "Calculator ne tourne pas")

    def running():
        result = call_ok(ctx, "is_app_running", app)
        expect(
            result.get("running") is True or "true" in json.dumps(result).lower(),
            f"is_app_running : {result}",
        )

    def close():
        call_ok(ctx, "close_app", app)
        expect(wait_until(lambda: not app_running(app)), "Calculator tourne encore")

    try:
        step("open_app Calculator", open_, critical=True)
        step("is_app_running Calculator", running)
        step("close_app Calculator", close)
    finally:
        if app_running(app):
            osascript(f'tell application "{app}" to quit', check=False)
