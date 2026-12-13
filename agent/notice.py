"""Visible desktop countdown in its own Tk main thread; private stdin/stdout IPC."""
import json
import os
import queue
import subprocess
import sys
import threading
import time

from shared.common import ROOT


class DesktopNotice:
    def __init__(self):
        self.process = None
        self.seen = 0.0
        self.shown = ""
        self.error = "Đang mở cửa sổ thông báo…"
        self.events = queue.Queue()

    def start(self):
        if sys.platform != "win32":
            self.error = "Cửa sổ khóa máy chỉ hỗ trợ Windows."
            return
        try:
            self.process = subprocess.Popen([sys.executable, "-m", "agent.notice"], cwd=ROOT,
                env={**os.environ, "PYTHONUTF8": "1"}, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                text=True, encoding="utf-8", bufsize=1)
            threading.Thread(target=self._read, daemon=True).start()
        except OSError as error:
            self.error = str(error)

    def _read(self):
        for line in self.process.stdout:
            try:
                event = json.loads(line)
                if event.get("event") == "alive":
                    self.seen, self.shown, self.error = time.monotonic(), event.get("id", ""), ""
                elif event.get("event") == "error":
                    self.error = event.get("detail", "Không mở được cửa sổ thông báo.")
                elif event.get("event") == "pause":
                    self.events.put(event)
            except (ValueError, TypeError):
                self.error = "Phản hồi cửa sổ thông báo không hợp lệ."
        self.seen = 0
        if not self.error:
            self.error = "Cửa sổ thông báo đã đóng; cần khởi động lại agent."

    @property
    def ready(self):
        return bool(self.process and self.process.poll() is None and time.monotonic()-self.seen < 3)

    def acknowledged(self, notice_id):
        return self.ready and self.shown == notice_id

    def send(self, payload):
        if self.process and self.process.poll() is None:
            try:
                self.process.stdin.write(json.dumps(payload, ensure_ascii=False)+"\n")
                self.process.stdin.flush()
            except (OSError, ValueError):
                self.seen = 0
                self.error = "Mất kết nối cửa sổ thông báo."

    def poll_events(self):
        result = []
        while True:
            try:
                result.append(self.events.get_nowait())
            except queue.Empty:
                return result

    def close(self):
        if self.process:
            if self.process.poll() is None:
                self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process.stdin.close()
            self.process.stdout.close()


def desktop_main():
    def emit(payload):
        print(json.dumps(payload, ensure_ascii=False), flush=True)
    try:
        import tkinter as tk
        from tkinter import ttk
        import webbrowser
        root = tk.Tk()
        root.withdraw()
        root.title("Đồng Hành — Nhắc lưu bài")
        root.attributes("-topmost", True)
        root.geometry("580x370")
        root.resizable(False, False)
        frame = ttk.Frame(root, padding=24)
        frame.pack(fill="both", expand=True)
        title, seconds, description = tk.StringVar(), tk.StringVar(), tk.StringVar()
        ttk.Label(frame, textvariable=title, wraplength=480, font=("Segoe UI", 14, "bold")).pack(anchor="w")
        ttk.Label(frame, textvariable=seconds, font=("Segoe UI", 26, "bold")).pack(pady=16)
        ttk.Label(frame, textvariable=description, wraplength=520).pack(anchor="w")
        incoming = queue.Queue()
        state = {"id": "", "last": time.monotonic(), "has_countdown": False, "dismissed_info": ""}
        def pause():
            emit({"event": "pause", "id": state["id"]})
            state["id"] = ""
            state["has_countdown"] = False
            state["dismissed_info"] = ""
            root.withdraw()
        def close_window():
            if state["has_countdown"]:
                root.lift()
                return
            state["dismissed_info"] = state["id"]
            root.withdraw()
        buttons = ttk.Frame(frame)
        buttons.pack(pady=22, fill="x")
        defer_button = ttk.Button(buttons, text="Hoãn 10 phút (bản lab)", command=pause)
        defer_button.pack(side="left")
        ttk.Button(buttons, text="Xin thêm giờ", command=lambda: webbrowser.open("http://127.0.0.1:8765")).pack(side="right")
        root.protocol("WM_DELETE_WINDOW", close_window)
        def reader():
            for line in sys.stdin:
                try:
                    incoming.put(json.loads(line))
                except ValueError:
                    pass
            incoming.put({"quit": True})
        threading.Thread(target=reader, daemon=True).start()
        def update():
            while not incoming.empty():
                payload = incoming.get_nowait()
                if payload.get("quit"):
                    root.destroy()
                    return
                state["last"] = time.monotonic()
                notice_id = payload.get("id", "")
                if notice_id:
                    if state["id"] != notice_id:
                        state["dismissed_info"] = ""
                    state["has_countdown"] = "seconds" in payload
                    defer_button.config(state="normal" if state["has_countdown"] else "disabled")
                    title.set(payload["title"])
                    seconds.set(f"{payload.get('action', 'Khóa')} sau {payload['seconds']} giây"
                                if 'seconds' in payload else '')
                    description.set(payload.get("description", "Hãy lưu công việc đang làm. Windows sẽ khóa màn hình; các ứng dụng vẫn mở. Đăng nhập Windows để quay lại."))
                    if (state["has_countdown"] or notice_id != state["dismissed_info"]) and (state["id"] != notice_id or root.state() != "normal"):
                        root.deiconify()
                        root.lift()
                    state["id"] = notice_id
                else:
                    state["id"] = ""
                    state["has_countdown"] = False
                    state["dismissed_info"] = ""
                    root.withdraw()
            if time.monotonic()-state["last"] > 6:
                root.destroy()  # Agent died/stalled; never leave a stale countdown.
                return
            root.update_idletasks()
            displayed = state["id"] if root.state() == "normal" and root.winfo_viewable() else ""
            emit({"event": "alive", "id": displayed})
            root.after(500, update)
        update()
        root.mainloop()
    except Exception as error:
        emit({"event": "error", "detail": f"Không mở được thông báo Tk: {error}"})
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(desktop_main())
