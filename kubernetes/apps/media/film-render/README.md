# film-render

Renders the paper films of The Likely Range with Blender, from a package on the
NAS to a finished film on the NAS. Nothing depends on the PC while it runs.

## Use

| Folder in `Media/film-render` | What it is |
| --- | --- |
| `incoming/` | Put a film package here, `NAME.zip`. Looked at every 15 minutes, oldest first. |
| `done/NAME/` | The film `NAME.mp4`, its logs, the package, and in `kept/` the pictures for re-timing. |
| `failed/NAME/` | A package that could not be rendered, with `error.txt` and the logs. |
| `status.json` | What is happening now. |

- A package is the same zip as on the PC: `engine/` and one film folder.
- A zip that is not complete, or was changed in the last minute, is left alone in `incoming/`.
- A run that is cut short (a reboot, an update) goes on with the chapter it was on.
- Nothing is written over: a second package with the same name gets the time added to its folder.
- **Re-timed films:** `reuse.json` names the earlier version, for example
  `{"from": "pre4"}`. Its `done/pre4/kept` is used, and only what changed is
  rendered. If it is not there, the whole film is.
- **Presenter:** footage or a stand-in head is used if the package has it
  (`render/heads.json`), otherwise a plain grey picture. The animated stand-in
  is not made here: it uses EEVEE, which needs a graphics card.

Before the first run, `Media/film-render` must exist on the NAS and be writable
for user 568, like the folders of the *arr apps.

## Speed

A film is about 3,000 pictures. Measured on worker3 on 2026-12-31 with 8
threads: 12.4 s a picture, about 10 hours a film. This job may use 12 threads
when nothing else wants them. The picture is the same as from the PC's card.

## The GPU switch

In `app/kustomization.yaml`, uncomment `components: [../gpu]`. That gives the job
a card (`nvidia.com/gpu`), the `nvidia` runtime class and `RENDER_DEVICE=gpu`.
Comment it out to go back. The image and the packages are the same for both. If
Blender cannot see the card, the job stops with an error; packages stay in
`incoming/`.

The switch only works once the node has a working card. That is done once:

1. The card. worker3 (Minisforum MS-A2) takes a single-slot, half-height card.
2. Talos: a new schematic for worker3 with `nvidia-open-gpu-kernel-modules` and
   `nvidia-container-toolkit` in matching versions, and a `KernelModuleConfig`
   for `nvidia`, `nvidia_uvm`, `nvidia_drm` and `nvidia_modeset`.
   See <https://docs.siderolabs.com/talos/v1.14/configure-your-talos-cluster/hardware-and-drivers/nvidia-gpu>.
3. `kube-tools/nvidia-device-plugin`: its `nodeSelector` names an old driver
   version (535.247.01 on Talos 1.10.3), so it runs nowhere today. Point it at
   the new one, and take out the MPS sharing or film-render gets a quarter of
   the card.
4. `kubectl describe node worker3` must show `nvidia.com/gpu`.

The GPU side has not been run in this cluster, because there is no card yet.
