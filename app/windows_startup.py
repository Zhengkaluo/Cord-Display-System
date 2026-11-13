import ctypes
import json
import subprocess
import sys
from contextlib import closing, contextmanager
from http.client import HTTPConnection, HTTPException
from threading import Event, Thread


INTERVAL_SECONDS = 5 * 60
INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
PROCESS_TERMINATE = 0x0001
SYNCHRONIZE = 0x00100000
WAIT_OBJECT_0 = 0


def _connection_owner(port: int, client_port: int) -> int:
    command = (
        f"Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort {port} "
        f"-RemoteAddress 127.0.0.1 -RemotePort {client_port} -State Established -ErrorAction Stop "
        "| Select-Object -ExpandProperty OwningProcess"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            check=True, capture_output=True, timeout=8,
        )
        return int(result.stdout.strip())
    except (subprocess.SubprocessError, ValueError) as exc:
        raise RuntimeError(f"Could not identify the process on port {port}.") from exc


def stop_previous_server(port: int) -> None:
    with closing(HTTPConnection("127.0.0.1", port, timeout=3)) as connection:
        try:
            connection.connect()
        except ConnectionRefusedError:
            return

        # Pin the process that owns this connection before reading its health response.
        pid = _connection_owner(port, connection.sock.getsockname()[1])
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.TerminateProcess.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
        kernel.TerminateProcess.restype = ctypes.c_int
        kernel.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
        kernel.WaitForSingleObject.restype = ctypes.c_uint32
        kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
        kernel.CloseHandle.restype = ctypes.c_int
        process = kernel.OpenProcess(PROCESS_TERMINATE | SYNCHRONIZE, False, pid)
        if not process:
            raise ctypes.WinError(ctypes.get_last_error())

        try:
            try:
                connection.request("GET", "/health")
                response = connection.getresponse()
                health = json.loads(response.read(4096)) if response.status == 200 else None
            except (HTTPException, OSError, ValueError):
                health = None
            if not (
                isinstance(health, dict)
                and health.get("ok") is True
                and health.get("service") == "music-player-flowsystem"
            ):
                raise RuntimeError(f"Port {port} is occupied and /health did not identify a CORD service.")

            print(f"Stopping previous CORD service (PID {pid})...")
            # Exit code zero also prevents the old start.bat from invoking its Python fallback.
            terminated = kernel.TerminateProcess(process, 0)
            error = ctypes.get_last_error() if not terminated else 0
            if kernel.WaitForSingleObject(process, 5000) != WAIT_OBJECT_0:
                if error:
                    raise ctypes.WinError(error)
                raise RuntimeError(f"CORD process {pid} did not exit within 5 seconds.")
        finally:
            kernel.CloseHandle(process)


class MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_int32),
        ("dy", ctypes.c_int32),
        ("mouseData", ctypes.c_uint32),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class Input(ctypes.Structure):
    # MOUSEINPUT sets the size and alignment of the Win32 INPUT union.
    _fields_ = [("type", ctypes.c_uint32), ("mouse", MouseInput)]


@contextmanager
def mouse_keep_awake():
    send_input = ctypes.WinDLL("user32").SendInput
    send_input.argtypes = (ctypes.c_uint32, ctypes.POINTER(Input), ctypes.c_int)
    send_input.restype = ctypes.c_uint32
    moves = (Input * 2)(
        Input(INPUT_MOUSE, MouseInput(dx=1, dwFlags=MOUSEEVENTF_MOVE)),
        Input(INPUT_MOUSE, MouseInput(dx=-1, dwFlags=MOUSEEVENTF_MOVE)),
    )
    stop = Event()

    def run() -> None:
        while not stop.wait(INTERVAL_SECONDS):
            if send_input(len(moves), moves, ctypes.sizeof(Input)) != len(moves):
                print("Windows mouse keep-awake: SendInput did not send both movements.", file=sys.stderr)

    worker = Thread(target=run, name="windows-mouse-keep-awake", daemon=True)
    worker.start()
    try:
        print("Windows mouse keep-awake: enabled (every 5 minutes).")
        yield
    finally:
        stop.set()
        worker.join()
