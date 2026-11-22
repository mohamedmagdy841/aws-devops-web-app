// Dashboard JavaScript
document.addEventListener("DOMContentLoaded", async () => {
  const user = await checkAuth();
  if (user) {
    document.getElementById("user-name").textContent = user.username;
    if (user.is_admin) {
      document.getElementById("user-role").textContent = "(Admin)";
    }
    loadHealth();
    loadMedia();
    setupUpload();
    setupLogout();
  }
});

// Verify authentication state with httpOnly cookie
async function checkAuth() {
  try {
    const res = await fetch("/api/auth/me", { credentials: "same-origin" });
    if (!res.ok) {
      window.location.href = "/login";
      return null;
    }
    return await res.json();
  } catch (err) {
    window.location.href = "/login";
    return null;
  }
}

// Fetch architecture health & configurations
async function loadHealth() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();

    document.getElementById("rds-status").textContent = data.database === "connected" ? "Connected" : data.database;
    document.getElementById("s3-bucket-name").textContent = data.s3_bucket || "Local Fallback (Active)";
    document.getElementById("cdn-status").textContent = data.cdn_enabled ? "Enabled" : "Disabled (Direct S3)";
  } catch (err) {
    console.error("Failed to load health check:", err);
  }
}

// Fetch media list
async function loadMedia() {
  const container = document.getElementById("media-grid");
  const countEl = document.getElementById("media-count");
  const rdsCountEl = document.getElementById("rds-count");

  try {
    const res = await fetch("/api/media", { credentials: "same-origin" });
    if (!res.ok) throw new Error("Failed to fetch media");

    const items = await res.json();
    countEl.textContent = `(${items.length})`;
    if (rdsCountEl) {
      rdsCountEl.textContent = `${items.length} records`;
    }

    if (items.length === 0) {
      container.innerHTML = `
        <div class="empty-state">
          <p>No media uploaded yet. Drag and drop an image above to demo S3 storage, RDS records, and CloudFront caching!</p>
        </div>
      `;
      return;
    }

    container.innerHTML = items.map(renderMediaCard).join("");
  } catch (err) {
    console.error(err);
    container.innerHTML = `<div class="empty-state"><p>Error loading media: ${err.message}</p></div>`;
  }
}

function renderMediaCard(item) {
  const sizeKb = (item.file_size / 1024).toFixed(1);
  const createdDate = new Date(item.created_at).toLocaleString();
  const isCdn = item.cdn_url && !item.cdn_url.startsWith("/uploads");
  const s3ObjectUrl = (item.canonical_s3_url || item.s3_url || "").split("?")[0];

  return `
    <div class="media-card" id="media-${item.id}">
      <div class="media-preview">
        <img src="${item.cdn_url}" alt="${escapeHtml(item.original_filename)}" loading="lazy" />
        <span class="source-badge">
          <span>⚡</span> ${isCdn ? "CloudFront CDN" : "Direct Storage"}
        </span>
      </div>
      <div class="media-body">
        <div class="media-title" title="${escapeHtml(item.original_filename)}">
          ${escapeHtml(item.original_filename)}
        </div>
        <div class="media-meta">
          <span>${sizeKb} KB</span>
          <span>${createdDate}</span>
        </div>

        <div class="url-box">
          <label>CloudFront CDN URL (Cached Edge):</label>
          <a href="${item.cdn_url}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.cdn_url)}</a>
        </div>

        <div class="url-box">
          <label>Amazon S3 Origin (Direct Object URL - Access Denied):</label>
          <a href="${s3ObjectUrl}" target="_blank" rel="noopener noreferrer">${escapeHtml(s3ObjectUrl)}</a>
        </div>

        <div class="media-actions">
          <button class="btn btn-sm btn-secondary" onclick="copyToClipboard('${item.cdn_url}', this)">
            Copy CDN Link
          </button>
          <button class="btn btn-sm btn-secondary" onclick="copyToClipboard('${s3ObjectUrl}', this)">
            Copy S3 Link
          </button>
          <button class="btn btn-sm btn-danger" onclick="deleteMedia(${item.id})">
            Delete
          </button>
        </div>
      </div>
    </div>
  `;
}

// Upload Setup
function setupUpload() {
  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("file-input");
  const uploadStatus = document.getElementById("upload-status");

  dropzone.addEventListener("click", () => fileInput.click());

  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("drag-over");
  });

  dropzone.addEventListener("dragleave", () => {
    dropzone.classList.remove("drag-over");
  });

  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("drag-over");
    if (e.dataTransfer.files.length) {
      handleFileUpload(e.dataTransfer.files[0]);
    }
  });

  fileInput.addEventListener("change", () => {
    if (fileInput.files.length) {
      handleFileUpload(fileInput.files[0]);
    }
  });
}

async function handleFileUpload(file) {
  const uploadStatus = document.getElementById("upload-status");
  uploadStatus.style.display = "block";
  uploadStatus.className = "alert alert-info";
  uploadStatus.textContent = `Uploading ${file.name} to AWS S3 & writing to RDS...`;

  const formData = new FormData();
  formData.append("file", file);

  try {
    const res = await fetch("/api/media/upload", {
      method: "POST",
      credentials: "same-origin",
      body: formData,
    });

    if (!res.ok) {
      const errData = await res.json();
      throw new Error(errData.detail || "Upload failed");
    }

    uploadStatus.className = "alert alert-info";
    uploadStatus.textContent = "Upload successful! Media stored in S3 & served via CloudFront CDN.";
    setTimeout(() => {
      uploadStatus.style.display = "none";
    }, 2500);

    // Refresh media grid
    loadMedia();
  } catch (err) {
    uploadStatus.className = "alert alert-danger";
    uploadStatus.textContent = `Error: ${err.message}`;
  }
}

// Delete media
async function deleteMedia(id) {
  if (!confirm("Are you sure you want to delete this media from S3 and RDS?")) return;

  try {
    const res = await fetch(`/api/media/${id}`, {
      method: "DELETE",
      credentials: "same-origin",
    });

    if (res.ok) {
      const card = document.getElementById(`media-${id}`);
      if (card) card.remove();
      loadMedia();
    } else {
      alert("Failed to delete media.");
    }
  } catch (err) {
    alert(`Error: ${err.message}`);
  }
}

// Logout
function setupLogout() {
  const btn = document.getElementById("logout-btn");
  if (!btn) return;
  btn.addEventListener("click", async () => {
    await fetch("/api/auth/logout", {
      method: "POST",
      credentials: "same-origin",
    });
    window.location.href = "/login";
  });
}

function copyToClipboard(text, btnElement) {
  navigator.clipboard.writeText(text).then(() => {
    const orig = btnElement.textContent;
    btnElement.textContent = "Copied!";
    setTimeout(() => {
      btnElement.textContent = orig;
    }, 1500);
  });
}

function escapeHtml(str) {
  if (!str) return "";
  return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

