import ctypes  # Gọi Windows API để điều khiển Console và đọc trạng thái phím.
from ctypes import wintypes  # Kiểu dữ liệu tương thích với Windows API.
import os  # Kiểm tra hệ điều hành, biến môi trường và chạy lệnh hệ thống.
import json  # Đọc/ghi bảng điểm cao dưới định dạng JSON.
import random  # Xáo trộn thứ tự sinh các khối theo cơ chế 7-Bag.
import shutil  # Lấy kích thước cửa sổ Terminal.
import sys  # Quản lý luồng xuất và kết thúc chương trình.
import time  # Đo thời gian rơi, DAS/ARR và Lock Delay.
import re  # Nhận diện mã màu ANSI trong chuỗi giao diện.

""" Trước khi in giao diện, chương trình kiểm tra xem đối tượng xuất dữ liệu chuẩn có hỗ trợ đổi cấu hình hay không.
 Kiểm tra bằng hasattr() giúp tránh gọi một phương thức không tồn tại trong một số môi trường. Nếu có reconfigure(),
 đặt mã hóa đầu ra thành UTF-8 để các chữ tiếng Việt và ký tự khung Unicode được gửi tới Terminal đúng định dạng; nếu không có, bỏ qua bước này và tiếp tục chạy."""
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# msvcrt đọc phím trực tiếp trên Windows, không cần người chơi nhấn Enter.
try:
    import msvcrt
except ImportError:
    print("Mã nguồn này yêu cầu Windows để chạy thư viện msvcrt.")
    sys.exit()

""" CẤU HÌNH BÀN CHƠI VÀ LUẬT VẬN HÀNH
 Bàn chơi được biểu diễn bằng ma trận hai chiều gồm H hàng và W cột. Mỗi phần tử là một ký tự: dấu cách biểu thị ô trống, ký tự của từng khối biểu thị ô đã chiếm,
 dấu # tạo tường bao. Hàng đầu/cuối và cột trái/phải được dành làm biên; vùng bên trong mới là nơi khối được di chuyển."""
H = 24
W = 15
# Khởi tạo ma trận ban đầu toàn ô trống; init_board() sẽ dựng lại tường bao trước mỗi ván mới.
board = [[" " for _ in range(W)] for _ in range(H)]

""" Mỗi lựa chọn độ khó lưu theo cặp (tên chế độ, thời gian rơi ban đầu tính bằng giây cho một ô). EASY có khoảng chờ dài hơn nên khối rơi chậm;
# HARD có khoảng chờ ngắn hơn nên khối rơi nhanh hơn. Sau khi xóa hàng, play_game() tiếp tục giảm khoảng chờ này theo số hàng vừa xóa."""
DIFFICULTIES = [
    ("EASY", 0.8),
    ("NORMAL", 0.5),
    ("HARD", 0.2),
]
# Giới hạn dưới của thời gian rơi: dù tốc độ tăng dần sau nhiều lần xóa hàng, khoảng chờ giữa hai lần rơi không được nhỏ hơn giá trị này.
MIN_FALL_DELAY = 0.08

""" DAS (Delayed Auto Shift) là thời gian chờ sau bước di chuyển ngang đầu tiên trước khi lặp tự động.
 ARR (Auto Repeat Rate) là khoảng thời gian giữa các bước di chuyển ngang tiếp theo khi vẫn giữ phím.
 LOCK_DELAY là thời gian khối được phép nằm trên mặt đất trước khi bị cố định vào bàn chơi.
 Mỗi lần di chuyển/xoay hợp lệ khi đang chạm đất có thể đặt lại bộ đếm Lock Delay,
 nhưng tối đa MAX_LOCK_RESETS lần để người chơi không thể giữ một khối trên mặt đất vô thời hạn."""
DAS = 0.150
ARR = 0.035
LOCK_DELAY = 0.500
MAX_LOCK_RESETS = 15

""" Các thông số kích thước được dùng chung khi dựng Menu và màn chơi, giúp hai giao diện có cùng chiều rộng và hạn chế việc bố cục thay đổi vị trí khi chuyển màn hình.
 UI_HEIGHT gồm H hàng bàn chơi cộng thêm hai hàng viền ngoài; SIDE_PANEL_INNER_W là chiều rộng phần nội dung của bảng bên phải."""
UI_WIDTH = 66
UI_HEIGHT = H + 2
SIDE_PANEL_INNER_W = 28

""" Nội dung hướng dẫn được lưu thành danh sách các dòng văn bản để không phải viết lại ở nhiều nơi. Menu chính và Pause Menu đều lấy danh sách này,
 bổ sung lời nhắc quay lại phù hợp rồi đưa vào make_panel() để hiển thị. Các dòng rỗng được giữ lại nhằm tạo khoảng cách giữa phần điều khiển và cách tính điểm."""
GUIDE_ITEMS = [
    "A / ←         : Di chuyển trái",
    "D / →         : Di chuyển phải",
    "W / ↑         : Xoay thuận chiều kim đồng hồ",
    "Z             : Xoay ngược chiều kim đồng hồ",
    "S / X / ↓     : Rơi nhanh",
    "SPACE         : Rơi tức thì",
    "C             : Đổi khối",
    "P / ESC       : Tạm dừng",
    "",
    "CÁCH TÍNH ĐIỂM:",
    "Hard-drop: +2 điểm / ô rơi tức thì bằng SPACE",
    "Điểm dọn hàng cơ bản: Single 100 | Double 300 ",
    "                      Triple 500 | Tetris 800 ",
    "Điểm dọn hàng = điểm dọn hàng cơ bản x Level",
    "Điểm Combo: 50 x số Combo x Level",
    "Điểm lượt xóa = điểm dọn hàng + điểm Combo",
    "Level tăng mỗi 10 hàng; xóa hàng dùng Level trước lượt.",
    "",
    "Nhấn phím bất kỳ để trở về.",
]

""" LINE_CLEAR_POINTS ánh xạ số hàng bị xóa trong cùng một lượt với điểm cơ bản: 1, 2, 3 hoặc 4 hàng. COMBO_BONUS là điểm cộng cho mỗi cấp Combo;
 chuỗi Combo chỉ tiếp tục khi các khối liên tiếp đều xóa hàng. LINES_PER_LEVEL quy định số hàng cần xóa tích lũy để tăng Level. Tệp JSON lưu thành tích,
 còn MAX_HIGH_SCORES giới hạn số kết quả được giữ lại trong bảng xếp hạng."""
LINE_CLEAR_POINTS = {1: 100, 2: 300, 3: 500, 4: 800}
COMBO_BONUS = 50
LINES_PER_LEVEL = 10
HIGH_SCORE_FILE = "high_scores.json"
MAX_HIGH_SCORES = 10

""" QUẢN LÝ HIỂN THỊ TERMINAL
 Trò chơi ưu tiên dùng chuỗi điều khiển ANSI để đổi vị trí con trỏ, ẩn con trỏ và cập nhật từng dòng. ANSI_ENABLED ghi nhận terminal có thể xử lý các mã này hay không;
 _WIN32_HANDLE lưu handle của luồng xuất Console để sử dụng phương án vẽ dự phòng qua Windows API khi ANSI không khả dụng."""
ANSI_ENABLED = False
_WIN32_HANDLE = None

class _COORD(ctypes.Structure):
    """
    Các lớp cấu trúc dưới đây mô tả đúng bố cục dữ liệu mà Windows API yêu cầu. _COORD biểu diễn một tọa độ theo cột X và hàng Y;
    kiểu SHORT tương ứng số nguyên ngắn của Win32.
    """

    _fields_ = [("X", wintypes.SHORT), ("Y", wintypes.SHORT)]

class _SMALL_RECT(ctypes.Structure):
    #_SMALL_RECT biểu diễn một vùng chữ nhật trong bộ đệm Console, gồm bốn cạnh trái/trên/phải/dưới.
    _fields_ = [
        ("Left", wintypes.SHORT),
        ("Top", wintypes.SHORT),
        ("Right", wintypes.SHORT),
        ("Bottom", wintypes.SHORT),
    ]

class _CONSOLE_SCREEN_BUFFER_INFO(ctypes.Structure):
    """
    Cấu trúc này gom thông tin về bộ đệm Console: kích thước vùng đệm, vị trí con trỏ, thuộc tính hiển thị, vùng cửa sổ đang nhìn thấy và kích thước tối đa của cửa sổ.
    """
    _fields_ = [
        ("dwSize", _COORD),
        ("dwCursorPosition", _COORD),
        ("wAttributes", wintypes.WORD),
        ("srWindow", _SMALL_RECT),
        ("dwMaximumWindowSize", _COORD),
    ]

def enable_windows_ansi():
    """
    Xác định cách Terminal sẽ hiển thị mã ANSI. Trên môi trường không phải Windows, hàm cho phép các mã ANSI được sử dụng trực tiếp. Trên Windows, hàm lấy handle đầu ra,
    khai báo kiểu tham số cho các hàm Win32 rồi đọc chế độ Console hiện tại. Nếu bật được ENABLE_VIRTUAL_TERMINAL_PROCESSING,
    ANSI_ENABLED được đặt True và hàm kết thúc ngay. Nếu thao tác API thất bại,
    hàm thử phương án dự phòng dựa trên biến môi trường của Terminal và trả về kết quả để các hàm vẽ chọn cách phù hợp.
    
    Mục đích và luồng xử lý của hàm:
    - ANSI_ENABLED là biến toàn cục ghi nhận Terminal có hỗ trợ mã điều khiển ANSI hay không; _WIN32_HANDLE lưu handle đầu ra Windows để dùng khi cần vẽ dự phòng.
    - env_ansi kiểm tra các biến môi trường WT_SESSION, TERM_PROGRAM và TERM. Chỉ cần một biến tồn tại thì kết quả bool(...) là True,
      dùng làm dấu hiệu nhận biết một số Terminal có khả năng xử lý ANSI.
    - Nếu hệ điều hành không phải Windows (os.name khác "nt"), hàm bật ANSI_ENABLED và trả True ngay, không cần gọi Windows API.
    - Trên Windows, kernel32 là đối tượng truy cập các hàm của Windows Kernel API.
      Các thuộc tính argtypes/restype khai báo kiểu tham số và kiểu trả về cho GetStdHandle, GetConsoleMode, SetConsoleMode để ctypes truyền dữ liệu đúng định dạng.
    - STD_OUTPUT_HANDLE (-11) yêu cầu handle của luồng xuất chuẩn; ENABLE_PROCESSED_OUTPUT và ENABLE_VIRTUAL_TERMINAL_PROCESSING là hai cờ chế độ Console cần bật.
    - handle nhận kết quả GetStdHandle và được lưu vào _WIN32_HANDLE. mode nhận chế độ Console hiện tại. Nếu handle hợp lệ và GetConsoleMode thành công,
      new_mode được tạo bằng phép OR giữa chế độ cũ và hai cờ mới, tức là giữ các cài đặt cũ đồng thời bổ sung khả năng xử lý ANSI.
    - SetConsoleMode thử áp dụng new_mode. Nếu thành công, ANSI_ENABLED chuyển thành True và hàm trả True. Nếu API lỗi hoặc phát sinh ngoại lệ, chương trình bỏ qua lỗi,
      gọi os.system("") như bước hỗ trợ tương thích, đặt ANSI_ENABLED theo env_ansi rồi trả về giá trị đó.
    """

    global ANSI_ENABLED, _WIN32_HANDLE

    if os.name != "nt":
        ANSI_ENABLED = True
        return True

    env_ansi = bool(
        os.environ.get("WT_SESSION")
        or os.environ.get("TERM_PROGRAM")
        or os.environ.get("TERM")
    )

    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.GetStdHandle.argtypes = [wintypes.DWORD]
        kernel32.GetStdHandle.restype = wintypes.HANDLE
        kernel32.GetConsoleMode.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(wintypes.DWORD),
        ]
        kernel32.GetConsoleMode.restype = wintypes.BOOL
        kernel32.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.SetConsoleMode.restype = wintypes.BOOL

        STD_OUTPUT_HANDLE = wintypes.DWORD(-11)
        ENABLE_PROCESSED_OUTPUT = 0x0001
        ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004

        handle = kernel32.GetStdHandle(STD_OUTPUT_HANDLE)
        _WIN32_HANDLE = handle
        mode = wintypes.DWORD()
        if handle and kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            new_mode = (
                mode.value
                | ENABLE_PROCESSED_OUTPUT
                | ENABLE_VIRTUAL_TERMINAL_PROCESSING
            )
            if kernel32.SetConsoleMode(handle, new_mode):
                ANSI_ENABLED = True
                return True
    except Exception:
        pass

    os.system("")
    ANSI_ENABLED = env_ansi
    return ANSI_ENABLED

def enter_screen_mode():
    """
    Bắt đầu chế độ hiển thị dành riêng cho trò chơi. Nếu ANSI khả dụng, lệnh điều khiển sẽ chuyển sang Alternate Screen Buffer, tắt tự xuống dòng, ẩn con trỏ,
    xóa vùng hiển thị và đưa con trỏ về góc trên trái. Nhờ vậy nội dung game được vẽ lại tại chỗ thay vì liên tục in thêm dòng vào lịch sử Terminal.
    Nếu ANSI không khả dụng, chương trình chỉ dùng lệnh hệ thống để xóa màn hình trước khi vẽ.
    
    Hàm không nhận tham số và dựa vào ANSI_ENABLED đã được xác định trước đó.
    - Khi ANSI_ENABLED=True, chuỗi điều khiển gửi tới Terminal lần lượt chuyển sang màn hình phụ (1049h), tắt tự xuống dòng (7l), ẩn con trỏ (25l),
      xóa màn hình (2J) và đưa con trỏ về hàng 1 cột 1 (1;1H). flush() buộc dữ liệu được gửi đi ngay thay vì chờ bộ đệm.
    - Khi ANSI_ENABLED=False, hàm dùng lệnh cls trên Windows hoặc clear trên hệ điều hành khác để xóa nội dung hiện tại. Hàm chỉ chuẩn bị vùng hiển thị;
      việc dựng khung game được thực hiện bởi các hàm render sau đó.
    """

    if ANSI_ENABLED:

        sys.stdout.write("\033[?1049h\033[?7l\033[?25l\033[2J\033[1;1H")
        sys.stdout.flush()
    else:
        os.system("cls" if os.name == "nt" else "clear")

def exit_screen_mode():
    """
    Kết thúc chế độ hiển thị riêng. Khi đang dùng ANSI, hàm bật lại tự xuống dòng,
    hiện con trỏ và rời Alternate Screen Buffer để trả Terminal về màn hình ban đầu của người dùng.
    
    Hàm khôi phục Terminal khi trò chơi kết thúc. Nó không cần tham số vì chỉ dựa vào cờ ANSI_ENABLED đã lưu toàn cục.
    
    - Nếu đã dùng ANSI, 7h bật lại tự xuống dòng, 25h hiện con trỏ và 1049l rời màn hình phụ để quay về màn hình Terminal ban đầu.
      flush() gửi các lệnh khôi phục ngay lập tức.
    - Nếu ANSI không được bật, hàm không cần làm gì thêm vì enter_screen_mode() chỉ xóa màn hình chứ không thay đổi chế độ hiển thị đặc biệt.
    """

    if ANSI_ENABLED:
        sys.stdout.write("\033[?7h\033[?25h\033[?1049l")
        sys.stdout.flush()

def get_terminal_size():
    """
    Đọc số cột và số hàng hiện có của cửa sổ Terminal. Nếu không lấy được kích thước thực tế,
    dùng kích thước dự phòng 80 x 28 để các bước dựng giao diện vẫn có giá trị tham chiếu.
    
    Hàm lấy kích thước hiện tại của cửa sổ Terminal và trả về một cặp số theo thứ tự (số cột, số hàng).
    - size là đối tượng do shutil.get_terminal_size() trả về; size.columns là chiều rộng tính theo cột ký tự, size.lines là chiều cao tính theo dòng.
    - fallback=(80, 28) là kích thước thay thế nếu môi trường không cung cấp được kích thước thật.
      Các hàm dựng/vẽ giao diện dùng hai giá trị trả về để kiểm tra khung có vừa cửa sổ hay không.
    """

    size = shutil.get_terminal_size(fallback=(80, 28))
    return size.columns, size.lines

def _render_frame_win32(lines, term_cols, term_rows):
    """
    Đây là bộ vẽ dự phòng khi không thể dùng ANSI. Hàm trước hết loại mã màu khỏi từng dòng vì WriteConsoleW ghi văn bản trực tiếp,
    không xử lý chuỗi mã màu như Terminal ANSI. Sau đó lấy vùng Console đang hiển thị, đưa con trỏ tới đầu từng hàng và ghi đè nội dung đã đệm đủ chiều rộng.
    Nếu không lấy được thông tin Console hoặc ghi trực tiếp thất bại, hàm xóa màn hình rồi in lại phần nội dung vừa với kích thước cửa sổ để game vẫn có thể hiển thị.
    
    Đầu vào: lines là danh sách các dòng cần hiển thị; term_cols và term_rows là số cột, số hàng Terminal hiện có.
    - clean_lines tạo bản sao nội dung đã loại mã màu ANSI vì WriteConsoleW ghi ký tự trực tiếp, không tự diễn giải mã màu. Bản gốc lines không bị thay đổi.
    - Trong nhánh Win32, kernel32 cung cấp các API ghi Console; csbi nhận thông tin bộ đệm và vùng cửa sổ đang nhìn thấy.
      Nếu _WIN32_HANDLE không hợp lệ hoặc GetConsoleScreenBufferInfo thất bại, hàm chủ động phát sinh OSError để chuyển sang nhánh dự phòng.
    - top_y là tọa độ hàng đầu của vùng cửa sổ hiện tại trong bộ đệm Console.
      max_cols lấy chiều rộng Terminal trừ một cột để tránh ghi sát mép phải và kích hoạt tự xuống dòng. written là biến nhận số ký tự API đã ghi.
    - idx chạy qua từng hàng từ 0 đến term_rows-1. text lấy dòng clean_lines tương ứng; nếu danh sách không đủ dòng thì dùng chuỗi rỗng.
      padded dùng ljust(max_cols) để phần dư của frame cũ bị xóa khi ghi đè frame mới.
    
    - SetConsoleCursorPosition đặt con trỏ ở cột 0, hàng top_y+idx; WriteConsoleW ghi padded tại vị trí đó. Khi ghi xong tất cả các hàng, return kết thúc hàm.
    - Nếu xảy ra lỗi, except xóa màn hình bằng cls/clear, cắt mỗi dòng theo max_cols, chỉ lấy tối đa term_rows-1 dòng rồi in lại bằng sys.stdout.
      Cách này kém mượt hơn nhưng giúp có phương án hiển thị thay thế.
    """

    clean_lines = [ANSI_RE.sub("", line) for line in lines]
    try:
        kernel32 = ctypes.windll.kernel32
        csbi = _CONSOLE_SCREEN_BUFFER_INFO()
        if not _WIN32_HANDLE or not kernel32.GetConsoleScreenBufferInfo(
            _WIN32_HANDLE, ctypes.byref(csbi)
        ):
            raise OSError("No console buffer")

        top_y = csbi.srWindow.Top
        max_cols = max(1, term_cols - 1)
        written = wintypes.DWORD()
        for idx in range(term_rows):
            text = clean_lines[idx][:max_cols] if idx < len(clean_lines) else ""
            padded = text.ljust(max_cols)
            kernel32.SetConsoleCursorPosition(
                _WIN32_HANDLE, _COORD(0, top_y + idx)
            )
            kernel32.WriteConsoleW(
                _WIN32_HANDLE, padded, len(padded), ctypes.byref(written), None
            )
        return
    except Exception:
        os.system("cls" if os.name == "nt" else "clear")
        max_cols = max(1, term_cols - 1)
        sys.stdout.write(
            "\n".join(line[:max_cols] for line in clean_lines[: max(1, term_rows - 1)])
        )
        sys.stdout.flush()

def render_frame(lines):
    """
    Bộ vẽ chính nhận danh sách dòng đã được dựng sẵn. Hàm đo kích thước Terminal và khung giao diện; nếu cửa sổ quá nhỏ, nó chèn cảnh báo vào dòng cuối có thể hiển thị.
    Tiếp theo, hàm chọn một trong hai cách vẽ: gọi _render_frame_win32() nếu ANSI không dùng được,
    hoặc gửi mã định vị con trỏ ANSI để ghi từng dòng tại đúng hàng tương ứng. Việc không in ký tự xuống dòng giúp hạn chế cuộn màn hình.
    
    Đầu vào lines là danh sách chuỗi đã được các hàm build_* dựng thành một frame hoàn chỉnh. Hàm chịu trách nhiệm chọn cách đưa frame đó lên Terminal.
    - term_cols, term_rows nhận kích thước cửa sổ từ get_terminal_size(). max_cols chừa lại một cột cuối để tránh wrap.
      frame_width là độ rộng hiển thị lớn nhất của các dòng (đã bỏ qua ANSI); frame_height là số dòng trong frame.
    - display_lines là bản sao của lines để có thể thêm cảnh báo mà không làm thay đổi dữ liệu gốc. Nếu cửa sổ nhỏ hơn frame,
      warning chứa kích thước hiện tại và kích thước tối thiểu cần có; dòng trống được thêm vào nếu cần rồi cảnh báo được đặt ở hàng cuối còn nhìn thấy.
    - Nếu ANSI_ENABLED=False, toàn bộ frame được giao cho _render_frame_win32() và return để không chạy tiếp nhánh ANSI.
    
    - Nếu ANSI_ENABLED=True, chunks gom các chuỗi lệnh điều khiển cho từng hàng. row_idx chạy từ 1 theo quy ước tọa độ ANSI; line lấy nội dung ở chỉ số row_idx-1.
      text được cắt bằng slice_ansi() nếu vượt max_cols, nếu không thì giữ nguyên; những hàng không có dữ liệu dùng chuỗi rỗng.
    - Mỗi phần tử chunks đưa con trỏ tới đầu hàng, in text và dùng ESC[K xóa phần còn lại của hàng.
      Cuối cùng join ghép tất cả lệnh thành một lần ghi và flush để cập nhật màn hình.
    """

    term_cols, term_rows = get_terminal_size()
    max_cols = max(1, term_cols - 1)
    frame_width = max((visible_len(line) for line in lines), default=UI_WIDTH)
    frame_height = len(lines)

    display_lines = list(lines)
    if term_rows < frame_height or term_cols < frame_width:
        warning = (
            f"[!] Terminal quá nhỏ ({term_cols}x{term_rows}), "
            f"cần >= {frame_width}x{frame_height}. Kéo rộng thêm!"
        )
        if term_rows >= 1:
            if len(display_lines) < term_rows:
                display_lines.extend([""] * (term_rows - len(display_lines)))
            display_lines[term_rows - 1] = warning[:max_cols]

    if not ANSI_ENABLED:
        _render_frame_win32(display_lines, term_cols, term_rows)
        return

    chunks = []
    for row_idx in range(1, term_rows + 1):
        if row_idx <= len(display_lines):
            line = display_lines[row_idx - 1]
            text = slice_ansi(line, 0, max_cols) if visible_len(line) > max_cols else line
        else:
            text = ""
        chunks.append(f"\033[{row_idx};1H{text}\033[K")
    sys.stdout.write("".join(chunks))
    sys.stdout.flush()

def compose_overlay(base_lines, panel_lines):
    """
    Ghép một bảng thông báo (panel_lines) lên trên giao diện đang có (base_lines). Hàm tính chiều rộng và chiều cao của hai phần,
    xác định vị trí bắt đầu để căn bảng nổi vào giữa, sau đó thay đoạn ký tự tương ứng trên từng dòng nền bằng nội dung của bảng.
    Phần nền bên trái và bên phải được giữ lại, nhờ đó Pause, Guide hoặc Game Over xuất hiện như lớp phủ mà không làm mất bố cục màn chơi.
    
    Đầu vào base_lines là frame nền (thường là màn chơi), panel_lines là nội dung bảng nổi (Pause, Guide hoặc Game Over). Hàm trả về một danh sách dòng mới,
    không sửa hai danh sách đầu vào.
    - merged sao chép frame nền. base_height/base_width là kích thước hiển thị của nền; panel_height/panel_width là kích thước bảng nổi.
      canvas_width chọn chiều rộng lớn hơn để cả hai phần có thể cùng nằm trên một canvas.
    
    - start_row và start_col là vị trí góc trên trái của panel sau khi căn giữa theo chiều dọc và chiều ngang. max(0, ...) ngăn vị trí âm khi panel lớn hơn nền.
    - offset duyệt từng dòng panel; target_row là hàng nền tương ứng. Nếu target_row nằm ngoài chiều cao nền, dòng panel được đệm giữa canvas rồi thêm vào merged.
    - Với hàng nằm trong nền, bg là dòng nền đã đệm đủ chiều rộng; end_col là cột kết thúc của phần panel.
      left_bg và right_bg lần lượt lấy phần nền trước và sau vùng panel bằng slice_ansi(), rồi ghép left_bg + panel_line + right_bg để thay nội dung ở giữa.
    - Sau khi xử lý hết các dòng, merged chứa frame nền có panel phủ lên giữa và được trả về cho render_frame().
    """

    merged = list(base_lines)
    base_height = len(merged)
    base_width = max((visible_len(line) for line in merged), default=UI_WIDTH)
    panel_height = len(panel_lines)
    panel_width = max((visible_len(line) for line in panel_lines), default=0)
    canvas_width = max(base_width, panel_width)

    start_row = max(0, (base_height - panel_height) // 2)
    start_col = max(0, (canvas_width - panel_width) // 2)

    for offset, panel_line in enumerate(panel_lines):
        target_row = start_row + offset
        if target_row >= base_height:
            merged.append(pad_ansi(panel_line, canvas_width, align="center"))
            continue
        bg = pad_ansi(merged[target_row], canvas_width, align="left")
        end_col = start_col + visible_len(panel_line)
        left_bg = slice_ansi(bg, 0, start_col)
        right_bg = slice_ansi(bg, end_col)
        merged[target_row] = left_bg + panel_line + right_bg
    return merged

# QUẢN LÝ ĐIỂM VÀ TIẾN TRÌNH
class GameStats:
    """
    Mỗi đối tượng GameStats đại diện cho dữ liệu của một ván, bao gồm điểm, tổng hàng đã xóa, Level và Combo hiện tại.
    Các hàm trong lớp được gọi từ vòng chơi khi người chơi hard-drop hoặc khi một khối được khóa; nhờ tách riêng phần thống kê,
    logic tính điểm không phải đặt trực tiếp trong vòng lặp game.
    """

    def __init__(self):
        """
        Khởi tạo bộ thống kê mới cho một ván. Tất cả thuộc tính bắt đầu từ trạng thái chưa ghi nhận thành tích:
        
        - score là tổng điểm hiện tại, gồm điểm Hard-drop và điểm xóa hàng/Combo.
        - total_lines là tổng số hàng đã xóa trong toàn ván; giá trị này được dùng để hiển thị tiến trình và xác định Level.
        
        - level bắt đầu ở 1 và tăng theo tổng hàng đã xóa, mỗi LINES_PER_LEVEL hàng tăng một cấp.
        - combo là cấp Combo đang hiển thị; _clear_streak đếm số lượt xóa hàng liên tiếp. Lượt xóa đầu tiên có combo=0, lượt xóa kế tiếp liên tiếp mới có combo=1.
        """

        self.score = 0
        self.total_lines = 0
        self.level = 1
        self.combo = 0
        self._clear_streak = 0

    def add_drop_points(self, points):
        """
        Cộng điểm hard-drop vào tổng điểm hiện tại. Số điểm được tính ở play_game() dựa trên số ô khối đã rơi, sau đó truyền vào đây để cập nhật thống nhất một biến điểm.
        
        Tham số points là số điểm Hard-drop đã được play_game() tính trước (2 điểm cho mỗi ô khối rơi xuống). Hàm không tự tính số ô mà chỉ cộng points vào self.score,
        nhờ đó mọi nguồn điểm đều được cộng vào cùng một biến tổng.
        """

        self.score += points

    def record_lock(self, cleared):
        """
        Cập nhật thống kê sau khi một khối đã được cố định và remove_line() trả về số hàng vừa xóa. Nếu không xóa hàng,
        chuỗi Combo bị ngắt và hàm kết thúc với điểm lượt bằng 0. Nếu có xóa hàng, hàm xác định điểm cơ bản, cộng thưởng Combo,
        nhân với Level hiện tại rồi cộng vào tổng điểm. Sau đó cập nhật tổng số hàng và tính lại Level cho những lượt tiếp theo;
        vì vậy lượt hiện tại vẫn dùng Level trước khi cộng số hàng vừa xóa.
        
        Tham số cleared là số hàng mà remove_line() vừa xóa sau khi khối được khóa.
        - Nếu cleared=0, không phát sinh điểm xóa hàng: _clear_streak và combo đều trở về 0, hàm trả 0. Điều này kết thúc chuỗi Combo.
        - Nếu cleared không có trong LINE_CLEAR_POINTS (không thuộc 1–4), hàm báo ValueError vì một khối Tetris không thể xóa quá bốn hàng trong một lượt.
        - Nếu có xóa hàng, _clear_streak tăng 1; combo được đặt bằng streak trừ 1 để lượt xóa đầu tiên trong chuỗi có Combo 0.
        
        - earned là điểm lượt: điểm cơ bản tra theo cleared cộng COMBO_BONUS nhân combo, rồi nhân self.level hiện tại. self.score cộng earned;
          self.total_lines cộng cleared.
        - Cuối cùng self.level được tính lại theo tổng hàng mới: 1 + total_lines // LINES_PER_LEVEL.
          Việc tính earned diễn ra trước bước cập nhật Level nên lượt đang xử lý sử dụng Level cũ; Level mới áp dụng cho các lượt sau. Hàm trả earned.
        """

        if cleared == 0:
            self._clear_streak = 0
            self.combo = 0
            return 0
        if cleared not in LINE_CLEAR_POINTS:
            raise ValueError("Mỗi khối chỉ có thể xóa từ 1 đến 4 hàng")

        self._clear_streak += 1
        self.combo = self._clear_streak - 1

        earned = (LINE_CLEAR_POINTS[cleared] + COMBO_BONUS * self.combo) * self.level
        self.score += earned
        self.total_lines += cleared
        self.level = 1 + self.total_lines // LINES_PER_LEVEL
        return earned

def load_high_scores():
    """
    Đọc dữ liệu trong HIGH_SCORE_FILE khi người chơi mở bảng điểm. Nếu tệp tồn tại và chứa JSON hợp lệ, hàm trả về danh sách kết quả; nếu tệp chưa được tạo,
    không truy cập được hoặc JSON bị lỗi, ngoại lệ được xử lý và hàm trả danh sách rỗng để phần còn lại của game vẫn hoạt động.
    
    Hàm không nhận tham số; tên tệp lấy từ hằng HIGH_SCORE_FILE.
    - file là đối tượng tệp được mở ở chế độ đọc văn bản UTF-8. json.load(file) phân tích nội dung thành đối tượng Python và gán vào scores.
    - Chỉ trả scores khi dữ liệu JSON là list, vì save_high_score() và phần hiển thị bảng xếp hạng xử lý danh sách bản ghi.
      Nếu dữ liệu hợp lệ về JSON nhưng không phải list, hàm trả list rỗng.
    - OSError bao gồm trường hợp tệp chưa tồn tại/không đọc được; JSONDecodeError xảy ra khi nội dung không phải JSON hợp lệ.
      Cả hai lỗi đều được xử lý bằng cách trả [] để game vẫn chạy khi chưa có bảng điểm.
    """

    try:
        with open(HIGH_SCORE_FILE, "r", encoding="utf-8") as file:
            scores = json.load(file)
        return scores if isinstance(scores, list) else []
    except (OSError, json.JSONDecodeError):
        return []

def save_high_score(score, difficulty, total_lines, level):
    """
    Lưu thành tích sau khi ván kết thúc. Hàm đọc danh sách cũ, thêm một bản ghi gồm điểm, độ khó, số hàng đã xóa và Level;
    sau đó sắp xếp các bản ghi theo điểm giảm dần và cắt danh sách còn MAX_HIGH_SCORES phần tử. Cuối cùng ghi lại JSON với ensure_ascii=False để giữ nguyên tiếng Việt.
    Nếu không thể ghi tệp, lỗi I/O được bỏ qua để việc kết thúc ván không bị gián đoạn.
    
    Tham số score, difficulty, total_lines và level là kết quả cuối ván cần lưu.
    - scores nhận danh sách cũ từ load_high_scores(). append() thêm một dict mới với bốn trường: score, difficulty, lines và level.
    - sort() sắp xếp giảm dần theo item["score"]. item là từng dict kết quả; get("score",
      0) giúp bản ghi thiếu trường score được xem như 0 thay vì gây KeyError.
    reverse=True đặt điểm cao lên trước.
    - scores[:MAX_HIGH_SCORES] chỉ giữ tối đa số bản ghi đã cấu hình.
    - Trong try, file mở ở chế độ ghi nên nội dung cũ được thay bằng danh sách đã sắp xếp. json.dump() ghi JSON; ensure_ascii=False giữ ký tự Unicode,
      indent=2 giúp tệp dễ đọc. Nếu ghi gặp OSError, except bỏ qua để lỗi lưu điểm không làm gián đoạn xử lý Game Over.
    """

    scores = load_high_scores()
    scores.append({
        "score": score,
        "difficulty": difficulty,
        "lines": total_lines,
        "level": level,
    })
    scores.sort(key=lambda item: item.get("score", 0), reverse=True)
    scores = scores[:MAX_HIGH_SCORES]
    try:
        with open(HIGH_SCORE_FILE, "w", encoding="utf-8") as file:
            json.dump(scores, file, ensure_ascii=False, indent=2)
    except OSError:
        pass

# HỆ THỐNG KHỐI TETRIS
def matrix(*rows):
    """
    Mỗi hình khối được lưu bằng ma trận ký tự, trong đó dấu cách là vị trí không có ô và chữ cái đại diện cho các ô thuộc khối.
    Các lớp khối kế thừa Block để dùng chung thuật toán kiểm tra va chạm, xoay và cập nhật bàn chơi, nhưng tự cung cấp ma trận ban đầu tương ứng với hình dạng của mình.
    matrix() chuyển các chuỗi hàng thành danh sách ký tự hai chiều để thuận tiện xử lý theo tọa độ.
    
    Tham số *rows nhận một hoặc nhiều chuỗi, mỗi chuỗi đại diện một hàng của hình khối.
    - Hàm duyệt từng row rồi list(row) chuyển chuỗi thành danh sách ký tự; kết quả là ma trận list hai chiều có thể truy cập bằng chỉ số [hàng][cột].
    - Dấu cách được giữ nguyên để biểu diễn vị trí rỗng trong khung ma trận; các chữ I/O/T/S/Z/J/L đánh dấu ô thật của khối.
      Ma trận trả về được truyền vào constructor của các lớp Block.
    """

    return [list(row) for row in rows]

class Block:
    """
    Lớp cơ sở Block quản lý vị trí góc trên trái (x, y) và ma trận hình dạng của một khối.
    Mọi phép di chuyển/xoay đều dựa trên can_move() để bảo đảm khối không xuyên qua tường hoặc các ô đã cố định.
    Danh sách _ghost_cells ghi lại tọa độ bóng chiếu để có thể xóa đúng những ô bóng đã vẽ ở frame trước mà không ảnh hưởng đến các khối thật.
    """

    def __init__(self, x=5, y=1, shape=None):
        """
        Tham số x và y là tọa độ góc trên bên trái của khung ma trận khối trong board; x tăng theo chiều phải, y tăng theo chiều xuống.
        shape là ma trận mô tả hình dạng khối.
        - self.x/self.y lưu vị trí hiện tại. self.shape nhận ma trận được truyền vào; nếu shape là None hoặc rỗng thì dùng [] để tránh lưu giá trị None.
        - self._ghost_cells bắt đầu là danh sách rỗng và sẽ lưu các cặp tọa độ (hàng, cột) mà bóng chiếu đã ghi vào board.
          Danh sách này giúp xóa bóng mà không phải tính lại vị trí cũ.
        """

        self.x, self.y, self.shape = x, y, shape or []
        self._ghost_cells = []

    def can_move(self, dx, dy, target_shape=None):
        """
        Kiểm tra một vị trí dự kiến có hợp lệ hay không. dx và dy là độ dịch chuyển cần thử; target_shape cho phép kiểm tra hình dạng mới trước khi thực hiện xoay.
        Với từng ô thực sự thuộc khối, hàm kiểm tra tọa độ vẫn nằm trong vùng chơi và ô đích trên board còn trống. Chỉ khi tất cả các ô đều thỏa mãn điều kiện,
        hàm mới trả True để thao tác được phép thực hiện.
        
        Tham số dx, dy là độ dịch chuyển cần thử theo cột và hàng (ví dụ trái=(-1,0), xuống=(0,1)); target_shape là ma trận tùy chọn dùng khi thử xoay.
        - shape chọn target_shape nếu có, nếu không dùng self.shape. Nhờ vậy thuật toán có thể kiểm tra ma trận sau xoay trước khi cập nhật khối thật.
        - Hai chỉ số i và j lần lượt duyệt hàng và cột của ma trận shape; cell là ký tự tại ô đó. Những cell là dấu cách bị bỏ qua vì không chiếm diện tích của khối.
        - Với mỗi ô thật, biểu thức kiểm tra tọa độ x+j+dx nằm giữa hai tường và y+i+dy nằm giữa hai biên trên/dưới; tiếp đó board tại tọa độ dự kiến phải là dấu cách.
        - all() chỉ trả True khi mọi ô thật đều thỏa mãn cả ba điều kiện. Chỉ cần một ô vượt biên hoặc trùng ô đã khóa,
          kết quả là False và thao tác di chuyển/xoay bị từ chối.
        """

        shape = target_shape or self.shape
        return all(
            1 <= self.x + j + dx < W - 1
            and 1 <= self.y + i + dy < H - 1
            and board[self.y + i + dy][self.x + j + dx] == " "
            for i, row in enumerate(shape) for j, cell in enumerate(row) if cell != " "
        )

    def _put(self, value):
        """
        Ghi một giá trị vào các ô đang được ma trận khối chiếm trên board. Hàm duyệt qua hình dạng hiện tại và bỏ qua các vị trí là dấu cách;
        value thường là dấu cách khi xóa khối khỏi ma trận. Đây là thao tác nội bộ được dùng bởi del_from_board() để dọn vị trí cũ trước khi cập nhật.
        
        value là ký tự sẽ ghi vào board tại vị trí các ô thật của khối, thường là dấu cách để xóa khối tạm thời.
        - i duyệt hàng, j duyệt cột của self.shape; cell dùng để phân biệt ô thuộc khối với ô đệm là dấu cách.
        
        - Với mỗi cell khác dấu cách, hàm ghi value vào board[self.y+i][self.x+j]. Hàm không thay đổi self.x, self.y hay self.shape; nó chỉ đồng bộ ma trận bàn chơi.
        """

        for i, row in enumerate(self.shape):
            for j, cell in enumerate(row):
                if cell != " ":
                    board[self.y + i][self.x + j] = value

    def to_board(self):
        """
        Đồng bộ vị trí hiện tại của khối vào ma trận bàn chơi bằng cách ghi ký tự loại khối vào đúng các ô tương ứng.
        Hàm được gọi sau khi đã tính xong vị trí mới để bộ vẽ đọc được trạng thái hiện tại từ board.
        
        Ghi khối hiện tại vào ma trận board sau khi tọa độ/hình dạng đã được cập nhật.
        - i và j là chỉ số hàng/cột trong self.shape; cell là ký hiệu loại khối tại vị trí đó. Vị trí dấu cách không ghi gì,
          còn vị trí có chữ cái được chép vào board tại hàng self.y+i, cột self.x+j.
        - board là dữ liệu nền mà can_move(), remove_line() và render_board_row() cùng sử dụng,
          vì vậy gọi hàm này làm vị trí khối xuất hiện trên bàn và trở thành vật cản cho các khối khác sau khi khóa.
        """

        for i, row in enumerate(self.shape):
            for j, cell in enumerate(row):
                if cell != " ":
                    board[self.y + i][self.x + j] = cell

    def del_from_board(self):
        """
        Xóa phần khối đang hiển thị khỏi board trước khi tính toán frame tiếp theo. Khối vẫn còn được lưu trong thuộc tính x,
        y và shape nên thao tác này chỉ xóa hình ảnh tạm trên ma trận, không làm mất trạng thái của đối tượng khối.
        
        Hàm gọi self._put(" ") để xóa các ô của khối khỏi board nhưng không xóa đối tượng khối. Tọa độ self.x/self.y và hình dạng self.shape vẫn được giữ,
        nhờ đó vòng lặp có thể kiểm tra vị trí mới rồi ghi khối lại bằng to_board().
        """

        self._put(" ")

    def rotate(self, clockwise=True):
        """
        Tạo ma trận xoay 90 độ theo chiều kim đồng hồ hoặc ngược chiều kim đồng hồ. Sau khi tạo hình dạng mới,
        hàm thử đặt khối ở vị trí hiện tại rồi dịch nhẹ sang trái/phải (wall kick đơn giản) nếu vị trí ban đầu bị vướng. Chỉ khi can_move() xác nhận hợp lệ,
        tọa độ x và ma trận shape mới được cập nhật; nếu mọi vị trí thử đều va chạm thì giữ nguyên.
        
        clockwise=True chọn xoay theo chiều kim đồng hồ; False chọn chiều ngược lại. self.shape là ma trận cũ.
        - Nếu xoay thuận, self.shape[::-1] đảo thứ tự hàng rồi zip(*...) chuyển hàng thành cột, tạo ma trận xoay 90 độ. Nếu xoay ngược,
          zip(*self.shape) chuyển vị rồi [::-1] đảo thứ tự hàng theo chiều tương ứng. Kết quả được chuyển thành list-of-lists và lưu trong rotated.
        - Vòng for thử dx theo thứ tự 0, -1, 1: trước hết thử giữ nguyên cột, sau đó dịch một ô sang trái hoặc phải nếu vị trí ban đầu vướng tường/khối khác.
          Mỗi lần thử gọi can_move(dx, 0, rotated), tức kiểm tra ma trận mới tại vị trí dự kiến.
        - Khi tìm được vị trí hợp lệ, self.x cộng dx và self.shape nhận rotated, sau đó break dừng thử. Nếu cả ba vị trí đều không hợp lệ,
          không có thuộc tính nào bị cập nhật nên khối giữ nguyên.
        """

        if clockwise:
            rotated = [list(row) for row in zip(*self.shape[::-1])]
        else:
            rotated = [list(row) for row in zip(*self.shape)][::-1]
        for dx in (0, -1, 1):
            if self.can_move(dx, 0, rotated):
                self.x += dx
                self.shape = rotated
                break

    def rotate_counterclockwise(self):
        """
        Hàm giao diện cho thao tác xoay ngược chiều kim đồng hồ; thuật toán thực tế vẫn dùng rotate() nhưng truyền False để chọn công thức xoay tương ứng.
        
        Không tự tính ma trận xoay. Hàm chuyển yêu cầu xoay ngược thành lời gọi self.rotate(False); toàn bộ kiểm tra va chạm và dịch cạnh vẫn do rotate() thực hiện.
        """

        self.rotate(False)

    def get_ghost_y(self):
        """
        Tính vị trí thấp nhất mà khối có thể rơi tới nếu rơi thẳng xuống, không thay đổi tọa độ thật. Bắt đầu từ vị trí hiện tại và tăng thử độ dịch chuyển dy từng hàng;
        khi can_move() không còn cho phép đi xuống, trả về hàng y cuối cùng hợp lệ. Giá trị này dùng để hiển thị Ghost Piece.
        
        Tính hàng y mà bóng chiếu sẽ nằm ở đó nếu khối rơi thẳng xuống, không thay đổi self.y thật.
        - dy là số hàng tạm thời đã thử dịch xuống, ban đầu bằng 0. Mỗi vòng lặp kiểm tra can_move(0, dy+1); nếu còn đi xuống được thì tăng dy thêm 1.
        - Khi bước tiếp theo bị chặn, vòng lặp dừng và trả self.y+dy, tức tọa độ hàng cuối cùng mà góc trên trái của khối có thể đạt tới.
          Giá trị này được dùng trong ghost_to_board().
        """

        dy = 0
        while self.can_move(0, dy + 1):
          dy += 1
        return self.y + dy

    def ghost_to_board(self, ghost_char="."):
        """
        Vẽ bóng chiếu tại vị trí thấp nhất vừa tính được. Trước hết xóa bóng cũ, sau đó xác định hàng đích của bóng;
        nếu khối không thể rơi thêm thì không cần vẽ bóng riêng. Với từng ô thuộc khối, chỉ ghi ký hiệu bóng vào những ô nằm trong vùng chơi và đang trống,
        đồng thời lưu tọa độ vào _ghost_cells để lần cập nhật tiếp theo có thể xóa chính xác.
        
        ghost_char là ký hiệu tạm dùng cho bóng chiếu (mặc định dấu chấm). Hàm không di chuyển khối thật mà chỉ đánh dấu vị trí dự kiến trong board.
        - Trước tiên xóa bóng cũ bằng del_ghost_from_board(), sau đó ghost_y nhận tọa độ thấp nhất từ get_ghost_y().
          Nếu ghost_y bằng self.y thì khối không thể rơi thêm, nên không vẽ bóng trùng lên khối thật.
        - size là kích thước cạnh ma trận khối; i/j duyệt từng ô. gx là cột thật của ô, gy là hàng của ô tại vị trí bóng (dùng ghost_y thay cho self.y).
        - Chỉ ô khác dấu cách, nằm trong vùng chơi và có board[gy][gx] đang trống mới được ghi ghost_char. Cặp (gy,
          gx) được append vào self._ghost_cells để lần sau xóa đúng các ô đã tạo.
        """

        self.del_ghost_from_board()
        ghost_y = self.get_ghost_y()
        if ghost_y == self.y:
            return

        size = len(self.shape)
        for i in range(size):
            for j in range(size):
                if self.shape[i][j] != " ":
                    gx = self.x + j
                    gy = ghost_y + i
                    if 1 <= gx < W - 1 and 1 <= gy < H - 1 and board[gy][gx] == " ":
                        board[gy][gx] = ghost_char
                        self._ghost_cells.append((gy, gx))

    def del_ghost_from_board(self, ghost_char="."):
        """
        Xóa các ô bóng chiếu đã ghi ở lần vẽ trước. Hàm chỉ duyệt những tọa độ được lưu trong _ghost_cells và chỉ xóa khi ô đó vẫn mang ký hiệu bóng,
        tránh vô tình xóa ô của khối đã khóa. Sau khi dọn xong, danh sách tọa độ được làm rỗng để chuẩn bị cho lần vẽ bóng kế tiếp.
        
        ghost_char phải trùng ký hiệu đã dùng khi vẽ bóng; mặc định là dấu chấm.
        - Vòng lặp lấy từng cặp (gy, gx) đã lưu trong self._ghost_cells. gy là hàng, gx là cột trên board. Hàm chỉ đổi ô về dấu cách nếu ô đó vẫn đúng bằng ghost_char,
          nhằm tránh xóa nhầm nếu nội dung đã bị thay bởi một khối thật.
        - Sau khi kiểm tra hết, self._ghost_cells được gán [] để danh sách không giữ lại tọa độ của bóng cũ.
        """

        for gy, gx in getattr(self, "_ghost_cells", []):
            if board[gy][gx] == ghost_char:
                board[gy][gx] = " "
        self._ghost_cells = []

# Mỗi lớp con cung cấp ma trận khởi tạo riêng nhưng kế thừa các thao tác chung từ Block.
# BlockO giữ nguyên hình vuông khi xoay nên phương thức rotate() không thực hiện thay đổi. BlockI chuyển giữa ma trận dọc và ngang,
# đồng thời thử nhiều độ dịch ngang để tránh vướng biên. Các khối T, S, Z, J và L dùng trực tiếp thuật toán xoay chung của lớp cha.
class BlockO(Block):
    def __init__(self, x=5, y=1):
        """
        x và y là tọa độ sinh khối; super().__init__() chuyển hai tọa độ cùng ma trận vuông 2x2 nằm giữa khung 4x4 cho Block.
        Các khoảng trắng xung quanh giúp các loại khối có kích thước ma trận thống nhất.
        """

        super().__init__(x, y, matrix("    ", " OO ", " OO ", "    "))

    def rotate(self, clockwise=True):
        """
        Khối O có hình vuông 2x2 nên xoay 90 độ không làm thay đổi hình dạng hoặc vị trí các ô. pass có chủ đích để thao tác xoay không làm thay đổi khối.
        """

        pass

    rotate_counterclockwise = rotate

class BlockI(Block):
    def __init__(self, x=5, y=1):
        """
        x và y là tọa độ góc trên trái khi sinh khối. super() khởi tạo ma trận dọc 4x4;
        self.is_vertical=True ghi nhớ hướng hiện tại để rotate() biết lần tới phải chuyển sang ma trận ngang.
        """

        super().__init__(x, y, matrix(" I  ", " I  ", " I  ", " I  "))
        self.is_vertical = True

    def rotate(self, clockwise=True):
        """
        clockwise không được dùng để phân biệt chiều vì khối I chỉ chuyển qua lại giữa hai hướng trong cách triển khai này.
        
        - self.is_vertical=True thì rotated là ma trận ngang; ngược lại rotated là ma trận dọc. Vòng for thử các độ lệch dx 0, -1, 1, -2,
          2 để có thể xoay gần tường hoặc cạnh khối khác.
        - can_move(dx, 0, rotated) kiểm tra ma trận mới tại vị trí lệch dx. Khi hợp lệ, self.x cập nhật theo dx,
          self.shape nhận ma trận mới và self.is_vertical đảo trạng thái bằng not. Nếu mọi vị trí đều bị chặn, cả ba thuộc tính giữ nguyên.
        """

        rotated = matrix("    ", "IIII", "    ", "    ") if self.is_vertical else matrix(" I  ", " I  ", " I  ", " I  ")
        for dx in (0, -1, 1, -2, 2):
            if self.can_move(dx, 0, rotated):
                self.x += dx
                self.shape, self.is_vertical = rotated, not self.is_vertical
                break

    rotate_counterclockwise = rotate

class BlockT(Block):
    def __init__(self, x=5, y=1):
        """
        x/y là tọa độ sinh khối; super() nhận ma trận 3x3 tạo hình chữ T. Các phương thức di chuyển, va chạm và xoay được kế thừa từ Block.
        """

        super().__init__(x, y, matrix(" T ", "TTT", "   "))

class BlockS(Block):
    def __init__(self, x=5, y=1):
        """
        x/y là tọa độ sinh khối; ma trận 3x3 đặt hai ô ở hàng đầu lệch phải và hai ô ở hàng kế lệch trái để tạo hình chữ S. Các thao tác chung được kế thừa từ Block.
        """

        super().__init__(x, y, matrix(" SS", "SS ", "   "))

class BlockZ(Block):
    def __init__(self, x=5, y=1):
        """
        x/y là tọa độ sinh khối; ma trận 3x3 đặt hai ô ở hàng đầu lệch trái và hai ô ở hàng kế lệch phải để tạo hình chữ Z. Các thao tác chung được kế thừa từ Block.
        """

        super().__init__(x, y, matrix("ZZ ", " ZZ", "   "))

class BlockJ(Block):
    def __init__(self, x=5, y=1):
        """
        x/y là tọa độ sinh khối; ma trận 3x3 có một ô ở góc trên trái và ba ô ở hàng dưới để tạo hình chữ J. Các thao tác chung được kế thừa từ Block.
        """

        super().__init__(x, y, matrix("J  ", "JJJ", "   "))

class BlockL(Block):
    def __init__(self, x=5, y=1):
        """
        x/y là tọa độ sinh khối; ma trận 3x3 có một ô ở góc trên phải và ba ô ở hàng dưới để tạo hình chữ L. Các thao tác chung được kế thừa từ Block.
        """

        super().__init__(x, y, matrix("  L", "LLL", "   "))

# Bộ 7-Bag lưu các lớp khối chưa được lấy ra trong túi hiện tại. Khi túi rỗng, spawn_block() đưa đủ bảy lớp vào danh sách, xáo trộn thứ tự rồi lấy từng lớp ra bằng pop().
# Chỉ sau khi cả bảy loại đã được dùng hết, túi mới được tạo lại; do đó mỗi nhóm bảy khối luôn có đủ bảy loại khác nhau.
_block_bag = []

def spawn_block():
    """
    Hàm không nhận tham số và sử dụng _block_bag dùng chung giữa các lần gọi.
    - _block_bag chứa các lớp khối chưa được lấy trong túi hiện tại, không phải các đối tượng khối đã tạo. Khi danh sách rỗng,
      hàm gán đủ bảy lớp BlockI/O/T/S/Z/J/L rồi random.shuffle() trộn thứ tự tại chỗ.
    - chosen_class = pop() lấy và đồng thời loại lớp cuối danh sách khỏi túi. Hàm gọi lớp đó với x=5,
      y=1 để tạo đối tượng mới ở vị trí sinh mặc định rồi trả đối tượng về cho current_block hoặc next_block.
    
    - Vì mỗi túi chỉ chứa mỗi lớp một lần, trước khi bắt đầu túi mới sẽ không có hai khối cùng loại trong cùng một nhóm bảy khối.
    """

    global _block_bag
    if not _block_bag:
        _block_bag = [BlockI, BlockO, BlockT, BlockS, BlockZ, BlockJ, BlockL]
        random.shuffle(_block_bag)
    chosen_class = _block_bag.pop()
    return chosen_class(x=5, y=1)

def init_board():
    """
    Đặt lại dữ liệu bàn chơi khi bắt đầu ván mới. Hàm xóa túi khối còn dang dở, sau đó duyệt từng tọa độ của ma trận: vị trí thuộc hàng/cột biên được gán '#',
    các ô ở vùng chơi được gán dấu cách. Các khối đã khóa từ ván trước vì vậy không còn ảnh hưởng đến ván mới.
    
    Hàm không nhận tham số, khởi tạo lại dữ liệu toàn cục board trước mỗi ván.
    - _block_bag.clear() bỏ các khối còn dư trong túi cũ để ván mới bắt đầu một chu kỳ 7-Bag mới.
    - i chạy từ hàng 0 đến H-1. Với mỗi hàng, list comprehension tạo W ô: j là chỉ số cột; nếu i là hàng trên/dưới hoặc j là cột trái/phải thì ô nhận "#",
      còn lại nhận dấu cách.
    - Mỗi hàng mới thay thế board[i], vì vậy toàn bộ khối đã khóa ở ván trước bị xóa và tường bao được dựng lại.
    """

    _block_bag.clear()
    for i in range(H):
        board[i] = ["#" if i in (0, H - 1) or j in (0, W - 1) else " " for j in range(W)]

# GIAO DIỆN VÀ CHỦ ĐỀ
# Các cấu hình giao diện tách khỏi logic khối: mỗi chủ đề xác định ký hiệu dùng để vẽ khối thật, ký hiệu bóng chiếu và mã màu ANSI cho từng loại khối.
# Mỗi ô dùng hai ký tự ngang để hình khối nhìn cân đối hơn trên Terminal vốn có ký tự thường cao hơn chiều rộng.
CELL_EMPTY = "  "
RESET_COLOR = "\033[0m"

THEMES = [
    ("CLASSIC", {
        "block": "██",
        "ghost": "░░",
        "colors": {
            "I": "\033[96m", "O": "\033[93m", "T": "\033[95m",
            "S": "\033[92m", "Z": "\033[91m", "J": "\033[94m",
            "L": "\033[38;5;208m", ".": "\033[90m",
        },
    }),
    ("NEON", {
        "block": "▓▓",
        "ghost": "▒▒",
        "colors": {
            "I": "\033[38;5;51m", "O": "\033[38;5;226m", "T": "\033[38;5;201m",
            "S": "\033[38;5;46m", "Z": "\033[38;5;196m", "J": "\033[38;5;33m",
            "L": "\033[38;5;208m", ".": "\033[38;5;240m",
        },
    }),
    ("PASTEL", {
        "block": "██",
        "ghost": "░░",
        "colors": {
            "I": "\033[38;5;159m", "O": "\033[38;5;229m", "T": "\033[38;5;183m",
            "S": "\033[38;5;157m", "Z": "\033[38;5;217m", "J": "\033[38;5;153m",
            "L": "\033[38;5;223m", ".": "\033[38;5;244m",
        },
    }),
    ("RETRO", {
        "block": "[]",
        "ghost": "..",
        "colors": {
            "I": "\033[38;5;118m", "O": "\033[38;5;154m", "T": "\033[38;5;82m",
            "S": "\033[38;5;46m", "Z": "\033[38;5;40m", "J": "\033[38;5;120m",
            "L": "\033[38;5;148m", ".": "\033[38;5;22m",
        },
    }),
]

CURRENT_THEME_INDEX = 0
CELL_BLOCK = "██"
CELL_GHOST = "░░"
BLOCK_COLORS = {}

def apply_theme(index):
    """
    Áp dụng một chủ đề theo chỉ số. Phép chia lấy dư giúp chỉ số luôn quay vòng trong danh sách,
    kể cả khi người chơi chuyển qua chủ đề trước mục đầu tiên hoặc sau mục cuối cùng.
    Hàm đọc cấu hình tương ứng rồi cập nhật các biến toàn cục mà những hàm vẽ sẽ sử dụng ngay ở frame tiếp theo.
    
    index là chỉ số chủ đề được yêu cầu; hàm cập nhật bốn biến toàn cục dùng cho việc vẽ.
    - CURRENT_THEME_INDEX = index % len(THEMES) dùng phép chia dư để khi vượt quá chủ đề cuối sẽ quay về chủ đề đầu; chỉ số âm cũng được đưa về một vị trí hợp lệ.
    - _, cfg lấy phần tử tại chỉ số đó. Dấu gạch dưới bỏ qua tên chủ đề; cfg là dict chứa block, ghost và colors.
    - CELL_BLOCK nhận ký hiệu khối thật, CELL_GHOST nhận ký hiệu bóng chiếu, BLOCK_COLORS nhận bảng mã màu theo từng loại khối. Các hàm vẽ đọc các biến toàn cục này,
      nên đổi theme sẽ thay đổi cách hiển thị mà không đổi logic khối.
    """

    global CURRENT_THEME_INDEX, CELL_BLOCK, CELL_GHOST, BLOCK_COLORS
    CURRENT_THEME_INDEX = index % len(THEMES)
    _, cfg = THEMES[CURRENT_THEME_INDEX]
    CELL_BLOCK = cfg["block"]
    CELL_GHOST = cfg["ghost"]
    BLOCK_COLORS = cfg["colors"]

apply_theme(0)

def render_board_row(i):
    """
    Chuyển hàng thứ i của board thành một dòng văn bản có viền. Hàng đầu/cuối được vẽ thành cạnh trên/dưới của bàn;
    các hàng ở giữa được duyệt qua vùng chơi và đổi từng giá trị ma trận thành ký hiệu phù hợp: ô trống, khối thật hoặc bóng chiếu. Nếu ANSI hoạt động,
    màu của từng loại khối được thêm vào chuỗi trước ký hiệu và được đặt lại sau đó để không ảnh hưởng các phần giao diện khác.
    
    i là chỉ số hàng cần chuyển từ ma trận board thành một dòng ký tự có viền.
    - board_inner_w tính chiều rộng phần chơi theo ký tự hiển thị: mỗi cột chơi chiếm hai ký tự, do CELL_BLOCK/CELL_EMPTY đều có độ rộng hai.
    - Nếu i là hàng 0 hoặc H-1, hàm trả cạnh trên/dưới của khung. Với hàng ở giữa, row_cells gom các ô từ cột 1 đến W-2, bỏ qua hai cột tường.
    - j là chỉ số cột; val là nội dung board[i][j]. Nếu val là dấu cách, thêm CELL_EMPTY. Nếu val là dấu chấm, lấy màu bóng trong BLOCK_COLORS và thêm CELL_GHOST.
      Trường hợp còn lại là ô của khối thật: lấy màu theo ký tự I/O/T/S/Z/J/L rồi thêm CELL_BLOCK.
    - RESET_COLOR kết thúc màu sau từng ô để màu của ô trước không lan sang ký tự tiếp theo. Cuối cùng join(row_cells) ghép các ô và thêm viền dọc hai bên.
    """

    board_inner_w = 2 * (W - 2)
    if i == 0:
        return "┌" + "─" * board_inner_w + "┐"
    if i == H - 1:
        return "└" + "─" * board_inner_w + "┘"

    row_cells = []
    for j in range(1, W - 1):
        val = board[i][j]
        if val == " ":
            row_cells.append(CELL_EMPTY)
        elif val == ".":
            color = BLOCK_COLORS.get(".", "") if ANSI_ENABLED else ""
            row_cells.append(f"{color}{CELL_GHOST}{RESET_COLOR}" if color else CELL_GHOST)
        else:
            color = BLOCK_COLORS.get(val, "") if ANSI_ENABLED else ""
            row_cells.append(f"{color}{CELL_BLOCK}{RESET_COLOR}" if color else CELL_BLOCK)

    return "│" + "".join(row_cells) + "│"

def build_stats_box(total_lines, fall_delay, difficulty, paused, score, level, combo):
    """
    Tạo bảng thông số bên phải bàn chơi. Các giá trị được truyền từ trạng thái hiện tại của ván để hiển thị độ khó, điểm, Level, số hàng đã xóa và Combo. Khi paused=True,
    dòng trạng thái tạm dừng được thêm vào; hàm chỉ tạo danh sách chuỗi, còn việc in ra Terminal do bộ vẽ đảm nhiệm.
    
    Các tham số là dữ liệu trạng thái của ván: total_lines là tổng hàng đã xóa; fall_delay là thời gian giữa các lần rơi tự động; difficulty là tên độ khó;
    paused quyết định có hiện nhãn tạm dừng; score, level và combo là các chỉ số cần trình bày.
    - w lấy độ rộng phần bên trong từ SIDE_PANEL_INNER_W. status_badge là dòng trạng thái: có nội dung khi paused=True và rỗng khi đang chơi.
    - Danh sách trả về chứa từng dòng của khung: viền trên, tiêu đề, đường phân cách, các dòng giá trị và viền dưới. ljust(w) căn nội dung về trái,
      center(w) căn giữa nhãn tạm dừng. Hàm chỉ tạo chuỗi, không trực tiếp in ra Terminal.
    """

    w = SIDE_PANEL_INNER_W
    status_badge = "*** TẠM DỪNG ***" if paused else ""
    return [
        "┌" + "─" * w + "┐",
        "│" + "TETRIS".center(w) + "│",
        "├" + "─" * w + "┤",
        "│" + f"  Độ khó     : {difficulty}".ljust(w) + "│",
        "│" + f"  Điểm       : {score}".ljust(w) + "│",
        "│" + f"  Level      : {level}".ljust(w) + "│",
        "│" + f"  Hàng đã xóa: {total_lines}".ljust(w) + "│",
        "│" + f"  Combo      : {combo}".ljust(w) + "│",
        "│" + status_badge.center(w) + "│",
        "└" + "─" * w + "┘",
    ]

# Bảng tra cứu hình dạng thu nhỏ của từng loại khối. Các mẫu này chỉ phục vụ khu vực xem trước, không dùng để thay đổi khối đang chơi;
# build_preview_box() chọn mẫu theo lớp khối tương ứng.
PREVIEW_SHAPES = {
    BlockI: ["IIII", "    "],
    BlockO: ["OO", "OO"],
    BlockT: [" T ", "TTT"],
    BlockS: [" SS", "SS "],
    BlockZ: ["ZZ ", " ZZ"],
    BlockJ: ["J  ", "JJJ"],
    BlockL: ["  L", "LLL"],
}

def build_preview_box(title, block_or_cls, dimmed=False):
    """
    Tạo khung xem trước cho NEXT BLOCK hoặc HOLD. Tham số có thể là một đối tượng khối hoặc lớp khối; hàm lấy lớp tương ứng rồi tra hình dạng trong PREVIEW_SHAPES.
    Nếu chưa có khối để hiển thị, phần giữa để trống. Khi dimmed=True (không thể Hold trong lượt hiện tại), khối được vẽ bằng kiểu bóng mờ.
    Kết quả vẫn là danh sách dòng có chiều rộng cố định để ghép thẳng vào bảng bên phải.
    
    title là nhãn của khung (NEXT BLOCK hoặc HOLD); block_or_cls có thể là đối tượng khối, lớp khối hoặc None;
    dimmed=True yêu cầu hiển thị dạng mờ khi chức năng Hold chưa thể sử dụng.
    - w là độ rộng bên trong khung; box ban đầu chứa viền trên, tiêu đề và đường phân cách.
    - Nếu block_or_cls=None, rows là hai dòng rỗng. Nếu có giá trị, cls nhận chính lớp được truyền vào hoặc lấy type() của đối tượng;
      PREVIEW_SHAPES.get() tra ma trận xem trước theo lớp, dùng mẫu rỗng nếu không tìm thấy.
    - row duyệt từng dòng của mẫu; cells gom ký hiệu hiển thị từng ô. cell khác dấu cách sẽ được vẽ bằng CELL_BLOCK hoặc CELL_GHOST tùy dimmed;
      color lấy mã màu tương ứng, dùng "." khi vẽ mờ. Ô trống được chuyển thành hai dấu cách để có cùng bề rộng.
    
    - pad_ansi() căn giữa nội dung mỗi dòng trong khung, sau đó thêm viền dọc. Cuối cùng thêm viền dưới và trả về box để build_game_frame() ghép vào giao diện.
    """

    w = SIDE_PANEL_INNER_W
    box = [
        "┌" + "─" * w + "┐",
        "│" + title.center(w) + "│",
        "├" + "─" * w + "┤",
    ]
    if block_or_cls is None:
        rows = ["", ""]
    else:
        cls = block_or_cls if isinstance(block_or_cls, type) else type(block_or_cls)
        rows = PREVIEW_SHAPES.get(cls, ["", ""])

    for row in rows:
        cells = []
        for cell in row:
            if cell != " ":
                color = BLOCK_COLORS.get("." if dimmed else cell, "") if ANSI_ENABLED else ""
                glyph = CELL_GHOST if dimmed else CELL_BLOCK
                cells.append(f"{color}{glyph}{RESET_COLOR}" if color else glyph)
            else:
                cells.append("  ")
        box.append("│" + pad_ansi("".join(cells), w, align="center") + "│")
    box.append("└" + "─" * w + "┘")
    return box

def build_game_frame(total_lines=0, fall_delay=1.5, difficulty="NORMAL",
                     paused=False, score=0, level=1, combo=0,
                     next_block=None, hold_block=None, can_hold=True):
    """
    Dựng toàn bộ khung màn chơi dưới dạng danh sách dòng trước khi gửi tới Terminal. Hàm tạo riêng khung Next Block, Hold và bảng thông số,
    ghép chúng thành một cột bên phải, rồi ghép từng dòng của cột này với hàng tương ứng của bàn chơi ở bên trái.
    Những vị trí cột bên phải không có nội dung được đệm bằng khoảng trắng để khung ngoài luôn thẳng hàng và có kích thước thống nhất.
    
    Các tham số total_lines/fall_delay/difficulty/paused/score/level/combo cung cấp dữ liệu cho bảng thông số; next_block và hold_block xác định khối xem trước;
    can_hold điều khiển việc làm mờ khung Hold.
    - outer_inner_w là chiều rộng bên trong khung ngoài; side_box_w là tổng chiều rộng của bảng bên phải tính cả hai cạnh;
      spacer là một dòng trống có đúng chiều rộng đó để tạo khoảng cách giữa các khung.
    - next_box, hold_box và stats_box lần lượt nhận danh sách dòng do các hàm build_preview_box()/build_stats_box() tạo. side_box nối ba khung theo chiều dọc,
      xen giữa hai dòng spacer.
    - lines bắt đầu bằng cạnh trên ngoài. i chạy qua từng hàng của bàn (0 đến H-1): left_part là hàng bàn chơi do render_board_row(i) tạo;
      right_part lấy dòng tương ứng của side_box hoặc dùng khoảng trắng nếu bảng bên phải đã hết dòng.
    
    - content ghép khoảng đệm, bàn chơi và bảng bên phải. pad_ansi() đệm content về đúng outer_inner_w rồi thêm viền ngoài.
      Cuối cùng thêm cạnh dưới và trả danh sách lines cho draw().
    """

    outer_inner_w = UI_WIDTH - 2
    side_box_w = SIDE_PANEL_INNER_W + 2
    spacer = [" " * side_box_w]

    next_box = build_preview_box("NEXT BLOCK", next_block)
    hold_box = build_preview_box("HOLD (C)", hold_block, dimmed=not can_hold)
    stats_box = build_stats_box(
        total_lines, fall_delay, difficulty, paused, score, level, combo
    )
    side_box = next_box + spacer + hold_box + spacer + stats_box

    lines = ["╔" + "═" * outer_inner_w + "╗"]
    for i in range(H):
        left_part = render_board_row(i)
        right_part = side_box[i] if i < len(side_box) else " " * side_box_w
        content = f"  {left_part}  {right_part}  "
        lines.append("║" + pad_ansi(content, outer_inner_w, align="left") + "║")
    lines.append("╚" + "═" * outer_inner_w + "╝")
    return lines

def draw(total_lines=0, fall_delay=1.5, difficulty="NORMAL", paused=False,
         score=0, level=1, combo=0, next_block=None, hold_block=None,
         can_hold=True, overlay=None):
    """
    Hàm điều phối việc vẽ một frame của trò chơi. Nó yêu cầu build_game_frame() dựng giao diện nền, nếu có overlay thì ghép thêm bảng nổi lên trên,
    sau đó chuyển danh sách dòng hoàn chỉnh cho render_frame() để hiển thị đúng vị trí trên Terminal.
    
    Các tham số chuyển nguyên trạng dữ liệu ván chơi sang bước dựng giao diện; overlay là danh sách dòng bảng nổi tùy chọn.
    - frame nhận khung nền từ build_game_frame(), sau khi hàm này tự dựng bàn, Next, Hold và bảng thống kê.
    - Nếu overlay khác None, compose_overlay(frame, overlay) ghép bảng nổi lên trên nền và thay frame bằng kết quả mới.
      render_frame(frame) là bước cuối cùng thực sự ghi frame ra Terminal.
    """

    frame = build_game_frame(
        total_lines=total_lines,
        fall_delay=fall_delay,
        difficulty=difficulty,
        paused=paused,
        score=score,
        level=level,
        combo=combo,
        next_block=next_block,
        hold_block=hold_block,
        can_hold=can_hold,
    )
    if overlay is not None:
        frame = compose_overlay(frame, overlay)
    render_frame(frame)

# CÁC TIỆN ÍCH CĂN CHỈNH CHUỖI
# Mã màu ANSI không chiếm độ rộng hiển thị thực tế. Các hàm dưới đây bỏ qua mã màu khi đếm, căn lề hoặc cắt chuỗi để các đường viền vẫn thẳng hàng trong terminal.
ANSI_RE = re.compile(r"\033\[[0-9;]*m")

def visible_len(text):
    """
    Đếm số ký tự thực sự chiếm cột trên màn hình bằng cách loại bỏ mã màu ANSI trước khi tính độ dài.
    
    text là chuỗi có thể chứa mã màu ANSI. ANSI_RE.sub("", text) loại bỏ các đoạn mã màu dạng ESC[...m trước khi len() đếm ký tự.
    
    - Kết quả là độ dài gần với số cột ký tự dùng để căn giao diện; nếu đếm trực tiếp chuỗi gốc, các ký tự điều khiển màu sẽ bị tính nhầm như nội dung hiển thị.
    """

    return len(ANSI_RE.sub("", text))

def pad_ansi(text, width, align="left"):
    """
    Bổ sung khoảng trắng để chuỗi đạt độ rộng yêu cầu. Chế độ center chia phần dư về hai phía; chế độ mặc định đặt toàn bộ khoảng trắng ở bên phải để căn trái.
    
    text là chuỗi cần căn; width là tổng số cột mong muốn; align chọn cách căn, mặc định là left.
    - pad là số cột còn thiếu sau khi lấy width trừ visible_len(text); max(0, ...) tránh thêm khoảng trắng âm nếu chuỗi đã dài hơn width.
    - Khi align="center", left nhận một nửa phần đệm (làm tròn xuống), phần còn lại đặt bên phải. Với kiểu căn khác, toàn bộ pad được nối sau text để căn trái.
    - visible_len() được dùng thay len() để chuỗi có mã màu ANSI vẫn được căn theo độ rộng thực tế.
    """

    pad = max(0, width - visible_len(text))
    if align == "center":
        left = pad // 2
        return " " * left + text + " " * (pad - left)
    return text + " " * pad

def slice_ansi(text, start, end=None):
    """
    Cắt chuỗi theo cột hiển thị thay vì theo chỉ số ký tự thô. Trong lúc duyệt, hàm nhận diện mã ANSI và giữ chúng như thành phần định dạng,
    nhưng chỉ tăng bộ đếm cột khi gặp ký tự hiển thị. Cách làm này tránh việc cắt giữa một mã màu hoặc làm sai vị trí cắt khi chuỗi có chứa nhiều mã định dạng.
    
    text là chuỗi cần cắt; start là cột hiển thị đầu tiên cần lấy; end là cột kết thúc không bao gồm (None nghĩa là lấy tới hết chuỗi).
    - out gom phần chuỗi sau khi cắt; col đếm cột hiển thị; i là vị trí đang đọc trong chuỗi gốc; n là tổng số ký tự thô của chuỗi.
    - Ở mỗi lượt, ANSI_RE.match(text, i) kiểm tra xem tại i có bắt đầu một mã màu hay không. Nếu có, mã màu được giữ lại khi vị trí hiện tại thuộc vùng đang lấy,
      i nhảy tới cuối mã và col không tăng vì mã màu không chiếm cột.
    - Nếu không phải mã màu, ký tự thường được thêm vào out khi col nằm trong khoảng [start, end); sau đó cả col và i tăng 1.
    - Khi ANSI_ENABLED=True, RESET_COLOR được thêm cuối chuỗi để đoạn bị cắt không làm màu tiếp tục lan sang nội dung kế tiếp. Hàm trả chuỗi đã cắt.
    """

    out = []
    col = 0
    i = 0
    n = len(text)
    while i < n:
        m = ANSI_RE.match(text, i)
        if m:
            if col >= start and (end is None or col < end):
                out.append(m.group(0))
            i = m.end()
            continue
        if col >= start and (end is None or col < end):
            out.append(text[i])
        col += 1
        i += 1
    if ANSI_ENABLED:
        out.append(RESET_COLOR)
    return "".join(out)

def make_panel(title, body_lines, width=UI_WIDTH, body_align="center", height=None):
    """
    Tạo một khung thông báo độc lập từ tiêu đề và danh sách nội dung. Mỗi dòng được căn lề và đặt giữa hai cạnh viền; nếu truyền height,
    hàm thêm các dòng trống phía trên/dưới để panel có chiều cao tối thiểu tương ứng. Kết quả được dùng cho Guide, High Scores, Pause và Game Over,
    sau đó có thể được render trực tiếp hoặc ghép lên trên giao diện game bằng compose_overlay().
    
    title là tiêu đề; body_lines là danh sách dòng nội dung; width là chiều rộng toàn bảng; body_align chọn căn trái/giữa cho phần thân;
    height là chiều cao mong muốn (có thể None).
    - inner = width-2 dành chỗ cho hai cạnh viền. formatted_body gom các dòng nội dung đã căn và bọc bằng ký tự viền dọc.
    
    - Với từng line, nếu visible_len(line)==len(line) thì chuỗi không chứa mã màu ANSI nên có thể cắt trực tiếp bằng inner;
      nếu có ANSI thì giữ nguyên để tránh cắt giữa mã định dạng. pad_ansi() sau đó căn nội dung về đúng độ rộng.
    - Nếu height được truyền, target_body_rows chọn ít nhất height-4 dòng thân (trừ bốn dòng dành cho viền/tiêu đề/phân cách). extra là số dòng trống cần bổ sung;
      top_pad và bottom_pad chia phần trống lên trên/dưới để nội dung được căn giữa theo chiều dọc.
    
    - lines tạo cạnh trên, dòng tiêu đề căn giữa và đường phân cách. Sau đó nối formatted_body, thêm cạnh dưới rồi trả toàn bộ các dòng để render_frame() hiển thị.
    """

    inner = width - 2
    formatted_body = []
    for line in body_lines:
        if visible_len(line) == len(line):
            line = line[:inner]
        aligned = pad_ansi(line, inner, align=body_align)
        formatted_body.append("║" + aligned + "║")

    if height is not None:
        target_body_rows = max(len(formatted_body), height - 4)
        extra = target_body_rows - len(formatted_body)
        top_pad = extra // 2
        bottom_pad = extra - top_pad
        blank_row = "║" + " " * inner + "║"
        formatted_body = [blank_row] * top_pad + formatted_body + [blank_row] * bottom_pad

    lines = [
        "╔" + "═" * inner + "╗",
        "║" + pad_ansi(title, inner, align="center") + "║",
        "╠" + "═" * inner + "╣",
    ]
    lines.extend(formatted_body)
    lines.append("╚" + "═" * inner + "╝")
    return lines

# XÓA HÀNG VÀ CẬP NHẬT BÀN CHƠI
def remove_line():
    """
    Hàm bắt đầu từ hàng thấp nhất trong vùng chơi và kiểm tra các ô bên trong tường. Nếu một hàng không còn ô trống, hàng đó được tính là đã xóa;
    các hàng phía trên lần lượt được sao chép xuống một vị trí và hàng trên cùng của vùng chơi được làm trống.
    Con trỏ kiểm tra không giảm sau thao tác dồn để kiểm tra lại hàng vừa chuyển xuống; nếu hàng hiện tại không đầy thì mới chuyển lên hàng trên. Cuối cùng,
    hàm trả tổng số hàng đã xóa để hệ thống điểm xử lý.
    
    Hàm thao tác trực tiếp trên board và trả về số hàng vừa xóa; không nhận tham số vì ma trận bàn là biến toàn cục.
    - lines_cleared đếm số hàng đầy đã loại bỏ. current_row bắt đầu ở H-2, tức hàng chơi thấp nhất ngay trên tường đáy.
    - playable_cells là phần từ cột 1 đến W-2, bỏ hai cột tường. Nếu không có dấu cách trong đoạn này, toàn bộ hàng đã kín: tăng lines_cleared.
    - target_row chạy từ current_row lên hàng 2; above_row=target_row-1. Mỗi lần lặp sao chép vùng chơi của hàng phía trên xuống hàng hiện tại,
      nhờ đó mọi hàng phía trên được dồn xuống một vị trí.
    - Sau khi dồn, hàng 1 được làm trống. current_row không giảm trong nhánh xóa vì hàng mới dồn xuống vị trí đó cần được kiểm tra lại (có thể tiếp tục đầy).
      Nếu hàng chưa đầy, current_row giảm để chuyển lên kiểm tra hàng phía trên.
    - Khi đã kiểm tra đến hàng 1, hàm trả lines_cleared cho GameStats.record_lock().
    """

    lines_cleared = 0
    current_row = H - 2
    while current_row >= 1:
        playable_cells = board[current_row][1:W - 1]
        if " " not in playable_cells:
            lines_cleared += 1
            for target_row in range(current_row, 1, -1):
                above_row = target_row - 1
                board[target_row][1:W - 1] = board[above_row][1:W - 1]
            board[1][1:W - 1] = [" "] * (W - 2)

        else:
            current_row -= 1
    return lines_cleared

# ĐỌC VÀ XỬ LÝ BÀN PHÍM
def read_key():
    """
    msvcrt trả về byte từ bàn phím. Phím mũi tên là phím mở rộng gồm một byte mở đầu và một byte mã phím,
    nên hàm phải đọc thêm byte thứ hai rồi ánh xạ sang tên up/down/left/right. Các phím Enter và Esc được đổi thành tên dễ dùng;
    những phím thông thường được giải mã UTF-8 và chuyển về chữ thường. Nếu byte không giải mã được,
    trả về 'unknown' để vòng điều khiển bỏ qua thay vì làm chương trình lỗi.
    
    Hàm không nhận tham số và đọc dữ liệu từ msvcrt.getch(). key là byte đầu tiên nhận được từ bàn phím.
    - Với phím mũi tên, key thường là byte mở đầu b"\\x00" hoặc b"\\xe0"; khi gặp trường hợp này, hàm đọc thêm byte second.
      Dict ánh xạ mã H/P/K/M thành up/down/left/right; mã không nhận diện trả unknown.
    - Enter (b"\\r") được chuẩn hóa thành enter, Esc (b"\\x1b") thành esc.
    - Các phím thông thường được decode("utf-8") rồi lower() để thống nhất chữ hoa/chữ thường. Nếu chuỗi byte không giải mã được,
      UnicodeDecodeError được bắt và hàm trả unknown thay vì làm vòng lặp điều khiển dừng đột ngột.
    """

    key = msvcrt.getch()

    if key in (b"\x00", b"\xe0"):
        second = msvcrt.getch()
        return {b"H": "up", b"P": "down", b"K": "left", b"M": "right"}.get(second, "unknown")
    if key == b"\r":
        return "enter"
    if key == b"\x1b":
        return "esc"
    try:
        return key.decode("utf-8").lower()
    except UnicodeDecodeError:
        return "unknown"

def wait_key_with_resize(redraw_callback):
    """
    Hàm chờ thao tác cho các màn hình không chạy gameplay. Trong vòng lặp, nó kiểm tra phím trước; khi có phím thì chuẩn hóa và trả về ngay. Nếu chưa có phím,
    hàm so sánh kích thước Terminal hiện tại với kích thước lần kiểm tra trước; khi khác nhau, gọi redraw_callback để dựng lại màn hình theo cỡ mới.
    Khoảng nghỉ ngắn giúp vòng chờ không chiếm toàn bộ CPU khi người dùng chưa thao tác.
    
    redraw_callback là hàm gọi lại để vẽ màn hình hiện tại; nó thường là lambda hoặc hàm lồng bên ngoài đã biết cần vẽ panel nào.
    - last_size lưu kích thước Terminal lúc bắt đầu chờ. Trong while True, msvcrt.kbhit() kiểm tra bộ đệm bàn phím; nếu có phím,
      read_key() chuẩn hóa rồi trả ngay cho nơi gọi, kết thúc vòng chờ.
    - Nếu chưa có phím, current_size lấy kích thước mới. Khi khác last_size,
      hàm cập nhật last_size và gọi redraw_callback() một lần để dựng lại giao diện theo kích thước mới.
    - time.sleep(0.03) nghỉ 30 ms giữa các lần kiểm tra để vòng chờ không chạy sát liên tục và chiếm CPU quá mức.
    """

    last_size = get_terminal_size()
    while True:
        if msvcrt.kbhit():
            return read_key()
        current_size = get_terminal_size()
        if current_size != last_size:
            last_size = current_size
            redraw_callback()
        time.sleep(0.03)

def build_menu_frame(menu_options, selected_index, difficulty_name, theme_name):
    """
    Dựng hình ảnh Menu chính. Phần đầu tạo chữ TETRIS cách điệu từ các mẫu ký tự và tô màu theo chủ đề; phần giữa duyệt danh sách mục,
    đặt dấu chọn và đóng khung mục hiện tại; riêng DIFFICULTY và THEME hiển thị thêm giá trị đang chọn. Phần cuối in hướng dẫn bàn phím.
    Các dòng trống được chia đều phía trên/dưới danh sách để tổng chiều cao khớp UI_HEIGHT.
    
    menu_options là danh sách tên mục; selected_index là vị trí đang được chọn; difficulty_name và theme_name là giá trị hiện tại để hiển thị cạnh hai mục cấu hình.
    - inner là chiều rộng trong của khung. blank_row, top, bottom và inner_top là các dòng khung dùng lại nhiều lần.
    
    - letters lưu các mẫu ký tự 5 hàng tạo chữ tiêu đề. r chạy qua 5 hàng của chữ; key là mã loại khối dùng tra màu trong BLOCK_COLORS; rows là mẫu của chữ đó;
      parts gom các chữ cùng một hàng rồi join bằng hai khoảng trắng.
    - header ghép cạnh trên, dòng trống, năm dòng chữ tiêu đề đã căn giữa và đường phân cách.
    - box_width là chiều rộng hộp đánh dấu mục. option_rows chứa các dòng lựa chọn: idx là chỉ số mục; option là tên mục; marker là dấu > nếu idx trùng selected_index;
      label bổ sung giá trị độ khó/chủ đề cho đúng hai mục cấu hình; content là nội dung cuối cùng của mục.
    - Mục đang chọn được tạo thành ba dòng viền trên/nội dung/viền dưới; mục khác chỉ tạo một dòng chữ. Sau mỗi mục (trừ mục cuối) thêm blank_row để tạo khoảng cách.
    - footer chứa hướng dẫn phím. remaining tính số dòng còn thiếu để đạt UI_HEIGHT sau khi trừ header, option_rows và footer;
      top_pad/bottom_pad chia số dòng đó hai phía. Hàm nối các phần và trả về frame menu.
    """

    inner = UI_WIDTH - 2
    blank_row = "║" + " " * inner + "║"
    top = "╔" + "═" * inner + "╗"
    bottom = "╚" + "═" * inner + "╝"
    inner_top = "╠" + "═" * inner + "╣"

    letters = [
        ("Z", ["█████", "  █  ", "  █  ", "  █  ", "  █  "]),
        ("L", ["█████", "█    ", "████ ", "█    ", "█████"]),
        ("O", ["█████", "  █  ", "  █  ", "  █  ", "  █  "]),
        ("S", ["████ ", "█   █", "████ ", "█  █ ", "█   █"]),
        ("I", ["███",   " █ ",   " █ ",   " █ ",   "███"  ]),
        ("T", [" ████", "█    ", " ███ ", "    █", "████ "]),
    ]
    title_art = []
    for r in range(5):
        parts = []
        for key, rows in letters:
            color = BLOCK_COLORS.get(key, "") if ANSI_ENABLED else ""
            parts.append(f"{color}{rows[r]}{RESET_COLOR}" if color else rows[r])
        title_art.append("  ".join(parts))

    header = [top, blank_row]
    header.extend("║" + pad_ansi(line, inner, align="center") + "║" for line in title_art)
    header.extend([blank_row, inner_top])

    box_width = inner - 6
    option_rows = []
    for idx, option in enumerate(menu_options):
        marker = ">" if idx == selected_index else " "
        if option == "DIFFICULTY":
            label = f"DIFFICULTY: {difficulty_name}"
        elif option == "THEME":
            label = f"THEME: {theme_name}"
        else:
            label = option
        content = f" {marker} {label}"
        if idx == selected_index:
            option_rows.append("║" + "   ┌" + "─" * (box_width - 2) + "┐   " + "║")
            option_rows.append("║" + "   │" + content.ljust(box_width - 2) + "│   " + "║")
            option_rows.append("║" + "   └" + "─" * (box_width - 2) + "┘   " + "║")
        else:
            option_rows.append("║" + ("    " + content).ljust(inner) + "║")
        if idx < len(menu_options) - 1:
            option_rows.append(blank_row)

    footer = [
        "║" + "W/S hoặc ↑/↓: Chọn mục  |  Enter: Xác nhận".center(inner) + "║",
        "║" + "A/D hoặc ←/→: Đổi độ khó / Theme".center(inner) + "║",
        bottom,
    ]

    remaining = UI_HEIGHT - len(header) - len(option_rows) - len(footer)
    top_pad = max(0, remaining // 2)
    bottom_pad = max(0, remaining - top_pad)

    return header + [blank_row] * top_pad + option_rows + [blank_row] * bottom_pad + footer

def show_menu():
    """
    Quản lý tương tác của Menu chính. Mỗi vòng lặp cập nhật tên độ khó/chủ đề, vẽ menu rồi chờ một phím. W/S hoặc phím lên/xuống đổi mục đang chọn;
    A/D hoặc trái/phải thay đổi độ khó hay chủ đề khi đang đứng tại đúng mục. Enter thực hiện mục được chọn: PLAY trả cấu hình về main(),
    HIGH SCORES và GUIDE dựng panel riêng rồi chờ phím để quay lại, còn EXIT trả None để main() kết thúc vòng lặp chương trình.
    
    Hàm chạy vòng lặp menu và chỉ kết thúc khi người chơi chọn PLAY hoặc EXIT.
    - difficulty_index là chỉ số trong DIFFICULTIES, khởi đầu bằng 1 (NORMAL). selected_index là vị trí mục đang chọn trong menu_options.
      menu_options quy định thứ tự PLAY,
    DIFFICULTY, THEME, HIGH SCORES, GUIDE, EXIT.
    - Mỗi vòng while lấy difficulty_name và _fall_delay từ cấu hình được chọn; _fall_delay chưa dùng để vẽ menu nhưng giữ lại phần thời gian rơi tương ứng.
      theme_name lấy tên chủ đề đang kích hoạt.
    - redraw_menu() dựng build_menu_frame() từ các trạng thái hiện tại rồi gọi render_frame(). key nhận phím từ wait_key_with_resize(); nếu cửa sổ đổi kích thước,
      callback này được gọi lại.
    - up/w và down/s thay đổi selected_index theo phép chia dư để đi qua đầu/cuối danh sách. left/a và right/d chỉ đổi độ khó khi đang chọn mục 1,
      hoặc đổi theme khi đang chọn mục 2.
    - Khi Enter được nhấn: PLAY trả về tuple độ khó (tên, thời gian rơi); DIFFICULTY tăng chỉ số; THEME chuyển sang chủ đề kế tiếp. Với HIGH SCORES,
      scores nhận dữ liệu lưu; score_lines tạo từng dòng; rank là thứ tự xếp hạng và item là bản ghi điểm dùng tạo nội dung;
      panel được dựng rồi hiển thị cho tới khi có phím.
    - Với GUIDE, guide_lines được tạo từ GUIDE_ITEMS (bỏ lời nhắc kết thúc cũ, thay bằng lời nhắc quay lại menu),
      sau đó make_panel() và wait_key_with_resize() xử lý phần hiển thị. Nếu mục còn lại là EXIT, hàm trả None để main() dừng vòng lặp.
    """

    difficulty_index = 1
    selected_index = 0
    menu_options = ["PLAY", "DIFFICULTY", "THEME", "HIGH SCORES", "GUIDE", "EXIT"]

    while True:
        difficulty_name, _fall_delay = DIFFICULTIES[difficulty_index]
        theme_name = THEMES[CURRENT_THEME_INDEX][0]

        def redraw_menu():
            """
            Hàm lồng bên trong show_menu() nên dùng được các biến difficulty_name, theme_name, menu_options và selected_index từ phạm vi hàm bên ngoài.
            - build_menu_frame() nhận bốn giá trị này để dựng lại menu theo đúng mục đang chọn, độ khó và chủ đề hiện tại.
              render_frame() sau đó đưa danh sách dòng ra Terminal.
            - Hàm không nhận tham số và không trả dữ liệu; nó chỉ làm mới màn hình.
              wait_key_with_resize() giữ tham chiếu tới hàm này để gọi lại khi cửa sổ Terminal đổi kích thước.
            """

            render_frame(
                build_menu_frame(menu_options, selected_index, difficulty_name, theme_name)
            )

        redraw_menu()
        key = wait_key_with_resize(redraw_menu)

        if key in ("up", "w"):
            selected_index = (selected_index - 1) % len(menu_options)
        elif key in ("down", "s"):
            selected_index = (selected_index + 1) % len(menu_options)
        elif key in ("left", "a") and selected_index == 1:
            difficulty_index = (difficulty_index - 1) % len(DIFFICULTIES)
        elif key in ("right", "d") and selected_index == 1:
            difficulty_index = (difficulty_index + 1) % len(DIFFICULTIES)
        elif key in ("left", "a") and selected_index == 2:
            apply_theme(CURRENT_THEME_INDEX - 1)
        elif key in ("right", "d") and selected_index == 2:
            apply_theme(CURRENT_THEME_INDEX + 1)
        elif key == "enter":
            if selected_index == 0:
                return DIFFICULTIES[difficulty_index]
            elif selected_index == 1:
                difficulty_index = (difficulty_index + 1) % len(DIFFICULTIES)
            elif selected_index == 2:
                apply_theme(CURRENT_THEME_INDEX + 1)
            elif selected_index == 3:
                scores = load_high_scores()
                score_lines = ["", " TOP 10 ĐIỂM CAO NHẤT"]
                if not scores:
                    score_lines.append("Chưa có điểm được lưu.")
                else:
                    for rank, item in enumerate(scores, 1):
                        score_lines.append(
                            f"{rank:>2}. {item.get('score', 0):>8} điểm | "
                            f"{item.get('difficulty', '?')} | "
                            f"{item.get('lines', 0)} hàng | Lv.{item.get('level', 1)}"
                        )
                score_lines.extend(["", "Nhấn phím bất kỳ để quay lại Menu."])
                panel = make_panel(
                    "HIGH SCORES", score_lines, width=UI_WIDTH,
                    body_align="left", height=UI_HEIGHT,
                )
                render_frame(panel)
                wait_key_with_resize(lambda: render_frame(panel))
            elif selected_index == 4:
                guide_lines = ["  " + item if item else "" for item in GUIDE_ITEMS[:-1]] + [
                    "",
                    "  Nhấn phím bất kỳ để quay lại Menu.",
                ]
                panel = make_panel(
                    "GAME GUIDE",
                    guide_lines,
                    width=UI_WIDTH,
                    body_align="left",
                    height=UI_HEIGHT,
                )
                render_frame(panel)
                wait_key_with_resize(lambda: render_frame(panel))
            else:
                return None

def is_key_held(vk):
    """
    Kiểm tra một phím có đang được giữ xuống hay không thông qua mã virtual-key của Windows. Nếu không chạy trên Windows,
    hàm trả False vì API GetAsyncKeyState không khả dụng. Trên Windows, bit trạng thái cao nhất cho biết phím đang được giữ;
    kết quả này được vòng lặp game dùng để tính DAS/ARR nên tốc độ di chuyển ngang không phụ thuộc thiết lập tự lặp phím của hệ điều hành.
    
    vk là mã Virtual-Key của Windows, ví dụ mã phím mũi tên trái/phải hoặc mã chữ A/D.
    - Nếu os.name không phải "nt", hàm trả False vì GetAsyncKeyState là API Windows và không được gọi ở hệ điều hành khác.
    
    - Trên Windows, GetAsyncKeyState(vk) trả trạng thái phím; phép AND với 0x8000 chỉ giữ bit cao dùng để xác định phím hiện đang được nhấn/giữ.
      bool() chuyển kết quả thành True/False cho phần DAS/ARR.
    """

    if os.name != "nt":
        return False
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)

# VÒNG LẶP CHÍNH CỦA MỘT VÁN TETRIS
def play_game(difficulty, base_fall_delay):
    """
    Hàm này điều hành một ván từ lúc khởi tạo đến khi người chơi thoát hoặc thua. Trước tiên, bàn chơi, khối hiện tại, khối kế tiếp và bộ thống kê được tạo mới.
    Sau đó vòng lặp liên tục xử lý phím, di chuyển ngang theo DAS/ARR, rơi tự động, kiểm tra va chạm và thời gian Lock Delay. Mỗi khi trạng thái thay đổi,
    cờ needs_redraw được bật để cập nhật giao diện ở cuối vòng; vòng lặp dừng khi game over hoặc thoát menu.
    
    THAM SỐ ĐẦU VÀO:
    - difficulty là tên chế độ EASY/NORMAL/HARD để hiển thị và lưu vào bảng điểm. base_fall_delay là thời gian rơi ban đầu (giây/ô) lấy từ DIFFICULTIES.
    CÁC BIẾN TRẠNG THÁI CHÍNH:
    - current_block là đối tượng khối đang được điều khiển; next_block là khối sẽ xuất hiện sau khi khối hiện tại được khóa.
      hold_block_cls lưu lớp khối đang nằm trong ô Hold (lưu lớp, không lưu đối tượng đang di chuyển). can_hold cho biết lượt hiện tại đã dùng quyền Hold chưa.
    - fall_delay là khoảng thời gian thực tế giữa hai lần rơi tự động; bắt đầu bằng base_fall_delay và giảm sau khi xóa hàng, nhưng không nhỏ hơn MIN_FALL_DELAY.
      stats là đối tượng GameStats lưu score/total_lines/level/combo.
    - last_fall_time là mốc time.monotonic() của lần xử lý rơi gần nhất; last_term_size lưu kích thước Terminal lần trước để nhận biết cửa sổ thay đổi.
    - horizontal_dir biểu diễn hướng giữ phím (-1 trái, 1 phải, 0 không có hướng duy nhất); horizontal_started là thời điểm hướng hiện tại bắt đầu được giữ;
      horizontal_last_repeat là mốc thời gian cho lần lặp ngang kế tiếp.
    - lock_started là thời điểm khối bắt đầu chạm đất (None khi đang còn rơi được); lock_resets đếm số lần người chơi đã làm mới Lock Delay;
      hard_drop_lock đánh dấu Hard-drop để khóa ngay không cần chờ Lock Delay.
    TRÌNH TỰ HOẠT ĐỘNG:
    1. init_board() dọn bàn, spawn_block() tạo current_block và next_block, GameStats() tạo thống kê mới;
       các mốc thời gian và trạng thái điều khiển được đặt về ban đầu.
    2. Các hàm lồng draw_game(), show_game_over() và lock_current_block() dùng chung các biến của play_game(). draw_game() chuyển chỉ số hiện tại cho draw();
       show_game_over() lưu điểm và chờ phím; lock_current_block() cố định khối, xóa hàng, cập nhật điểm/tốc độ, chuyển Next thành Current và kiểm tra Game Over.
    3. Trước khi vào vòng lặp, can_move(0,0) kiểm tra khối đầu có thể sinh tại vị trí (x,y) hay không. Nếu bị chặn, ván kết thúc; nếu hợp lệ,
       bóng chiếu và khối thật được ghi vào board rồi vẽ frame đầu.
    4. Mỗi vòng while đặt needs_redraw=False, kiểm tra kích thước Terminal rồi xóa hình khối/bóng cũ khỏi board. Việc xóa chỉ tác động lên ma trận hiển thị;
       tọa độ và hình dạng trong current_block vẫn được giữ.
    5. Đọc trạng thái trái/phải thành left_held và right_held. held_dir xác định hướng duy nhất đang giữ; now_input là thời điểm hiện tại. Khi held_dir đổi,
       khối đi ngay một ô hợp lệ và bộ đếm DAS được khởi tạo. Khi giữ đủ DAS, repeats tính số bước ARR đã đến hạn; mỗi bước gọi can_move() rồi mới tăng current_block.x.
    
    6. was_grounded ghi nhận khối có đang chạm đất trước một bước ngang hay không. Nếu khối đang chạm đất,
       thao tác ngang hợp lệ có thể đặt lock_started về now_input và tăng lock_resets, nhưng chỉ khi chưa vượt MAX_LOCK_RESETS.
    7. Trong khi msvcrt.kbhit() còn phím chờ, key nhận kết quả read_key(). Soft-drop tăng current_block.y một hàng và đặt lại last_fall_time. Với xoay,
       old_shape/old_x/old_y lưu trạng thái trước xoay để xác định có thay đổi thật hay không; thao tác thành công lúc chạm đất có thể làm mới Lock Delay.
    8. Hard-drop dùng drop_cells đếm số hàng khối đã rơi trong vòng lặp can_move(0,1); điểm nhận được là 2*drop_cells và hard_drop_lock=True yêu cầu khóa ngay.
       Với Hold, hold_block_cls nhận lớp khối đang dùng hoặc đổi chỗ với lớp cũ; can_hold=False khóa thao tác cho tới lần khối kế tiếp được khóa.
    9. Khi Pause, pause_start ghi thời điểm bắt đầu; pause_options chứa RESUME/GUIDE/EXIT; pause_selected là chỉ số mục; pause_action là kết quả đã chọn.
       panel_w/inner_w/opt_box_w điều khiển kích thước menu; pause_body gom các dòng; pause_key nhận thao tác. Nếu mở GUIDE,
       guide_lines/guide_panel tạo bảng hướng dẫn rồi quay lại Pause Menu.
    
    10. Khi thoát Pause, pause_duration tính tổng thời gian đã dừng.
        Khoảng này được cộng vào last_fall_time và lock_started để thời gian tạm dừng không làm khối rơi/khóa nhanh hơn.
        horizontal_dir được xóa và các mốc lặp ngang được đặt lại.
    11. now lấy thời điểm hiện tại để kiểm tra trọng lực. Nếu now-last_fall_time >= fall_delay, khối được thử rơi một hàng;
        grounded xác định khối có bị chặn ngay phía dưới. Khi grounded lần đầu, lock_started được ghi; khi rời đất, lock_started bị xóa.
    12. Nếu hard_drop_lock=True hoặc thời gian từ lock_started đạt LOCK_DELAY trong lúc grounded, lock_current_block() được gọi. Nếu hàm trả False, ván dừng; nếu True,
        last_fall_time đặt lại cho khối mới.
    13. Cuối vòng lặp, ghost_to_board() ghi bóng chiếu, to_board() ghi khối thật đè lên; nếu needs_redraw=True thì draw_game() cập nhật hình ảnh.
        sleep(0.01) tạo nhịp nghỉ ngắn để vòng lặp không chạy liên tục quá mức.
    """

    init_board()
    current_block = spawn_block()
    next_block = spawn_block()
    hold_block_cls = None
    can_hold = True
    fall_delay = base_fall_delay
    stats = GameStats()
    last_fall_time = time.monotonic()
    last_term_size = get_terminal_size()

    horizontal_dir = 0
    horizontal_started = 0.0
    horizontal_last_repeat = 0.0
    lock_started = None
    lock_resets = 0
    hard_drop_lock = False

    def draw_game(paused=False, overlay=None):
        """
        Hàm tiện ích nội bộ để vẽ trạng thái mới nhất của ván hiện tại. Nó gom các chỉ số từ stats,
        trạng thái khối Next/Hold và thông tin tạm dừng rồi chuyển cho draw() để dựng và hiển thị frame.
        
        paused cho biết bảng thông số có cần hiện trạng thái tạm dừng; overlay là danh sách dòng bảng nổi cần phủ lên màn chơi hoặc None nếu không có.
        - Hàm dùng các biến bên ngoài của play_game(): stats cung cấp total_lines/score/level/combo; fall_delay và difficulty cho tốc độ/độ khó; next_block,
          hold_block_cls và can_hold quyết định hai khung xem trước.
        - Các giá trị được truyền bằng tên tham số tới draw(), tránh phải đọc trực tiếp trạng thái game trong bộ dựng giao diện. Hàm không tính điểm hay thay đổi khối,
          chỉ hiển thị trạng thái đã có.
        """

        draw(
            stats.total_lines,
            fall_delay,
            difficulty,
            paused=paused,
            score=stats.score,
            level=stats.level,
            combo=stats.combo,
            next_block=next_block,
            hold_block=hold_block_cls,
            can_hold=can_hold,
            overlay=overlay,
        )

    def show_game_over():
        """
        Được gọi khi khối mới không thể xuất hiện ở vị trí khởi tạo. Hàm lưu thành tích của ván, tạo panel Game Over có điểm và tiến trình cuối cùng,
        phủ panel lên màn chơi rồi chờ người chơi nhấn phím trước khi luồng điều khiển quay về Menu chính.
        
        Hàm không nhận tham số vì lấy kết quả cuối ván trực tiếp từ stats và difficulty trong phạm vi play_game().
        
        - save_high_score() nhận score, difficulty, total_lines và level để ghi thành tích.
        - panel là danh sách dòng do make_panel() tạo, gồm điểm cuối, tổng hàng, Level và hướng dẫn quay về menu.
          draw_game(overlay=panel) giữ màn chơi làm nền và phủ thông báo lên trên.
        
        - wait_key_with_resize() chờ một phím bất kỳ; callback vẽ lại cùng panel nếu Terminal đổi kích thước. Sau khi hàm kết thúc,
          luồng gọi tiếp tục ở nơi đã gọi show_game_over().
        """

        save_high_score(stats.score, difficulty, stats.total_lines, stats.level)
        panel = make_panel(
            "GAME OVER",
            [
                "",
                f"Điểm cuối cùng: {stats.score}",
                f"Hàng đã xóa: {stats.total_lines} | Level: {stats.level}",
                "",
                "Nhấn phím bất kỳ để về menu.",
            ],
            width=46,
        )
        draw_game(overlay=panel)
        wait_key_with_resize(lambda: draw_game(overlay=panel))

    def lock_current_block():
        """
        Cố định khối hiện tại sau hard-drop hoặc khi Lock Delay đã hết. Hàm ghi khối vào board,
        gọi remove_line() để xóa các hàng đầy rồi chuyển số hàng đó cho GameStats cập nhật điểm, Combo, tổng hàng và Level. Nếu có xóa hàng,
        fall_delay được nhân với hệ số giảm theo số hàng vừa xóa nhưng vẫn bị chặn bởi MIN_FALL_DELAY. Sau đó khối Next trở thành khối hiện tại,
        một khối mới được sinh cho vùng xem trước và quyền Hold được mở lại. Các bộ đếm Lock Delay được đặt lại. Cuối cùng,
        hàm kiểm tra khối mới có thể xuất hiện ở vị trí đầu hay không: nếu bị chặn thì hiển thị Game Over và trả False; nếu hợp lệ thì trả True để ván tiếp tục.
        
        Hàm lồng bên trong play_game() nên cần nonlocal cho các biến sẽ thay thế giá trị ở phạm vi hàm ngoài: current_block, next_block, fall_delay, lock_started,
        lock_resets, hard_drop_lock và can_hold.
        - current_block.to_board() ghi khối đang rơi vào board như các ô đã cố định. cleared nhận số hàng remove_line() vừa xóa;
          stats.record_lock(cleared) cập nhật điểm, Combo, tổng hàng và Level.
        - Nếu cleared>0, fall_delay được nhân với 0.9797 mũ cleared; max() bảo đảm tốc độ không vượt giới hạn MIN_FALL_DELAY.
        - current_block được thay bằng next_block; next_block nhận một khối mới từ spawn_block(). can_hold=True mở lại Hold cho khối mới.
        - lock_started=None, lock_resets=0 và hard_drop_lock=False xóa trạng thái khóa của khối cũ. Sau đó can_move(0,0) kiểm tra khối mới ở vị trí sinh:
          nếu không hợp lệ, show_game_over() được gọi và trả False; nếu hợp lệ, trả True để vòng lặp tiếp tục.
        """

        nonlocal current_block, next_block, fall_delay, lock_started, lock_resets, hard_drop_lock, can_hold
        current_block.to_board()
        cleared = remove_line()
        stats.record_lock(cleared)
        if cleared > 0:
            fall_delay = max(MIN_FALL_DELAY, fall_delay * (0.9797 ** cleared))
        current_block = next_block
        next_block = spawn_block()
        can_hold = True
        lock_started = None
        lock_resets = 0
        hard_drop_lock = False
        if not current_block.can_move(0, 0):
            show_game_over()
            return False
        return True

    """ Kiểm tra ngay vị trí sinh khối đầu tiên. Nếu vị trí này đã bị chiếm, ván kết thúc trước khi vòng lặp bắt đầu; ngược lại,
     vẽ bóng chiếu và khối thật rồi mới hiển thị frame đầu tiên."""
    if not current_block.can_move(0, 0):
        show_game_over()
        return

    current_block.ghost_to_board()
    current_block.to_board()
    draw_game()

    while True:
        """ Mỗi lượt của vòng lặp tương ứng một lần cập nhật trạng thái game. needs_redraw theo dõi xem có thay đổi nào cần vẽ lại hay không;
         kích thước Terminal cũng được kiểm tra liên tục để giao diện có thể tự cập nhật nếu người chơi kéo thay đổi kích thước cửa sổ."""
        needs_redraw = False
        current_term_size = get_terminal_size()
        if current_term_size != last_term_size:
            last_term_size = current_term_size
            needs_redraw = True

        """ Trước khi xử lý di chuyển, xóa hình khối và bóng chiếu đang được ghi tạm trên board. Đối tượng current_block vẫn giữ tọa độ và hình dạng riêng;
         việc dọn ma trận giúp kiểm tra vị trí mới không nhầm chính các ô cũ của khối thành vật cản. Cuối vòng lặp, chúng sẽ được vẽ lại."""
        current_block.del_from_board()
        current_block.del_ghost_from_board()

        """ Phần di chuyển ngang không dùng sự kiện lặp phím thông thường mà tự đo thời gian giữ phím. Nếu người chơi chỉ giữ một hướng,
         khối đi ngay một ô khi hướng vừa thay đổi, bắt đầu chờ DAS, rồi sau đó lặp các bước theo ARR. Nếu thả phím hoặc đồng thời giữ cả hai hướng,
         held_dir bằng 0 nên trạng thái lặp được dừng. Mỗi bước đều kiểm tra va chạm trước khi cập nhật tọa độ."""
        left_held = is_key_held(0x25) or is_key_held(ord("A"))
        right_held = is_key_held(0x27) or is_key_held(ord("D"))
        held_dir = -1 if left_held and not right_held else (1 if right_held and not left_held else 0)
        now_input = time.monotonic()
        if held_dir != horizontal_dir:
            horizontal_dir = held_dir
            horizontal_started = now_input
            horizontal_last_repeat = now_input + DAS
            if horizontal_dir and current_block.can_move(horizontal_dir, 0):
                was_grounded = not current_block.can_move(0, 1)
                current_block.x += horizontal_dir
                needs_redraw = True
                if was_grounded and lock_started is not None and lock_resets < MAX_LOCK_RESETS:
                    lock_started = now_input
                    lock_resets += 1
        elif horizontal_dir and now_input - horizontal_started >= DAS:
            if now_input - horizontal_last_repeat >= ARR:
                repeats = max(1, int((now_input - horizontal_last_repeat) / ARR))
                for _ in range(repeats):
                    if current_block.can_move(horizontal_dir, 0):
                        was_grounded = not current_block.can_move(0, 1)
                        current_block.x += horizontal_dir
                        needs_redraw = True
                        if was_grounded and lock_started is not None and lock_resets < MAX_LOCK_RESETS:
                            lock_started = now_input
                            lock_resets += 1
                    horizontal_last_repeat += ARR

        """ Sau khi xử lý trạng thái giữ trái/phải, đọc hết các phím sự kiện đang chờ trong bộ đệm. Các phím trái/phải được bỏ qua vì đã xử lý bằng DAS/ARR.
         Những nhánh tiếp theo lần lượt xử lý soft-drop, xoay thuận/ngược, hard-drop, Hold và Pause;
         mỗi thao tác cập nhật trạng thái khối hoặc đồng hồ liên quan rồi bật needs_redraw khi giao diện cần được làm mới."""
        while msvcrt.kbhit():
            key = read_key()
            if key in ("a", "left", "d", "right"):
                continue
            # Soft-drop đẩy khối xuống một hàng nếu ô phía dưới còn trống.
            # Đồng hồ rơi tự động được đặt lại để khối không tiếp tục rơi thêm ngay lập tức sau thao tác của người chơi.
            elif key in ("s", "x", "down") and current_block.can_move(0, 1):
                current_block.y += 1
                last_fall_time = time.monotonic()
                needs_redraw = True
            # Xoay thuận chiều kim đồng hồ. Lưu hình dạng và tọa độ trước khi xoay để xác định thao tác có thực sự thành công hay không;
            # nếu khối đang chạm đất và xoay đổi được vị trí/hình dạng, bộ đếm Lock Delay được đặt lại, nhưng không vượt quá MAX_LOCK_RESETS.
            elif key in ("w", "up"):
                old_shape, old_x, old_y = current_block.shape, current_block.x, current_block.y
                current_block.rotate()
                needs_redraw = True
                if (current_block.shape != old_shape or current_block.x != old_x or current_block.y != old_y) and lock_started is not None and lock_resets < MAX_LOCK_RESETS:
                    lock_started = time.monotonic()
                    lock_resets += 1
            # Xoay ngược chiều kim đồng hồ, áp dụng cùng nguyên tắc kiểm tra thành công và giới hạn số lần đặt lại Lock Delay như thao tác xoay thuận.
            elif key == "z":
                old_shape, old_x, old_y = current_block.shape, current_block.x, current_block.y
                current_block.rotate_counterclockwise()
                needs_redraw = True
                if (current_block.shape != old_shape or current_block.x != old_x or current_block.y != old_y) and lock_started is not None and lock_resets < MAX_LOCK_RESETS:
                    lock_started = time.monotonic()
                    lock_resets += 1
            # Hard-drop đưa khối xuống thấp nhất có thể trong một thao tác. Vòng while thử đi xuống từng hàng cho đến khi va chạm;
            # số ô đã rơi được dùng để cộng 2 điểm mỗi ô. Cờ hard_drop_lock yêu cầu khóa khối ngay trong phần xử lý thời gian ở cuối vòng lặp, bỏ qua Lock Delay.
            elif key == " ":

                drop_cells = 0
                while current_block.can_move(0, 1):
                    current_block.y += 1
                    drop_cells += 1
                stats.add_drop_points(2 * drop_cells)
                hard_drop_lock = True
                needs_redraw = True
            # Hold chỉ được sử dụng một lần giữa hai lần khóa khối. Nếu ô Hold đang trống, lưu loại khối hiện tại rồi đưa khối Next lên bàn và sinh Next mới;
            # nếu Hold đã có khối, hoán đổi hai loại khối và tạo khối được lấy ra ở vị trí xuất phát. Sau thao tác, khóa Hold đến khi khối hiện tại được khóa,
            # đặt lại các mốc thời gian và kiểm tra vị trí sinh khối có bị chặn không.
            elif key == "c" and can_hold and not hard_drop_lock:
                if hold_block_cls is None:
                    hold_block_cls = type(current_block)
                    current_block = next_block
                    next_block = spawn_block()
                else:
                    hold_block_cls, swapped_cls = type(current_block), hold_block_cls
                    current_block = swapped_cls(x=5, y=1)
                can_hold = False
                lock_started = None
                lock_resets = 0
                last_fall_time = time.monotonic()
                needs_redraw = True
                if not current_block.can_move(0, 0):
                    show_game_over()
                    return
            # Khi người chơi tạm dừng, vẽ khối và bóng chiếu ở trạng thái hiện tại rồi mở Pause Menu. Vòng lặp Pause chạy độc lập, cho phép chọn RESUME, GUIDE hoặc EXIT;
            # gameplay không cập nhật trong thời gian này. Sau khi tiếp tục, thời gian tạm dừng được bù vào các đồng hồ game.
            elif key in ("p", "esc"):
                current_block.ghost_to_board()
                current_block.to_board()
                pause_start = time.monotonic()
                pause_options = ["RESUME", "GUIDE", "EXIT"]
                pause_selected = 0
                pause_action = None

                # Lặp cho đến khi người chơi chọn Resume/Exit hoặc nhấn phím tạm dừng lần nữa. Mỗi lượt dựng danh sách dòng có đánh dấu mục đang chọn,
                # hiển thị panel và chờ phím. GUIDE mở một panel hướng dẫn tạm thời; sau khi người chơi quay lại, vòng Pause tiếp tục ở mục GUIDE.
                while pause_action is None:
                    panel_w = 46
                    inner_w = panel_w - 2
                    opt_box_w = inner_w - 6
                    pause_body = [""]
                    for idx, option in enumerate(pause_options):
                        if idx == pause_selected:
                            pause_body.extend([
                                "   ┌" + "─" * (opt_box_w - 2) + "┐",
                                "   │" + f" > {option}".ljust(opt_box_w - 2) + "│",
                                "   └" + "─" * (opt_box_w - 2) + "┘",
                            ])
                        else:
                            pause_body.append(f"      {option}")
                    pause_body.append("")
                    pause_body.append("W/S hoặc ↑/↓: Chọn | Enter: Xác nhận".center(inner_w))
                    pause_panel = make_panel("PAUSED", pause_body, width=panel_w, body_align="left")

                    def redraw_pause():
                        """
                        Hàm lồng trong nhánh Pause của play_game(). pause_panel là bảng Pause đã dựng ở lượt lặp hiện tại;
                        redraw_pause() truyền bảng đó vào draw_game() cùng paused=True.
                        - draw_game() dựng lại nền game với nhãn tạm dừng rồi phủ pause_panel lên giữa. Hàm không thay đổi pause_selected hay pause_action;
                          nó chỉ được dùng làm callback để hiển thị lại cùng trạng thái khi Terminal đổi kích thước.
                        """

                        draw_game(paused=True, overlay=pause_panel)

                    redraw_pause()
                    pause_key = wait_key_with_resize(redraw_pause)
                    if pause_key in ("up", "w"):
                        pause_selected = (pause_selected - 1) % len(pause_options)
                    elif pause_key in ("down", "s"):
                        pause_selected = (pause_selected + 1) % len(pause_options)
                    elif pause_key in ("p", "esc"):
                        pause_action = "RESUME"
                    elif pause_key == "enter":
                        pause_action = pause_options[pause_selected]

                    if pause_action == "GUIDE":
                        guide_lines = ["  " + item if item else "" for item in GUIDE_ITEMS[:-1]] + [
                            "",
                            "  Nhấn phím bất kỳ để quay lại Pause Menu.",
                        ]
                        guide_panel = make_panel("GAME GUIDE", guide_lines, width=62, body_align="left")
                        draw_game(paused=True, overlay=guide_panel)
                        wait_key_with_resize(lambda: draw_game(paused=True, overlay=guide_panel))
                        pause_action = None
                        pause_selected = 1

                """ EXIT kết thúc ngay ván hiện tại và trả quyền điều khiển về main(). Nếu tiếp tục,
                 tính tổng thời gian đã tạm dừng rồi cộng bù vào mốc rơi và mốc Lock Delay (nếu đang chạy), nhờ đó thời gian trong Pause không bị tính là thời gian chơi.
                 Trạng thái phím giữ ngang cũng được xóa để khi quay lại không phát sinh bước DAS/ARR ngoài ý muốn."""
                if pause_action == "EXIT":
                    return
                pause_duration = time.monotonic() - pause_start
                last_fall_time += pause_duration
                if lock_started is not None:
                    lock_started += pause_duration
                horizontal_dir = 0
                horizontal_started = horizontal_last_repeat = time.monotonic()
                current_block.del_from_board()
                current_block.del_ghost_from_board()
                needs_redraw = True

        # Từ thời điểm hiện tại, xử lý trọng lực và điều kiện khóa khối. Dùng đồng hồ monotonic để đo thời gian trôi qua ổn định,
        # không phụ thuộc việc đồng hồ hệ thống bị thay đổi.
        now = time.monotonic()

        # Nếu đã đủ fall_delay kể từ lần rơi trước, thử đưa khối xuống một hàng. Khi còn khoảng trống, khối đi xuống và bộ đếm chạm đất được xóa; nếu phía dưới bị chặn,
        # khởi động Lock Delay lần đầu.
        if now - last_fall_time >= fall_delay:
            last_fall_time = now
            needs_redraw = True
            if current_block.can_move(0, 1):
                current_block.y += 1
                lock_started = None
            elif lock_started is None:
                lock_started = now

        grounded = not current_block.can_move(0, 1)
        if not grounded:
            lock_started = None
        elif lock_started is None:
            lock_started = now

        """ Hard-drop đặt cờ để khóa ngay; các trường hợp rơi thông thường chỉ khóa khi khối đang chạm nền và thời gian kể từ lock_started đạt LOCK_DELAY.
         lock_current_block() sẽ cố định khối, xóa hàng, cập nhật điểm/tốc độ và đưa khối tiếp theo vào chơi. Nếu hàm báo không thể tiếp tục, vòng chơi kết thúc;
         nếu không, đồng hồ rơi được đặt lại cho khối mới."""
        if hard_drop_lock or (grounded and lock_started is not None and now - lock_started >= LOCK_DELAY):
            if not lock_current_block():
                return
            last_fall_time = time.monotonic()
            needs_redraw = True

        # Hoàn tất frame: vẽ bóng chiếu trước rồi ghi khối thật lên trên để khối thật luôn nổi bật.
        # Chỉ gọi draw_game() khi có thay đổi trạng thái hoặc kích thước Terminal, tránh vẽ lại không cần thiết.
        current_block.ghost_to_board()
        current_block.to_board()
        if needs_redraw:
            draw_game()
        time.sleep(0.01)

# ĐIỂM BẮT ĐẦU CHƯƠNG TRÌNH
def main():
    """
    main() thiết lập bộ sinh ngẫu nhiên và mã hóa đầu ra, kiểm tra khả năng hiển thị ANSI rồi chuyển Terminal sang chế độ riêng cho game. Vòng lặp chính liên tục mở Menu;
    khi người chơi chọn PLAY, cấu hình độ khó được chuyển sang play_game(). Khi ván kết thúc, chương trình quay lại Menu;
    khi chọn EXIT thì show_menu() trả None và vòng lặp dừng. Khối finally luôn khôi phục Terminal kể cả khi Ctrl+C.
    
    Hàm không nhận tham số và là điểm điều phối toàn chương trình.
    - random.seed() khởi tạo bộ sinh số ngẫu nhiên để thứ tự 7-Bag được xáo trộn. Khối if reconfigure kiểm tra lại khả năng đặt UTF-8 trước khi in giao diện.
    - enable_windows_ansi() xác định cách hiển thị; enter_screen_mode() chuyển Terminal vào chế độ dành riêng cho trò chơi.
    
    - Trong try, selected nhận kết quả show_menu(). Nếu selected=None (người chơi chọn EXIT), break kết thúc vòng menu. Nếu không,
      selected được tách thành difficulty_name và base_fall_delay rồi truyền vào play_game(). Khi một ván kết thúc, vòng lặp quay lại Menu.
    - KeyboardInterrupt được bắt để Ctrl+C không in traceback ra giữa giao diện. finally luôn gọi exit_screen_mode(),
      bảo đảm con trỏ và màn hình Terminal được khôi phục cả khi thoát bình thường lẫn khi bị ngắt.
    """

    random.seed()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    enable_windows_ansi()
    enter_screen_mode()

    try:
        while True:
            selected = show_menu()
            if selected is None:
                break
            difficulty_name, base_fall_delay = selected
            play_game(difficulty_name, base_fall_delay)
    except KeyboardInterrupt:
        pass
    finally:
        exit_screen_mode()

# Điều kiện này phân biệt việc chạy trực tiếp tệp với việc import tệp từ một chương trình khác. Chỉ khi đây là chương trình được khởi chạy trực tiếp,
# main() mới được gọi để bắt đầu toàn bộ game; nếu tệp được import, các lớp và hàm chỉ được nạp mà không tự mở Menu.
if __name__ == "__main__":
    main()
