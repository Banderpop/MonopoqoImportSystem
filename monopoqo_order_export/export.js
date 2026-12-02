(() => {
  const API_BASE = "https://alb.monopoqo.com:3003/api/admin";
  const SELECTED_CATEGORIES = new Set(["DESIGN", "SELECTED_MESH"]);
  const IMAGE_CATEGORIES = new Set(["REFERENCE_IMAGE"]);
  const IMAGE_EXTENSIONS = [".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"];

  const el = (id) => document.getElementById(id);
  const orderNumberEl = el("order-number");
  const countsEl = el("counts");
  const folderNameEl = el("folder-name");
  const chooseButton = el("choose");
  const rememberedButton = el("remembered-button");
  const forgetButton = el("forget");
  const rememberedEl = el("remembered");
  const progressEl = el("progress");
  const statusEl = el("status");
  const failedImagesEl = el("failed-images");
  const failedListEl = el("failed-list");

  let pending = null;
  let plans = [];
  let buildErrors = [];
  let storedHandle = null;
  let busy = false;
  let autoMode = false;
  let sourceTabId = null;
  let currentTabId = null;

  function setStatus(text, kind = "") {
    statusEl.textContent = text || "";
    statusEl.className = kind;
  }

  function setBusy(value) {
    busy = value;
    chooseButton.disabled = value;
    rememberedButton.disabled = value;
    forgetButton.disabled = value;
  }

  function setProgress(value, total) {
    progressEl.hidden = false;
    progressEl.max = Math.max(total, 1);
    progressEl.value = value;
  }

  function safeName(value, fallback = "order") {
    const cleaned = String(value || "")
      .replace(/^#/, "")
      .replace(/[<>:"/\\|?*\x00-\x1f]/g, "_")
      .replace(/[. ]+$/g, "")
      .trim();
    return cleaned || fallback;
  }

  function uniqueName(name, used) {
    const safe = safeName(name, "image");
    const dot = safe.lastIndexOf(".");
    const stem = dot > 0 ? safe.slice(0, dot) : safe;
    const ext = dot > 0 ? safe.slice(dot) : "";
    let candidate = safe;
    let index = 2;
    while (used.has(candidate.toLowerCase())) {
      candidate = `${stem} (${index})${ext}`;
      index += 1;
    }
    used.add(candidate.toLowerCase());
    return candidate;
  }

  function normalizeCategory(file) {
    return String(file?.file_category || file?.category || file?.fileType || "").toUpperCase();
  }

  function isObjFile(file) {
    const name = String(file?.file_name || file?.original_file_name || "").toLowerCase();
    const url = String(file?.file_url || file?.file_path || "").toLowerCase().split("?")[0];
    return name.endsWith(".obj") || url.endsWith(".obj");
  }

  function isImageFile(file) {
    const name = String(file?.original_file_name || file?.file_name || "").toLowerCase();
    const mime = String(file?.mime_type || "").toLowerCase();
    return mime.startsWith("image/") || IMAGE_EXTENSIONS.some((ext) => name.endsWith(ext));
  }

  function apiDownloadUrl(orderId, itemId, file) {
    const fileId = file?.file_id ?? file?.id;
    if (fileId === undefined || fileId === null) return "";
    return `${API_BASE}/orders/${orderId}/items/${itemId}/files/${fileId}/download`;
  }

  function fileEntry(orderId, itemId, file) {
    const direct =
      file?.file_url ||
      file?.fileUrl ||
      file?.file_path ||
      file?.url ||
      file?.thumbnail_url;
    const apiUrl = apiDownloadUrl(orderId, itemId, file);
    const primary = direct && /^https?:\/\//i.test(String(direct)) ? String(direct) : apiUrl;
    return {
      file_id: file?.file_id ?? file?.id ?? null,
      file_name: file?.original_file_name || file?.file_name || "order-file",
      download_url: primary,
      fallback_url: direct && apiUrl && apiUrl !== primary ? apiUrl : "",
    };
  }

  async function api(path, token) {
    const response = await fetch(`${API_BASE}${path}`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    const text = await response.text();
    let data = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch {
      data = null;
    }
    if (!response.ok) {
      throw new Error(data?.message || data?.error || `接口请求失败：HTTP ${response.status}`);
    }
    return data?.data ?? data;
  }

  async function getItemFiles(orderId, itemId, token) {
    try {
      const files = await api(`/orders/${orderId}/items/${itemId}/files`, token);
      return Array.isArray(files) ? files : [];
    } catch (error) {
      console.warn("读取商品文件失败", orderId, itemId, error);
      return [];
    }
  }

  async function getProductionSelected(orderId, itemId, token) {
    try {
      const files = await api(
        `/orders/${orderId}/items/${itemId}/production-files?fileType=SELECTED_MESH`,
        token
      );
      return Array.isArray(files) ? files : [];
    } catch (error) {
      console.warn("读取生产文件失败", orderId, itemId, error);
      return [];
    }
  }

  async function buildPlan(orderId, orderNumber, token) {
    let order = null;
    if (orderId) {
      order = await api(`/orders/${orderId}`, token);
    } else if (orderNumber) {
      const found = await api(`/orders/by-number/${encodeURIComponent(orderNumber)}`, token);
      orderId = found?.id;
      if (!orderId) throw new Error(`找不到订单 ${orderNumber}`);
      order = await api(`/orders/${orderId}`, token);
    } else {
      throw new Error("缺少订单信息，请重新从订单页面导出");
    }
    if (!order?.id) throw new Error("订单数据为空");

    const items = await api(`/orders/${order.id}/items`, token);
    if (!Array.isArray(items) || !items.length) throw new Error("订单里没有商品");

    const selected = [];
    const images = [];
    for (const item of items) {
      const files = await getItemFiles(order.id, item.id, token);
      let models = files.filter(
        (file) => SELECTED_CATEGORIES.has(normalizeCategory(file)) && isObjFile(file)
      );
      if (!models.length) {
        const production = await getProductionSelected(order.id, item.id, token);
        models = production.filter(
          (file) =>
            SELECTED_CATEGORIES.has(normalizeCategory(file)) &&
            isObjFile(file) &&
            Boolean(file.file_url || file.fileUrl || file.file_path || file.id)
        );
      }
      for (const file of models) {
        selected.push(fileEntry(order.id, item.id, file));
      }
      for (const file of files) {
        if (IMAGE_CATEGORIES.has(normalizeCategory(file)) && isImageFile(file)) {
          images.push(fileEntry(order.id, item.id, file));
        }
      }
    }

    if (!selected.length) throw new Error("该订单没有找到「已选白模」OBJ 文件");

    const number = String(order.order_number || orderNumber || orderId);
    const total = selected.length;
    const fileBase = safeName(number, "order");
    const models = selected.map((file, index) => ({
      name: total === 1 ? `${fileBase}.obj` : `${fileBase}-${index + 1}.obj`,
      file,
    }));

    const used = new Set(models.map((model) => model.name.toLowerCase()));
    const imagePlan = images.map((file) => ({
      name: uniqueName(file.file_name, used),
      file,
    }));

    return {
      orderId: order.id,
      orderNumber: number,
      folderName: safeName(number, "order"),
      models,
      images: imagePlan,
      itemCount: items.length,
    };
  }

  async function downloadBlob(file, token) {
    const candidates = [file.download_url, file.fallback_url].filter(Boolean);
    let lastError = null;
    for (const rawUrl of candidates) {
      let url = String(rawUrl);
      const parsed = new URL(url, location.href);
      const apiHost = parsed.hostname === "alb.monopoqo.com" || parsed.hostname === "order.monopoqo.com";
      const headers = {};
      if (apiHost) {
        headers.Authorization = `Bearer ${token}`;
        if (parsed.pathname.endsWith("/download") && !parsed.searchParams.has("token")) {
          parsed.searchParams.set("token", token);
          url = parsed.toString();
        }
      }
      try {
        const response = await fetch(url, {
          headers,
          credentials: "include",
          referrer: "https://order.monopoqo.com/",
          cache: "no-store",
        });
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }
        return await response.blob();
      } catch (error) {
        lastError = error;
      }
    }
    throw new Error(`下载失败：${file.file_name}（${lastError?.message || "未知错误"}）`);
  }

  async function writeBlob(directory, name, blob) {
    const fileHandle = await directory.getFileHandle(name, { create: true });
    const writable = await fileHandle.createWritable();
    await writable.write(blob);
    await writable.close();
  }

  async function directoryExists(parent, name) {
    try {
      await parent.getDirectoryHandle(name);
      return true;
    } catch (error) {
      if (error?.name === "NotFoundError") return false;
      if (error?.name === "TypeMismatchError") return true;
      throw error;
    }
  }

  async function createOrderDirectory(root, baseName) {
    let name = baseName;
    let index = 2;
    while (await directoryExists(root, name)) {
      name = `${baseName} (${index})`;
      index += 1;
    }
    const handle = await root.getDirectoryHandle(name, { create: true });
    return { name, handle };
  }

  function notifyResult(ok, message) {
    try {
      chrome.runtime
        .sendMessage({
          type: "monopoqo-export-result",
          ok,
          message,
          sourceTabId,
        })
        .catch(() => {});
    } catch {
      // The source tab may have been closed.
    }
  }

  function closeTab() {
    if (currentTabId && chrome.tabs?.remove) {
      chrome.tabs.remove(currentTabId);
    } else {
      window.close();
    }
  }

  async function exportTo(root) {
    if (!plans.length || busy) return;
    setBusy(true);
    setStatus("准备导出...");
    progressEl.hidden = false;
    failedImagesEl.hidden = true;
    failedListEl.replaceChildren();
    try {
      const total = plans.reduce(
        (sum, plan) => sum + plan.models.length + plan.images.length,
        0
      );
      let done = 0;
      const failedImages = [];
      const exportedFolders = [];

      for (const plan of plans) {
        const { name: folderName, handle: orderDirectory } = await createOrderDirectory(
          root,
          plan.folderName
        );
        exportedFolders.push(folderName);
        const used = new Set();

        for (const model of plan.models) {
          setStatus(`[${plan.orderNumber}] 下载模型 ${done + 1}/${total}：${model.name}`);
          const blob = await downloadBlob(model.file, pending.adminToken);
          await writeBlob(orderDirectory, uniqueName(model.name, used), blob);
          done += 1;
          setProgress(done, total);
        }

        for (const image of plan.images) {
          setStatus(`[${plan.orderNumber}] 下载图片 ${done + 1}/${total}：${image.name}`);
          try {
            const blob = await downloadBlob(image.file, pending.adminToken);
            await writeBlob(orderDirectory, uniqueName(image.name, used), blob);
          } catch (error) {
            console.warn("图片自动保存失败", plan.orderNumber, image.name, error);
            failedImages.push({
              name: image.name,
              file: image.file,
              folderName,
            });
          }
          done += 1;
          setProgress(done, total);
        }
      }

      folderNameEl.textContent =
        exportedFolders.length === 1
          ? exportedFolders[0]
          : `${exportedFolders.length} 个订单文件夹`;

      if (buildErrors.length || failedImages.length) {
        if (failedImages.length) {
          showFailedImages(failedImages);
        }
        const parts = [];
        if (buildErrors.length) parts.push(`${buildErrors.length} 个订单读取失败`);
        if (failedImages.length) parts.push(`${failedImages.length} 张图片自动保存失败`);
        const tail = failedImages.length
          ? "图片可打开下方链接后右键另存为到对应订单文件夹"
          : "读取失败的订单请稍后重试";
        const message = `已完成 ${exportedFolders.length} 个订单；${parts.join("，")}。${tail}`;
        setStatus(message, "err");
        notifyResult(false, message);
      } else {
        const modelCount = plans.reduce((sum, plan) => sum + plan.models.length, 0);
        const imageCount = plans.reduce((sum, plan) => sum + plan.images.length, 0);
        const message = `导出完成：${exportedFolders.length} 个订单、${modelCount} 个 OBJ、${imageCount} 张图片`;
        setStatus(message, "ok");
        await chrome.storage.session.remove("pendingExport");
        notifyResult(true, message);
        if (autoMode) {
          setTimeout(closeTab, 900);
        }
      }
    } catch (error) {
      console.error(error);
      const message = error?.message || String(error) || "导出失败";
      setStatus(message, "err");
      notifyResult(false, message);
    } finally {
      setBusy(false);
    }
  }

  function manualImageUrl(file) {
    const raw = file.download_url || file.fallback_url;
    if (!raw) return "";
    try {
      const url = new URL(raw);
      const apiHost = url.hostname === "alb.monopoqo.com" || url.hostname === "order.monopoqo.com";
      if (apiHost && url.pathname.endsWith("/download") && !url.searchParams.has("token")) {
        url.searchParams.set("token", pending.adminToken);
      }
      return url.toString();
    } catch {
      return raw;
    }
  }

  function showFailedImages(failedImages) {
    failedListEl.replaceChildren();
    for (const item of failedImages) {
      const li = document.createElement("li");
      const link = document.createElement("a");
      link.href = manualImageUrl(item.file);
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = `${item.folderName} / ${item.name}`;
      li.appendChild(link);
      failedListEl.appendChild(li);
    }
    failedImagesEl.hidden = false;
  }

  function openDatabase() {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open("monopoqo_exporter", 1);
      request.onupgradeneeded = () => {
        const db = request.result;
        if (!db.objectStoreNames.contains("handles")) {
          db.createObjectStore("handles");
        }
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
  }

  async function getStoredHandle() {
    const db = await openDatabase();
    return new Promise((resolve, reject) => {
      const transaction = db.transaction("handles", "readonly");
      const request = transaction.objectStore("handles").get("root");
      request.onsuccess = () => resolve(request.result || null);
      request.onerror = () => reject(request.error);
    });
  }

  async function storeHandle(handle) {
    const db = await openDatabase();
    await new Promise((resolve, reject) => {
      const transaction = db.transaction("handles", "readwrite");
      transaction.objectStore("handles").put(handle, "root");
      transaction.oncomplete = () => resolve();
      transaction.onerror = () => reject(transaction.error);
    });
    await chrome.storage.local.set({ exportFolderName: handle.name });
  }

  async function clearStoredHandle() {
    const db = await openDatabase();
    await new Promise((resolve, reject) => {
      const transaction = db.transaction("handles", "readwrite");
      transaction.objectStore("handles").delete("root");
      transaction.oncomplete = () => resolve();
      transaction.onerror = () => reject(transaction.error);
    });
    await chrome.storage.local.remove("exportFolderName");
  }

  async function ensurePermission(handle) {
    const options = { mode: "readwrite" };
    if ((await handle.queryPermission(options)) === "granted") return true;
    return (await handle.requestPermission(options)) === "granted";
  }

  async function chooseFolder() {
    if (!plans.length || busy) return;
    if (typeof window.showDirectoryPicker !== "function") {
      setStatus("当前 Edge 不支持文件夹选择，请升级 Edge 后重试", "err");
      return;
    }
    try {
      const handle = await window.showDirectoryPicker({
        mode: "readwrite",
        startIn: "documents",
      });
      storedHandle = handle;
      await storeHandle(handle);
      updateRememberedButton();
      await exportTo(handle);
    } catch (error) {
      if (error?.name === "AbortError") {
        setStatus("已取消选择文件夹");
        return;
      }
      setStatus(error?.message || String(error) || "无法打开文件夹", "err");
    }
  }

  async function useRememberedFolder() {
    if (!storedHandle || !plans.length || busy) return;
    try {
      if (!(await ensurePermission(storedHandle))) {
        setStatus("没有获得该文件夹的写入权限，请重新选择文件夹", "err");
        return;
      }
      await exportTo(storedHandle);
    } catch (error) {
      setStatus(error?.message || String(error) || "无法使用上次文件夹", "err");
    }
  }

  function updateRememberedButton() {
    if (storedHandle) {
      rememberedButton.hidden = false;
      forgetButton.hidden = false;
      rememberedButton.textContent = `使用上次文件夹导出（${storedHandle.name}）`;
      rememberedEl.textContent = `已记住文件夹：${storedHandle.name}`;
    } else {
      rememberedButton.hidden = true;
      forgetButton.hidden = true;
      rememberedEl.textContent = "";
    }
  }

  async function forgetFolder() {
    await clearStoredHandle();
    storedHandle = null;
    updateRememberedButton();
    setStatus("已清除记住的文件夹");
  }

  function getCurrentTabId() {
    return new Promise((resolve) => {
      if (!chrome.tabs?.getCurrent) {
        resolve(null);
        return;
      }
      chrome.tabs.getCurrent((tab) => {
        resolve(tab?.id || null);
      });
    });
  }

  async function init() {
    chooseButton.addEventListener("click", chooseFolder);
    rememberedButton.addEventListener("click", useRememberedFolder);
    forgetButton.addEventListener("click", forgetFolder);
    currentTabId = await getCurrentTabId();

    try {
      const data = await chrome.storage.session.get("pendingExport");
      pending = data?.pendingExport || null;
    } catch {
      pending = null;
    }
    if (!pending?.adminToken) {
      setStatus("没有待导出数据：请从订单页面点击「导出订单」打开此窗口", "err");
      chooseButton.disabled = true;
      return;
    }
    autoMode =
      Boolean(pending.auto) &&
      new URLSearchParams(location.search).get("manual") !== "1";
    sourceTabId = pending.sourceTabId || null;

    const requests =
      Array.isArray(pending.orders) && pending.orders.length
        ? pending.orders
        : [{ orderId: pending.orderId, orderNumber: pending.orderNumber }];

    orderNumberEl.textContent =
      requests.length === 1
        ? requests[0].orderNumber || requests[0].orderId || "读取中..."
        : `共 ${requests.length} 个订单`;

    plans = [];
    buildErrors = [];
    for (let index = 0; index < requests.length; index += 1) {
      const request = requests[index];
      setStatus(`读取订单 ${index + 1}/${requests.length}...`);
      try {
        const plan = await buildPlan(
          request.orderId,
          request.orderNumber,
          pending.adminToken
        );
        plans.push(plan);
      } catch (error) {
        buildErrors.push(
          `${request.orderNumber || request.orderId || index + 1}: ${
            error?.message || String(error)
          }`
        );
      }
    }

    if (!plans.length) {
      const message = `没有可导出的订单\n${buildErrors.join("\n")}`;
      setStatus(message, "err");
      chooseButton.disabled = true;
      notifyResult(false, message);
      return;
    }

    const modelCount = plans.reduce((sum, plan) => sum + plan.models.length, 0);
    const imageCount = plans.reduce((sum, plan) => sum + plan.images.length, 0);
    orderNumberEl.textContent =
      plans.length === 1 ? plans[0].orderNumber : `共 ${plans.length} 个订单`;
    countsEl.textContent = `${modelCount} 个 OBJ / ${imageCount} 张图`;
    folderNameEl.textContent =
      plans.length === 1 ? plans[0].folderName : `${plans.length} 个订单文件夹`;
    if (buildErrors.length) {
      setStatus(
        `已读取 ${plans.length} 个订单；${buildErrors.length} 个订单读取失败：\n${buildErrors.join("\n")}`,
        "err"
      );
    } else {
      setStatus(
        plans.length === 1
          ? "准备就绪，请选择导出文件夹"
          : `已读取 ${plans.length} 个订单，请选择导出根文件夹`
      );
    }

    try {
      storedHandle = await getStoredHandle();
      updateRememberedButton();
      if (storedHandle) {
        // Migrate older versions that stored the handle but not this flag.
        await chrome.storage.local.set({ exportFolderName: storedHandle.name });
      }
    } catch (error) {
      console.warn("读取上次文件夹失败", error);
    }

    if (!autoMode) return;
    if (!storedHandle) {
      chooseButton.disabled = false;
      const message = "还没有可用的导出文件夹，请选择文件夹后导出";
      setStatus(message, "err");
      notifyResult(false, message);
      return;
    }
    try {
      const permission = await storedHandle.queryPermission({ mode: "readwrite" });
      if (permission !== "granted") {
        const message = "上次文件夹需要重新授权，请点击「使用上次文件夹导出」";
        setStatus(message, "err");
        notifyResult(false, message);
        return;
      }
      await exportTo(storedHandle);
    } catch (error) {
      const message =
        error?.message || String(error) || "自动导出失败，请重新授权文件夹";
      setStatus(message, "err");
      notifyResult(false, message);
    }
  }

  init();
})();
