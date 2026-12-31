"""Renders the film packages that lie in a folder, oldest first, then stops.

NAS_DIR/incoming/NAME.zip   a package: engine/ and one film folder side by side
NAS_DIR/done/NAME/          the film, its logs, the package and the kept pictures
NAS_DIR/failed/NAME/        the package and the logs of a film that failed
NAS_DIR/status.json         what is happening now
WORK_DIR/NAME/              the film being made. A run that was cut short goes on
                            here: finished chapters are not rendered again.

RENDER_DEVICE=cpu renders on the processor. RENDER_DEVICE=gpu wants an NVIDIA
card and stops at once if there is none, instead of quietly taking ten hours.
The film's own scripts pick the card by themselves when the pod has one.

The NAS can forget a folder that nobody touched for some minutes, and answers
"stale file handle" from then on. So the folders are looked at every minute, and
if the NAS is lost anyway, the run stops without blaming the film: the package
and the pictures stay, and the next run, in a new pod, only has to save.
"""
import errno
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import zipfile
from pathlib import Path

NAS = Path(os.environ.get("NAS_DIR", "/nas"))
WORK = Path(os.environ.get("WORK_DIR", "/work"))
DEVICE = os.environ.get("RENDER_DEVICE", "cpu")
SETTLE = int(os.environ.get("SETTLE_SECONDS", 60))
IN, DONE, FAILED = NAS / "incoming", NAS / "done", NAS / "failed"


LOST = {errno.ESTALE, errno.EIO, errno.ETIMEDOUT, errno.ENOTCONN, errno.EHOSTDOWN}


def nas_lost(e):
    return isinstance(e, OSError) and e.errno in LOST


def keep_awake():
    while True:
        for d in (NAS, IN, DONE, FAILED):
            try:
                os.listdir(d)
            except OSError as e:
                say("NAS:", repr(e))
        time.sleep(60)


def say(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def status(**k):
    tmp = NAS / "status.json.tmp"
    tmp.write_text(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "device": DEVICE, **k}, indent=1))
    os.replace(tmp, NAS / "status.json")


def gpu_present():
    code = (
        "import bpy; p = bpy.context.preferences.addons['cycles'].preferences\n"
        "p.compute_device_type = 'OPTIX'; p.get_devices()\n"
        "print('CARD', *[d.name for d in p.devices if d.type == 'OPTIX'])"
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    m = re.search(r"^CARD (.+)$", r.stdout, re.M)
    if m:
        say("graphics card:", m[1])
    return bool(m)


def waiting():
    """Packages that are completely copied, oldest first."""
    now = time.time()
    z = [p for p in IN.glob("*.zip") if now - p.stat().st_mtime > SETTLE]
    return sorted((p for p in z if zipfile.is_zipfile(p)), key=lambda p: p.stat().st_mtime)


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def unpack(package, folder):
    """Unpacks, unless this very package is already there from a run cut short."""
    mark, sum_ = folder / ".package", md5(package)
    if mark.exists() and mark.read_text() == sum_:
        say("going on with", folder.name)
    else:
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        with zipfile.ZipFile(package) as z:
            z.extractall(folder)
        mark.write_text(sum_)
    films = [p.parent.name for p in folder.glob("*/timing.json")]
    if len(films) != 1 or not (folder / "engine/render_paper.py").exists():
        raise RuntimeError(f"expected engine/ and one film folder, found films {films}")
    return films[0]


def earlier_pictures(folder, ep):
    """reuse.json names an earlier version of the film. Its pictures were kept in
    done/VERSION/kept, so fetch them, or render everything if they are not there.
    The name may still be a path on the PC: .../VERSION/EP."""
    f = folder / ep / "reuse.json"
    if not f.exists():
        return
    parts = [x for x in re.split(r"[\\/]", json.loads(f.read_text())["from"]) if x]
    name = parts[-2] if len(parts) > 1 else parts[-1]
    tars = sorted((DONE / name / "kept").glob("*.tar"))
    if not tars:
        say(f"no kept pictures of {name} here, rendering everything")
        f.rename(f.with_suffix(".unused"))
        return
    old = folder / "earlier"
    for t in tars:
        if not (old / "render-paper" / t.stem).exists():
            with tarfile.open(t) as x:
                x.extractall(old / "render-paper", filter="data")
    f.write_text(json.dumps({"from": str(old)}))


def put(source, target):
    """Copies to the NAS under a temporary name, so a half copy is never taken for a file."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".part")
    shutil.copyfile(source, tmp)
    if tmp.stat().st_size != Path(source).stat().st_size:
        raise RuntimeError(f"copy of {target.name} is incomplete")
    os.replace(tmp, target)


def free(folder):
    """A folder name that is not taken: an earlier film is never written over."""
    return folder if not folder.exists() else folder.with_name(folder.name + time.strftime("-%Y%m%d-%H%M%S"))


def save_logs(o, target):
    for f in (*o.glob("render-paper/*.log"), o / "render.log"):
        if f.exists():
            put(f, target / "logs" / f.name)


def film(package):
    name, t0 = package.stem, time.time()
    folder = WORK / name
    status(film=name, state="rendering", waiting=[p.stem for p in waiting() if p != package])
    ep = unpack(package, folder)
    o = folder / ep
    earlier_pictures(folder, ep)
    env = {**os.environ, "JOBS": os.environ.get("JOBS", "1")}
    if not (o / "render/heads.json").exists():
        say("no presenter in the package, using the plain grey picture")
        env["PRES"] = "0"
    say("rendering", name, "on the", DEVICE)
    with open(o / "render.log", "a", buffering=1) as log:
        p = subprocess.Popen(
            [sys.executable, "-u", str(folder / "engine/render_paper.py"), "blender", ep],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, cwd=folder,
        )
        for line in p.stdout:
            log.write(line)
            say(" ", line.rstrip())
    out = o / f"{ep}-paper.mp4"
    if p.wait() or not out.exists():
        raise RuntimeError(f"render_paper.py ended with {p.returncode}")
    final = free(DONE / name)
    target = DONE / f".{name}.part"  # gets its real name when everything is in it
    shutil.rmtree(target, ignore_errors=True)
    save_logs(o, target)
    for kept in sorted(o.glob("render-paper/*.kept")):
        tar = o / f"{kept.name}.tar"
        with tarfile.open(tar, "w") as x:
            x.add(kept, arcname=kept.name)
        put(tar, target / "kept" / tar.name)
        tar.unlink()
    put(out, target / f"{name}.mp4")
    os.replace(target, final)
    os.replace(package, final / package.name)
    shutil.rmtree(folder)
    say("DONE", name, f"{(time.time() - t0) / 60:.0f} minutes")


def main():
    for d in (IN, DONE, FAILED):
        d.mkdir(parents=True, exist_ok=True)
    if not waiting():
        say("nothing to render")
        return 0
    if DEVICE == "gpu" and not gpu_present():
        status(state="stopped", error="RENDER_DEVICE is gpu, but Blender sees no NVIDIA card")
        say("RENDER_DEVICE is gpu, but Blender sees no NVIDIA card")
        return 1
    threading.Thread(target=keep_awake, daemon=True).start()
    bad = 0
    while packages := waiting():
        p = packages[0]
        try:
            film(p)
        except Exception as e:
            if nas_lost(e):
                say("LOST THE NAS", p.stem, repr(e), "- the next run goes on from here")
                return 1
            bad += 1
            say("FAILED", p.stem, repr(e))
            target = free(FAILED / p.stem)
            target.mkdir(parents=True)
            (target / "error.txt").write_text(repr(e))
            for o in (WORK / p.stem).glob("*/timing.json"):
                save_logs(o.parent, target)
            os.replace(p, target / p.name)
    status(state="empty", failed_in_last_run=bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
