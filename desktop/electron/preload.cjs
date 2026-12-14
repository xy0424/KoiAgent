const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("codeAgent", {
  listProjects: () => ipcRenderer.invoke("projects:list"),
  pickFolder: () => ipcRenderer.invoke("projects:pickFolder"),
  removeProject: (targetPath) => ipcRenderer.invoke("projects:remove", targetPath),
  rpc: (method, params) => ipcRenderer.invoke("rpc:call", method, params),
  onEvent: (callback) => {
    const listener = (_event, payload) => callback(payload);
    ipcRenderer.on("agent:event", listener);
    return () => ipcRenderer.removeListener("agent:event", listener);
  },
  onStderr: (callback) => {
    const listener = (_event, text) => callback(text);
    ipcRenderer.on("agent:stderr", listener);
    return () => ipcRenderer.removeListener("agent:stderr", listener);
  },
});
