const EXPORT_PAGE = "export.html";

async function openExportPage(active = true, manual = false) {
  const url =
    chrome.runtime.getURL(EXPORT_PAGE) + (manual ? "?manual=1" : "");
  return new Promise((resolve, reject) => {
    chrome.tabs.create({ url, active }, (tab) => {
      if (chrome.runtime.lastError) {
        reject(new Error(chrome.runtime.lastError.message));
        return;
      }
      resolve(tab);
    });
  });
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (!message || typeof message !== "object") {
    return false;
  }

  if (message.type === "monopoqo-prepare-export") {
    const adminToken = String(message.adminToken || "").trim();
    let orders = [];
    if (Array.isArray(message.orders)) {
      orders = message.orders
        .map((item) => ({
          orderId: item?.id || item?.orderId || null,
          orderNumber: String(item?.number || item?.orderNumber || "").replace(/^#/, "").trim(),
        }))
        .filter((item) => item.orderId || item.orderNumber);
    } else {
      const orderId = message.orderId || null;
      const orderNumber = String(message.orderNumber || "").replace(/^#/, "").trim();
      if (orderId || orderNumber) orders = [{ orderId, orderNumber }];
    }

    if (!orders.length) {
      sendResponse({ ok: false, error: "缺少订单信息，请刷新订单页面" });
      return false;
    }
    if (orders.length > 100) {
      sendResponse({ ok: false, error: "一次最多导出 100 个订单" });
      return false;
    }
    if (!adminToken) {
      sendResponse({ ok: false, error: "缺少登录 token，请刷新订单页面" });
      return false;
    }

    chrome.storage.local
      .get({ exportFolderName: "" })
      .then(async (stored) => {
        const auto = Boolean(stored.exportFolderName);
        await chrome.storage.session.set({
          pendingExport: {
            orders,
            adminToken,
            createdAt: Date.now(),
            auto,
            sourceTabId: sender?.tab?.id || null,
          },
        });
        const tab = await openExportPage(!auto);
        await chrome.storage.session.set({ exportTabId: tab?.id || null });
        return auto;
      })
      .then((auto) => sendResponse({ ok: true, auto }))
      .catch((error) => sendResponse({ ok: false, error: error.message || String(error) }));
    return true;
  }

  if (message.type === "monopoqo-hub-session") {
    fetch("http://127.0.0.1:8790/api/session", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(message.payload || {}),
    })
      .then(async (response) => {
        const data = await response.json().catch(() => null);
        sendResponse({ ok: response.ok && data?.ok !== false, data });
      })
      .catch((error) => sendResponse({ ok: false, error: error.message }));
    return true;
  }

  if (message.type === "monopoqo-hub-models") {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 28000);
    fetch("http://127.0.0.1:8790/api/models", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(message.payload || {}),
      signal: controller.signal,
    })
      .then(async (response) => {
        const text = await response.text();
        let data = null;
        try {
          data = text ? JSON.parse(text) : null;
        } catch {
          data = null;
        }
        if (!response.ok || data?.ok === false) {
          sendResponse({
            ok: false,
            error: data?.error || `Hub HTTP ${response.status}`,
            code: data?.code || "",
            data,
          });
          return;
        }
        sendResponse({ ok: true, data });
      })
      .catch((error) =>
        sendResponse({
          ok: false,
          error:
            error?.name === "AbortError"
              ? "读取模型版本超时"
              : `连不上 Monopoqo Hub：${error.message}`,
        })
      )
      .finally(() => clearTimeout(timer));
    return true;
  }

  if (message.type === "monopoqo-hub-import") {
    fetch("http://127.0.0.1:8790/api/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(message.payload || {}),
    })
      .then(async (response) => {
        const text = await response.text();
        let data = null;
        try {
          data = text ? JSON.parse(text) : null;
        } catch {
          data = null;
        }
        if (!response.ok || data?.ok === false) {
          sendResponse({
            ok: false,
            error: data?.error || `Hub HTTP ${response.status}`,
            code: data?.code || "",
            data,
          });
          return;
        }
        sendResponse({ ok: true, data });
      })
      .catch((error) =>
        sendResponse({ ok: false, error: `连不上 Monopoqo Hub：${error.message}` })
      );
    return true;
  }

  if (message.type === "monopoqo-open-export-page") {
    openExportPage()
      .then(() => sendResponse({ ok: true }))
      .catch((error) => sendResponse({ ok: false, error: error.message || String(error) }));
    return true;
  }

  if (message.type === "monopoqo-focus-export") {
    chrome.storage.session
      .get({ exportTabId: null })
      .then(
        (data) =>
          new Promise((resolve) => {
            if (!data.exportTabId) {
              openExportPage(true, true).then(resolve).catch(() => resolve(null));
              return;
            }
            chrome.tabs.update(data.exportTabId, { active: true }, () => {
              if (chrome.runtime.lastError) {
                openExportPage(true, true).then(resolve).catch(() => resolve(null));
                return;
              }
              resolve(true);
            });
          })
      )
      .then(() => sendResponse({ ok: true }))
      .catch((error) => sendResponse({ ok: false, error: error.message || String(error) }));
    return true;
  }

  if (message.type === "monopoqo-export-result") {
    const sourceTabId = message.sourceTabId;
    if (sourceTabId) {
      chrome.tabs.sendMessage(
        sourceTabId,
        {
          type: "monopoqo-export-status",
          text: message.message || "",
          kind: message.ok ? "success" : "error",
        },
        () => void chrome.runtime.lastError
      );
    }
    sendResponse({ ok: true });
    return false;
  }

  return false;
});
