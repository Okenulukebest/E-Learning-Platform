let db;

const req = indexedDB.open("LasuLearnDB", 2);

req.onupgradeneeded = (e) => {
  const database = e.target.result;
  if (!database.objectStoreNames.contains("offlineResults")) {
    database.createObjectStore("offlineResults", { keyPath: "id", autoIncrement: true });
  }
  if (!database.objectStoreNames.contains("offlineDownloads")) {
    database.createObjectStore("offlineDownloads", { keyPath: "id", autoIncrement: true });
  }
  if (!database.objectStoreNames.contains("cachedLectures")) {
    database.createObjectStore("cachedLectures", { keyPath: "courseId" });
  }
};

req.onsuccess = (e) => {
  db = e.target.result;
  trySync();
  trySyncDownloads();
};

req.onerror = (e) => {
  console.error("IndexedDB error:", e.target.error);
};

// --- QUIZ ---
function saveOfflineQuiz(courseId, score) {
  localStorage.setItem("progress_" + courseId, score);
  if (!db) {
    console.log("DB not ready, saved to localStorage only");
    return;
  }
  try {
    const tx = db.transaction("offlineResults", "readwrite");
    tx.objectStore("offlineResults").add({ courseId, score, date: new Date().toISOString(), synced: false });
  } catch (err) { console.error("saveOfflineQuiz failed:", err); }
}

// --- DOWNLOADS ---
function trackDownload(courseId, courseTitle, fileType, fileUrl) {
  const record = { courseId, courseTitle, fileType, fileUrl, date: new Date().toISOString(), synced: false };
  // 1. IndexedDB
  if (db) {
    try {
      const tx = db.transaction("offlineDownloads", "readwrite");
      tx.objectStore("offlineDownloads").add(record);
    } catch (err) { console.error(err); }
  }
  // 2. localStorage backup - avoid duplicates
  try {
    let downloads = JSON.parse(localStorage.getItem("my_downloads") || "[]");
    const exists = downloads.some(d => d.courseId === courseId && d.fileType === fileType);
    if (!exists) {
      downloads.push(record);
      localStorage.setItem("my_downloads", JSON.stringify(downloads));
    }
  } catch (err) { console.error(err); }
  // 3. Cache file for offline - do NOT block download
  if ("caches" in window && fileUrl) {
    caches.open("lasulearn-v2").then(c => c.add(fileUrl).catch(()=>{})).catch(()=>{});
  }
  // No alert here - alert blocks the download in some browsers
  // Quiz page already shows "Saved" message
  return true;
}

// --- CACHE COURSE ---
async function cacheCourse() {
  try {
    const theoryEl = document.querySelector(".theory-box");
    const theoryText = theoryEl ? theoryEl.innerText : "";
    const parts = window.location.pathname.split("/").filter(Boolean);
    const courseId = parts[parts.length - 1] || "unknown";
    if (db) {
      const tx = db.transaction("cachedLectures", "readwrite");
      tx.objectStore("cachedLectures").put({ courseId: courseId, theory_lecture: theoryText, date: new Date().toISOString() });
    }
    if ("caches" in window) {
      const cache = await caches.open("lasulearn-v2");
      await cache.add(window.location.href).catch(()=>{});
      const links = document.querySelectorAll("a[download], video source, video");
      for (const el of links) {
        const url = el.href || el.src || el.getAttribute("src");
        if (url && url.startsWith("http")) cache.add(url).catch(()=>{});
      }
    }
    localStorage.setItem("downloaded_" + courseId, "yes");
    alert("Course + Theory + Video cached for offline!");
  } catch (err) {
    console.error("Cache failed:", err);
    alert("Could not cache this course. Check your connection.");
  }
}

// --- SYNC QUIZ ---
function trySync() {
  if (!navigator.onLine || !db) return;
  const tx = db.transaction("offlineResults", "readwrite");
  const store = tx.objectStore("offlineResults");
  const getAllReq = store.getAll();
  getAllReq.onsuccess = (e) => {
    const unsynced = e.target.result.filter((r) => !r.synced);
    if (unsynced.length === 0) return;
    fetch("/api/sync", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ results: unsynced })
    })
      .then((r) => {
        if (!r.ok) throw new Error("Server returned " + r.status);
        return r.json();
      })
      .then((d) => {
        // Only mark synced if server confirmed
        if (d && (d.success !== false)) {
          const markTx = db.transaction("offlineResults", "readwrite");
          const markStore = markTx.objectStore("offlineResults");
          unsynced.forEach((r) => { r.synced = true; markStore.put(r); });
          const statusEl = document.getElementById("syncStatus");
          if (statusEl) statusEl.innerText = "Synced " + (d.count || unsynced.length) + " records";
        }
      })
      .catch((err) => console.error("Sync failed:", err));
  };
}

// --- SYNC DOWNLOADS ---
function trySyncDownloads() {
  if (!navigator.onLine || !db) return;
  const tx = db.transaction("offlineDownloads", "readwrite");
  const store = tx.objectStore("offlineDownloads");
  const getAllReq = store.getAll();
  getAllReq.onsuccess = (e) => {
    const unsynced = e.target.result.filter((r) => !r.synced);
    if (unsynced.length === 0) return;
    fetch("/api/sync_download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ downloads: unsynced })
    }).then(r => {
      if (!r.ok) throw new Error("Server returned " + r.status);
      return r.json();
    }).then(d => {
      if (d && d.success !== false) {
        const markTx = db.transaction("offlineDownloads", "readwrite");
        const markStore = markTx.objectStore("offlineDownloads");
        unsynced.forEach((r) => { r.synced = true; markStore.put(r); });
      }
    }).catch(err => console.error("Download sync failed:", err));
  };
}

window.addEventListener("online", () => { trySync(); trySyncDownloads(); });

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(err => console.log("SW failed:", err));
  });
}