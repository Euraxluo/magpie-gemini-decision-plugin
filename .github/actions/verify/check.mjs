// Run from any directory: node /path/to/repository/.github/actions/verify/check.mjs
// Uses only Node.js, npm, and Python 3; never executes live validation scripts.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { dirname, isAbsolute, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '../../..');
const read = (path) => readFileSync(resolve(root, path), 'utf8');
const run = (command, args) => execFileSync(command, args, {
  cwd: root,
  encoding: 'utf8',
  stdio: ['ignore', 'pipe', 'pipe'],
});
const list = (directory, suffix) => readdirSync(resolve(root, directory))
  .filter((name) => name.endsWith(suffix))
  .map((name) => `${directory}/${name}`);

const sourceFiles = ['index.mjs', 'adapter.mjs', 'media.mjs',
  '.github/actions/verify/check.mjs', ...list('test', '.mjs')];
for (const file of sourceFiles) run(process.execPath, ['--check', file]);

// AST parsing checks Python syntax without importing modules, writing bytecode,
// opening local credentials, or executing the integration checks.
const pythonFiles = list('scripts', '.py');
run('python3', ['-c',
  'import ast,pathlib,sys; [ast.parse(pathlib.Path(p).read_text(encoding="utf-8"), filename=p) for p in sys.argv[1:]]',
  ...pythonFiles]);

const documents = readdirSync(root).filter((name) => /^README(?:\.[\w-]+)?\.md$/.test(name));
if (existsSync(resolve(root, 'VERIFICATION.md'))) documents.push('VERIFICATION.md');
if (existsSync(resolve(root, 'docs'))) documents.push(...list('docs', '.md'));
let jsonExamples = 0;
for (const document of documents) {
  const markdown = read(document);
  for (const match of markdown.matchAll(/^```json\s*\r?\n([\s\S]*?)^```\s*$/gm)) {
    try {
      JSON.parse(match[1]);
    } catch (error) {
      throw new Error(`Invalid JSON example in ${document}: ${error.message}`);
    }
    jsonExamples++;
  }
  // Validate inline local file links. External URLs and same-page anchors are
  // intentionally not fetched: CI documentation checks must work offline.
  for (const match of markdown.matchAll(/\[[^\]\n]*\]\(([^)\s]+)(?:\s+"[^"\n]*")?\)/g)) {
    const href = match[1].replace(/^<|>$/g, '');
    if (/^(?:[a-z][a-z\d+.-]*:|#|\/\/)/i.test(href)) continue;
    const path = decodeURIComponent(href.split(/[?#]/, 1)[0]);
    if (!path) continue;
    const target = resolve(root, dirname(document), path);
    const inside = relative(root, target);
    assert(!inside.startsWith('..') && !isAbsolute(inside), `Local link escapes repository in ${document}`);
    assert(existsSync(target), `Missing local link target in ${document}: ${path}`);
  }
}
assert(jsonExamples > 0, 'No JSON documentation examples were found');

// Keep the shipped package restricted to runtime code and public documentation.
// This is a packaging boundary, not a substitute for a pre-push secret review.
const allowed = /^(?:(?:index|adapter|media)\.mjs|package\.json|README(?:\.[\w-]+)?\.md|VERIFICATION\.md|docs\/examples\.md|LICENSE(?:\.md)?)$/;
const packageJson = JSON.parse(read('package.json'));
assert(Array.isArray(packageJson.files) && packageJson.files.length > 0, 'package.json must define an explicit files allowlist');
for (const file of packageJson.files) {
  assert(allowed.test(file), `Unexpected package allowlist entry: ${file}`);
  assert(existsSync(resolve(root, file)) && statSync(resolve(root, file)).isFile(), `Missing package file: ${file}`);
}
const packOutput = JSON.parse(run('npm', ['pack', '--dry-run', '--json', '--ignore-scripts']));
// npm 12 keys results by package name; earlier versions return an array.
const packs = Array.isArray(packOutput) ? packOutput : Object.values(packOutput);
assert.equal(packs.length, 1, 'Expected exactly one package');
const packedFiles = new Set(packs[0].files.map((file) => file.path));
for (const file of packedFiles) assert(allowed.test(file), `Unexpected file in npm package: ${file}`);
for (const file of ['package.json', ...packageJson.files]) assert(packedFiles.has(file), `File omitted from npm package: ${file}`);

console.log(`Verified ${sourceFiles.length} JavaScript files, ${pythonFiles.length} Python scripts, ${documents.length} documents, ${jsonExamples} JSON examples, and ${packedFiles.size} package files.`);
