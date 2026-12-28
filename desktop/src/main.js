const { app, BrowserWindow, Menu, Tray, dialog, ipcMain, net, session, shell } = require('electron');
const fs = require('fs');
const path = require('path');

const ORIGIN = 'https://web.telegram.org';
const START = ORIGIN + '/k/';
const ICON = path.join(__dirname, 'icon.png');
const listFile = () => path.join(app.getPath('userData'), 'hidden-people.json');
const versionFile = () => path.join(app.getPath('userData'), 'latest-version.json');
// Published releases only: drafts never show here.
const RELEASES_API = 'https://api.github.com/repos/kozakusek/Epigram/releases/latest';
const DAY = 24 * 60 * 60 * 1000;

let win = null;
let tray = null;
let quitting = false;

const isTelegram = (url) => {
  try { return new URL(url).origin === ORIGIN; } catch { return false; }
};
const openOutside = (url) => {
  if (/^(https?|mailto):/i.test(url)) shell.openExternal(url);
};

function show() {
  if (!win) return createWindow();
  if (win.isMinimized()) win.restore();
  win.show();
  win.focus();
}

function createWindow() {
  win = new BrowserWindow({
    width: 1200, height: 800, minWidth: 380, minHeight: 500,
    title: 'Epigram', icon: ICON, backgroundColor: '#212121',
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, sandbox: true, nodeIntegration: false },
  });
  const page = win.webContents;

  // Only Telegram Web stays in this window; every other link goes to the normal browser.
  page.setWindowOpenHandler(({ url }) => { openOutside(url); return { action: 'deny' }; });
  page.on('will-navigate', (event) => {
    if (!isTelegram(event.url)) { event.preventDefault(); openOutside(event.url); }
  });
  page.on('did-fail-load', async (event, code, text, url, isMainFrame) => {
    if (!isMainFrame || code === -3) return;
    const { response } = await dialog.showMessageBox(win, {
      type: 'warning', message: 'Cannot connect to Telegram Web', detail: text,
      buttons: ['Try again', 'Quit'], cancelId: 1,
    });
    if (response === 0) win.loadURL(START); else { quitting = true; app.quit(); }
  });

  // Closing the window hides the app in the tray, so notifications keep coming.
  win.on('close', (event) => {
    if (!quitting && tray) { event.preventDefault(); win.hide(); }
  });
  win.on('closed', () => { win = null; });
  win.loadURL(START);
}

function setMenus() {
  const openList = () => { show(); win.webContents.send('list:open'); };
  const quit = () => { quitting = true; app.quit(); };
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    { label: 'Epigram', submenu: [
      { label: 'Hidden people', accelerator: 'CmdOrCtrl+Shift+H', click: openList },
      { label: 'Reload', accelerator: 'CmdOrCtrl+R', click: () => win && win.reload() },
      { type: 'separator' },
      { label: 'Quit', accelerator: 'CmdOrCtrl+Q', click: quit },
    ] },
    { label: 'Edit', submenu: [
      { label: 'Undo', role: 'undo' }, { label: 'Redo', role: 'redo' }, { type: 'separator' },
      { label: 'Cut', role: 'cut' }, { label: 'Copy', role: 'copy' }, { label: 'Paste', role: 'paste' },
      { label: 'Select all', role: 'selectAll' },
    ] },
    { label: 'View', submenu: [
      { label: 'Zoom in', role: 'zoomIn' }, { label: 'Zoom out', role: 'zoomOut' }, { label: 'Actual size', role: 'resetZoom' },
      { label: 'Full screen', role: 'togglefullscreen' },
    ] },
  ]));
  try {
    tray = new Tray(ICON);
    tray.setToolTip('Epigram');
    tray.setContextMenu(Menu.buildFromTemplate([
      { label: 'Open', click: show }, { label: 'Hidden people', click: openList }, { type: 'separator' }, { label: 'Quit', click: quit },
    ]));
    tray.on('click', show);
  } catch { tray = null; } // without a tray, closing the window quits
}

// The newest published version, such as "1.2.0", or '' if there is none. GitHub is asked at most once a
// day; the page asks only while "Tell me when a new version is out" is on.
let asking = null;
let failedAt = 0;
function latestVersion() {
  let saved = {};
  try { saved = JSON.parse(fs.readFileSync(versionFile(), 'utf8')); } catch { /* not asked yet */ }
  const known = typeof saved.version === 'string' ? saved.version : '';
  if (Date.now() - (saved.checked || 0) < DAY || Date.now() - failedAt < DAY / 24) return Promise.resolve(known);
  asking = asking || (async () => {
    try {
      const response = await net.fetch(RELEASES_API, { headers: { Accept: 'application/vnd.github+json' } });
      if (!response.ok && response.status !== 404) throw new Error('HTTP ' + response.status);
      // 404: nothing is published yet.
      const tag = response.ok ? String((await response.json()).tag_name || '') : '';
      const version = tag.replace(/^v/, '');
      fs.writeFileSync(versionFile(), JSON.stringify({ version, checked: Date.now() }));
      return version;
    } catch {
      failedAt = Date.now(); // offline: try again in an hour
      return known;
    } finally {
      asking = null;
    }
  })();
  return asking;
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.setAppUserModelId('local.epigram.desktop');
  app.on('second-instance', show);
  app.on('before-quit', () => { quitting = true; });
  app.on('window-all-closed', () => app.quit());
  app.on('activate', show);

  const trusted = (event) => event.senderFrame && isTelegram(event.senderFrame.url);
  ipcMain.on('list:get', (event) => {
    let text = '';
    try { if (trusted(event)) text = fs.readFileSync(listFile(), 'utf8'); } catch { /* first start */ }
    event.returnValue = text;
  });
  ipcMain.on('window:show', (event) => { if (trusted(event)) show(); });
  ipcMain.handle('version:latest', (event) => (trusted(event) ? latestVersion() : ''));
  ipcMain.on('list:set', (event, text) => {
    if (!trusted(event) || typeof text !== 'string') return;
    try {
      const temp = listFile() + '.tmp';
      fs.writeFileSync(temp, text);
      fs.renameSync(temp, listFile());
    } catch (error) {
      dialog.showErrorBox('Could not save the list', error.message);
    }
  });

  app.whenReady().then(() => {
    const allowed = new Set(['notifications', 'media', 'fullscreen', 'clipboard-sanitized-write', 'clipboard-read', 'persistent-storage']);
    session.defaultSession.setPermissionRequestHandler((contents, permission, done, details) =>
      done(isTelegram(details.requestingUrl || contents.getURL()) && allowed.has(permission)));
    setMenus();
    createWindow();
  });
}
