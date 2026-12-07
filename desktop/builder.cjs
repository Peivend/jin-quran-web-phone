const fs = require('node:fs');
const path = require('node:path');

// Electron Builder treats an empty certificate path as the current directory.
for (const name of ['CSC_LINK', 'WIN_CSC_LINK']) {
  if (process.env[name] === '') delete process.env[name];
}

const target = process.env.JIN_DESKTOP_TARGET || `${process.platform}-${process.arch}`;
const staged = path.join('stage', target);
const updatesRepo = process.env.JIN_DESKTOP_UPDATES_REPO;
if (updatesRepo && !/^[\w.-]+\/[\w.-]+$/.test(updatesRepo)) {
  throw new Error('JIN_DESKTOP_UPDATES_REPO must be a public GitHub owner/repository.');
}
if (!fs.existsSync(path.join(__dirname, staged, 'backend', 'desktop_backend.py'))) {
  throw new Error(`Desktop resources for ${target} are missing. Run npm run stage first.`);
}

module.exports = {
  appId: 'app.jinquran.desktop',
  productName: 'The Covenant Scroll',
  icon: path.resolve(__dirname, '../main_app/quran_advisor/web/assets/logo.png'),
  files: ['main.cjs'],
  extraResources: [{ from: staged, to: 'jin' }],
  artifactName: 'The-Covenant-Scroll-${version}-${os}-${arch}.${ext}',
  publish: updatesRepo ? {
    provider: 'generic',
    url: `https://github.com/${updatesRepo}/releases/latest/download/`,
    channel: target === 'darwin-arm64' ? 'latest-arm64' : 'latest',
  } : null,
  toolsets: { nsis: process.platform === 'win32' ? '0.0.0' : '1.2.1', appimage: '1.0.3' },
  mac: {
    target: updatesRepo ? ['dmg', 'zip'] : 'dmg',
    category: 'public.app-category.reference',
    identity: process.env.CSC_LINK ? undefined : '-',
    hardenedRuntime: Boolean(process.env.CSC_LINK),
  },
  win: {
    target: 'nsis',
    signAndEditExecutable: Boolean(process.env.WIN_CSC_LINK || process.env.CSC_LINK),
    ...(process.env.JIN_DESKTOP_WINDOWS_PUBLISHER && {
      signtoolOptions: { publisherName: process.env.JIN_DESKTOP_WINDOWS_PUBLISHER },
    }),
  },
  linux: { target: ['AppImage', 'deb'], category: 'Education', maintainer: 'Peivend' },
  deb: {
    publish: null,
    compression: 'gz',
    depends: [
      'libgtk-3-0', 'libnotify4', 'libnss3', 'libxss1', 'libxtst6', 'xdg-utils',
      'libatspi2.0-0', 'libuuid1', 'libsecret-1-0', 'libasound2',
      'libc6 (>= 2.34)', 'libstdc++6 (>= 12)', 'libgomp1', 'libssl3 | libssl3t64',
    ],
  },
};
