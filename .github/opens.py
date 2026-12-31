"""Starts mide and waits for it to say that a real browser fetched the page."""
import subprocess
import sys
import threading
import time

p = subprocess.Popen(["mide", "serve", "--port", "8290"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
said: list[str] = []
threading.Thread(target=lambda: [said.append(x) for x in p.stdout], daemon=True).start()
end = time.time() + 90
while time.time() < end and "is open in your browser" not in "".join(said):
    time.sleep(.5)
p.terminate()
print("".join(said))
sys.exit("mide is open in your browser" not in "".join(said))
