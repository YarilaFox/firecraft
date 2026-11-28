import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
// Compile our source fork; an upstream archive is not this app.
// A full inventory is opt-in; ordinary builds resume Cargo's saved artifacts.
if (process.argv.includes('--audit')) {
  const audit = spawnSync('python', ['audit-build-tools.py'], { stdio: 'inherit', cwd: import.meta.dirname });
  if (audit.error) console.error(audit.error.message);
  if (audit.status !== 0) process.exit(audit.status ?? 1);
}
const packageOnly = process.argv.includes('--package-only');
const build = spawnSync('python', packageOnly ? ['package-existing.py'] : ['native.py', 'build'], { stdio: 'inherit', cwd: import.meta.dirname });
const readiness = spawnSync('python', ['launch-readiness.py'], { stdio: 'inherit', cwd: import.meta.dirname });
if (build.error) console.error(build.error.message);
if (build.status !== 0) process.exit(build.status ?? 1);
if (readiness.status !== 0) process.exit(readiness.status ?? 1);
if (!existsSync(new URL('./servo/target/release/servoshell.exe', import.meta.url))) {
  console.error('BUILD NOT READY: compilation did not produce servoshell.exe.');
  process.exit(1);
}
console.log(packageOnly ? 'Existing browser packaged without compilation.' : 'Custom browser compiled. Launch and visual verification still required.');
