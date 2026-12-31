# Renders the paper films with Blender, on a processor or an NVIDIA card: see
# kubernetes/apps/media/film-render/README.md.
FROM python:3.13-slim

# ffmpeg for the clips and the final cut; the rest are the libraries that the
# bpy wheel links to but does not bring.
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg libegl1 libgl1 libgomp1 libice6 libsm6 libx11-6 libxfixes3 \
      libxi6 libxkbcommon0 libxrender1 libxt6 libxxf86vm1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY blender /usr/local/bin/blender
COPY worker.py overlaps.py /app/
RUN chmod 755 /usr/local/bin/blender

# Fails the build if a library is missing or Cycles cannot make a picture.
RUN printf '%s\n' 'import bpy' 's = bpy.context.scene' 's.render.engine = "CYCLES"' \
      's.cycles.samples = 1' 's.render.resolution_percentage = 5' \
      's.render.filepath = "/tmp/t/a.png"' 'bpy.ops.render.render(write_still=True)' > /tmp/t.py \
    && blender -b --factory-startup --python /tmp/t.py -- && test -s /tmp/t/a.png \
    && rm -rf /tmp/t /tmp/t.py

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 568:568
CMD ["python", "/app/worker.py"]
