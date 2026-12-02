const DEFAULT_PORT = 8787;
const portInput = document.querySelector("#port");
const tokenInput = document.querySelector("#token");
const status = document.querySelector("#status");
const saveButton = document.querySelector("#save");
const testButton = document.querySelector("#test");

function setStatus(text, kind = "") {
  status.textContent = text || "";
  status.className = kind;
}

async function load() {
  const stored = await chrome.storage.local.get({ port: DEFAULT_PORT, token: "" });
  portInput.value = stored.port || DEFAULT_PORT;
  tokenInput.value = stored.token || "";
}

async function save() {
  const port = Number(portInput.value);
  if (!Number.isFinite(port) || port < 1024 || port > 65535) {
    setStatus("端口必须在 1024 到 65535 之间", "err");
    return;
  }
  const token = tokenInput.value.trim();
  await chrome.storage.local.set({ port, token });
  setStatus("已保存", "ok");
}

async function test() {
  await save();
  setStatus("正在测试...");
  try {
    const response = await chrome.runtime.sendMessage({ type: "monopoqo-test-bridge" });
    if (response?.ok) {
      setStatus(`Blender 桥接在线：127.0.0.1:${response.health?.port || portInput.value}`, "ok");
    } else {
      setStatus(response?.error || "连接失败", "err");
    }
  } catch (error) {
    setStatus(String(error), "err");
  }
}

saveButton.addEventListener("click", save);
testButton.addEventListener("click", test);
load().catch((error) => setStatus(String(error), "err"));
