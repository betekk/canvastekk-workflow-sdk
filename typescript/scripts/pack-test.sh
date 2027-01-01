#!/usr/bin/env bash
# Pack + install-without-express smoke test (#225).
#
# Proves the published artifact shape: the root entry imports cleanly in a
# clean install with NO express present (express is an optional peer, not a
# dependency), and the ./express subpath fails while naming the missing
# package. Run from CI (ci-typescript.yml) or locally: bash scripts/pack-test.sh
#
# #427 adds a with-express section at the end: once express is installed into
# the scratch install, a hook-less node and a hooked node are booted from the
# installed tarball through the ESM and the CommonJS entries, and the served
# contract is read over loopback HTTP.
set -euo pipefail
cd "$(dirname "$0")/.."

npm run build >/dev/null
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
# A TMPDIR inside the checkout must still install into the scratch project.
printf '{"private":true}\n' > "$WORK/package.json"
[ "$(cd "$WORK" && npm root)" = "$WORK/node_modules" ] || {
  echo "FAIL: npm install would use a directory outside the scratch project" >&2
  exit 1
}

npm pack --pack-destination "$WORK" >/dev/null 2>&1
PKG_TGZ="$(echo "$WORK"/betekk-canvastekk-workflow-sdk-*.tgz)"
[ -f "$PKG_TGZ" ] || { echo "FAIL: npm pack produced no tarball" >&2; exit 1; }

(cd "$WORK" && npm install --silent "$PKG_TGZ" >/dev/null 2>&1)
PKG="$WORK/node_modules/@betekk/canvastekk-workflow-sdk"
[ -d "$PKG" ] || { echo "FAIL: package did not install" >&2; exit 1; }

node --input-type=module -e "
const root = await import('$PKG/dist/index.js');
if (typeof root.WorkflowNodeBase !== 'function') { throw new Error('root import missing WorkflowNodeBase'); }
if (typeof root.TekkNodeAuth !== 'function') { throw new Error('root import missing TekkNodeAuth'); }
console.log('root import OK without express');
"

if node --input-type=module -e "await import('$PKG/dist/express.js');" 2>"$WORK/express-err.txt"; then
  echo "FAIL: ./express subpath imported even though express is not installed" >&2
  exit 1
fi
if ! grep -q "express" "$WORK/express-err.txt"; then
  echo "FAIL: ./express failure does not name the missing package:" >&2
  cat "$WORK/express-err.txt" >&2
  exit 1
fi
echo "./express subpath fails clearly without express (optional peer honored)"

# ./workflow-inputs subpath (#357): the browser-safe entry, resolved through the package's
# exports map from the installed tree. It must import with only zod present and classify.
(cd "$WORK" && node --input-type=module -e "
const pkg = (await import('node:module')).createRequire(import.meta.url)('$PKG/package.json');
const entry = pkg.exports['./workflow-inputs'];
if (!entry || entry.import !== './dist/workflow-inputs.js' || entry.require !== './dist/workflow-inputs.cjs' || entry.types !== './dist/workflow-inputs.d.ts') {
  throw new Error('exports[\"./workflow-inputs\"] is incomplete: ' + JSON.stringify(entry));
}
const inputs = await import('@betekk/canvastekk-workflow-sdk/workflow-inputs');
const inputsCjs = (await import('node:module')).createRequire(import.meta.url)('@betekk/canvastekk-workflow-sdk/workflow-inputs');
for (const api of [inputs, inputsCjs]) {
  if (api.TekkCheckRoleEnum.LIMIT !== 'LIMIT' || api.VERDICT_MARK !== 'x-verdict') { throw new Error('./workflow-inputs verdict exports are off'); }
  if (api.workflowInputContractDifferences({ minimum: 0 }, { 'x-allowed': { GTE: 0 } }).length !== 0) { throw new Error('./workflow-inputs limit forms do not match'); }
  if (api.workflowInputContractToCopy({ description: 'Node wording' }).description !== 'Node wording') { throw new Error('./workflow-inputs cannot copy description'); }
  const start = { properties: { level: { title: 'Level' } }, anyOf: [{ required: ['level'] }] };
  const { rules } = api.readWorkflowInputRequirements(start, { level: null });
  if (rules[0]?.groups[0]?.missing[0]?.title !== 'Level' || !api.validateWorkflowInputRequirements(start, { level: 0 }).valid) {
    throw new Error('./workflow-inputs START requirement exports are off');
  }
  // #386: the definition check lints START with its cross-input rules, then compares wired inputs.
  const definition = api.workflowDefinitionInputWarnings(
    {
      input_schema: { type: 'object', properties: { limit: { type: 'number', description: 'L.', 'x-input-type': 'NUMBER', minimum: 1, 'x-allowed': { GTE: 1 } } } },
      edges: [{ from_node: 'start', from_output: 'limit', to_node: 'check', to_input: 'threshold' }],
    },
    { start: { slug: '__start__' }, check: { slug: 'echo', input_schema: { properties: { threshold: { type: 'number', 'x-input-type': 'NUMBER', minimum: 2, 'x-allowed': { GTE: 2 } } } } } },
  );
  const wired = definition[0];
  if (definition.length !== 1 || wired.code !== 'wired_input_mismatch' || wired.input !== 'limit' ||
      wired.message !== 'Start input \'limit\' differs from \'check.threshold\' in x-allowed, minimum.') {
    throw new Error('./workflow-inputs definition warnings are off: ' + JSON.stringify(definition));
  }
  const previous = { properties: { level: { type: 'number' } } };
  const following = { ...previous, required: ['level'] };
  const minimum = api.workflowDefinitionMinimumBump(previous, following);
  if (minimum.bump !== 'major' || minimum.reasons[0]?.input !== 'level') {
    throw new Error('./workflow-inputs minimum bump export is off');
  }
}
if (inputs.workflowInputTypeOf({ type: 'number' }) !== 'NUMBER') { throw new Error('./workflow-inputs cannot classify a number'); }
if (typeof inputs.WorkflowInputBuilder.number !== 'function') { throw new Error('./workflow-inputs missing WorkflowInputBuilder.number'); }
if (inputs.workflowInputWarnings({ type: 'object', properties: { x: { type: 'number' } } }).length !== 2) { throw new Error('./workflow-inputs warnings are off'); }
const { readFileSync } = await import('node:fs');
for (const file of ['workflow-inputs.js', 'workflow-inputs.cjs', 'workflow-inputs.d.ts']) {
  if (readFileSync('$PKG/dist/' + file, 'utf8').includes('node:')) { throw new Error('./workflow-inputs dist/' + file + ' references a node: module'); }
}
const declarations = readFileSync('$PKG/dist/workflow-inputs.d.ts', 'utf8');
if (!/\btype TekkCheckRole\b/.test(declarations)) { throw new Error('./workflow-inputs missing TekkCheckRole declaration'); }
console.log('./workflow-inputs subpath import OK (browser build, no node: imports)');
")

# Exercise both runtime exports of ./surface-triangles from the installed tarball.
(cd "$WORK" && node --input-type=module -e "
import { deepStrictEqual, doesNotMatch, ok } from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const specifier = '@betekk/canvastekk-workflow-sdk/surface-triangles';
const esm = await import(specifier);
const cjs = require(specifier);
for (const { splitIntoTriangles, SURFACE_TRIANGLE_TEST_VECTORS } of [esm, cjs]) {
  const vector = SURFACE_TRIANGLE_TEST_VECTORS.cases.find(({ expected }) => expected);
  const outline = vector.points.map(([x, y, z]) => ({ x, y, z }));
  deepStrictEqual(splitIntoTriangles(outline), vector.expected);
}
const { types } = require('$PKG/package.json').exports['./surface-triangles'];
ok(readFileSync('$PKG/' + types, 'utf8').includes('splitIntoTriangles'));
doesNotMatch(readFileSync(new URL(import.meta.resolve(specifier)), 'utf8'), /node:/);
doesNotMatch(readFileSync(require.resolve(specifier), 'utf8'), /node:/);
console.log('./surface-triangles ESM, CommonJS and declarations OK (no node: imports)');
")

# Both package formats must include the assessment schema and examples without
# relying on the repository's schemas/ directory.
(cd "$WORK" && node --input-type=module -e "
import { deepStrictEqual, equal, throws } from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const specifier = '@betekk/canvastekk-workflow-sdk/photo-assessment';
for (const api of [await import(specifier), require(specifier)]) {
  const { b2_single_photo, b1_technical_partial } = api.loadPhotoAssessmentEnvelopeExamples();
  const legacy = api.loadPhotoAssessmentExamples().b1_technical_partial;
  equal(b2_single_photo.assessment.v1.subjects.length, 1);
  equal(b1_technical_partial.assessment.v1.subjects[1].classification, 'unavailable');
  deepStrictEqual(api.readPhotoAssessmentEnvelope(legacy), b1_technical_partial);
  deepStrictEqual(api.readPhotoAssessmentOutput(b1_technical_partial), legacy);
  equal(api.loadPhotoAssessmentOutputSchema().properties.assessment.properties.schema_version.const, api.PHOTO_ASSESSMENT_VERSION);
  deepStrictEqual(api.loadPhotoAssessmentEnvelopeSchema().properties.assessment.required, [api.PHOTO_ASSESSMENT_VERSION_KEY]);
  throws(() => api.readPhotoAssessmentOutput({ assessment: { schema_version: 'assessment.unsupported' } }), api.PhotoAssessmentError);
  throws(() => api.readPhotoAssessmentEnvelope({ assessment: { ...legacy.assessment, ...b1_technical_partial.assessment } }), api.PhotoAssessmentError);
}
const { types } = require('$PKG/package.json').exports['./photo-assessment'];
equal(readFileSync('$PKG/' + types, 'utf8').includes('PhotoAssessmentOutput'), true);
console.log('./photo-assessment schema, fixtures, reader and declarations OK from the installed package');
")

# The federation schemas ship as bundled JSON (#372): from the installed tarball, validate an artifact
# and write canonical JSON without loading schema files from the checkout.
FEDERATION_VECTORS="$PWD/../schemas/federation/vectors/header.json"
(cd "$WORK" && node --input-type=module -e "
import { readFileSync } from 'node:fs';
const root = await import('$PKG/dist/index.js');
const identity = [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
const frame = {
  length_unit: 'm', origin_m: [0, 0, 0], crs: null,
  files: [{ unit_scale: 1, crs: null, alignment: { rotation: identity, translation_m: [0, 0, 0] }, alignment_reason: 'run_frame' }],
};
const document = {
  header: { schema: root.IFC_MERGE_PLAN_SCHEMA, schema_version: '1.0.0', files: [{ priority: 0, file_id: 7, sha256: 'a'.repeat(64) }], frame },
  units: [{ unit_id: 'file:0', step: 0, scope: 'file', decisions: [], merge_blockers: [] }],
};
root.validateFederationDocument(document, root.IFC_MERGE_PLAN_SCHEMA);
for (const [schema, unit_id] of [
  [root.IFC_PROPERTY_DIFF_SCHEMA, 'step:0/within'],
  [root.IFC_GEOMETRY_DIFF_SCHEMA, 'step:0/within/tile:0'],
]) {
  root.validateFederationDocument({
    header: { ...document.header, schema },
    units: [{ unit_id, step: 0, scope: 'within', guid_groups: [] }],
  }, schema);
}
const { bases } = JSON.parse(readFileSync(process.argv[1], 'utf8'));
for (const schema of [root.IFC_CLASH_SCHEMA, root.IFC_ELEMENT_INDEX_SCHEMA]) {
  root.validateFederationDocument(JSON.parse(root.canonicalJson(bases[schema])), schema);
}
// The reconciliation's reader rule (#376) must be in the installed tarball too, not only its schema.
const kept = { global_id: '2BD2G4daFN_YHeZA5WsQJZ', priority: 0, step_id: 41, action: 'keep', reason: 'only_copy', model_global_id: '2BD2G4daFN_YHeZA5WsQJZ' };
const reconciliation = {
  header: { ...document.header, schema: root.IFC_RECONCILIATION_SCHEMA },
  units: [{
    unit_id: 'file:0', step: 0, scope: 'file',
    copies: [kept, { global_id: kept.global_id, priority: 0, step_id: 42, action: 'drop', reason: 'within_file_repeat', kept_priority: 0 }],
  }],
};
root.validateFederationDocument(reconciliation, root.IFC_RECONCILIATION_SCHEMA);
reconciliation.units[0].copies.push({ ...kept, step_id: 43, action: 'rename', reason: 'reissued' }); // the kept copy's GlobalId, listed again
try {
  root.validateFederationDocument(reconciliation, root.IFC_RECONCILIATION_SCHEMA);
  throw new Error('a model_global_id listed twice was accepted');
} catch (error) {
  if (!(error instanceof root.FederationSchemaError) || error.path !== 'units/0/copies/2/model_global_id') throw error;
}
if (root.canonicalJson({ b: 1, a: 2.5, c_mm: 1.25 }) !== '{\"a\":2.5,\"b\":1,\"c_mm\":1.3}') { throw new Error('canonicalJson is off in the installed tarball'); }
document.header.files[0].sha256 = 'short';
try {
  root.validateFederationDocument(document, root.IFC_MERGE_PLAN_SCHEMA);
  throw new Error('a short sha256 was accepted');
} catch (error) {
  if (!(error instanceof root.FederationSchemaError) || error.path !== 'header/files/0/sha256') throw error;
}
console.log('federation schemas validate and canonical JSON writes from the installed tarball');
" "$FEDERATION_VECTORS")

# Resolve the public subpath from the installed package with a browser bundler.
ESBUILD="$PWD/node_modules/.bin/esbuild"
(cd "$WORK" && "$ESBUILD" --bundle --platform=browser --target=es2022 --format=esm \
  --outfile=surface-triangles.browser.js --log-level=warning <<'JS'
export { splitIntoTriangles, SURFACE_TRIANGLE_TEST_VECTORS } from "@betekk/canvastekk-workflow-sdk/surface-triangles";
JS
)
(cd "$WORK" && "$ESBUILD" --bundle --platform=browser --target=es2022 --format=esm \
  --outfile=photo-assessment.browser.js --log-level=warning <<'JS'
export { readPhotoAssessmentEnvelope } from "@betekk/canvastekk-workflow-sdk/photo-assessment";
JS
)

# The served contract from the installed artifact, in both module formats (#427). The CommonJS
# entries are each bundled on their own, so a node extends one copy of WorkflowNodeBase (the
# root entry) while the express adapter runs another. The served default contract must still
# follow hook(): a hook-less node leaves /hook out and answers 501 there, a hooked node keeps
# it and answers 200. vitest runs from src/ with a single copy and cannot see this split.
(cd "$WORK" && npm install --silent express@^5.3 >/dev/null 2>&1)
node --input-type=module -e "
import { createRequire } from 'node:module';
import { deepStrictEqual } from 'node:assert/strict';
import { existsSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
const require = createRequire(import.meta.url);
const PKG = '$PKG';
const WITHOUT_HOOK = ['/execute', '/health', '/manifest', '/metrics', '/live', '/ready'];
const WITH_HOOK = ['/execute', '/health', '/manifest', '/hook', '/metrics', '/live', '/ready'];
const entries = {
  esm: [(await import(PKG + '/dist/index.js')).WorkflowNodeBase, (await import(PKG + '/dist/express.js')).createWorkflowNodeApp],
  cjs: [require(PKG + '/dist/index.cjs').WorkflowNodeBase, require(PKG + '/dist/express.cjs').createWorkflowNodeApp],
};
for (const [format, [Base, createWorkflowNodeApp]] of Object.entries(entries)) {
  const outputBase = join('$WORK', format);
  process.env.CANVASTEKK_OUTPUT_DIR = outputBase;
  const manifest = (slug) => ({ slug, version: '1.0.0', name: slug, description: 'pack smoke', input_schema: { type: 'object' }, output_schema: { type: 'object' } });
  class Plain extends Base {
    manifest = manifest('pack-plain');
    execute(_inputs, context) {
      writeFileSync(join(context.downloadsDir, 'input'), 'input');
      writeFileSync(context.outputPath('result'), 'output');
      return {};
    }
  }
  class Hooked extends Base { manifest = manifest('pack-hooked'); execute() { return {}; } hook() { return { received: true }; } }
  for (const [node, routes, hookStatus] of [[new Plain(), WITHOUT_HOOK, 501], [new Hooked(), WITH_HOOK, 200]]) {
    const server = createWorkflowNodeApp(node).listen(0, '127.0.0.1');
    await new Promise((resolve) => server.once('listening', resolve));
    const base = 'http://127.0.0.1:' + server.address().port;
    try {
      const served = await (await fetch(base + '/manifest')).json();
      deepStrictEqual(served.contract.routes, routes);
      const hook = await fetch(base + '/hook', { method: 'POST', headers: { 'content-type': 'application/json' }, body: '{}' });
      if (hook.status !== hookStatus) { throw new Error(format + ': POST /hook answered ' + hook.status + ', expected ' + hookStatus); }
      if (node instanceof Plain) {
        const execution = await fetch(base + '/execute', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ run_id: 'run', node_id: 'node', inputs: {} }) });
        const result = await execution.json();
        if (result.status !== 'pass' || existsSync(join(outputBase, 'run/node/downloads')) || !existsSync(join(outputBase, 'run/node/result'))) {
          throw new Error(format + ': installed adapter did not clean downloads and preserve outputs');
        }
      }
    } finally {
      await new Promise((resolve) => server.close(resolve));
    }
  }
  console.log(format + ': the served contract follows hook() from the installed tarball');
}
"
