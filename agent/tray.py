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
           'Nếu trang bị chặn, em có thể trao đổi với bố mẹ.\n\n'
           'Nếu cần giúp đỡ khẩn cấp, em hãy gọi Tổng đài bảo vệ trẻ em 111. '
           'Ứng dụng không chặn cuộc gọi khẩn cấp của Windows.')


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
    sensor = WindowsActivity(idle_seconds=int(os.getenv('MMT_IDLE_SECONDS', '300')))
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
        pystray.MenuItem('Xin thêm giờ', lambda _i, _item: webbrowser.open('http://127.0.0.1:8765/#extra-time-form')),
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
    has_countdown, dismissed_info = False, ''
    web_report, web_dismiss, web_id, feedback_seen = None, None, '', set()
    web_popup = tk.Toplevel(root)
    web_popup.withdraw()
    web_popup.title('Trang web bị chặn · Đồng Hành')
    web_popup.attributes('-topmost', True)
    web_popup.geometry('540x260')
    web_title = ttk.Label(web_popup, wraplength=490, font=('Segoe UI', 12, 'bold'))
    web_title.pack(padx=20, pady=14)
    web_detail = ttk.Label(web_popup, wraplength=490)
    web_detail.pack(padx=20, pady=8)

    def report_web():
        nonlocal web_report
        web_report = web_id
        web_popup.withdraw()

    ttk.Button(web_popup, text='Em nghĩ trang này bị chặn nhầm', command=report_web).pack(padx=10, pady=10)
    ttk.Button(web_popup, text='Xin thêm giờ', command=lambda: webbrowser.open('http://127.0.0.1:8765')).pack(pady=2)
    def dismiss_web():
        nonlocal web_dismiss
        web_dismiss = web_id
        web_popup.withdraw()

    web_popup.protocol('WM_DELETE_WINDOW', dismiss_web)

    def defer():
        nonlocal pause
        pause = pending
        notice.withdraw()

    def close_notice():
        nonlocal dismissed_info
        if has_countdown:
            notice.lift()
            return
        dismissed_info = pending
        notice.withdraw()

    defer_button = ttk.Button(notice, text='Hoãn 10 phút (bản lab)', command=defer)
    defer_button.pack(side='left', padx=25)
    ttk.Button(notice, text='Xin thêm giờ', command=lambda: webbrowser.open('http://127.0.0.1:8765')).pack(side='right', padx=25)
    notice.protocol('WM_DELETE_WINDOW', close_notice)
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
        nonlocal shown, pending, pause, next_result, web_report, web_dismiss, web_id, has_countdown, dismissed_info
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
                   'sample': asdict(sample), 'foreground_pid': foreground, 'result': next_result,
                   'web_report': web_report, 'web_dismiss': web_dismiss}
        pause = None
        next_result = None
        web_report = web_dismiss = None
        try:
            answer = send(port, token, payload)
            if not answer.get('ready'):
                raise RuntimeError('Service từ chối tray')
        except Exception:
            icon.stop()
            root.quit()
            return
        remaining = answer.get('remaining_seconds')
        tooltip = 'Đồng Hành đang chạy'
        if remaining is not None:
            minutes, seconds = divmod(remaining, 60)
            tooltip = f'Đồng Hành · Còn {minutes} phút {seconds:02} giây'
        if icon.title != tooltip:
            icon.title = tooltip
        new = answer.get('notice') or {}
        if new.get('id') != pending:
            pending = new.get('id', '')
            shown = ''
            dismissed_info = ''
        has_countdown = bool(pending and 'seconds' in new)
        defer_button.config(state='normal' if has_countdown else 'disabled')
        if pending:
            title.config(text=new.get('title', 'Bố mẹ đặt giới hạn dùng máy'))
            message = str(new.get('description', 'Hãy lưu bài trước khi tiếp tục.'))[:400]
            if 'seconds' in new:
                action = new.get('action', 'Khóa máy')
                message += f"\n{action} sau {new['seconds']} giây."
            detail.config(text=message)
            if not notice.winfo_viewable() and (has_countdown or pending != dismissed_info):
                notice.deiconify()
                notice.lift()
            shown = pending if notice.winfo_viewable() else ''
        else:
            has_countdown = False
            dismissed_info = ''
            notice.withdraw()
        blocked = answer.get('web_notice') or {}
        if blocked.get('id') and blocked['id'] != web_id:
            web_id = blocked['id']
            subject = str(blocked['subject']).strip()
            heading = f"{subject[0].upper()}{subject[1:]} bị chặn" if subject.lower().startswith('trang ') else f"Trang {subject} bị chặn"
            web_title.config(text=heading)
            reasons = {'category': 'Trang thuộc nhóm nội dung đã giới hạn',
                       'blocklist': 'Trang có trong danh sách chặn',
                       'schedule': 'Trang đang ngoài khung giờ được dùng',
                       'alias': 'Trang chuyển tới một tên miền bị chặn',
                       'default': 'Chỉ các trang trong danh sách cho phép mới được mở'}
            reason = reasons.get(blocked['reason'], blocked['reason'])
            web_detail.config(text=f"{reason}. Luật do {blocked['actor']} đặt.")
            web_popup.deiconify()
            web_popup.lift()
        for item in answer.get('feedback', []):
            if item['id'] not in feedback_seen:
                feedback_seen.add(item['id'])
                icon.notify(('Bố mẹ đã '+('đồng ý' if item['status']=='approved' else 'từ chối')+' yêu cầu của em. '+item.get('message',''))[:255], 'Phản hồi từ bố mẹ')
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
