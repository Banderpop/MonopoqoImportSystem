const clearButton = document.querySelector("#clear");
const status = document.querySelector("#status");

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

clearButton.addEventListener("click", async () => {
  try {
    const db = await openDatabase();
    await new Promise((resolve, reject) => {
      const transaction = db.transaction("handles", "readwrite");
      transaction.objectStore("handles").delete("root");
      transaction.oncomplete = () => resolve();
      transaction.onerror = () => reject(transaction.error);
    });
    await chrome.storage.local.remove("exportFolderName");
    status.textContent = "已清除记住的文件夹";
  } catch (error) {
    status.textContent = `清除失败：${error.message || error}`;
  }
});
