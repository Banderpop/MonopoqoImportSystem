const importButton = document.querySelector("#import");
const settingsButton = document.querySelector("#settings");
const bridge = document.querySelector("#bridge");
const status = document.querySelector("#status");

function setStatus(text, kind = "") {
  status.textContent = text || "";
  status.className = kind;
}

async function refreshBridge() {
  try {
    const response = await chrome.runtime.sendMessage({ type: "monopoqo-test-bridge" });
    if (response?.ok) {
      bridge.textContent = `Blender 桥接：ONLINE (${response.health?.port || "?"})`;
      bridge.className = "ok";
      importButton.disabled = false;
    } else {
      bridge.textContent = `Blender 桥接：OFFLINE`;
      bridge.className = "err";
      setStatus(response?.error || "请先启动 Blender 里的 Monopoqo Bridge", "err");
      importButton.disabled = true;
    }
  } catch (error) {
    bridge.textContent = "Blender 桥接：OFFLINE";
    bridge.className = "err";
    setStatus(String(error), "err");
    importButton.disabled = true;
  }
}

async function getActiveTab() {
  const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
  return tabs[0] || null;
}

importButton.addEventListener("click", async () => {
  const tab = await getActiveTab();
  if (!tab?.id || !/order\.monopoqo\.com/.test(tab.url || "")) {
    setStatus("请先打开 order.monopoqo.com 并点开一个订单", "err");
    return;
  }
  try {
    await chrome.tabs.sendMessage(tab.id, { type: "monopoqo-trigger" });
    setStatus("已发送到页面，请看页面右下角状态", "ok");
    setTimeout(() => window.close(), 1200);
  } catch (error) {
    setStatus("页面脚本未加载，请刷新订单页面", "err");
  }
});

settingsButton.addEventListener("click", () => {
  chrome.runtime.openOptionsPage();
});

refreshBridge();
