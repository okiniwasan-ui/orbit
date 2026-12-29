"""Give a windowless Windows recorder its own hidden console for graceful stops."""

import ctypes
import subprocess
import sys
import time


def run(command):
    try:
        return supervise(command)
    except OSError as exc:
        if sys.stderr:
            print(exc, file=sys.stderr)
        return 1


def supervise(command):
    # QProcess.terminate posts WM_CLOSE, which --no-window cannot receive.
    # scrcpy handles Ctrl+C by flushing the muxer. Isolate the signal from
    # Orbit, other mirrors and any terminal the user launched Orbit from.
    kernel = ctypes.windll.kernel32
    kernel.GetStdHandle.restype = ctypes.c_void_p
    pipe = ctypes.c_void_p(kernel.GetStdHandle(-10))  # STD_INPUT_HANDLE from QProcess
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
    with subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NEW_CONSOLE,
        startupinfo=startup,
    ) as child:
        try:
            while child.poll() is None:
                # The dashboard closes the pipe on Pause, Stop or exit.
                if not kernel.PeekNamedPipe(pipe, None, 0, None, None, None):
                    kernel.FreeConsole()
                    if not kernel.AttachConsole(child.pid):
                        return 1
                    if not kernel.SetConsoleCtrlHandler(None, True):
                        return 1
                    if not kernel.GenerateConsoleCtrlEvent(0, 0):
                        return 1
                    return child.wait(timeout=2)
                time.sleep(0.05)
            return child.returncode
        except subprocess.TimeoutExpired:
            return 1
        finally:
            if child.poll() is None:
                child.kill()


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))
