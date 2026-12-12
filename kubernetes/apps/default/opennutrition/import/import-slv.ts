// Import Livsmedelsverket's food table from the CSV made by convert.py.
//
//   npx tsx scripts/import/import-slv.ts <slv.csv> --version=YYYY-MM-DD [--dry-run]
//
// scripts/import/csv.ts with one addition: the `name_sv` column becomes names.sv, so a food is
// found by its Swedish name too ("falukorv"). The foods are an ordinary CSV table with the id
// "slv": `npm run import:csv -- --delete --id=slv` takes them out again. Re-running csv.ts on the
// same file would keep names.sv but drop the Swedish words from the search text; re-run this
// script instead.
import path from 'node:path'
import { delimiterOf, key, mapHeader, normalizeCsvRow, splitLine, type CsvDataset } from '../../src/modules/sources/csv'
import { args, FoodBatcher, finishRun, openDb, readLines, startRun } from './lib'

const { positional, flags } = args()
const file = positional[0]
const version = flags.version
if (!file || !version) {
  console.error('usage: npx tsx scripts/import/import-slv.ts <slv.csv> --version=YYYY-MM-DD [--dry-run]')
  process.exit(1)
}
const dry = flags['dry-run'] === 'true'
const ds: CsvDataset = {
  id: 'slv',
  name: 'Livsmedelsverkets livsmedelsdatabas',
  license: 'CC-BY-4.0',
  attribution: `Livsmedelsverket (Swedish Food Agency), food database version ${version}`,
  url: 'https://soknaringsinnehall.livsmedelsverket.se/',
  per: 'g',
  language: 'en',
}

let map: ReturnType<typeof mapHeader> | null = null
let sep = ','
let svCol = -1
const rows: NonNullable<ReturnType<typeof normalizeCsvRow>>[] = []
let skipped = 0
let withSv = 0
for await (const line of readLines(file)) {
  if (!map) {
    sep = delimiterOf(line)
    const header = splitLine(line, sep)
    map = mapHeader(header)
    svCol = header.findIndex((h) => key(h) === 'name_sv')
    continue
  }
  const cells = splitLine(line, sep)
  const f = normalizeCsvRow(cells, map, ds, sep !== ',')
  if (!f) {
    skipped++
    continue
  }
  const sv = svCol >= 0 ? cells[svCol]?.trim() : ''
  if (sv && sv !== f.name) {
    f.names = { sv }
    withSv++
  }
  rows.push(f)
}
if (!map) throw new Error(`${file} is empty`)
console.log(`Columns used: ${[...new Set(map.values())].join(', ')}`)
console.log(`${rows.length} foods (${withSv} with a Swedish name), ${skipped} rows skipped.`)
if (dry) {
  for (const f of rows.slice(0, 3)) console.log(`  ${f.sourceId} ${f.name} / ${f.names?.sv}: ${JSON.stringify(f.nutrients)}`)
  console.log('Dry run: nothing written.')
  process.exit(0)
}

const { db, close } = await openDb()
const runId = await startRun(db, 'csv', path.basename(file), ds.id)
const batch = new FoodBatcher(db, runId)
try {
  for (const f of rows) await batch.add(f)
  await batch.flush()
  await finishRun(db, runId, batch.stats)
  console.log(`\nimported as table "${ds.id}": ${JSON.stringify(batch.stats)}`)
} catch (e) {
  await finishRun(db, runId, batch.stats, (e as Error).message)
  throw e
} finally {
  await close()
}
