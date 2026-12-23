from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import unittest
import struct

from remote.play import View, KEY, gesture, local


class RemoteTests(unittest.TestCase):
    def test_guard(self):
        for address in ("0.0.0.0", "8.8.8.8", "example.org"):
            with self.assertRaises(ValueError):
                local(address)
        for action in ([-1, 1, 10, 1, 42], [0, 1, 4, 5, 11111], ["1", 1, 2, 3, 4]):
            with self.assertRaises(ValueError):
                gesture(action, (30, 20))
        self.assertEqual(gesture([1, 2, 14, 2, 4], (30, 20)),
                         ["swipe", "1", "2", "14", "2", "50"])

    def test_session(self):
        requests = []
        def emulator(*args):
            requests.append(args)
            if args[1] == "dumpsys":
                return b"mCurrentFocus=Window{u0 com.atari.mobile.rct4m/.rct}"
            if args[1] == "screencap":
                return struct.pack("<III", 8, 4, 1) + bytes(8*4*4)
            return b""

        with ThreadingHTTPServer(("127.0.0.1", 0), View) as server, ThreadPoolExecutor(1) as pool:
            server.run_adb = emulator
            address = "http://127.0.0.1:%d" % server.server_port
            def call(route, data=None, key=KEY):
                r = Request(address+route, data, {"X-Park-Key":key})
                with urlopen(r, timeout=4) as response:
                    return response.read()

            pool.submit(server.serve_forever)
            try:
                with self.assertRaises(HTTPError) as error:
                    call("/frame", key="wrong")
                self.assertEqual(error.exception.code, 403)
                error.exception.close()
                self.assertEqual(requests, [])
                self.assertTrue(call("/frame").startswith(b"\xff\xd8"))
                call("/touch", b"[3,2,3,2,40]")
                self.assertEqual(requests[-1], ("shell","input","tap","3","2"))
                server.run_adb = lambda *args: b"mCurrentFocus=System"
                with self.assertRaises(HTTPError) as error:
                    call("/frame")
                self.assertEqual(error.exception.code, 409)
                error.exception.close()
            finally:
                server.shutdown()


if __name__ == "__main__":
    unittest.main()
