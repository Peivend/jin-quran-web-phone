const { execFileSync } = require('node:child_process');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');

const host = process.platform + '-' + process.arch;
const target = process.env.JIN_DESKTOP_TARGET || host;
const platform = {
  'darwin-arm64': ['aarch64-apple-darwin', 'macos-arm64.tar.gz', ['macosx_14_0_arm64']],
  'darwin-x64': ['x86_64-apple-darwin', 'macos-x64.tar.gz', ['macosx_14_0_x86_64']],
  'linux-x64': ['x86_64-unknown-linux-gnu', 'ubuntu-x64.tar.gz',
    Array.from({ length: 24 }, (_, i) => `manylinux_2_${40 - i}_x86_64`).concat('manylinux2014_x86_64')],
  'win32-x64': ['x86_64-pc-windows-msvc', 'win-cpu-x64.zip', ['win_amd64']],
}[target];
if (!platform) throw new Error('Unsupported desktop build host.');

const stage = path.resolve(__dirname, 'stage', target);
const source = path.resolve(__dirname, '../main_app/quran_advisor');
const scratch = fs.mkdtempSync(path.join(os.tmpdir(), 'jin-stage-'));
const windows = target.startsWith('win32-');

function run(executable, args) {
  execFileSync(executable, args, { stdio: 'inherit' });
}

function download(url) {
  const archive = path.join(scratch, path.basename(url));
  run('curl', ['--fail', '--location', '--retry', '3', '--output', archive, url]);
  return archive;
}

function extract(url, destination) {
  const archive = download(url);
  fs.mkdirSync(destination, { recursive: true });
  run('tar', ['-xf', archive, '-C', destination]);
}

function stageWindowsCrt(runtime) {
  // Ship the redistributable C++ DLLs app-local so friends can launch without
  // installing a system runtime or granting administrator access.
  const sha256 = '9c02c9ed120f671b900e6b9471d890e3b2414117a7e53f4ae2e855466fa2b7c9';
  const url = 'https://download.visualstudio.microsoft.com/download/pr/' +
    `78d061c5-9ef3-42ab-98ed-3309d1095dc4/${sha256.toUpperCase()}/VC_redist.x64.exe`;
  const bundle = fs.readFileSync(download(url));
  if (createHash('sha256').update(bundle).digest('hex') !== sha256) {
    throw new Error('Microsoft C++ runtime checksum failed.');
  }
  const payload = path.join(scratch, 'runtime.cab');
  // The signed 14.52.37029 bundle contains its install payload as an embedded CAB.
  const payloadOffset = 629952;
  const payloadSize = bundle.readUInt32LE(payloadOffset + 8);
  fs.writeFileSync(payload, bundle.subarray(payloadOffset, payloadOffset + payloadSize));
  run('tar', ['-xf', payload, '-C', scratch, 'a4']);
  const files = ['msvcp140', 'msvcp140_1', 'msvcp140_2', 'msvcp140_atomic_wait',
    'msvcp140_codecvt_ids', 'vcruntime140', 'vcruntime140_1', 'vcruntime140_threads'];
  run('tar', ['-xf', path.join(scratch, 'a4'), '-C', scratch,
    ...files.map(name => `${name}.dll_amd64`)]);
  for (const name of files) {
    fs.copyFileSync(path.join(scratch, `${name}.dll_amd64`), path.join(runtime, `${name}.dll`));
  }
}

try {
  fs.rmSync(stage, { recursive: true, force: true });
  fs.mkdirSync(stage, { recursive: true });
  const pythonRelease = '20261124';
  const pythonFile = `cpython-3.12.16+${pythonRelease}-${platform[0]}-install_only.tar.gz`;
  extract(`https://github.com/astral-sh/python-build-standalone/releases/download/${pythonRelease}/${pythonFile}`, stage);
  const interpreter = path.join(stage, 'python', windows ? 'python.exe' : 'bin/python3');
  const python = target === host ? interpreter : process.env.JIN_DESKTOP_BUILD_PYTHON;
  if (!python) throw new Error('Set JIN_DESKTOP_BUILD_PYTHON to a host Python with pip for cross-packaging.');
  const cross = target === host ? [] : [
    '--target', path.join(stage, 'python', windows ? 'Lib/site-packages' : 'lib/python3.12/site-packages'),
    '--python-version', '3.12', '--implementation', 'cp', '--abi', 'cp312',
    ...platform[2].flatMap(tag => ['--platform', tag]),
  ];
  run(python, ['-m', 'pip', 'install', '--disable-pip-version-check', '--no-cache-dir',
    '--only-binary=:all:', ...cross, '-r', path.join(source, 'requirements.txt')]);

  const llamaRelease = 'b12900';
  const llama = path.join(scratch, 'llama');
  extract(`https://github.com/ggml-org/llama.cpp/releases/download/${llamaRelease}/llama-${llamaRelease}-bin-${platform[1]}`, llama);
  const serverName = windows ? 'llama-server.exe' : 'llama-server';
  const archiveRoot = fs.readdirSync(llama).includes(serverName)
    ? llama : path.join(llama, fs.readdirSync(llama)[0]);
  const runtime = path.join(stage, 'llama');
  fs.mkdirSync(runtime);
  for (const name of fs.readdirSync(archiveRoot)) {
    if (name === serverName || /^(lib.*\.(so|dylib)(\..*)?|.*\.dll|.*license.*)$/i.test(name)) {
      fs.cpSync(path.join(archiveRoot, name), path.join(runtime, name), { recursive: true, dereference: true });
    }
  }
  if (!fs.existsSync(path.join(runtime, serverName))) throw new Error('llama-server missing from release archive');
  if (windows) stageWindowsCrt(runtime);

  const backend = path.join(stage, 'backend');
  fs.mkdirSync(backend);
  for (const name of ['agent', 'tools', 'web', 'data', 'models', 'scripts', 'web_server.py']) {
    fs.cpSync(path.join(source, name), path.join(backend, name), {
      recursive: true,
      filter: file => !/__pycache__|\.pyc$/.test(path.basename(file)),
    });
  }
  fs.copyFileSync(path.join(__dirname, 'backend.py'), path.join(backend, 'desktop_backend.py'));
} finally {
  fs.rmSync(scratch, { recursive: true, force: true });
}
