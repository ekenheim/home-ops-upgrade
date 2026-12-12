# openNutrition: food tables

The running image holds only the web app. Food tables are loaded by hand with the app's
`opennutrition-tools` image, which carries the importers and a database client. Nothing in this
folder is applied by Flux (`ks.yaml` points at `../app`).

Loaded on 2026-12-12:

| Table | Foods | How |
|---|---|---|
| Livsmedelsverkets livsmedelsdatabas, version 2026-07-01 | 2 606 | `import-slv.ts`, table id `slv` |
| USDA Foundation Foods 2026-04 | 363 | `npm run db:seed` (bundled in the tools image) |
| NIH DSLD supplement labels | 14 | same seed |

The meal photo matches the AI's food names against this catalogue, so without these tables most
generic foods ("fried egg") found no match.

## Livsmedelsverket

Source: the Swedish Food Agency's open API (`dataportal.livsmedelsverket.se/livsmedel`),
licence CC BY 4.0 with Livsmedelsverket named as the source. Every food carries that attribution.

1. `python fetch.py raw` downloads the food list in English and Swedish and one nutrient file per
   food (about 2 600 requests, a few minutes). Re-running keeps what is already on disk.
2. `python convert.py raw slv.csv` writes one row per food, per 100 g edible portion, with the
   app's nutrient codes as headers. EPA and DHA are converted from g to mg; energy is the kcal row.
3. Start the tools shell and load the table:

   ```sh
   kubectl apply -f job.yaml
   kubectl -n default wait --for=condition=Ready pod -l job-name=opennutrition-tools
   kubectl -n default exec -i job/opennutrition-tools -- sh -c 'mkdir -p /tmp/slv && cat > /tmp/slv/slv.csv' < slv.csv
   kubectl -n default exec -i job/opennutrition-tools -- sh -c 'cat > /app/scripts/import/import-slv.ts' < import-slv.ts
   kubectl -n default exec job/opennutrition-tools -- sh -c \
     'cd /app && npx tsx scripts/import/import-slv.ts /tmp/slv/slv.csv --version=YYYY-MM-DD --dry-run'
   ```

   Drop `--dry-run` once "Columns used" lists every column and the count is right. Re-running
   updates the same foods (the id is Livsmedelsverket's `nummer`).

`import-slv.ts` is the app's `scripts/import/csv.ts` plus one thing: the `name_sv` column becomes
`names.sv`, so "falukorv" finds the food as well as its English name does. Do not re-run the
app's own `import:csv` on this file: it keeps the Swedish names but drops them from the search text.

`--version` is the newest version date in the download:

```sh
python -c "import json;print(max(f['version'] for f in json.load(open('raw/list-2.json',encoding='utf-8')))[:10])"
```

## Taking a table out again

```sh
kubectl -n default exec job/opennutrition-tools -- sh -c 'cd /app && npm run import:csv -- --delete --id=slv'
```

Diary entries keep their numbers; they carry their own copy.

## The Job

`job.yaml` is a shell that sleeps for an hour and is deleted five minutes after it ends. Keep its
image tag equal to the app's tag in `../app/helmrelease.yaml`: the importers run the database
migrations on connect, and a newer tools image would migrate the database ahead of the app.
