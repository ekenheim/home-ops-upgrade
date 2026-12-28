# Ray Experiment Runbook

This runbook documents how to launch and validate Ray subsystem examples in this repo.

## Profiles

- PyMC fan-out: `kubernetes/apps/datasci/ray/examples/pymc` (the pattern for batches of model fits)
- CPU profile (safe default): `kubernetes/apps/datasci/ray/examples/cpu`
- GPU profile (optional): `kubernetes/apps/datasci/ray/examples/gpu`

The GPU profile is intentionally isolated so non-GPU clusters are not impacted.
The RayCluster has no GPU worker group, so the GPU Jobs' `num_gpus=1` tasks
wait unscheduled until one is added.

Every CPU and GPU Job is a Ray Client driver, so its image must be the cluster's exact
image ref (`image` in `app/helmrelease.yaml`): Ray refuses a driver whose Ray
version or Python minor differs from the cluster's. Renovate's "Ray" group
(`.github/renovate/groups.json5`) moves them together.

From Ray 2.61 every client expects an auth token by default, while KubeRay
starts this cluster without one. Any driver or `ray` command outside the Ray
pods needs `RAY_AUTH_MODE=disabled`, or it stops with an `AuthenticationError`.

## PyMC batches

```sh
kubectl apply -k kubernetes/apps/datasci/ray/examples/pymc
kubectl -n datasci logs -f job/pymc-smoke
kubectl delete -k kubernetes/apps/datasci/ray/examples/pymc
```

Loads every package in the shared set, then runs two fits of 2 CPUs each. For a
real batch, copy the folder and change `fit()`, `FIT_CPUS` and `memory`.

Packages: `requirements.in` is the shared set for model jobs and
`requirements.txt` its lock (the command is at the top of `requirements.in`).
Jobs point at the lock, so none of them needs its own list. To add a package,
edit `requirements.in`, lock, add its import name to `MODULES` and run the smoke
job. Renovate re-locks the whole set every Monday and merges it unattended (`pip-compile`
in `.github/renovate.json5`); CI does not install it, so run the smoke job before a
big batch. Ray installs the set once per worker pod; the head never does.

Two limits to plan around:

- The cluster runs 16 CPUs at most (2 workers of 8), so 8 two-chain fits at a
  time. Fits slow each other down: with 8 running, each took about 1.7 times as
  long as with 4. A third worker made the whole batch slower (2026-12-28).
- A merged change to the RayCluster, a Renovate image bump included, restarts
  Ray and loses running jobs. Write each result out as it finishes.

## Launch

Run from repo root.

```sh
kubectl apply -k kubernetes/apps/datasci/ray/examples/cpu
```

Optional GPU experiments:

```sh
kubectl apply -k kubernetes/apps/datasci/ray/examples/gpu
```

## Check Job Status

```sh
kubectl -n datasci get jobs -l app.kubernetes.io/name=ray-examples
kubectl -n datasci get pods -l app.kubernetes.io/name=ray-examples
```

## Logs by Subsystem

```sh
kubectl -n datasci logs job/ray-core-smoke
kubectl -n datasci logs job/ray-data-smoke
kubectl -n datasci logs job/ray-train-smoke
kubectl -n datasci logs job/ray-tune-smoke
kubectl -n datasci logs job/ray-serve-smoke
kubectl -n datasci logs job/ray-rllib-smoke
```

## Prometheus Validation Queries

Use Prometheus expression browser or Grafana Explore.

- Core: `sum(ray_scheduler_tasks{ray_io_cluster=~".+"}) by (State)`
- Data: `sum(ray_data_num_tasks_running{ray_io_cluster=~".+"})`
- Train API presence: `count({__name__=~"ray_train_.*",ray_io_cluster=~".+"})`
- Tune presence: `count({__name__=~"ray_tune_.*",ray_io_cluster=~".+"})`
- Serve: `count({__name__=~"ray_serve_.*",ray_io_cluster=~".+"})`
- RLlib presence: `count({__name__=~"ray_rllib_.*|rllib_.*",ray_io_cluster=~".+"})`

## Known Empty Panels (Expected)

These can legitimately show `No Data` when idle or when a feature is unused:

- GPU utilization and GRAM panels when no GPU nodes are present.
- OOM failure panels unless memory pressure events have occurred.
- Ray Data panels until a Data workload has run.
- Tune/Train/RLlib metric-family panels if framework-specific runs have not emitted metrics.
- Some task/actor-by-name panels when there are no active named tasks/actors.

## Cleanup

```sh
kubectl -n datasci delete job -l app.kubernetes.io/name=ray-examples
kubectl -n datasci delete pod -l app.kubernetes.io/name=ray-examples --ignore-not-found=true
```
