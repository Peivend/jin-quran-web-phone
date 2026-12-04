const { app, BrowserWindow, dialog, Menu, MenuItem, shell } = require('electron');
const { spawn } = require('node:child_process');
const { randomBytes } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const readline = require('node:readline');

// Keep the original data directory when the displayed app name changes.
if (!app.commandLine.hasSwitch('user-data-dir')) {
  const dataPath = path.join(app.getPath('appData'), 'jin-quran-desktop');
  fs.mkdirSync(dataPath, { recursive: true });
  app.setPath('userData', dataPath);
}
app.setName('The Covenant Scroll');

let window;
let backend;
let closing = false;
let origin;
let failed = false;
let updater;
let updateReady = false;
let applyingUpdate = false;

function startUpdates() {
  if (!app.isPackaged || !fs.existsSync(path.join(process.resourcesPath, 'app-update.yml'))) return;
  if (process.platform === 'linux' && !process.env.APPIMAGE) return;

  ({ autoUpdater: updater } = require('electron-updater'));
  updater.autoInstallOnAppQuit = false;
  updater.autoRunAppAfterInstall = process.platform === 'darwin';
  // The latest GitHub release URL serves the new assets, not older blockmaps.
  updater.disableDifferentialDownload = true;
  updater.on('error', error => {
    console.warn('Desktop update failed:', error.message);
    if (applyingUpdate) app.quit();
  });
  updater.on('update-downloaded', () => { updateReady = true; });
  const check = () => {
    if (!closing && !updateReady) void updater.checkForUpdates().catch(() => {});
  };
  check();
  setInterval(check, 4 * 60 * 60 * 1000).unref();
}

function finishQuit() {
  if (updateReady && !failed) {
    updateReady = false;
    applyingUpdate = true;
    updater.quitAndInstall(true, false);
  } else {
    app.quit();
  }
}

const webPath = app.isPackaged
  ? path.join(process.resourcesPath, 'jin', 'backend', 'web')
  : path.resolve(__dirname, '../main_app/quran_advisor/web');

function showError(message, state) {
  if (closing || failed) return;
  failed = true;
  const options = {
    type: 'error',
    title: 'The Covenant Scroll',
    message: 'The Covenant Scroll could not start or keep running.',
    detail: String(message).slice(0, 1500),
    buttons: ['Quit', 'Open logs folder'],
  };
  const choice = window && !window.isDestroyed()
    ? dialog.showMessageBoxSync(window, options) : dialog.showMessageBoxSync(options);
  if (choice === 1) void shell.openPath(state);
  app.quit();
}

async function start() {
  const state = app.getPath('userData');
  fs.mkdirSync(state, { recursive: true });
  const token = randomBytes(32).toString('hex');
  const icon = path.join(webPath, 'assets', 'logo.png');
  app.dock?.setIcon(icon);
  window = new BrowserWindow({
    title: 'The Covenant Scroll', width: 1280, height: 900, minWidth: 700, minHeight: 540,
    icon,
    backgroundColor: '#050810',
    webPreferences: { sandbox: true, contextIsolation: true, nodeIntegration: false },
  });

  window.webContents.on('will-navigate', event => {
    const destination = new URL(event.url);
    if (destination.origin === origin) return;
    event.preventDefault();
    if (['https:', 'http:'].includes(destination.protocol)) void shell.openExternal(event.url);
  });
  window.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//i.test(url)) void shell.openExternal(url);
    return { action: 'deny' };
  });
  window.webContents.session.webRequest.onBeforeSendHeaders(
    { urls: ['http://127.0.0.1/*'] }, (details, callback) => {
      if (new URL(details.url).origin === origin) {
        details.requestHeaders.Authorization = `Bearer ${token}`;
      }
      callback({ requestHeaders: details.requestHeaders });
    }
  );

  await window.loadFile(path.join(webPath, 'startup.html'));
  const resources = app.isPackaged ? path.join(process.resourcesPath, 'jin')
    : path.join(__dirname, 'stage', `${process.platform}-${process.arch}`);
  const python = path.join(resources, 'python', process.platform === 'win32' ? 'python.exe' : 'bin/python3');
  const entry = app.isPackaged
    ? path.join(resources, 'backend', 'desktop_backend.py') : path.join(__dirname, 'backend.py');
  const args = ['-I', '-B', '-u', entry, resources, state];
  if (!app.isPackaged) {
    if (!fs.existsSync(python)) throw new Error('Run npm run stage in the desktop directory first.');
    args.push(path.resolve(__dirname, '../main_app/quran_advisor'));
    const menu = Menu.getApplicationMenu() || new Menu();
    menu.append(new MenuItem({
      label: 'Developer',
      submenu: [{
        label: 'Reload Source',
        accelerator: 'CommandOrControl+Shift+L',
        click: () => {
          if (closing) return;
          app.relaunch();
          app.quit();
        },
      }],
    }));
    Menu.setApplicationMenu(menu);
  }
  backend = spawn(python, args, {
    cwd: state, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'],
    env: { ...process.env, QURAN_ADVISOR_APP_API_TOKEN: token },
  });
  const log = fs.createWriteStream(path.join(state, 'desktop.log'), { flags: 'w' });
  log.on('error', () => {});
  backend.stderr.pipe(log);
  backend.stdin.on('error', () => {});
  backend.on('error', error => showError(error.message, state));
  backend.on('close', code => {
    backend = undefined;
    if (closing) finishQuit();
    else showError(`The background service exited (code ${code}). See desktop.log.`, state);
  });
  readline.createInterface({ input: backend.stdout }).on('line', line => {
    if (closing || failed || window.isDestroyed()) return;
    let message;
    try {
      message = JSON.parse(line);
    } catch {
      return;
    }
    if (message.error) {
      showError(message.error, state);
    } else if (message.url) {
      origin = new URL(message.url).origin;
      window.loadURL(message.url).catch(error => showError(error.message, state));
    } else if (message.status && !origin) {
      void window.webContents.executeJavaScript(`
        document.getElementById('status').textContent = ${JSON.stringify(message.status)};
        document.getElementById('progress').hidden = ${typeof message.progress !== 'number'};
        document.getElementById('progress').value = ${Number(message.progress) || 0};
      `).catch(() => {});
    }
  });
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (!window || window.isDestroyed()) return;
    if (window.isMinimized()) window.restore();
    window.focus();
  });
  app.whenReady().then(start).then(startUpdates)
    .catch(error => showError(error.message, app.getPath('userData')));
  app.on('window-all-closed', () => app.quit());
  app.on('before-quit', event => {
    if (!backend) {
      if (updateReady && !failed) {
        event.preventDefault();
        finishQuit();
      }
      return;
    }
    event.preventDefault();
    if (closing) return;
    closing = true;
    backend.stdin.end();
    setTimeout(() => backend?.kill(), 25000).unref();
  });
}
