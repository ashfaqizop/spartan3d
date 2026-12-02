# ==== Spartan3D · Kaggle live-session cell ===================================
# Paste this whole file into ONE notebook cell and run it.
#   Notebook settings: Accelerator = GPU T4 x2, Internet = On.
# It prints a line like   S3D_CONNECT host=xxxx.trycloudflare.com   -> paste the
# output back to Claude. Re-running the cell is safe at any time: it reuses
# what is already set up and prints a fresh S3D_CONNECT line.
# The cell then stays running (keep-alive): it watches the tunnel, restarts it
# if it dies (and prints a NEW S3D_CONNECT line), and prints a heartbeat.
# Stopping the cell does NOT kill the tunnel or running jobs (they are detached).
# Stop the whole session (Kaggle: Run > Stop session) when done: an open
# session uses GPU quota even when idle.
# =============================================================================
import os, re, subprocess, time, json, shutil, datetime

PUBKEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAXjGRFOtKOC1vhE7czLPWF1mSfSGZSuWUOONl0jKA/Q spartan3d-kaggle"
PORT = 2222
WORK = "/kaggle/tmp"               # repo, HF cache, job outputs (session-local, large disk)
CF_BIN = "/usr/local/bin/cloudflared"
CF_LOG = "/tmp/s3d_cloudflared.log"
CHECK_EVERY_S = 30
HEARTBEAT_EVERY_S = 300


def sh(cmd, check=False):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"{cmd}\n{r.stdout}\n{r.stderr}")
    return r


def log(msg):
    print(f"[{datetime.datetime.now():%H:%M:%S}] {msg}", flush=True)


# ---- 1. SSH key login (key only) -------------------------------------------
os.makedirs("/root/.ssh", mode=0o700, exist_ok=True)
ak = "/root/.ssh/authorized_keys"
keys = open(ak).read().splitlines() if os.path.exists(ak) else []
if PUBKEY not in keys:
    keys.append(PUBKEY)
open(ak, "w").write("\n".join(k for k in keys if k.strip()) + "\n")
os.chmod(ak, 0o600)

# ---- 2. sshd on 127.0.0.1:2222 (only reachable through the tunnel) ----------
if not shutil.which("sshd") and not os.path.exists("/usr/sbin/sshd"):
    log("installing openssh-server ...")
    sh("apt-get -qq update && DEBIAN_FRONTEND=noninteractive apt-get -qq install -y openssh-server", check=True)
sh("ssh-keygen -A")
os.makedirs("/run/sshd", exist_ok=True)
SSHD_CONF = "/etc/ssh/sshd_s3d.conf"
open(SSHD_CONF, "w").write(f"""Port {PORT}
ListenAddress 127.0.0.1
PermitRootLogin prohibit-password
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
AuthorizedKeysFile /root/.ssh/authorized_keys
AcceptEnv *
ClientAliveInterval 30
ClientAliveCountMax 10
Subsystem sftp internal-sftp
PidFile /run/sshd_s3d.pid
""")


def sshd_up():
    return sh(f"ss -ltn 2>/dev/null | grep -q ':{PORT} ' || netstat -ltn 2>/dev/null | grep -q ':{PORT} '").returncode == 0


if not sshd_up():
    sh(f"/usr/sbin/sshd -f {SSHD_CONF}", check=True)
    time.sleep(1)
log(f"sshd listening on 127.0.0.1:{PORT}: {sshd_up()}")

# ---- 3. environment for jobs (login shells pick this up) --------------------
for d in ("s3d", "hf", "input", "jobs", "pip-cache"):
    os.makedirs(f"{WORK}/{d}", exist_ok=True)
env_lines = [
    f"export HF_HOME={WORK}/hf",
    f"export PIP_CACHE_DIR={WORK}/pip-cache",
    f"export SPARTAN_INPUT={WORK}/input",
    "export PYTHONIOENCODING=utf-8",
    # the notebook's own PATH (has /opt/bin/nvidia-smi, CUDA) + common extras
    f'export PATH="{os.environ.get("PATH", "")}:/usr/local/bin:/opt/conda/bin:$PATH"',
]
# carry the notebook's own environment (CUDA paths, conda) into ssh sessions
for k in ("LD_LIBRARY_PATH", "CUDA_HOME", "CONDA_PREFIX", "KAGGLE_KERNEL_RUN_TYPE"):
    if os.environ.get(k):
        env_lines.append(f'export {k}="{os.environ[k]}"')
open("/root/.s3d_env", "w").write("\n".join(env_lines) + "\n")
for rc in ("/root/.bashrc", "/root/.profile"):
    txt = open(rc).read() if os.path.exists(rc) else ""
    if ". /root/.s3d_env" not in txt:
        open(rc, "a").write("\n[ -f /root/.s3d_env ] && . /root/.s3d_env\n")

# ---- 4. cloudflared quick tunnel (detached: survives cell interrupts) -------
if not os.path.exists(CF_BIN):
    log("downloading cloudflared ...")
    sh(f"wget -q -O {CF_BIN} https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 && chmod +x {CF_BIN}", check=True)


def tunnel_host():
    try:
        m = re.findall(r"https://([a-z0-9-]+\.trycloudflare\.com)", open(CF_LOG).read())
        return m[-1] if m else None
    except FileNotFoundError:
        return None


def tunnel_alive():
    return sh("pgrep -f 'cloudflared tunnel --url ssh://127.0.0.1'").returncode == 0


def start_tunnel():
    sh("pkill -f 'cloudflared tunnel --url ssh://127.0.0.1'")
    time.sleep(1)
    open(CF_LOG, "w").close()
    sh(f"setsid nohup {CF_BIN} tunnel --no-autoupdate --url ssh://127.0.0.1:{PORT} > {CF_LOG} 2>&1 < /dev/null &")
    for _ in range(60):
        h = tunnel_host()
        if h:
            return h
        time.sleep(1)
    raise RuntimeError("tunnel did not come up:\n" + open(CF_LOG).read()[-2000:])


host = tunnel_host() if tunnel_alive() else None
if not host:
    host = start_tunnel()

# ---- 5. report -----------------------------------------------------------------
gpus = sh("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader").stdout.strip().splitlines()
disk = shutil.disk_usage(WORK)
info = {
    "gpus": gpus,
    "ram_gb": round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30, 1),
    "tmp_free_gb": round(disk.free / 2**30),
    "python": sh("python -V").stdout.strip(),
    "torch": sh("python -c 'import torch;print(torch.__version__, torch.cuda.is_available())'").stdout.strip(),
}
print("\n" + "=" * 70)
print(f"S3D_CONNECT host={host} port=22 user=root")
print("S3D_INFO " + json.dumps(info))
print("=" * 70 + "\n", flush=True)

# ---- 6. keep-alive: watch tunnel + sshd, heartbeat --------------------------
log("keep-alive running (safe to interrupt; tunnel stays up). Watching tunnel...")
last_beat = 0.0
try:
    while True:
        time.sleep(CHECK_EVERY_S)
        if not sshd_up():
            sh(f"/usr/sbin/sshd -f {SSHD_CONF}")
            log("sshd was down -> restarted")
        if not tunnel_alive():
            host = start_tunnel()
            print("\n" + "!" * 70)
            print(f"S3D_CONNECT host={host} port=22 user=root   <-- NEW tunnel, paste this to Claude")
            print("!" * 70 + "\n", flush=True)
        if time.time() - last_beat >= HEARTBEAT_EVERY_S:
            util = sh("nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader,nounits").stdout.strip().replace("\n", " | ")
            jobs = sh(f"ls {WORK}/jobs 2>/dev/null | tr '\\n' ' '").stdout.strip()
            log(f"alive · tunnel {host} · gpu util/mem {util} · jobs: {jobs or '-'}")
            last_beat = time.time()
except KeyboardInterrupt:
    log(f"keep-alive stopped. Tunnel still up: {tunnel_alive()} ({host})")
