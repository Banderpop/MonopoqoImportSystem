(() => {
  if (window.__monopoqoBridgeLoaded) {
    return;
  }
  window.__monopoqoBridgeLoaded = true;

  const STORAGE_KEY = "monopoqo_last_order";
  let busy = false;
  let statusTimer = null;

  const widget = document.createElement("div");
  widget.id = "monopoqo-bridge-widget";
  widget.innerHTML = `
    <div id="monopoqo-bridge-status"></div>
    <button id="monopoqo-bridge-button" type="button">打开订单后导入</button>
    <span id="monopoqo-bridge-settings">设置</span>
  `;
  document.documentElement.appendChild(widget);

  const button = widget.querySelector("#monopoqo-bridge-button");
  const status = widget.querySelector("#monopoqo-bridge-status");
  const settings = widget.querySelector("#monopoqo-bridge-settings");

  function setStatus(text, kind = "info") {
    status.textContent = text || "";
    status.className = kind === "success" ? "is-success" : kind === "error" ? "is-error" : "";
    if (statusTimer) {
      clearTimeout(statusTimer);
      statusTimer = null;
    }
    if (text && kind !== "error") {
      statusTimer = setTimeout(() => {
        status.textContent = "";
        status.className = "";
      }, 7000);
    }
  }

  function setBusy(value, label) {
    busy = value;
    button.disabled = value;
    if (value) {
      button.textContent = label || "正在导入...";
      button.classList.remove("is-idle");
    } else {
      updateAvailability();
    }
  }

  function cleanOrderNumber(value) {
    return String(value || "")
      .replace(/^#/, "")
      .replace(/订单号[:：]?/g, "")
      .trim();
  }

  function readLastOrder() {
    try {
      const raw = sessionStorage.getItem(STORAGE_KEY);
      if (!raw) return null;
      const value = JSON.parse(raw);
      if (value && (value.id || value.number)) {
        return { id: value.id || null, number: cleanOrderNumber(value.number) };
      }
    } catch {
      // Ignore malformed session storage.
    }
    return null;
  }

  function saveLastOrder(id, number) {
    if (!id && !number) return;
    try {
      sessionStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({ id: id || null, number: cleanOrderNumber(number) })
      );
    } catch {
      // Ignore storage failures.
    }
  }

  function readOrderNumberFromModal() {
    const root = document.querySelector(".order-detail-root");
    if (!root) return "";
    for (const label of root.querySelectorAll("dt")) {
      if (/订单号|order\s*number/i.test(label.textContent || "")) {
        const value = label.nextElementSibling;
        if (value) {
          const text = cleanOrderNumber(value.textContent || "");
          if (text) return text;
        }
      }
    }
    const body = root.querySelector(".modal-body");
    const text = body?.innerText || "";
    const match = text.match(/\b[A-F0-9]{4}(?:-[A-F0-9]{4}){3}\b/i);
    return match ? match[0] : "";
  }

  function currentOrder() {
    const last = readLastOrder();
    if (last?.id) {
      return last;
    }
    const modalNumber = readOrderNumberFromModal();
    if (modalNumber) {
      return { id: null, number: modalNumber };
    }
    return last;
  }

  function hasOrderModal() {
    return Boolean(document.querySelector(".order-detail-root"));
  }

  function updateAvailability() {
    if (busy) return;
    const order = currentOrder();
    const modal = hasOrderModal();
    const enabled = modal || Boolean(order?.id);
    const text = enabled ? "导入 Blender" : "打开订单后导入";
    if (button.textContent !== text) {
      button.textContent = text;
    }
    if (enabled) {
      if (button.classList.contains("is-idle")) {
        button.classList.remove("is-idle");
      }
      const title = order?.number ? `导入订单 ${order.number}` : "导入当前订单";
      if (button.title !== title) button.title = title;
    } else {
      if (!button.classList.contains("is-idle")) {
        button.classList.add("is-idle");
      }
      if (button.title !== "先在订单列表中点开一个订单") {
        button.title = "先在订单列表中点开一个订单";
      }
    }
  }

  async function triggerImport() {
    if (busy) return;
    const order = currentOrder();
    if (!order || (!order.id && !order.number)) {
      setStatus("请先在订单列表中点开一个订单，再点击导入", "error");
      return;
    }
    setBusy(true, "正在读取订单...");
    setStatus("正在读取订单和文件列表...");
    try {
      let adminToken = "";
      try {
        adminToken = localStorage.getItem("admin_token") || "";
      } catch {
        adminToken = "";
      }
      if (!adminToken || adminToken === "null") {
        throw new Error("没有找到 Monopoqo 登录 token，请刷新页面并重新登录");
      }
      const response = await chrome.runtime.sendMessage({
        type: "monopoqo-import",
        orderId: order.id,
        orderNumber: order.number,
        adminToken,
      });
      if (!response?.ok) {
        throw new Error(response?.error || "导入失败");
      }
      setBusy(false);
      setStatus(
        `已发送 ${response.order_number || order.number || "订单"}：${response.models || 0} 个模型，${response.images || 0} 张参考图`,
        "success"
      );
    } catch (error) {
      setBusy(false);
      setStatus(error?.message || String(error) || "导入失败", "error");
    }
  }

  button.addEventListener("click", triggerImport);
  settings.addEventListener("click", () => {
    try {
      const result = chrome.runtime.sendMessage({ type: "monopoqo-open-options" });
      if (result && typeof result.catch === "function") {
        result.catch(() => {});
      }
    } catch {
      // The extension may have been reloaded.
    }
  });

  document.addEventListener(
    "click",
    (event) => {
      const target = event.target;
      if (!(target instanceof Element)) return;
      const row = target.closest("tr[data-order-id]");
      if (!row) return;
      const id = row.getAttribute("data-order-id");
      const number = row.getAttribute("data-order-number") || "";
      if (id || number) {
        saveLastOrder(id, number);
        updateAvailability();
      }
    },
    true
  );

  chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (message?.type === "monopoqo-status") {
      setStatus(message.text || "", message.kind || "info");
      if (message.kind === "success" || message.kind === "error") {
        setBusy(false);
      }
      sendResponse?.({ ok: true });
      return false;
    }
    if (message?.type === "monopoqo-trigger") {
      triggerImport();
      sendResponse?.({ ok: true });
      return false;
    }
    return false;
  });

  let lastModalSeen = hasOrderModal();
  let lastUploadError = "";

  async function checkPendingUpload() {
    if (busy) return;
    let adminToken = "";
    try {
      adminToken = localStorage.getItem("admin_token") || "";
    } catch {
      adminToken = "";
    }
    try {
      const response = await chrome.runtime.sendMessage({
        type: "monopoqo-check-upload",
        adminToken,
      });
      if (response?.uploaded) {
        lastUploadError = "";
        setBusy(false);
        setStatus(
          `上传成功：${response.file_name || "模型"}，刷新订单页面即可看到`,
          "success"
        );
        return;
      }
      if (response?.error && response.error !== lastUploadError) {
        lastUploadError = response.error;
        if (!response.waiting && !response.silent) {
          setStatus(response.error, "error");
        }
      }
    } catch {
      // Extension context can be invalidated while reloading.
    }
  }

  const observer = new MutationObserver(() => {
    const modal = hasOrderModal();
    if (modal !== lastModalSeen) {
      lastModalSeen = modal;
      updateAvailability();
    }
  });
  observer.observe(document.documentElement, { childList: true, subtree: true });

  updateAvailability();
  setTimeout(checkPendingUpload, 2500);
  setInterval(checkPendingUpload, 5000);
})();
