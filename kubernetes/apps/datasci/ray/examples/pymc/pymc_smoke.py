"""PyMC fan-out on Ray: N independent fits, one Ray task each.

Checks what a real batch of fits needs: the libraries reach the workers, fits
run side by side and keep to the CPUs they asked for, results come back. Each
result is one `RESULT {json}` line, so the job log is enough to collect them.
"""
import argparse
import json
import time

import ray

FIT_CPUS = 2

# The shared package set, locked in requirements.txt. On the task, not on the
# job, so that the head never installs it. Ray builds the environment once per
# worker pod and keeps it while the pod lives.
FIT_ENV = {
    "uv": "requirements.txt",
    # nutpie runs one thread per chain. Without these the maths libraries also
    # start a thread per core of the node, not per CPU the task asked for.
    "env_vars": {
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "XLA_FLAGS": "--xla_cpu_multi_thread_eigen=false",
    },
}


# Imported once per run, so that a package that installs but does not load on the
# cluster shows up here and not halfway through a real batch.
MODULES = """pymc pymc_extras pymc_marketing.mmm bambi pytensor arviz preliz nutpie jax numpyro
blackjax numpy pandas polars pyarrow scipy sklearn statsmodels.api xarray h5netcdf zarr s3fs mlflow
matplotlib.pyplot""".split()


@ray.remote(num_cpus=1, runtime_env=FIT_ENV)
def check_imports():
    import importlib

    failed = {}
    for name in MODULES:
        try:
            importlib.import_module(name)
        except Exception as error:
            failed[name] = repr(error)
    return failed


# max_retries covers a worker lost mid-fit. A head restart loses the whole job.
@ray.remote(num_cpus=FIT_CPUS, memory=2 * 1024**3, max_retries=2, runtime_env=FIT_ENV)
def fit(seed):
    import socket

    import arviz as az
    import numpy as np
    import nutpie
    import pymc as pm

    t0 = time.time()
    rng = np.random.default_rng(seed)
    group = rng.integers(0, 40, 2000)
    p = 1 / (1 + np.exp(-rng.normal(0, 0.5, 40)[group]))
    y = (rng.random(2000) < p).astype(int)
    with pm.Model() as model:
        s = pm.HalfNormal("s", 1)
        z = pm.Normal("z", 0, 1, shape=40)
        pm.Bernoulli("y", logit_p=s * z[group], observed=y)
    compiled = nutpie.compile_pymc_model(model, backend="jax", gradient_backend="jax")
    t1 = time.time()
    trace = nutpie.sample(
        compiled, draws=300, tune=300, chains=FIT_CPUS, cores=FIT_CPUS, seed=seed, progress_bar=False
    )
    row = az.summary(trace, var_names=["s"]).iloc[0]
    return {
        "seed": seed,
        "s": float(row["mean"]),
        "r_hat": float(row["r_hat"]),
        "compile_s": round(t1 - t0, 1),
        "sample_s": round(time.time() - t1, 1),
        "worker": socket.gethostname(),
        "pymc": pm.__version__,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fits", type=int, default=2)
    fits = parser.parse_args().fits
    ray.init()
    start = time.time()
    failed = ray.get(check_imports.remote())
    print(f"IMPORTS {len(MODULES) - len(failed)} of {len(MODULES)} ok {failed or ''}", flush=True)
    if failed:
        raise SystemExit(1)
    print(f"READY after {time.time() - start:.0f}s", flush=True)
    pending = [fit.remote(i) for i in range(fits)]
    while pending:
        done, pending = ray.wait(pending)
        print("RESULT", json.dumps(ray.get(done[0])), flush=True)
    print(f"DONE {fits} fits in {time.time() - start:.0f}s", flush=True)
