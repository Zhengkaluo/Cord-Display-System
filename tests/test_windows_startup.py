import ctypes
import json
import unittest
from unittest.mock import call, patch

from app.windows_startup import mouse_keep_awake, stop_previous_server


class WindowsMouseKeepAwakeTest(unittest.TestCase):
    @patch("app.windows_startup.ctypes.WinDLL", create=True)
    @patch("app.windows_startup.Event")
    def test_sends_a_round_trip_after_waiting_five_minutes(self, event_factory, win_dll):
        stop = event_factory.return_value
        stop.wait.side_effect = [False, True]
        send_input = win_dll.return_value.SendInput
        send_input.return_value = 2

        with mouse_keep_awake():
            pass

        self.assertEqual(stop.wait.call_args_list, [call(300), call(300)])
        stop.set.assert_called_once_with()
        send_input.assert_called_once()
        count, moves, input_size = send_input.call_args.args
        self.assertEqual(count, 2)
        self.assertEqual(input_size, 40 if ctypes.sizeof(ctypes.c_size_t) == 8 else 28)
        self.assertEqual(
            [(event.type, event.mouse.dx, event.mouse.dy, event.mouse.dwFlags) for event in moves],
            [(0, 1, 0, 1), (0, -1, 0, 1)],
        )


class WindowsServerReplacementTest(unittest.TestCase):
    @patch("app.windows_startup.HTTPConnection")
    def test_port_available(self, http):
        http.return_value.connect.side_effect = ConnectionRefusedError
        stop_previous_server(8765)
        http.assert_called_once_with("127.0.0.1", 8765, timeout=3)
        http.return_value.request.assert_not_called()

    @patch("app.windows_startup.ctypes.WinDLL", create=True)
    @patch("app.windows_startup._connection_owner", return_value=42)
    @patch("app.windows_startup.HTTPConnection")
    def test_only_stops_a_verified_cord_service(self, http, owner, win_dll):
        connection = http.return_value
        connection.sock.getsockname.return_value = ("127.0.0.1", 53000)
        response = connection.getresponse.return_value
        response.status = 200
        kernel = win_dll.return_value
        kernel.OpenProcess.return_value = 123
        kernel.TerminateProcess.return_value = 1
        kernel.WaitForSingleObject.return_value = 0

        response.read.return_value = json.dumps({"ok": True, "service": "unrelated"}).encode()
        with self.assertRaisesRegex(RuntimeError, "did not identify a CORD service"):
            stop_previous_server(8765)
        kernel.TerminateProcess.assert_not_called()
        kernel.CloseHandle.assert_called_once_with(123)

        response.read.return_value = json.dumps({"ok": True, "service": "music-player-flowsystem"}).encode()
        stop_previous_server(8765)
        owner.assert_called_with(8765, 53000)
        connection.request.assert_called_with("GET", "/health")
        kernel.TerminateProcess.assert_called_once_with(123, 0)
        kernel.WaitForSingleObject.assert_called_once_with(123, 5000)
