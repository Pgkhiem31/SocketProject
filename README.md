# LANLink Desktop · Tkinter

Bản Tkinter của ứng dụng chat và truyền tệp trong LAN. Giao diện có danh sách thiết bị bên trái và khung chat tối bên phải. Backend sử dụng socket Python và SQLite. UDP phát bản tin `HELLO|tên|cổng TCP|trạng thái`.

## Cài đặt và chạy trên Windows

Mở PowerShell trong thư mục này. Dùng Python 3.12 có sẵn Tkinter. Lệnh đầu tiên mở một cửa sổ nhỏ để kiểm tra Tkinter đã được cài.

```powershell
py -3.12 -m tkinter
py -3.12 -m venv .venv
& '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt
& '.\.venv\Scripts\python.exe' '.\main.py'
```

Nhập tên lần đầu. Chọn thiết bị ở cột trái, nhập tin nhắn và nhấn **Enter** để gửi. Nhấn **Shift+Enter** để xuống dòng. Bấm trạng thái cạnh tên ở thanh trên để chuyển giữa **Trực tuyến** và **Vắng mặt**. Bấm **Gửi tệp** để đính kèm hoặc **Tệp** để xem các lượt truyền và mở tệp đã nhận.

## Demo hai máy

Chạy ứng dụng trên hai máy cùng LAN IPv4. Dùng UDP **9999** và TCP **5000** trên cả hai máy. Khi Windows Firewall hỏi, cho phép Python trên mạng riêng tư đang dùng.

## Demo hai phiên trên một máy

Chạy mỗi lệnh trong một cửa sổ PowerShell riêng.

```powershell
& '.\.venv\Scripts\python.exe' '.\main.py' --name An --interface 127.0.0.1 --tcp-port 5001 --udp-port 9991 --discovery-target 127.0.0.1:9992 --data-dir '.\.lanlink\demo-an' --downloads '.\downloads\an'
& '.\.venv\Scripts\python.exe' '.\main.py' --name Binh --interface 127.0.0.1 --tcp-port 5002 --udp-port 9992 --discovery-target 127.0.0.1:9991 --data-dir '.\.lanlink\demo-binh' --downloads '.\downloads\binh'
```

## Đọc mã và kiểm thử

- `main.py` đọc tham số, tạo cửa sổ và khởi động dịch vụ.
- `frontend/main_window.py` xử lý widget, nhận sự kiện từ hàng đợi và cập nhật GUI qua `after()`.
- `backend/` chứa các module UDP, TCP, lưu trữ và truyền tệp. Xem `python main.py --help` để chọn card mạng, cổng hoặc thư mục nhận.

```powershell
& '.\.venv\Scripts\python.exe' -m unittest discover -s tests -v
```
