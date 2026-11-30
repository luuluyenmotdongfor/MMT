"""Interactive tray; no direct DB or external API credentials."""
from dataclasses import asdict
import json
import os
import sys
import threading
import time
from urllib.request import Request, build_opener, ProxyHandler
import webbrowser

EXPLAIN = ('Ứng dụng này ghi nhận gì về em?\n\n'
           'Ứng dụng đếm thời gian em dùng máy, tên ứng dụng và tên trang web. '
           'Em và bố mẹ cùng xem được. Bố mẹ đặt giờ và luật; em có thể xin thêm giờ.\n\n'
           'Ứng dụng không đọc tin nhắn, không ghi chữ em gõ và không chụp màn hình. '
           'Nếu trang bị chặn, em có thể trao đổi với bố mẹ.')


def send(port, token, body):
    request = Request('http://127.0.0.1:%d/v1/tray' % port,
        json.dumps(body, ensure_ascii=False).encode(),
        {'X-OGK-Local-Token': token, 'Content-Type': 'application/json'}, method='POST')
    with build_opener(ProxyHandler({})).open(request, timeout=1) as response:
        return json.load(response)


def run_tray():
    if sys.platform != 'win32':
        raise RuntimeError('Tray requires an interactive Windows session')
    import ctypes
    import tkinter as tk
    from tkinter import ttk
    import pystray
    from PIL import Image, ImageDraw
    from agent.windows_activity import WindowsActivity
    from agent.windows_control import lock_workstation
    port = int(os.environ['OGK_IPC_PORT'])
    token = os.environ['OGK_IPC_TOKEN']
    session = int(os.environ['OGK_IPC_SESSION'])
    sensor = WindowsActivity(idle_seconds=int(os.getenv('MMT_IDLE_SECONDS', '60')))
    if sensor.initialization_error or sensor.session_id != session:
        raise RuntimeError(sensor.initialization_error or 'Wrong user session')
    root = tk.Tk()
    root.withdraw()
    root.title('Đồng Hành')
    image = Image.new('RGB', (64, 64), '#206b87')
    brush = ImageDraw.Draw(image)
    brush.ellipse((12, 10, 52, 50), fill='#ffffff')
    brush.text((22, 21), 'O', fill='#206b87')
    explain = None

    def show_explain():
        nonlocal explain
        if explain and explain.winfo_exists():
            explain.lift()
            return
        explain = tk.Toplevel(root)
        explain.title('Ứng dụng này ghi nhận gì về em')
        explain.geometry('540x310')
        ttk.Label(explain, text=EXPLAIN, wraplength=490, justify='left',
                  font=('Segoe UI', 11)).pack(padx=20, pady=22)
        ttk.Button(explain, text='Em đã hiểu', command=explain.destroy).pack(pady=5)

    icon = pystray.Icon('OGKAgent', image, 'Đồng Hành đang chạy', menu=pystray.Menu(
        pystray.MenuItem('Ứng dụng này ghi nhận gì về em', lambda _i, _item: root.after(0, show_explain)),
        pystray.MenuItem('Hôm nay em đã dùng gì', lambda _i, _item: webbrowser.open('http://127.0.0.1:8765'))))
    notice = tk.Toplevel(root)
    notice.withdraw()
    notice.title('Đồng Hành · Nhắc lưu bài')
    notice.attributes('-topmost', True)
    notice.geometry('540x280')
    title = ttk.Label(notice, wraplength=490, font=('Segoe UI', 14, 'bold'))
    title.pack(padx=22, pady=18)
    detail = ttk.Label(notice, wraplength=490)
    detail.pack(padx=22, pady=10)
    shown, pending, pause, next_result = '', '', None, None

    def defer():
        nonlocal pause
        pause = pending
        notice.withdraw()

    ttk.Button(notice, text='Hoãn 10 phút', command=defer).pack(side='left', padx=25)
    ttk.Button(notice, text='Xin thêm giờ', command=lambda: webbrowser.open('http://127.0.0.1:8765')).pack(side='right', padx=25)
    notice.protocol('WM_DELETE_WINDOW', defer)
    threading.Thread(target=icon.run, daemon=True).start()
    for _ in range(30):
        if icon.visible:
            break
        time.sleep(.1)
    if not icon.visible:
        raise RuntimeError('Không hiện được biểu tượng tray.')
    try:
        icon.notify('Đồng Hành đã khởi động. Em có thể xem ứng dụng ghi nhận gì qua biểu tượng.',
                    'Ứng dụng đang hoạt động')
    except Exception:
        icon.stop()
        raise RuntimeError('Không thể thông báo khởi động trong tray.')

    def pulse():
        nonlocal shown, pending, pause, next_result
        if not icon.visible:
            root.quit()
            return
        sample = sensor.sample()
        try:
            user = ctypes.WinDLL('user32')
            user.GetForegroundWindow.restype = ctypes.c_void_p
            user.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
            pid = ctypes.c_uint32()
            user.GetWindowThreadProcessId(user.GetForegroundWindow(), ctypes.byref(pid))
            foreground = pid.value
        except Exception:
            foreground = 0
        payload = {'session_id': session, 'visible': True, 'shown': shown, 'pause': pause,
                   'sample': asdict(sample), 'foreground_pid': foreground, 'result': next_result}
        pause = None
        next_result = None
        try:
            answer = send(port, token, payload)
            if not answer.get('ready'):
                raise RuntimeError('Service từ chối tray')
        except Exception:
            icon.stop()
            root.quit()
            return
        new = answer.get('notice') or {}
        if new.get('id') != pending:
            pending = new.get('id', '')
            shown = ''
        if pending:
            title.config(text=new.get('title', 'Bố mẹ đặt giới hạn dùng máy'))
            detail.config(text=str(new.get('description', 'Hãy lưu bài trước khi tiếp tục.'))[:400])
            if not notice.winfo_viewable():
                notice.deiconify()
                notice.lift()
            shown = pending if notice.winfo_viewable() else ''
        else:
            notice.withdraw()
        for action in answer.get('actions', []):
            if action.get('kind') == 'lock':
                ok = False
                try:
                    lock_workstation()
                    ok = True
                except OSError:
                    pass
                next_result = {'id': action['id'], 'ok': ok}
        root.after(500, pulse)

    root.after(50, pulse)
    try:
        root.mainloop()
    finally:
        try:
            send(port, token, {'session_id': session, 'visible': False})
        except Exception:
            pass
        icon.stop()
        root.destroy()


if __name__ == '__main__':
    run_tray()
