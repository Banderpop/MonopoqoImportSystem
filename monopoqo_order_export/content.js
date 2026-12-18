(() => {
  if (window.__monopoqoExporterLoaded) {
    return;
  }
  window.__monopoqoExporterLoaded = true;

  const STORAGE_KEY = "monopoqo_export_order";
  const DEST_KEY = "monopoqo_destination";
  const DESTINATIONS = ["local", "blender", "zbrush"];
  const DEST_LABELS = { local: "本地", blender: "Blender", zbrush: "ZBrush" };

  let busy = false;
  let statusTimer = null;
  let canOpenExport = false;
  let destination = "local";
  try {
    const saved = localStorage.getItem(DEST_KEY);
    if (DESTINATIONS.includes(saved)) destination = saved;
  } catch {
    destination = "local";
  }
  let lastModalSeen = Boolean(document.querySelector(".order-detail-root"));
  let lastRowCount = -1;

  const widget = document.createElement("div");
  widget.id = "monopoqo-export-widget";
  widget.innerHTML = `
    <div id="monopoqo-export-status"></div>
    <div id="monopoqo-dest-row">
      <button id="monopoqo-dest-prev" class="dest-arrow" type="button">‹</button>
      <button id="monopoqo-dest-label" class="dest-label" type="button">本地</button>
      <button id="monopoqo-dest-next" class="dest-arrow" type="button">›</button>
    </div>
    <button id="monopoqo-export-page" class="secondary" type="button">导出本页全部订单</button>
    <button id="monopoqo-export-button" type="button">打开订单后导出</button>
    <div id="monopoqo-model-picker" hidden></div>
  `;
  document.documentElement.appendChild(widget);

  const button = widget.querySelector("#monopoqo-export-button");
  const pageButton = widget.querySelector("#monopoqo-export-page");
  const status = widget.querySelector("#monopoqo-export-status");
  const destLabel = widget.querySelector("#monopoqo-dest-label");
  const destPrev = widget.querySelector("#monopoqo-dest-prev");
  const destNext = widget.querySelector("#monopoqo-dest-next");
  const modelPicker = widget.querySelector("#monopoqo-model-picker");
  let modelItems = null;
  let modelSelections = new Map();
  let modelLoadSequence = 0;
  let modelLoading = false;
  let lastPickerKey = "";
  let pickerTimer = null;

  function setStatus(text, kind = "info") {
    status.textContent = text || "";
    status.className =
      (kind === "success" ? "is-success" : kind === "error" ? "is-error" : "") +
      (canOpenExport ? " can-open" : "");
    status.title = canOpenExport ? "点击查看导出详情" : "";
    if (statusTimer) {
      clearTimeout(statusTimer);
      statusTimer = null;
    }
    if (text && kind !== "error") {
      statusTimer = setTimeout(() => {
        status.textContent = "";
        status.className = "";
      }, 8000);
    }
  }

  function setBusy(value) {
    busy = value;
    button.disabled = value;
    pageButton.disabled = value;
    destPrev.disabled = value;
    destNext.disabled = value;
    modelPicker.style.pointerEvents = value ? "none" : "";
    if (value) {
      button.textContent = "正在准备...";
    } else {
      updateAvailability();
    }
  }

  function readAdminToken() {
    try {
      return localStorage.getItem("admin_token") || "";
    } catch {
      return "";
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
      // Ignore malformed storage.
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
    if (last?.id) return last;
    const modalNumber = readOrderNumberFromModal();
    if (modalNumber) return { id: null, number: modalNumber };
    return last;
  }

  function hasOrderModal() {
    return Array.from(document.querySelectorAll(".order-detail-root")).some(
      (root) => {
        if (root.hidden || root.getAttribute("aria-hidden") === "true") {
          return false;
        }
        const style = getComputedStyle(root);
        if (
          style.display === "none" ||
          style.visibility === "hidden" ||
          style.opacity === "0"
        ) {
          return false;
        }
        return root.getClientRects().length > 0;
      }
    );
  }

  function collectPageOrders() {
    const rows = Array.from(document.querySelectorAll("tr[data-order-id]"));
    const seen = new Set();
    const orders = [];
    for (const row of rows) {
      const id = row.getAttribute("data-order-id");
      const number = row.getAttribute("data-order-number") || "";
      if (!id && !number) continue;
      const key = String(id || number);
      if (seen.has(key)) continue;
      seen.add(key);
      orders.push({ id, number: cleanOrderNumber(number) });
    }
    return orders;
  }

  function updateAvailability() {
    if (busy) return;
    const order = currentOrder();
    const enabled = hasOrderModal() || Boolean(order?.id || order?.number);
    let text;
    if (!enabled) {
      text =
        destination === "local"
          ? "打开订单后导出"
          : `打开订单后导入 ${DEST_LABELS[destination]}`;
    } else {
      text = destination === "local" ? "导出订单" : `导入 ${DEST_LABELS[destination]}`;
    }
    if (button.textContent !== text) button.textContent = text;
    if (enabled) {
      if (button.classList.contains("is-idle")) button.classList.remove("is-idle");
    } else if (!button.classList.contains("is-idle")) {
      button.classList.add("is-idle");
    }

    pageButton.hidden = destination !== "local";
    if (destination === "local") {
      const pageOrders = collectPageOrders();
      pageButton.disabled = pageOrders.length === 0;
      const pageText =
        pageOrders.length > 0
          ? `导出本页全部订单 (${pageOrders.length})`
          : "本页没有订单";
      if (pageButton.textContent !== pageText) pageButton.textContent = pageText;
    }
  }

  function updateDestinationUI() {
    destLabel.textContent = DEST_LABELS[destination];
    pageButton.hidden = destination !== "local";
    updateAvailability();
    if (destination === "blender" || destination === "zbrush") {
      scheduleModelPicker();
    } else {
      hideModelPicker();
    }
  }

  function cycleDestination(delta) {
    if (busy) return;
    const index = DESTINATIONS.indexOf(destination);
    destination = DESTINATIONS[(index + delta + DESTINATIONS.length) % DESTINATIONS.length];
    try {
      localStorage.setItem(DEST_KEY, destination);
    } catch {
      // Ignore storage failures.
    }
    canOpenExport = false;
    updateDestinationUI();
    setStatus(`目的地：${DEST_LABELS[destination]}`, "info");
  }

  const MODEL_CATEGORY_LABELS = {
    EXTRACTED_MODEL: "原始模型",
    ORIGINAL_MODEL: "原始模型",
    "3D_MODEL": "原始模型",
    MODIFIED_MODEL: "修改后模型",
    SELECTED_MESH: "已选白模",
    MODIFIED_MESH: "修改后的白模",
    DESIGN: "已选白模",
  };

  function shorten(value, max = 24) {
    const text = String(value || "");
    return text.length > max ? `${text.slice(0, max - 1)}…` : text;
  }

  function formatDate(value) {
    const text = String(value || "");
    if (!text) return "";
    const date = new Date(text);
    if (Number.isNaN(date.getTime())) return "";
    return `${date.getMonth() + 1}/${date.getDate()}`;
  }

  function formatSize(value) {
    const size = Number(value) || 0;
    if (!size) return "";
    if (size >= 1024 * 1024) return `${(size / (1024 * 1024)).toFixed(1)} MB`;
    if (size >= 1024) return `${Math.round(size / 1024)} KB`;
    return `${size} B`;
  }

  function modelOrderKey(order) {
    return order ? String(order.id || order.number || "") : "";
  }

  function hideModelPicker() {
    modelPicker.hidden = true;
    modelPicker.innerHTML = "";
    modelItems = null;
    modelSelections = new Map();
    modelLoading = false;
    lastPickerKey = "";
    if (pickerTimer) {
      clearTimeout(pickerTimer);
      pickerTimer = null;
    }
  }

  function selectedModelArray() {
    return [...modelSelections.entries()].map(([itemId, candidate]) => {
      if (candidate?.skip) return { item_id: itemId, skip: true };
      return {
        item_id: itemId,
        file_id: candidate.file_id,
        source: candidate.source,
        category: candidate.category,
      };
    });
  }

  function renderModelPicker(data) {
    modelItems = Array.isArray(data?.items) ? data.items : [];
    modelSelections = new Map();
    modelPicker.innerHTML = "";
    const visibleItems = modelItems.filter(
      (item) => Array.isArray(item.candidates) && item.candidates.length > 0
    );
    if (!visibleItems.length) {
      modelPicker.hidden = false;
      const empty = document.createElement("div");
      empty.className = "model-picker-empty";
      empty.textContent = "没有可导入的模型文件";
      modelPicker.appendChild(empty);
      return;
    }

    for (const item of visibleItems) {
      const wrapper = document.createElement("div");
      wrapper.className = "model-picker-item";

      const head = document.createElement("div");
      head.className = "model-picker-head";
      const title = document.createElement("div");
      title.className = "model-picker-title";
      const importIndex = Number(item.import_index) || 0;
      const itemName = item.name || `商品 ${importIndex || item.item_index || ""}`;
      title.textContent = item.import_suffix
        ? `商品 #${importIndex} · ${itemName}`
        : itemName;
      const toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = "model-picker-toggle";
      toggle.textContent = "▾";
      toggle.title = "收起/展开";
      toggle.addEventListener("click", () => {
        const collapsed = wrapper.classList.toggle("is-collapsed");
        toggle.textContent = collapsed ? "▸" : "▾";
      });
      head.appendChild(title);
      head.appendChild(toggle);
      wrapper.appendChild(head);

      const candidates = Array.isArray(item.candidates) ? item.candidates : [];
      const choices = [{ skip: true }, ...candidates];
      const row = document.createElement("div");
      row.className = "model-candidates";
      const labels = [];
      const applyIndex = (index) => {
        const safeIndex = Math.min(Math.max(0, Number(index) || 0), choices.length - 1);
        labels.forEach((label, labelIndex) => {
          const active = labelIndex === safeIndex;
          label.classList.toggle("is-active", active);
          label.setAttribute("aria-pressed", active ? "true" : "false");
        });
        const choice = choices[safeIndex];
        modelSelections.set(
          String(item.item_id),
          choice.skip ? { skip: true } : choice
        );
      };
      const noImport = document.createElement("button");
      noImport.type = "button";
      noImport.className = "model-candidate model-skip";
      noImport.textContent = "不导入";
      noImport.title = "本次不导入该商品";
      noImport.setAttribute("aria-pressed", "false");
      noImport.addEventListener("click", () => applyIndex(0));
      row.appendChild(noImport);
      labels.push(noImport);

      candidates.forEach((candidate, index) => {
        const label = document.createElement("button");
        label.type = "button";
        label.className = "model-candidate";
        const category =
          MODEL_CATEGORY_LABELS[String(candidate.category || "").toUpperCase()] ||
          candidate.category ||
          "模型";
        const nameSpan = document.createElement("span");
        nameSpan.className = "model-candidate-name";
        nameSpan.textContent = `${category} · ${shorten(candidate.file_name, 24)}`;
        label.appendChild(nameSpan);
        const meta = [
          formatDate(candidate.created_at),
          formatSize(candidate.size),
        ].filter(Boolean);
        if (meta.length) {
          const metaSpan = document.createElement("span");
          metaSpan.className = "model-candidate-meta";
          metaSpan.textContent = meta.join(" · ");
          label.appendChild(metaSpan);
        }
        label.title = candidate.file_name || "";
        label.setAttribute("aria-pressed", "false");
        label.addEventListener("click", () => applyIndex(index + 1));
        row.appendChild(label);
        labels.push(label);
      });
      wrapper.appendChild(row);
      applyIndex(choices.length - 1);
      modelPicker.appendChild(wrapper);
    }
    modelPicker.hidden = false;
  }

  function scheduleModelPicker() {
    if (pickerTimer) {
      clearTimeout(pickerTimer);
      pickerTimer = null;
    }
    if (
      (destination !== "blender" && destination !== "zbrush") ||
      !hasOrderModal()
    ) {
      hideModelPicker();
      return;
    }
    pickerTimer = setTimeout(() => {
      pickerTimer = null;
      if (
        (destination !== "blender" && destination !== "zbrush") ||
        !hasOrderModal()
      ) {
        hideModelPicker();
        return;
      }
      const key = `${destination}:${modelOrderKey(currentOrder())}`;
      if (key && key !== lastPickerKey) {
        modelItems = null;
        modelSelections = new Map();
      }
      if (key && key === lastPickerKey && modelItems) return;
      loadModelOptions();
    }, 120);
  }

  async function loadModelOptions() {
    if (
      (destination !== "blender" && destination !== "zbrush") ||
      busy
    ) {
      if (destination !== "blender" && destination !== "zbrush") {
        hideModelPicker();
      }
      return null;
    }
    if (!hasOrderModal()) {
      hideModelPicker();
      return null;
    }
    const order = currentOrder();
    if (!order?.id) {
      hideModelPicker();
      return null;
    }
    const key = `${destination}:${modelOrderKey(order)}`;
    if (key === lastPickerKey && modelItems) return modelItems;
    const adminToken = readAdminToken();
    if (!adminToken || adminToken === "null") {
      hideModelPicker();
      return null;
    }

    const sequence = ++modelLoadSequence;
    modelLoading = true;
    modelPicker.hidden = false;
    modelPicker.innerHTML =
      '<div class="model-picker-empty">正在读取模型版本...</div>';
    try {
      const response = await Promise.race([
        chrome.runtime.sendMessage({
          type: "monopoqo-hub-models",
          payload: {
            orderId: order.id,
            token: adminToken,
            destination,
          },
        }),
        new Promise((_, reject) =>
          setTimeout(
            () => reject(new Error("读取模型版本超时，请检查 Hub 日志或刷新页面")),
            25000
          )
        ),
      ]);
      if (sequence !== modelLoadSequence) return null;
      if (!response?.ok) {
        throw new Error(response?.error || "无法读取模型列表");
      }
      lastPickerKey = key;
      renderModelPicker(response.data);
      return modelItems;
    } catch (error) {
      if (sequence === modelLoadSequence) {
        modelItems = [];
        modelSelections = new Map();
        lastPickerKey = key;
        modelPicker.hidden = false;
        modelPicker.innerHTML = "";
        const empty = document.createElement("div");
        empty.className = "model-picker-empty";
        empty.textContent = error?.message || String(error) || "读取模型失败";
        modelPicker.appendChild(empty);
      }
      return null;
    } finally {
      if (sequence === modelLoadSequence) modelLoading = false;
    }
  }

  async function importToHub(order, selections, confirmOverwrite = false) {
    const adminToken = readAdminToken();
    if (!adminToken || adminToken === "null") {
      setStatus("没有找到登录 token，请刷新页面并重新登录", "error");
      return;
    }
    setBusy(true);
    setStatus(`正在发送到 Monopoqo Hub（${DEST_LABELS[destination]}）...`);
    try {
      const response = await chrome.runtime.sendMessage({
        type: "monopoqo-hub-import",
        payload: {
          destination,
          orders: [order],
          token: adminToken,
          selections: selections || [],
          confirmOverwrite,
        },
      });
      if (!response?.ok) {
        if (response?.code === "ORDER_EXISTS" && !confirmOverwrite) {
          setBusy(false);
          const confirmed = window.confirm(
            "该订单的文件夹已经存在。\n\n继续导入会覆盖原有模型文件和 Blender 中同名的集合。\n\n是否覆盖？"
          );
          if (confirmed) {
            return importToHub(order, selections, true);
          }
          setStatus("已取消导入，未覆盖现有文件", "info");
          return;
        }
        throw new Error(response?.error || "Hub 返回错误");
      }
      canOpenExport = false;
      setBusy(false);
      setStatus(
        destination === "zbrush"
          ? "已生成 ZBrush 任务；请打开 ZBrush，点击 ZPlugin > Monopoqo > Import"
          : "已发送到 Hub，正在下载并等待 Blender 导入",
        "success"
      );
    } catch (error) {
      canOpenExport = false;
      setBusy(false);
      setStatus(error?.message || String(error) || "Hub 导入失败", "error");
    }
  }

  async function exportOrder() {
    if (busy) return;
    const order = currentOrder();
    if (!order || (!order.id && !order.number)) {
      setStatus("请先在订单列表中点开一个订单，再操作", "error");
      return;
    }
    if (destination === "blender" || destination === "zbrush") {
      const currentKey = `${destination}:${modelOrderKey(order)}`;
      if (!modelItems || currentKey !== lastPickerKey) {
        modelItems = null;
        modelSelections = new Map();
        await loadModelOptions();
      }
      const selections = selectedModelArray();
      if (!selections.length || !selections.some((selection) => !selection.skip)) {
        setStatus("没有选择任何要导入的模型", "error");
        return;
      }
      await importToHub(order, selections);
      return;
    }

    const adminToken = readAdminToken();
    if (!adminToken || adminToken === "null") {
      setStatus("没有找到登录 token，请刷新页面并重新登录", "error");
      return;
    }

    setBusy(true);
    setStatus("正在打开导出窗口...");
    try {
      const response = await chrome.runtime.sendMessage({
        type: "monopoqo-prepare-export",
        orderId: order.id,
        orderNumber: order.number,
        adminToken,
      });
      if (!response?.ok) {
        throw new Error(response?.error || "无法打开导出窗口");
      }
      canOpenExport = Boolean(response.auto);
      setBusy(false);
      setStatus(
        response.auto
          ? "正在后台导出到上次文件夹，请稍候..."
          : "已打开导出窗口，请选择文件夹",
        "success"
      );
    } catch (error) {
      setBusy(false);
      setStatus(error?.message || String(error) || "导出失败", "error");
    }
  }

  async function exportPageOrders() {
    if (busy) return;
    if (destination !== "local") {
      setStatus("批量导出目前只支持“本地”目的地", "error");
      return;
    }
    const orders = collectPageOrders();
    if (!orders.length) {
      setStatus("当前页没有找到订单", "error");
      return;
    }
    const adminToken = readAdminToken();
    if (!adminToken || adminToken === "null") {
      setStatus("没有找到登录 token，请刷新页面并重新登录", "error");
      return;
    }

    setBusy(true);
    setStatus(`正在准备导出 ${orders.length} 个订单...`);
    try {
      const response = await chrome.runtime.sendMessage({
        type: "monopoqo-prepare-export",
        orders,
        adminToken,
      });
      if (!response?.ok) {
        throw new Error(response?.error || "无法打开导出窗口");
      }
      canOpenExport = Boolean(response.auto);
      setBusy(false);
      setStatus(
        response.auto
          ? `正在后台导出 ${orders.length} 个订单，请稍候...`
          : `已打开导出窗口，共 ${orders.length} 个订单`,
        "success"
      );
    } catch (error) {
      setBusy(false);
      setStatus(error?.message || String(error) || "批量导出失败", "error");
    }
  }

  button.addEventListener("click", exportOrder);
  pageButton.addEventListener("click", exportPageOrders);
  destPrev.addEventListener("click", () => cycleDestination(-1));
  destNext.addEventListener("click", () => cycleDestination(1));
  status.addEventListener("click", () => {
    if (!canOpenExport) return;
    try {
      const result = chrome.runtime.sendMessage({ type: "monopoqo-focus-export" });
      if (result && typeof result.catch === "function") result.catch(() => {});
    } catch {
      // Ignore extension reload.
    }
  });

  chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (message?.type === "monopoqo-export-status") {
      canOpenExport = message.kind !== "success";
      setBusy(false);
      setStatus(message.text || "", message.kind === "success" ? "success" : "error");
      sendResponse?.({ ok: true });
      return false;
    }
    return false;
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
        if ((destination === "blender" || destination === "zbrush") && hasOrderModal()) scheduleModelPicker();
      }
    },
    true
  );

  const observer = new MutationObserver(() => {
    const modal = hasOrderModal();
    const rowCount = collectPageOrders().length;
    const orderKey = `${destination}:${modelOrderKey(currentOrder())}`;
    if (
      modal &&
      (destination === "blender" || destination === "zbrush") &&
      !modelLoading &&
      orderKey &&
      orderKey !== lastPickerKey
    ) {
      scheduleModelPicker();
    }
    if (modal !== lastModalSeen || rowCount !== lastRowCount) {
      lastModalSeen = modal;
      lastRowCount = rowCount;
      updateAvailability();
      if (!modal) {
        hideModelPicker();
      } else if (destination === "blender" || destination === "zbrush") {
        scheduleModelPicker();
      }
    }
  });
  observer.observe(document.documentElement, { childList: true, subtree: true });

  const initialToken = readAdminToken();
  if (initialToken && initialToken !== "null") {
    chrome.runtime
      .sendMessage({ type: "monopoqo-hub-session", payload: { token: initialToken } })
      .catch(() => {});
  }

  setInterval(() => {
    if (!hasOrderModal() && !modelPicker.hidden) {
      lastModalSeen = false;
      hideModelPicker();
    }
  }, 700);

  updateDestinationUI();
})();
