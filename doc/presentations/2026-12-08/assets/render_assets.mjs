import path from 'node:path';
import os from 'node:os';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
const runtimeRequire = createRequire(path.join(os.homedir(), '.cache', 'codex-runtimes', 'codex-primary-runtime', 'dependencies', 'node', 'package.json'));
const sharp = runtimeRequire('sharp');
const directory = path.dirname(fileURLToPath(import.meta.url));
for (const name of ['c2_paired_success', 'method_flow', 'scope_example']) {
  await sharp(path.join(directory, `${name}.svg`), { density: 144 })
    .resize(1920, 1080).flatten({ background: '#FFFFFF' })
    .png().toFile(path.join(directory, `${name}.png`));
}
process.stdout.write('Rendered three SVG figures as 1920x1080 PNG files.\n');
