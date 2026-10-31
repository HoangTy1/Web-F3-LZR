"""
Discord 4-char username tool - bản hoàn chỉnh
Mỗi vòng:
  1) Theo dõi: kiểm tra lại toàn bộ tên trong names.txt (tên bạn chọn)
  2) (tùy chọn) Quét thêm một lượng nhỏ tên ngẫu nhiên chưa quét
  3) Nghỉ một lúc rồi lặp lại
Chỉ in ra tên CÒN TRỐNG. Không tự đăng ký tên.

Chống rate limit (tuân thủ giới hạn của Discord, không né tránh):
  - Đọc header X-RateLimit-* và chờ đúng thời gian Discord yêu cầu
  - Xử lý 429 (JSON, Retry-After, hoặc trang HTML của Cloudflare)
  - Tự chậm lại khi bị limit, nhanh dần khi ổn định
  - Bị limit nhiều lần liên tiếp thì tự nghỉ dài (cooldown)
  - Lỗi mạng / lỗi 5xx: thử lại với thời gian chờ tăng dần

Cài đặt:  python -m pip install requests
Chạy:     python discord_username_scanner.py
"""

import os
import random
import string
import sys
import time

import requests

# ====== CẤU HÌNH ======
TOKEN = ""                  # dán token vào đây (hoặc để trống để nhập khi chạy)
CHARSET = string.ascii_lowercase + string.digits
RANDOM_PER_CYCLE = 200      # số tên ngẫu nhiên quét thêm mỗi vòng (0 = chỉ theo dõi names.txt)
RANDOM_STYLE = "mixed"      # "mixed" = tên có cả chữ lẫn số (ít người nhắm tới), "any" = mọi tổ hợp
CYCLE_REST = 45             # nghỉ giữa các vòng (giây)

START_DELAY = 1.5           # độ trễ ban đầu giữa 2 lần check (giây)
MIN_DELAY = 1.0             # nhanh nhất
MAX_DELAY = 10.0            # chậm nhất

STRIKE_LIMIT = 3            # bị 429 từng này lần trong STRIKE_WINDOW giây...
STRIKE_WINDOW = 600
COOLDOWN = 600              # ...thì nghỉ dài từng này giây
MAX_FAILS = 15              # lỗi liên tiếp quá số này thì dừng tool
# ======================

API = "https://discord.com/api/v9"
CHECK_URL = f"{API}/users/@me/pomelo-attempt"
ME_URL = f"{API}/users/@me"
HEADERS_BASE = {
    "Content-Type": "application/json",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
}

FREE, TAKEN, SKIP = "free", "taken", "skip"


class Stop(Exception):
    """Dừng tool với một thông báo rõ ràng."""


def setup_console() -> None:
    """Tránh lỗi font/unicode trên console Windows."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def writable_dir() -> str:
    candidates = [
        os.path.dirname(os.path.abspath(__file__)),
        os.path.join(os.path.expanduser("~"), "discord_scanner"),
        os.path.join(os.path.expanduser("~"), "Documents", "discord_scanner"),
    ]
    for d in candidates:
        try:
            os.makedirs(d, exist_ok=True)
            test = os.path.join(d, ".write_test")
            with open(test, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(test)
            return d
        except OSError:
            continue
    raise Stop("Không tìm được thư mục có quyền ghi file. "
               "Hãy đặt tool vào Desktop hoặc Documents.")


def is_valid(name: str) -> bool:
    return len(name) == 4 and all(c in CHARSET for c in name)


def append_line(path: str, text: str) -> None:
    with open(path, "a", encoding="utf-8") as f:
        f.write(text + "\n")


def read_lines(path: str) -> list:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [line.strip() for line in f]


def ensure_names_file(path: str) -> None:
    if os.path.exists(path):
        return
    sample = set()
    while len(sample) < 40:
        sample.add("".join(
            random.choice(string.ascii_lowercase if i % 2 == 0 else string.digits)
            for i in range(4)
        ))
    with open(path, "w", encoding="utf-8") as f:
        f.write("# Mỗi dòng 1 tên 4 ký tự (a-z, 0-9). Dòng bắt đầu bằng # sẽ bị bỏ qua.\n")
        f.write("# Xóa danh sách mẫu bên dưới và thay bằng tên của riêng bạn.\n")
        f.write("\n".join(sorted(sample)) + "\n")
    print(f"[i] Đã tạo file mẫu: {path}")


def load_watchlist(path: str) -> list:
    ensure_names_file(path)
    names, seen, bad = [], set(), 0
    for line in read_lines(path):
        n = line.lower()
        if not n or n.startswith("#"):
            continue
        if not is_valid(n):
            bad += 1
            continue
        if n not in seen:
            seen.add(n)
            names.append(n)
    if bad:
        print(f"[i] Bỏ qua {bad} dòng không hợp lệ trong names.txt (cần đúng 4 ký tự a-z, 0-9).")
    return names


def get_token() -> str:
    token = TOKEN.strip() or os.getenv("DISCORD_TOKEN", "").strip()
    if not token:
        token = input("Dán token Discord của bạn: ").strip()
    token = token.strip('"').strip("'").strip()
    if not token:
        raise Stop("Chưa nhập token.")
    return token


class Checker:
    """Gửi request kiểm tra tên, tự tuân thủ và thích ứng với rate limit."""

    def __init__(self, session: requests.Session):
        self.session = session
        self.delay = START_DELAY
        self.streak = 0
        self.fails = 0
        self.strikes = []
        self.requests = 0
        self.limited = 0

    # ---- tiện ích ----
    def _sleep(self, seconds: float, why: str = "") -> None:
        if seconds >= 3 and why:
            print(f"\n[~] {why} - chờ {seconds:.0f}s...")
        time.sleep(max(0.0, seconds))

    def _fail(self, why: str) -> None:
        self.fails += 1
        if self.fails >= MAX_FAILS:
            raise Stop(f"Lỗi liên tiếp {self.fails} lần ({why}). Kiểm tra mạng/token rồi chạy lại.")
        wait = min(60.0, 2 ** min(self.fails, 6)) + random.uniform(0, 1.5)
        self._sleep(wait, f"{why} (lần {self.fails})")

    def _cooldown_if_needed(self) -> None:
        now = time.time()
        self.strikes = [t for t in self.strikes if now - t < STRIKE_WINDOW]
        if len(self.strikes) >= STRIKE_LIMIT:
            self._sleep(COOLDOWN, f"Bị rate limit {len(self.strikes)} lần liên tiếp, nghỉ dài cho Discord hạ nhiệt")
            self.strikes.clear()
            self.delay = max(self.delay, 4.0)

    @staticmethod
    def _retry_after(r: requests.Response) -> float:
        try:
            return float(r.json()["retry_after"])
        except Exception:
            pass
        try:
            return float(r.headers.get("Retry-After", ""))
        except (TypeError, ValueError):
            return 30.0

    # ---- xử lý phản hồi ----
    def _on_429(self, r: requests.Response) -> None:
        self.limited += 1
        self.strikes.append(time.time())
        self.streak = 0
        self.delay = min(MAX_DELAY, self.delay * 1.6)
        wait = self._retry_after(r) + random.uniform(0.5, 1.5)
        self._sleep(wait, "Discord báo rate limit")

    def _on_ok(self, r: requests.Response) -> None:
        self.fails = 0
        remaining = r.headers.get("X-RateLimit-Remaining")
        reset_after = r.headers.get("X-RateLimit-Reset-After")
        if remaining == "0" and reset_after:
            try:
                self._sleep(float(reset_after) + 0.3)
            except ValueError:
                pass
        self.streak += 1
        if self.streak >= 25:
            self.delay = max(MIN_DELAY, self.delay * 0.92)
            self.streak = 0

    # ---- hàm chính ----
    def query(self, name: str) -> str:
        """Trả về FREE / TAKEN / SKIP. Tự thử lại cho đến khi có kết quả chắc chắn."""
        while True:
            self._cooldown_if_needed()
            try:
                r = self.session.post(CHECK_URL, json={"username": name}, timeout=15)
            except requests.RequestException as e:
                self._fail(f"Lỗi mạng ({e.__class__.__name__})")
                continue

            self.requests += 1
            code = r.status_code

            if code == 200:
                try:
                    taken = bool(r.json()["taken"])
                except (ValueError, KeyError, TypeError):
                    self._fail("Phản hồi không đọc được")
                    continue
                self._on_ok(r)
                return TAKEN if taken else FREE

            if code == 429:
                self._on_429(r)
                continue

            if code == 401:
                raise Stop("Token sai hoặc đã hết hạn (401).")
            if code == 403:
                raise Stop("Discord từ chối request (403). Tài khoản có thể bị hạn chế "
                           "hoặc bị chặn tạm thời. Hãy nghỉ một lúc rồi thử lại.")
            if code == 400:
                self.fails = 0
                return SKIP
            if code >= 500:
                self._fail(f"Discord lỗi {code}")
                continue

            self._fail(f"Mã phản hồi lạ {code}")

    def pace(self) -> None:
        time.sleep(self.delay * random.uniform(0.9, 1.25))


def verify_token(session: requests.Session) -> None:
    try:
        r = session.get(ME_URL, timeout=15)
    except requests.RequestException as e:
        raise Stop(f"Không kết nối được Discord: {e.__class__.__name__}")
    if r.status_code == 401:
        raise Stop("Token không hợp lệ (401).")
    if r.status_code != 200:
        raise Stop(f"Không xác thực được token (mã {r.status_code}).")
    try:
        name = r.json().get("username", "?")
    except ValueError:
        name = "?"
    print(f"[OK] Đã đăng nhập: {name}")


def alert(name: str, source: str, out_file: str) -> None:
    print(f"\r[+] CÒN TRỐNG: {name}  ({source})" + " " * 40)
    try:
        import winsound
        winsound.Beep(1000, 400)
    except Exception:
        print("\a", end="", flush=True)
    append_line(out_file, name)


def random_batch(count: int, exclude: set) -> list:
    """Chọn ngẫu nhiên tên chưa quét mà không cần dựng cả 1,6 triệu tổ hợp trong bộ nhớ."""
    total = len(CHARSET) ** 4
    batch = set()
    attempts = 0
    while len(batch) < count and len(exclude) + len(batch) < total and attempts < count * 200:
        attempts += 1
        n = "".join(random.choice(CHARSET) for _ in range(4))
        if RANDOM_STYLE == "mixed" and not (any(c.isdigit() for c in n) and any(c.isalpha() for c in n)):
            continue
        if n not in exclude and n not in batch:
            batch.add(n)
    return list(batch)


def run_batch(checker, names, label, reported, out_file, done_file=None) -> int:
    found = 0
    total = len(names)
    for i, name in enumerate(names, 1):
        result = checker.query(name)

        if done_file:
            append_line(done_file, name)

        if result == FREE and name not in reported:
            reported.add(name)
            found += 1
            alert(name, label, out_file)

        status = (f"{label}: {i}/{total} | trống mới: {found} | "
                  f"delay {checker.delay:.1f}s | bị limit: {checker.limited}")
        print(f"\r{status:<95}", end="", flush=True)
        checker.pace()
    print()
    return found


def main() -> None:
    data_dir = writable_dir()
    out_file = os.path.join(data_dir, "available.txt")
    done_file = os.path.join(data_dir, "checked.txt")
    names_file = os.path.join(data_dir, "names.txt")

    token = get_token()
    session = requests.Session()
    session.headers.update(HEADERS_BASE)
    session.headers["Authorization"] = token
    verify_token(session)

    checker = Checker(session)
    reported = set()
    print(f"Dữ liệu lưu tại: {data_dir}")
    print("Chỉ hiện tên CÒN TRỐNG. Nhấn Ctrl+C để dừng.\n")

    cycle = 0
    total_found = 0
    while True:
        cycle += 1
        print(f"===== Vòng {cycle} =====")

        watch = load_watchlist(names_file)
        if watch:
            total_found += run_batch(checker, watch, "Theo dõi", reported, out_file)
        else:
            print("names.txt đang trống - hãy thêm tên cần theo dõi.")

        if RANDOM_PER_CYCLE > 0:
            exclude = {n for n in read_lines(done_file) if n} | set(watch)
            batch = random_batch(RANDOM_PER_CYCLE, exclude)
            if batch:
                total_found += run_batch(checker, batch, "Quét ngẫu nhiên",
                                         reported, out_file, done_file)
            else:
                print("Đã quét hết toàn bộ tổ hợp.")

        if not watch and RANDOM_PER_CYCLE <= 0:
            raise Stop("Không có tên nào để kiểm tra. Thêm tên vào names.txt rồi chạy lại.")

        print(f"Tổng tên trống tìm được: {total_found}. Nghỉ {CYCLE_REST}s trước vòng sau...\n")
        time.sleep(CYCLE_REST)


if __name__ == "__main__":
    setup_console()
    try:
        main()
    except KeyboardInterrupt:
        print("\nĐã dừng. Lần sau chạy lại sẽ tiếp tục.")
    except Stop as e:
        print(f"\n[x] {e}")
    except Exception:
        import traceback
        print("\n[x] Tool gặp lỗi không mong đợi:")
        traceback.print_exc()
    finally:
        try:
            input("\nNhấn Enter để đóng cửa sổ...")
        except (EOFError, KeyboardInterrupt):
            pass