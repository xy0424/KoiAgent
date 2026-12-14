const { app, BrowserWindow, dialog, ipcMain } = require("electron");
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const readline = require("node:readline");

const REPO_ROOT = path.resolve(__dirname, "..", "..");
const DEFAULT_CONFIG = path.join(REPO_ROOT, "config", "agent.toml");
const PROJECTS_STORE_FILE = () => path.join(app.getPath("userData"), "projects.json");

let mainWindow = null;
let rpcProcess = null;
let lastWorkspace = null;
let nextRpcId = 1;
const pendingRequests = new Map();

function resolvePythonExecutable() {
  if (process.env.CODE_AGENT_PYTHON && fs.existsSync(process.env.CODE_AGENT_PYTHON)) {
    return process.env.CODE_AGENT_PYTHON;
  }
  const isWin = process.platform === "win32";
  if (process.env.CONDA_PREFIX) {
    const condaPy = path.join(
      process.env.CONDA_PREFIX,
      isWin ? "python.exe" : path.join("bin", "python")
    );
    if (fs.existsSync(condaPy)) return condaPy;
  }
  return isWin ? "python" : "python3";
}

function loadSavedProjects() {
  try {
    const raw = fs.readFileSync(PROJECTS_STORE_FILE(), "utf8");
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) {
      return parsed.filter((p) => typeof p === "string" && fs.existsSync(p));
    }
  } catch {
    // First launch or missing file
  }
  return [];
}

function saveProjects(projects) {
  try {
    fs.mkdirSync(path.dirname(PROJECTS_STORE_FILE()), { recursive: true });
    fs.writeFileSync(PROJECTS_STORE_FILE(), JSON.stringify(projects, null, 2), "utf8");
  } catch {
    // Ignore persistence errors
  }
}

function startRpcServer(initialWorkspace) {
  if (rpcProcess) return;
  const pythonBin = resolvePythonExecutable();
  const srcDir = path.join(REPO_ROOT, "src");
  const existingPyPath = process.env.PYTHONPATH || "";
  const pythonPath = existingPyPath ? `${srcDir}${path.delimiter}${existingPyPath}` : srcDir;

  rpcProcess = spawn(
    pythonBin,
    [
      "-m",
      "koi_agent.rpc.server",
      "--config",
      DEFAULT_CONFIG,
      "--workspace",
      initialWorkspace,
    ],
    {
      cwd: REPO_ROOT,
      env: {
        ...process.env,
        PYTHONPATH: pythonPath,
        PYTHONIOENCODING: "utf-8",
      },
      stdio: ["pipe", "pipe", "pipe"],
    }
  );

  const rl = readline.createInterface({ input: rpcProcess.stdout });
  rl.on("line", (line) => {
    const trimmed = line.trim();
    if (!trimmed) return;
    let payload;
    try {
      payload = JSON.parse(trimmed);
    } catch {
      return;
    }
    // The backend sends JSON-RPC notifications with method "event" (see rpc/protocol.py);
    // accept the historical "agent/event" spelling too so a rename cannot silently drop output.
    if ((payload.method === "event" || payload.method === "agent/event") && payload.params) {
      if (mainWindow && !mainWindow.isDestroyed()) {
        mainWindow.webContents.send("agent:event", payload.params);
      }
      return;
    }
    if (payload.id !== undefined && pendingRequests.has(payload.id)) {
      const { resolve, reject } = pendingRequests.get(payload.id);
      pendingRequests.delete(payload.id);
      if (payload.error) {
        reject(new Error(payload.error.message || "RPC error"));
      } else {
        resolve(payload.result);
      }
    }
  });

  rpcProcess.stderr.on("data", (chunk) => {
    const text = chunk.toString("utf8").trim();
    if (text && mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.webContents.send("agent:stderr", text);
    }
  });

  rpcProcess.on("exit", (code) => {
    for (const { reject } of pendingRequests.values()) {
      reject(new Error(`Backend process exited (code ${code ?? "unknown"}).`));
    }
    pendingRequests.clear();
    if (code && mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.webContents.send("agent:event", {
        type: "error",
        text: `后端进程异常退出（退出码 ${code}）`,
      });
    }
    rpcProcess = null;
  });
}

function sendRpc(method, params = {}) {
  if (!rpcProcess || !rpcProcess.stdin.writable) {
    return Promise.reject(new Error("Python RPC backend is not running."));
  }
  const id = nextRpcId++;
  const message = JSON.stringify({ jsonrpc: "2.0", id, method, params }) + "\n";
  return new Promise((resolve, reject) => {
    pendingRequests.set(id, { resolve, reject });
    rpcProcess.stdin.write(message, "utf8");
  });
}

function stopRpcServer() {
  if (!rpcProcess) return;
  const process_ = rpcProcess;
  try {
    if (process_.exitCode === null) sendRpc("shutdown").catch(() => {});
  } catch {
    // A backend that already exited cannot acknowledge shutdown.
  }
  setTimeout(() => {
    if (rpcProcess === process_ && process_.exitCode === null) process_.kill();
  }, 300);
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1320,
    height: 860,
    minWidth: 960,
    minHeight: 620,
    titleBarStyle: process.platform === "darwin" ? "hiddenInset" : "default",
    backgroundColor: "#f8f9fa",
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  const devUrl = process.env.VITE_DEV_SERVER_URL;
  if (devUrl) {
    mainWindow.loadURL(devUrl);
  } else {
    mainWindow.loadFile(path.join(__dirname, "..", "dist", "index.html"));
  }
}

app.whenReady().then(() => {
  const savedProjects = loadSavedProjects();
  if (savedProjects.length > 0) {
    lastWorkspace = savedProjects[0];
    startRpcServer(lastWorkspace);
  }
  createWindow();

  app.on("activate", () => {
    // macOS keeps the app alive after its last window closes; restart backend if a project is active.
    if (!rpcProcess && lastWorkspace) startRpcServer(lastWorkspace);
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => {
  // Only macOS survives window closes; other platforms quit and stop the backend below.
  if (process.platform === "darwin") return;
  stopRpcServer();
  app.quit();
});

app.on("before-quit", () => {
  stopRpcServer();
});

// IPC Handlers
ipcMain.handle("projects:list", () => loadSavedProjects());

ipcMain.handle("projects:pickFolder", async () => {
  const result = await dialog.showOpenDialog(mainWindow, {
    properties: ["openDirectory"],
    title: "选择项目文件夹",
  });
  if (result.canceled || !result.filePaths.length) return null;
  const chosen = result.filePaths[0];
  const existing = loadSavedProjects();
  const updated = [chosen, ...existing.filter((p) => p !== chosen)];
  saveProjects(updated);
  return { chosen, projects: updated };
});

ipcMain.handle("projects:remove", (_event, targetPath) => {
  const updated = loadSavedProjects().filter((p) => p !== targetPath);
  saveProjects(updated);
  return updated;
});

ipcMain.handle("rpc:call", async (_event, method, params) => {
  const safeParams = params || {};
  if (method === "workspace/open" && !rpcProcess && typeof safeParams.workspace === "string") {
    lastWorkspace = safeParams.workspace;
    startRpcServer(lastWorkspace);
    await sendRpc("initialize", {});
  }
  const result = await sendRpc(method, safeParams);
  // Remember the active project so a restarted backend reopens the same workspace.
  if (method === "workspace/open" && typeof result?.workspace === "string") {
    lastWorkspace = result.workspace;
  }
  return result;
});
