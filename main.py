"""Start one LANLink peer."""

import argparse
import logging
import sys
from ipaddress import IPv4Address
from pathlib import Path

import tkinter as tk
from tkinter import messagebox, simpledialog

from backend.app_config import Config
from backend.lan_service import LanLink
from frontend.main_window import MainWindow, NetworkEvents

ROOT = Path(__file__).resolve().parent
MIB = 1024 * 1024


def port(value):
    number = int(value)
    if not 1 <= number <= 65535:
        raise argparse.ArgumentTypeError("Cổng phải nằm trong khoảng 1–65535.")
    return number


def target(value):
    address, separator, number = value.partition(":")
    if not separator:
        raise argparse.ArgumentTypeError("Nhập đích discovery theo dạng IPv4:CỔNG.")
    return str(IPv4Address(address)), port(number)


def display_name(value):
    name = value.strip()
    if not name or len(name) > 40 or not name.isprintable():
        raise argparse.ArgumentTypeError("Tên hiển thị phải có 1–40 ký tự hiển thị được.")
    return name


def limit(value):
    number = int(value)
    if not 1 <= number <= 4096:
        raise argparse.ArgumentTypeError("Giới hạn tệp phải nằm trong khoảng 1–4096 MiB.")
    return number


def launch_options():
    parser = argparse.ArgumentParser(description="LANLink Desktop · Chat và truyền tệp trong LAN")
    parser.add_argument("--name", type=display_name, help="Tên hiển thị")
    parser.add_argument("--tcp-port", type=port, help="Cổng TCP, mặc định 5000")
    parser.add_argument("--udp-port", type=port, help="Cổng UDP, mặc định 9999")
    parser.add_argument("--interface", type=IPv4Address, help="IPv4 của card mạng")
    parser.add_argument("--broadcast", type=IPv4Address, help="Địa chỉ broadcast IPv4")
    parser.add_argument("--data-dir", type=Path, help="Thư mục dữ liệu của phiên LANLink")
    parser.add_argument("--downloads", type=Path, help="Thư mục nhận tệp")
    parser.add_argument("--file-limit-mib", type=limit, help="Kích thước tối đa mỗi tệp, mặc định 512 MiB")
    parser.add_argument("--discovery-target", type=target, action="append", default=[],
                        help="Đích UDP IPv4:CỔNG để kiểm thử nhiều phiên")
    return parser.parse_args()


def main():
    # Giữ tiếng Việt khi đầu ra console được chuyển hướng trên Windows.
    for output in (sys.stdout, sys.stderr):
        if hasattr(output, "reconfigure"):
            output.reconfigure(encoding="utf-8", errors="backslashreplace")
    options = launch_options()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config = Config(
        (options.data_dir or ROOT / ".lanlink" / str(options.tcp_port or "default")).expanduser().absolute(),
        (options.downloads or ROOT / "downloads").expanduser().absolute(),
        tcp_port=options.tcp_port or 5000,
        udp_port=options.udp_port or 9999,
        interface=str(options.interface) if options.interface else None,
        broadcast=str(options.broadcast) if options.broadcast else None,
        file_limit=(options.file_limit_mib or 512) * MIB,
        name=options.name,
        targets=tuple(options.discovery_target),
    )
    root = tk.Tk()
    root.withdraw()
    events = NetworkEvents()
    service = None
    try:
        service = LanLink(config, events)
        while not service.profile()["name"]:
            name = simpledialog.askstring("Thiết lập LANLink", "Tên hiển thị trên mạng LAN", parent=root)
            if name is None:
                service.close()
                root.destroy()
                return 0
            try:
                name = display_name(name)
            except argparse.ArgumentTypeError as exc:
                messagebox.showwarning("Tên chưa hợp lệ", str(exc), parent=root)
            else:
                service.update({"name": name})
        MainWindow(root, service, events)
    except Exception as exc:
        logging.exception("Không thể mở LANLink")
        if service is not None:
            service.close()
        messagebox.showerror("LANLink", f"Không thể mở ứng dụng.\n{exc}", parent=root)
        root.destroy()
        return 1
    root.deiconify()
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
