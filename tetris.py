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
    """Các lớp cấu trúc dưới đây mô tả đúng bố cục dữ liệu mà Windows API yêu cầu. _COORD biểu diễn một tọa độ theo cột X và hàng Y; kiểu SHORT tương ứng số nguyên ngắn của Win32.
    Các trường X và Y lưu tọa độ cột/hàng dạng SHORT, được truyền cho các hàm Win32.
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
    """Cấu trúc này gom thông tin về bộ đệm Console: kích thước vùng đệm, vị trí con trỏ, thuộc tính hiển thị, vùng cửa sổ đang nhìn thấy và kích thước tối đa của cửa sổ. Cấu trúc
    lưu các trường dữ liệu phục vụ Các trường dwSize, dwCursorPosition, wAttributes, srWindow và dwMaximumWindowSize lưu trạng thái bộ đệm và vùng cửa sổ Console.
    """
    _fields_ = [
        ("dwSize", _COORD),
        ("dwCursorPosition", _COORD),
        ("wAttributes", wintypes.WORD),
        ("srWindow", _SMALL_RECT),
        ("dwMaximumWindowSize", _COORD),
    ]

def enable_windows_ansi():
    """dụng dữ liệu cấu hình/toàn cục và trả kết quả hoặc cập nhật trạng thái. sử dụng os.name và ctypes để kiểm tra/cấu hình Terminal, cập nhật ANSI_ENABLED và trả về trạng thái bật
    ANSI.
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
    """Bắt đầu chế độ hiển thị dành riêng cho trò chơi. Nếu ANSI khả dụng, lệnh điều khiển sẽ chuyển sang Alternate Screen Buffer, tắt tự xuống dòng, ẩn con trỏ, xóa vùng hiển thị và
    sử dụng ANSI_ENABLED để chọn lệnh ANSI hoặc phương án Win32, thay đổi chế độ hiển thị Terminal.
    """

    if ANSI_ENABLED:

        sys.stdout.write("\033[?1049h\033[?7l\033[?25l\033[2J\033[1;1H")
        sys.stdout.flush()
    else:
        os.system("cls" if os.name == "nt" else "clear")

def exit_screen_mode():
    """Kết thúc chế độ hiển thị riêng. Khi đang dùng ANSI, hàm bật lại tự xuống dòng, hiện con trỏ và rời Alternate Screen Buffer để trả Terminal về màn hình ban đầu của người dùng.
    sử dụng ANSI_ENABLED để khôi phục hiển thị/con trỏ và thoát màn hình riêng của game.
    """

    if ANSI_ENABLED:
        sys.stdout.write("\033[?7h\033[?25h\033[?1049l")
        sys.stdout.flush()

def get_terminal_size():
    """Đọc số cột và số hàng hiện có của cửa sổ Terminal. Nếu không lấy được kích thước thực tế, dùng kích thước dự phòng 80 x 28 để các bước dựng giao diện vẫn có giá trị tham trả
    về tuple (columns, lines) từ shutil.get_terminal_size(), hoặc (80, 28) nếu truy vấn thất bại.
    """

    size = shutil.get_terminal_size(fallback=(80, 28))
    return size.columns, size.lines

def _render_frame_win32(lines, term_cols, term_rows):
    """Đây là bộ vẽ dự phòng khi không thể dùng ANSI. Hàm trước hết loại mã màu khỏi từng dòng vì WriteConsoleW ghi văn bản trực tiếp, không xử lý chuỗi mã màu như Terminal ANSI. đầu
    ra hoặc trạng thái cập nhật theo chức năng hàm. loại mã ANSI rồi ghi nội dung qua Win32 Console.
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
    """Bộ vẽ chính nhận danh sách dòng đã được dựng sẵn. Hàm đo kích thước Terminal và khung giao diện; nếu cửa sổ quá nhỏ, nó chèn cảnh báo vào dòng cuối có thể hiển thị. sử dụng
    get_terminal_size() để kiểm tra kích thước và hiển thị khung qua ANSI hoặc Win32.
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
    """Ghép panel_lines (danh sách dòng bảng nổi) lên base_lines (giao diện nền), căn panel vào giữa theo chiều rộng/chiều cao và trả merged (danh sách dòng sau khi phủ overlay).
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
    """GameStats lưu score (điểm), total_lines (tổng hàng xóa), level và combo; các phương thức cập nhật thống kê khi khối rơi hoặc được khóa. Đầu vào/đầu ra được mô tả ở từng phương
    thức.
    """

    def __init__(self):
        """Khởi tạo bộ thống kê mới cho một ván. Tất cả thuộc tính bắt đầu từ trạng thái chưa ghi nhận thành tích: - score là tổng điểm hiện tại, gồm điểm Hard-drop và điểm xóa
        hàng/Combo. Đầu vào không có tham số trực tiếp; hàm sử dụng dữ liệu cấu hình/toàn cục và trả kết quả hoặc cập nhật trạng thái. Đầu vào: self; khởi tạo score, total_lines,
        level và combo về giá trị ban đầu.
        """

        self.score = 0
        self.total_lines = 0
        self.level = 1
        self.combo = 0
        self._clear_streak = 0

    def add_drop_points(self, points):
        """Cộng điểm hard-drop vào tổng điểm hiện tại. Số điểm được tính ở play_game() dựa trên số ô khối đã rơi, sau đó truyền vào đây để cập nhật thống nhất một biến điểm. Đầu vào:
        points; đầu ra hoặc trạng thái cập nhật theo chức năng hàm. Đầu vào: self và points; cộng points vào score, cập nhật điểm của đối tượng thống kê.
        """

        self.score += points

    def record_lock(self, cleared):
        """Cập nhật thống kê sau khi một khối đã được cố định và remove_line() trả về số hàng vừa xóa. Nếu không xóa hàng, chuỗi Combo bị ngắt và hàm kết thúc với điểm lượt bằng 0. Đầu
        vào: cleared; đầu ra hoặc trạng thái cập nhật theo chức năng hàm. Đầu vào: self và cleared (số hàng vừa xóa); cập nhật total_lines, level, combo và điểm thưởng, trả earned
        hoặc 0.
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
    """Đọc dữ liệu trong HIGH_SCORE_FILE khi người chơi mở bảng điểm. Nếu tệp tồn tại và chứa JSON hợp lệ, hàm trả về danh sách kết quả; nếu tệp chưa được tạo, không truy cập được
    cục và trả kết quả hoặc cập nhật trạng thái. đọc HIGH_SCORE_FILE, xử lý JSON và trả về scores dạng list nếu hợp lệ, hoặc [] khi tệp/dữ liệu không đọc được.
    """

    try:
        with open(HIGH_SCORE_FILE, "r", encoding="utf-8") as file:
            scores = json.load(file)
        return scores if isinstance(scores, list) else []
    except (OSError, json.JSONDecodeError):
        return []

def save_high_score(score, difficulty, total_lines, level):
    """Lưu thành tích sau khi ván kết thúc. Hàm đọc danh sách cũ, thêm một bản ghi gồm điểm, độ khó, số hàng đã xóa và Level; sau đó sắp xếp các bản ghi theo điểm giảm dần và cắt ghi
    bản ghi vào HIGH_SCORE_FILE, sắp xếp và giới hạn theo MAX_HIGH_SCORES, không trả dữ liệu.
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
    """Mỗi hình khối được lưu bằng ma trận ký tự, trong đó dấu cách là vị trí không có ô và chữ cái đại diện cho các ô thuộc khối. Các lớp khối kế thừa Block để dùng chung thuật toán
    hình/toàn cục và trả kết quả hoặc cập nhật trạng thái. đọc rows của lớp khối và trả ma trận list-of-lists mới để tránh dùng chung trực tiếp ma trận gốc.
    """

    return [list(row) for row in rows]

class Block:
    """Block quản lý x, y (tọa độ), shape (ma trận hình khối) và board (ma trận bàn chơi); các phương thức kiểm tra va chạm, xoay, di chuyển, ghi/xóa khối và tính ghost.
    """

    def __init__(self, x=5, y=1, shape=None):
        """Tham số x và y là tọa độ góc trên bên trái của khung ma trận khối trong board; x tăng theo chiều phải, y tăng theo chiều xuống. shape là ma trận mô tả hình dạng khối. Đầu vào:
        x, y, shape; đầu ra hoặc trạng thái cập nhật theo chức năng hàm. Đầu vào: self, x, y và shape; thiết lập vị trí cùng ma trận shape của khối.
        """

        self.x, self.y, self.shape = x, y, shape or []
        self._ghost_cells = []

    def can_move(self, dx, dy, target_shape=None):
        """Kiểm tra một vị trí dự kiến có hợp lệ hay không. dx và dy là độ dịch chuyển cần thử; target_shape cho phép kiểm tra hình dạng mới trước khi thực hiện xoay. Đầu vào: dx, dy,
        target_shape; đầu ra hoặc trạng thái cập nhật theo chức năng hàm. Đầu vào: self, dx, dy và target_shape tùy chọn; kiểm tra vùng di chuyển dự kiến dựa trên board và trả
        True/False.
        """

        shape = target_shape or self.shape
        return all(
            1 <= self.x + j + dx < W - 1
            and 1 <= self.y + i + dy < H - 1
            and board[self.y + i + dy][self.x + j + dx] == " "
            for i, row in enumerate(shape) for j, cell in enumerate(row) if cell != " "
        )

    def _put(self, value):
        """Ghi một giá trị vào các ô đang được ma trận khối chiếm trên board. Hàm duyệt qua hình dạng hiện tại và bỏ qua các vị trí là dấu cách; value thường là dấu cách khi xóa khối Đầu
        vào: self và value; ghi ký tự value cho các ô khối vào board theo x, y và shape.
        """

        for i, row in enumerate(self.shape):
            for j, cell in enumerate(row):
                if cell != " ":
                    board[self.y + i][self.x + j] = value

    def to_board(self):
        """Đồng bộ vị trí hiện tại của khối vào ma trận bàn chơi bằng cách ghi ký tự loại khối vào đúng các ô tương ứng. Hàm được gọi sau khi đã tính xong vị trí mới để bộ vẽ đọc được
        trạng thái hiện tại từ board. Đầu vào không có tham số trực tiếp; hàm sử dụng dữ liệu cấu hình/toàn cục và trả kết quả hoặc cập nhật trạng thái. Đầu vào: self; ghi khối hiện
        tại lên board bằng ký hiệu khối.
        """

        for i, row in enumerate(self.shape):
            for j, cell in enumerate(row):
                if cell != " ":
                    board[self.y + i][self.x + j] = cell

    def del_from_board(self):
        """Xóa phần khối đang hiển thị khỏi board trước khi tính toán frame tiếp theo. Khối vẫn còn được lưu trong thuộc tính x, y và shape nên thao tác này chỉ xóa hình ảnh tạm trên ma
        trận, không làm mất trạng thái của đối tượng khối. Đầu vào không có tham số trực tiếp; hàm sử dụng dữ liệu cấu hình/toàn cục và trả kết quả hoặc cập nhật trạng thái. Đầu vào:
        self; xóa các ô của khối khỏi board để chuẩn bị di chuyển/xoay.
        """

        self._put(" ")

    def rotate(self, clockwise=True):
        """Tạo ma trận xoay 90 độ theo chiều kim đồng hồ hoặc ngược chiều kim đồng hồ. Sau khi tạo hình dạng mới, hàm thử đặt khối ở vị trí hiện tại rồi dịch nhẹ sang trái/phải (wall Đầu
        vào: self và clockwise; xoay shape theo chiều chỉ định, kiểm tra vị trí hợp lệ rồi cập nhật khối.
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
        """Hàm giao diện cho thao tác xoay ngược chiều kim đồng hồ; thuật toán thực tế vẫn dùng rotate() nhưng truyền False để chọn công thức xoay tương ứng. Không tự tính ma trận xoay.
        Đầu vào không có tham số trực tiếp; hàm sử dụng dữ liệu cấu hình/toàn cục và trả kết quả hoặc cập nhật trạng thái. Đầu vào: self; gọi thao tác xoay ngược chiều và cập nhật
        shape/vị trí khi hợp lệ.
        """

        self.rotate(False)

    def get_ghost_y(self):
        """Tính vị trí thấp nhất mà khối có thể rơi tới nếu rơi thẳng xuống, không thay đổi tọa độ thật. Bắt đầu từ vị trí hiện tại và tăng thử độ dịch chuyển dy từng hàng; khi
        can_move() không còn cho phép đi xuống, trả về hàng y cuối cùng hợp lệ. Đầu vào không có tham số trực tiếp; hàm sử dụng dữ liệu cấu hình/toàn cục và trả kết quả hoặc cập nhật
        trạng thái. Đầu vào: self; dò vị trí rơi thấp nhất không va chạm và trả tọa độ y dự kiến của ghost.
        """

        dy = 0
        while self.can_move(0, dy + 1):
          dy += 1
        return self.y + dy

    def ghost_to_board(self, ghost_char="."):
        """Vẽ bóng chiếu tại vị trí thấp nhất vừa tính được. Trước hết xóa bóng cũ, sau đó xác định hàng đích của bóng; nếu khối không thể rơi thêm thì không cần vẽ bóng riêng. Đầu vào:
        ghost_char; đầu ra hoặc trạng thái cập nhật theo chức năng hàm. Đầu vào: self và ghost_char; vẽ bóng khối lên board ở vị trí rơi dự kiến bằng ký hiệu ghost_char.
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
        """Xóa các ô bóng chiếu đã ghi ở lần vẽ trước. Hàm chỉ duyệt những tọa độ được lưu trong _ghost_cells và chỉ xóa khi ô đó vẫn mang ký hiệu bóng, tránh vô tình xóa ô của khối đã
        Đầu vào: self và ghost_char; xóa các ô bóng khỏi board theo ký hiệu ghost_char.
        """

        for gy, gx in getattr(self, "_ghost_cells", []):
            if board[gy][gx] == ghost_char:
                board[gy][gx] = " "
        self._ghost_cells = []

""" Mỗi lớp con cung cấp ma trận khởi tạo riêng nhưng kế thừa các thao tác chung từ Block.
 BlockO giữ nguyên hình vuông khi xoay nên phương thức rotate() không thực hiện thay đổi. BlockI chuyển giữa ma trận dọc và ngang,
 đồng thời thử nhiều độ dịch ngang để tránh vướng biên. Các khối T, S, Z, J và L dùng trực tiếp thuật toán xoay chung của lớp cha."""
class BlockO(Block):
    def __init__(self, x=5, y=1):
        """x và y là tọa độ sinh khối; super().__init__() chuyển hai tọa độ cùng ma trận vuông 2x2 nằm giữa khung 4x4 cho Block. Các khoảng trắng xung quanh giúp các loại khối có kích
        Đầu vào: self, x, y; khởi tạo vị trí và shape cố định của khối O.
        """

        super().__init__(x, y, matrix("    ", " OO ", " OO ", "    "))

    def rotate(self, clockwise=True):
        """Khối O có hình vuông 2x2 nên xoay 90 độ không làm thay đổi hình dạng hoặc vị trí các ô. pass có chủ đích để thao tác xoay không làm thay đổi khối. Đầu vào: clockwise; đầu ra
        hoặc trạng thái cập nhật theo chức năng hàm. Đầu vào: self và clockwise; giữ nguyên hình dạng khối O vì xoay không làm thay đổi ma trận hiển thị.
        """

        pass

    rotate_counterclockwise = rotate

class BlockI(Block):
    def __init__(self, x=5, y=1):
        """x và y là tọa độ góc trên trái khi sinh khối. super() khởi tạo ma trận dọc 4x4; self.is_vertical=True ghi nhớ hướng hiện tại để rotate() biết lần tới phải chuyển sang ma trận
        Đầu vào: self, x, y; khởi tạo vị trí và shape của khối I.
        """

        super().__init__(x, y, matrix(" I  ", " I  ", " I  ", " I  "))
        self.is_vertical = True

    def rotate(self, clockwise=True):
        """clockwise không được dùng để phân biệt chiều vì khối I chỉ chuyển qua lại giữa hai hướng trong cách triển khai này. Vòng for thử các độ lệch dx 0, -1, 1, -2, 2 để có thể xoay
        Đầu vào: self và clockwise; xoay shape khối I, kiểm tra điều kiện hợp lệ và cập nhật vị trí khi cần.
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
        """x/y là tọa độ sinh khối; super() nhận ma trận 3x3 tạo hình chữ T. Các phương thức di chuyển, va chạm và xoay được kế thừa từ Block. Đầu vào: x, y; đầu ra hoặc trạng thái cập
        nhật theo chức năng hàm. Đầu vào: self, x, y; khởi tạo vị trí và shape của khối T.
        """

        super().__init__(x, y, matrix(" T ", "TTT", "   "))

class BlockS(Block):
    def __init__(self, x=5, y=1):
        """x/y là tọa độ sinh khối; ma trận 3x3 đặt hai ô ở hàng đầu lệch phải và hai ô ở hàng kế lệch trái để tạo hình chữ S. Các thao tác chung được kế thừa từ Block. Đầu vào: x, y;
        đầu ra hoặc trạng thái cập nhật theo chức năng hàm. Đầu vào: self, x, y; khởi tạo vị trí và shape của khối S.
        """

        super().__init__(x, y, matrix(" SS", "SS ", "   "))

class BlockZ(Block):
    def __init__(self, x=5, y=1):
        """x/y là tọa độ sinh khối; ma trận 3x3 đặt hai ô ở hàng đầu lệch trái và hai ô ở hàng kế lệch phải để tạo hình chữ Z. Các thao tác chung được kế thừa từ Block. Đầu vào: x, y;
        đầu ra hoặc trạng thái cập nhật theo chức năng hàm. Đầu vào: self, x, y; khởi tạo vị trí và shape của khối Z.
        """

        super().__init__(x, y, matrix("ZZ ", " ZZ", "   "))

class BlockJ(Block):
    def __init__(self, x=5, y=1):
        """x/y là tọa độ sinh khối; ma trận 3x3 có một ô ở góc trên trái và ba ô ở hàng dưới để tạo hình chữ J. Các thao tác chung được kế thừa từ Block. Đầu vào: x, y; đầu ra hoặc trạng
        thái cập nhật theo chức năng hàm. Đầu vào: self, x, y; khởi tạo vị trí và shape của khối J.
        """

        super().__init__(x, y, matrix("J  ", "JJJ", "   "))

class BlockL(Block):
    def __init__(self, x=5, y=1):
        """x/y là tọa độ sinh khối; ma trận 3x3 có một ô ở góc trên phải và ba ô ở hàng dưới để tạo hình chữ L. Các thao tác chung được kế thừa từ Block. Đầu vào: x, y; đầu ra hoặc trạng
        thái cập nhật theo chức năng hàm. Đầu vào: self, x, y; khởi tạo vị trí và shape của khối L.
        """

        super().__init__(x, y, matrix("  L", "LLL", "   "))

""" Bộ 7-Bag lưu các lớp khối chưa được lấy ra trong túi hiện tại. Khi túi rỗng, spawn_block() đưa đủ bảy lớp vào danh sách, xáo trộn thứ tự rồi lấy từng lớp ra bằng pop().
 Chỉ sau khi cả bảy loại đã được dùng hết, túi mới được tạo lại; do đó mỗi nhóm bảy khối luôn có đủ bảy loại khác nhau."""
_block_bag = []

def spawn_block():
    """Dùng _block_bag (list chứa các lớp khối) để rút khối theo thứ tự đã xáo; khi túi rỗng, tạo đủ bảy loại I/O/T/S/Z/J/L rồi shuffle. Trả về đối tượng khối mới tại tọa độ khởi
    tạo.
    """

    global _block_bag
    if not _block_bag:
        _block_bag = [BlockI, BlockO, BlockT, BlockS, BlockZ, BlockJ, BlockL]
        random.shuffle(_block_bag)
    chosen_class = _block_bag.pop()
    return chosen_class(x=5, y=1)

def init_board():
    """Đặt lại dữ liệu bàn chơi khi bắt đầu ván mới. Hàm xóa túi khối còn dang dở, sau đó duyệt từng tọa độ của ma trận: vị trí thuộc hàng/cột biên được gán '#', các ô ở vùng chơi
    tạo/cập nhật board (ma trận H × W) với viền # và vùng chơi trống, đồng thời reset _block_bag.
    """

    _block_bag.clear()
    for i in range(H):
        board[i] = ["#" if i in (0, H - 1) or j in (0, W - 1) else " " for j in range(W)]

""" GIAO DIỆN VÀ CHỦ ĐỀ
 Các cấu hình giao diện tách khỏi logic khối: mỗi chủ đề xác định ký hiệu dùng để vẽ khối thật, ký hiệu bóng chiếu và mã màu ANSI cho từng loại khối.
 Mỗi ô dùng hai ký tự ngang để hình khối nhìn cân đối hơn trên Terminal vốn có ký tự thường cao hơn chiều rộng."""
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
    """Áp dụng một chủ đề theo chỉ số. Phép chia lấy dư giúp chỉ số luôn quay vòng trong danh sách, kể cả khi người chơi chuyển qua chủ đề trước mục đầu tiên hoặc sau mục cuối cùng.
    cập nhật THEME_INDEX và các màu/chủ đề đang dùng bằng cách chọn phần tử theo modulo.
    """

    global CURRENT_THEME_INDEX, CELL_BLOCK, CELL_GHOST, BLOCK_COLORS
    CURRENT_THEME_INDEX = index % len(THEMES)
    _, cfg = THEMES[CURRENT_THEME_INDEX]
    CELL_BLOCK = cfg["block"]
    CELL_GHOST = cfg["ghost"]
    BLOCK_COLORS = cfg["colors"]

apply_theme(0)

def render_board_row(i):
    """Chuyển hàng thứ i của board thành một dòng văn bản có viền. Hàng đầu/cuối được vẽ thành cạnh trên/dưới của bàn; các hàng ở giữa được duyệt qua vùng chơi và đổi từng giá trị ma
    đọc board, khối hiện tại và ghost để trả về chuỗi hàng có viền, gồm ký hiệu ô trống/ô khối/ghost.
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
    """Tạo bảng thông số từ total_lines, fall_delay, difficulty, paused, score, level và combo; trả list[str] chứa các dòng giao diện thể hiện thống kê và trạng thái.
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
    """Tạo khung xem trước cho NEXT BLOCK hoặc HOLD. Tham số có thể là một đối tượng khối hoặc lớp khối; hàm lấy lớp tương ứng rồi tra hình dạng trong PREVIEW_SHAPES. tra
    PREVIEW_SHAPES và trả về box, list[str] hiển thị hình khối xem trước.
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
    """Dựng toàn bộ khung màn chơi dưới dạng danh sách dòng trước khi gửi tới Terminal. Hàm tạo riêng khung Next Block, Hold và bảng thông số, ghép chúng thành một cột bên phải, rồi
    ghép từng dòng của cột này với hàng tương ứng của bàn chơi ở bên trái. trả về lines, list[str] ghép bàn chơi với các khung Next/Hold và thông số.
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
    """Hàm điều phối việc vẽ một frame của trò chơi. Nó yêu cầu build_game_frame() dựng giao diện nền, nếu có overlay thì ghép thêm bảng nổi lên trên, sau đó chuyển danh sách dòng
    hoàn chỉnh cho render_frame() để hiển thị đúng vị trí trên Terminal. gọi build_game_frame(), compose_overlay() nếu cần rồi render_frame() để vẽ, không trả dữ liệu.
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
    """Đếm số ký tự thực sự chiếm cột trên màn hình bằng cách loại bỏ mã màu ANSI trước khi tính độ dài. text là chuỗi có thể chứa mã màu ANSI. đầu ra hoặc trạng thái cập nhật theo
    chức năng hàm. trả về số cột hiển thị sau khi loại mã ANSI bằng ANSI_RE.
    """

    return len(ANSI_RE.sub("", text))

def pad_ansi(text, width, align="left"):
    """Bổ sung khoảng trắng để chuỗi đạt độ rộng yêu cầu. Chế độ center chia phần dư về hai phía; chế độ mặc định đặt toàn bộ khoảng trắng ở bên phải để căn trái. trả chuỗi đã thêm
    khoảng trắng để đạt width cột hiển thị, căn trái hoặc căn giữa.
    """

    pad = max(0, width - visible_len(text))
    if align == "center":
        left = pad // 2
        return " " * left + text + " " * (pad - left)
    return text + " " * pad

def slice_ansi(text, start, end=None):
    """Cắt chuỗi theo cột hiển thị thay vì theo chỉ số ký tự thô. Trong lúc duyệt, hàm nhận diện mã ANSI và giữ chúng như thành phần định dạng, nhưng chỉ tăng bộ đếm cột khi gặp ký
    trả chuỗi con đã giữ mã ANSI cần thiết, cắt theo cột thay vì index ký tự.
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
    """Tạo một khung thông báo độc lập từ tiêu đề và danh sách nội dung. Mỗi dòng được căn lề và đặt giữa hai cạnh viền; nếu truyền height, hàm thêm các dòng trống phía trên/dưới để
    trả lines (list[str]) chứa panel có tiêu đề, nội dung, viền và căn chỉnh.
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
    """Hàm bắt đầu từ hàng thấp nhất trong vùng chơi và kiểm tra các ô bên trong tường. Nếu một hàng không còn ô trống, hàng đó được tính là đã xóa; các hàng phía trên lần lượt được
    nhật trạng thái. cập nhật board bằng cách loại hàng đầy, dồn hàng phía trên xuống và trả lines_cleared (số hàng đã xóa).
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
    """msvcrt trả về byte từ bàn phím. Phím mũi tên là phím mở rộng gồm một byte mở đầu và một byte mã phím, nên hàm phải đọc thêm byte thứ hai rồi ánh xạ sang tên đọc byte bàn phím
    qua msvcrt, xử lý mã phím mở rộng và trả tên phím như up/down/left/right/enter/esc hoặc ký tự.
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
    """Hàm chờ thao tác cho các màn hình không chạy gameplay. Trong vòng lặp, nó kiểm tra phím trước; khi có phím thì chuẩn hóa và trả về ngay. đầu ra hoặc trạng thái cập nhật theo
    chức năng hàm. chờ phím, gọi callback khi cần và trả kết quả read_key().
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
    """Dựng hình ảnh Menu chính. Phần đầu tạo chữ TETRIS cách điệu từ các mẫu ký tự và tô màu theo chủ đề; phần giữa duyệt danh sách mục, đặt dấu chọn và đóng khung mục hiện tại;
    riêng DIFFICULTY và THEME hiển thị thêm giá trị đang chọn. đầu ra hoặc trạng thái cập nhật theo chức năng hàm. trả header/footer cùng option_rows thành list[str] của Menu.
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
    """và trả kết quả hoặc cập nhật trạng thái. cập nhật lựa chọn menu và chỉ số độ khó/chủ đề, trả DIFFICULTIES[difficulty_index] khi bắt đầu hoặc None khi thoát.
    """

    difficulty_index = 1
    selected_index = 0
    menu_options = ["PLAY", "DIFFICULTY", "THEME", "HIGH SCORES", "GUIDE", "EXIT"]

    while True:
        difficulty_name, _fall_delay = DIFFICULTIES[difficulty_index]
        theme_name = THEMES[CURRENT_THEME_INDEX][0]

        def redraw_menu():
            """
                Hàm lồng bên trong show_menu() nên dùng được các biến difficulty_name, theme_name, menu_options và selected_index từ phạm vi hàm bên ngoài. render_frame() sau đó đưa danh sách
                dòng ra Terminal. Đầu vào không có tham số trực tiếp; hàm sử dụng dữ liệu cấu hình/toàn cục và trả kết quả hoặc cập nhật trạng thái.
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
    """Kiểm tra một phím có đang được giữ xuống hay không thông qua mã virtual-key của Windows. Nếu không chạy trên Windows, hàm trả False vì API GetAsyncKeyState không khả dụng. đầu
    ra hoặc trạng thái cập nhật theo chức năng hàm. trả bool biểu thị phím đang giữ qua GetAsyncKeyState, hoặc False nếu không dùng Windows.
    """

    if os.name != "nt":
        return False
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)

# VÒNG LẶP CHÍNH CỦA MỘT VÁN TETRIS
def play_game(difficulty, base_fall_delay):
    """Điều hành một ván: khởi tạo board, block, next_block, hold_block và GameStats; xử lý vòng gameplay theo difficulty/base_fall_delay, rồi trả True hoặc False tùy kết quả ván.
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
            Hàm tiện ích nội bộ để vẽ trạng thái mới nhất của ván hiện tại. Nó gom các chỉ số từ stats, trạng thái khối Next/Hold và thông tin tạm dừng rồi chuyển cho draw() để dựng và
            hiển thị frame. Đầu vào: paused, overlay; đầu ra hoặc trạng thái cập nhật theo chức năng hàm.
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
            Được gọi khi khối mới không thể xuất hiện ở vị trí khởi tạo. Hàm lưu thành tích của ván, tạo panel Game Over có điểm và tiến trình cuối cùng, phủ panel lên màn chơi rồi chờ
            người chơi nhấn phím trước khi luồng điều khiển quay về Menu chính. Đầu vào không có tham số trực tiếp; hàm sử dụng dữ liệu cấu hình/toàn cục và trả kết quả hoặc cập nhật
            trạng thái.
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
            Cố định khối hiện tại sau hard-drop hoặc khi Lock Delay đã hết. Hàm ghi khối vào board, gọi remove_line() để xóa các hàng đầy rồi chuyển số hàng đó cho GameStats cập nhật
            điểm, Combo, tổng hàng và Level. Đầu vào không có tham số trực tiếp; hàm sử dụng dữ liệu cấu hình/toàn cục và trả kết quả hoặc cập nhật trạng thái.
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
         held_dir bằng 0 nên trạng thái lặp được dừng. Mỗi bước đều kiểm tsra va chạm trước khi cập nhật tọa độ."""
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
                            Hàm lồng trong nhánh Pause của play_game(). pause_panel là bảng Pause đã dựng ở lượt lặp hiện tại; redraw_pause() truyền bảng đó vào draw_game() cùng paused=True. Đầu vào
                            không có tham số trực tiếp; hàm sử dụng dữ liệu cấu hình/toàn cục và trả kết quả hoặc cập nhật trạng thái.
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
    """Khởi tạo random, mã hóa đầu ra, kiểm tra ANSI và chuyển Terminal sang chế độ game; lặp show_menu(), gọi play_game() khi chọn chơi, sau đó khôi phục màn hình khi thoát.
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
