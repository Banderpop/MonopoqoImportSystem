const API_BASE = "https://alb.monopoqo.com:3003/api/admin";
const DEFAULT_PORT = 8787;
const SELECTED_CATEGORIES = new Set(["DESIGN", "SELECTED_MESH"]);
const IMAGE_CATEGORIES = new Set(["REFERENCE_IMAGE"]);
const IMAGE_EXTENSIONS = [".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"];

async function getConfig() {
  const stored = await chrome.storage.local.get({ port: DEFAULT_PORT, token: "" });
  return {
    port: Number(stored.port) || DEFAULT_PORT,
    token: String(stored.token || ""),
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
    const message =
      data?.message || data?.error || `接口请求失败：HTTP ${response.status}`;
    throw new Error(message);
  }
  return data?.data ?? data;
}

function normalizeCategory(file) {
  return String(file?.file_category || file?.category || file?.fileType || "").toUpperCase();
}

function isImageFile(file) {
  const name = String(file?.file_name || file?.original_file_name || "").toLowerCase();
  const mime = String(file?.mime_type || "").toLowerCase();
  return mime.startsWith("image/") || IMAGE_EXTENSIONS.some((ext) => name.endsWith(ext));
}

function isObjFile(file) {
  const name = String(file?.file_name || file?.original_file_name || "").toLowerCase();
  const url = String(file?.file_url || file?.file_path || "").toLowerCase().split("?")[0];
  return name.endsWith(".obj") || url.endsWith(".obj");
}

function apiDownloadUrl(orderId, itemId, file) {
  const fileId = file?.file_id ?? file?.id;
  if (fileId !== undefined && fileId !== null) {
    return `${API_BASE}/orders/${orderId}/items/${itemId}/files/${fileId}/download`;
  }
  return "";
}

function downloadUrl(orderId, itemId, file) {
  const direct = file?.file_url || file?.fileUrl || file?.file_path || file?.url;
  if (direct && /^https?:\/\//i.test(String(direct))) {
    return String(direct);
  }
  return apiDownloadUrl(orderId, itemId, file);
}

function fileEntry(orderId, itemId, file) {
  const fileId = file?.file_id ?? file?.id ?? null;
  const direct = file?.file_url || file?.fileUrl || file?.file_path || file?.url;
  const apiUrl = apiDownloadUrl(orderId, itemId, file);
  const primary = downloadUrl(orderId, itemId, file);
  return {
    file_id: fileId,
    file_name:
      file?.original_file_name || file?.file_name || `order-file-${fileId || "unknown"}`,
    download_url: primary,
    fallback_url: direct && apiUrl && apiUrl !== primary ? apiUrl : "",
  };
}

async function getOrder(orderId, token) {
  return api(`/orders/${orderId}`, token);
}

async function getOrderItems(orderId, token) {
  const items = await api(`/orders/${orderId}/items`, token);
  return Array.isArray(items) ? items : [];
}

async function getItemFiles(orderId, itemId, token) {
  try {
    const files = await api(`/orders/${orderId}/items/${itemId}/files`, token);
    return Array.isArray(files) ? files : [];
  } catch (error) {
    console.warn("Failed to load item files", orderId, itemId, error);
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
    console.warn("Failed to load production files", orderId, itemId, error);
    return [];
  }
}

async function buildManifest(orderId, token) {
  const order = await getOrder(orderId, token);
  if (!order || order.id === undefined) {
    throw new Error("没有找到该订单，请确认已登录并有权限");
  }
  const items = await getOrderItems(order.id, token);
  if (!items.length) {
    throw new Error("订单里没有商品");
  }

  const prepared = [];
  for (const item of items) {
    const files = await getItemFiles(order.id, item.id, token);
    let selected = files.filter(
      (file) => SELECTED_CATEGORIES.has(normalizeCategory(file)) && isObjFile(file)
    );
    if (!selected.length) {
      const production = await getProductionSelected(order.id, item.id, token);
      selected = production.filter(
        (file) =>
          SELECTED_CATEGORIES.has(normalizeCategory(file)) &&
          isObjFile(file) &&
          Boolean(file.file_url || file.fileUrl || file.file_path || file.id)
      );
    }
    if (!selected.length) {
      continue;
    }
    const images = files.filter(
      (file) => IMAGE_CATEGORIES.has(normalizeCategory(file)) && isImageFile(file)
    );
    prepared.push({
      id: item.id,
      product_name:
        item.product_name ||
        item.production_type_display_name ||
        item.production_type_name ||
        "",
      models: selected.map((file) => fileEntry(order.id, item.id, file)),
      images: images.map((file) => fileEntry(order.id, item.id, file)),
    });
  }

  if (!prepared.length) {
    throw new Error("该订单没有找到「已选白模」OBJ 文件");
  }

  return {
    order_number: String(order.order_number || orderId),
    order_id: order.id,
    items: prepared,
  };
}

async function bridgeHealth(port) {
  const response = await fetch(`http://127.0.0.1:${port}/api/health`, {
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(`Blender 桥接返回 HTTP ${response.status}`);
  }
  return response.json();
}

async function bridgeImport(port, token, manifest) {
  const response = await fetch(`http://127.0.0.1:${port}/api/import`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Bridge-Token": token,
    },
    body: JSON.stringify(manifest),
  });
  const text = await response.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!response.ok || data?.ok === false) {
    throw new Error(data?.error || data?.message || `Blender 桥接返回 HTTP ${response.status}`);
  }
  return data;
}

let uploadBusy = false;

async function bridgeRequest(port, token, path, options = {}) {
  const headers = new Headers(options.headers || {});
  headers.set("X-Bridge-Token", token);
  const response = await fetch(`http://127.0.0.1:${port}${path}`, {
    ...options,
    headers,
  });
  if (!response.ok) {
    let message = `Blender 桥接返回 HTTP ${response.status}`;
    try {
      const data = await response.json();
      message = data?.error || message;
    } catch {
      // Keep the HTTP message.
    }
    throw new Error(message);
  }
  return response;
}

async function checkPendingUpload(adminToken) {
  if (uploadBusy) {
    return { ok: true, pending: 1, busy: true };
  }
  const config = await getConfig();
  if (!config.token) {
    return { ok: false, error: "还没有配置 Bridge Token" };
  }

  let pendingResponse;
  try {
    pendingResponse = await bridgeRequest(
      config.port,
      config.token,
      "/api/uploads/pending"
    );
  } catch (error) {
    return { ok: false, pending: 0, silent: true, error: `连不上 Blender 桥接：${error.message}` };
  }
  const pendingData = await pendingResponse.json();
  const uploads = Array.isArray(pendingData?.uploads) ? pendingData.uploads : [];
  if (!uploads.length) {
    return { ok: true, pending: 0 };
  }
  if (!adminToken || adminToken === "null") {
    return { ok: false, waiting: true, error: "请先登录订单系统，再上传模型" };
  }

  const upload = uploads[0];
  uploadBusy = true;
  try {
    const fileResponse = await bridgeRequest(
      config.port,
      config.token,
      `/api/uploads/${encodeURIComponent(upload.id)}/file`
    );
    const blob = await fileResponse.blob();
    if (!blob.size) {
      throw new Error("待上传的 OBJ 是空文件");
    }

    const form = new FormData();
    form.append("files", blob, upload.file_name || "model.obj");
    form.append("category", "MODIFIED_MESH");
    form.append("userVisible", "false");

    const apiResponse = await fetch(
      `${API_BASE}/orders/${upload.order_id}/items/${upload.item_id}/files`,
      {
        method: "POST",
        headers: { Authorization: `Bearer ${adminToken}` },
        body: form,
      }
    );
    const text = await apiResponse.text();
    let data = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch {
      data = null;
    }
    if (!apiResponse.ok || data?.success === false) {
      throw new Error(
        data?.message || data?.error || `上传接口返回 HTTP ${apiResponse.status}`
      );
    }

    await bridgeRequest(
      config.port,
      config.token,
      `/api/uploads/${encodeURIComponent(upload.id)}/complete`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ success: true, message: "Uploaded to Monopoqo" }),
      }
    ).catch(() => {});

    return {
      ok: true,
      uploaded: true,
      file_name: upload.file_name,
      order_id: upload.order_id,
      item_id: upload.item_id,
    };
  } catch (error) {
    await bridgeRequest(
      config.port,
      config.token,
      `/api/uploads/${encodeURIComponent(upload.id)}/complete`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ success: false, message: error.message || "Upload failed" }),
      }
    ).catch(() => {});
    return { ok: false, pending: 1, error: error.message || "上传失败" };
  } finally {
    uploadBusy = false;
  }
}

async function notify(tabId, text, kind = "info") {
  if (!tabId) return;
  try {
    await chrome.tabs.sendMessage(tabId, {
      type: "monopoqo-status",
      text,
      kind,
    });
  } catch {
    // The tab may have navigated away.
  }
}

async function handleImport(message, sender) {
  const tabId = message.tabId || sender?.tab?.id;
  const config = await getConfig();
  if (!config.token) {
    throw new Error("还没有配置 Bridge Token：打开扩展选项，粘贴 Blender 面板里的 Token");
  }

  const adminToken = String(message.adminToken || "").trim();
  if (!adminToken || adminToken === "null") {
    throw new Error("没有找到 Monopoqo 登录 token，请刷新订单页面并重新登录");
  }

  let orderId = message.orderId || null;
  const orderNumber = String(message.orderNumber || "").replace(/^#/, "").trim();
  if (!orderId && !orderNumber) {
    throw new Error("请先在订单列表里点开一个订单，再点「导入 Blender」");
  }

  await notify(tabId, "检查 Blender 桥接...");
  try {
    await bridgeHealth(config.port);
  } catch (error) {
    throw new Error(
      `连不上 Blender 桥接（127.0.0.1:${config.port}）。请确认 Blender 已启动并且 Monopoqo Bridge 面板显示 ONLINE`
    );
  }

  let order;
  if (orderId) {
    order = await getOrder(orderId, adminToken);
  } else {
    const byNumber = await api(`/orders/by-number/${encodeURIComponent(orderNumber)}`, adminToken);
    orderId = byNumber?.id;
    if (!orderId) {
      throw new Error(`找不到订单 ${orderNumber}`);
    }
    order = await getOrder(orderId, adminToken);
  }
  if (!order?.id) {
    throw new Error("订单数据为空");
  }

  await notify(tabId, "读取订单商品和文件...");
  const manifest = await buildManifest(order.id, adminToken);
  const modelCount = manifest.items.reduce((count, item) => count + item.models.length, 0);
  const imageCount = manifest.items.reduce((count, item) => count + item.images.length, 0);
  await notify(tabId, `找到 ${modelCount} 个模型、${imageCount} 张参考图，发送到 Blender...`);

  const result = await bridgeImport(config.port, config.token, manifest);
  await notify(
    tabId,
    `已发送订单 ${manifest.order_number} 到 Blender（${modelCount} 个模型，${imageCount} 张图）`,
    "success"
  );
  return {
    ok: true,
    job_id: result?.job_id || "",
    order_number: manifest.order_number,
    models: modelCount,
    images: imageCount,
  };
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (!message || typeof message !== "object") {
    return false;
  }

  if (message.type === "monopoqo-import") {
    handleImport(message, sender)
      .then((result) => sendResponse(result))
      .catch(async (error) => {
        const tabId = message.tabId || sender?.tab?.id;
        await notify(tabId, error.message || "导入失败", "error");
        sendResponse({ ok: false, error: error.message || "导入失败" });
      });
    return true;
  }

  if (message.type === "monopoqo-test-bridge") {
    getConfig()
      .then((config) => bridgeHealth(config.port))
      .then((health) => sendResponse({ ok: true, health }))
      .catch((error) => sendResponse({ ok: false, error: error.message || String(error) }));
    return true;
  }

  if (message.type === "monopoqo-check-upload") {
    checkPendingUpload(message.adminToken)
      .then((result) => sendResponse(result))
      .catch((error) => sendResponse({ ok: false, error: error.message || String(error) }));
    return true;
  }

  if (message.type === "monopoqo-open-options") {
    chrome.runtime.openOptionsPage();
    sendResponse({ ok: true });
    return false;
  }

  if (message.type === "monopoqo-get-config") {
    getConfig()
      .then((config) => sendResponse({ ok: true, config }))
      .catch((error) => sendResponse({ ok: false, error: String(error) }));
    return true;
  }

  return false;
});
