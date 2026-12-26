/**
 * SparklVC web UI controller.
 *
 * This file wires the static HTML UI to the local FastAPI endpoints.
 * It intentionally uses plain browser JavaScript (no framework/build step).
 *
 * Responsibilities:
 * - Load and render watched documents + version timelines
 * - Track/untrack files and refresh folder status
 * - Render side-by-side/overlay/diff comparisons
 * - Handle zoom/pan/reset interactions for image previews
 * - Trigger restore/export actions via token-protected API endpoints
 * - Persist and apply light/dark theme preference
 */
const documentsEl = document.querySelector("#documents");
const documentsCount = document.querySelector("#documents-count");
const fileTreeEl = document.querySelector("#file-tree");
const watchedFolderPath = document.querySelector("#watched-folder-path");
const backupFolderPath = document.querySelector("#backup-folder-path");
const backupDot = document.querySelector("#backup-dot");
const fileTreeStatus = document.querySelector("#file-tree-status");
const refreshFileTreeButton = document.querySelector("#refresh-file-tree");
const trackSelectedButton = document.querySelector("#track-selected");
const untrackSelectedButton = document.querySelector("#untrack-selected");
const timelineEl = document.querySelector("#timeline");
const timelineTitle = document.querySelector("#timeline-title");
const restoreStatus = document.querySelector("#restore-status");
const compareStatus = document.querySelector("#compare-status");
const storageStatus = document.querySelector("#storage-status");
const exportButton = document.querySelector("#export-history");
const exportStatus = document.querySelector("#export-status");
const themeToggleButton = document.querySelector("#toggle-theme");
const rootElement = document.documentElement;
const sessionToken = document.querySelector('meta[name="sparklvc-session"]')?.content ?? "";
const headerDocumentName = document.querySelector("#header-document-name");
const headerDocumentPath = document.querySelector("#header-document-path");
const sidebar = document.querySelector("#sidebar");
const toggleSidebarButton = document.querySelector("#toggle-sidebar");
const compareSection = document.querySelector("#compare");
const compareWarning = document.querySelector("#compare-warning");
const overlaySection = document.querySelector("#overlay");
const overlayControls = document.querySelector("#overlay-controls");
const changesControls = document.querySelector("#changes-controls");
const changesSection = document.querySelector("#changes");
const overlayLeft = document.querySelector("#overlay-left");
const overlayRight = document.querySelector("#overlay-right");
const overlaySlider = document.querySelector("#overlay-slider");
const changesBase = document.querySelector("#changes-base");
const changesOverlay = document.querySelector("#changes-overlay");
const highlightOpacity = document.querySelector("#highlight-opacity");
const modeSide = document.querySelector("#mode-side");
const modeOverlay = document.querySelector("#mode-overlay");
const modeChanges = document.querySelector("#mode-changes");
const leftPreview = document.querySelector("#left-preview");
const rightPreview = document.querySelector("#right-preview");
const zoomPercent = document.querySelector("#zoom-percent");
const shell = document.querySelector(".app-shell");
const canvases = [
  document.querySelector("#left-canvas"),
  document.querySelector("#right-canvas"),
  document.querySelector("#overlay-canvas"),
  document.querySelector("#changes-canvas"),
];
const panes = [
  document.querySelector("#left-pane"),
  document.querySelector("#right-pane"),
  document.querySelector("#overlay-pane"),
  document.querySelector("#changes-pane"),
];

const selection = { document: null, left: null, right: null };
const compareTransform = { scale: 1, x: 0, y: 0 };
let fitScale = 1;
let drag = null;
let overlayAvailable = false;
let changesAvailable = false;
let activeMode = "side";
let documentsById = new Map();
let versionMetaById = new Map();

const MODE_HELP = {
  side: "Show versions A and B side by side",
  overlay: "Blend versions A and B â€” select two versions to enable",
  changes: "Highlight changed pixels â€” select two versions to enable",
};

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

// --- Theme (light/dark) ----------------------------------------------------
function syncThemeButton() {
  const dark = rootElement.dataset.theme === "dark";
  const label = dark ? "Switch to light theme" : "Switch to dark theme";
  themeToggleButton.setAttribute("aria-label", label);
  themeToggleButton.setAttribute("aria-pressed", String(dark));
  themeToggleButton.title = label;
}

function setTheme(theme, persist = true) {
  const selected = theme === "dark" ? "dark" : "light";
  rootElement.dataset.theme = selected;
  syncThemeButton();
  if (persist) {
    try {
      localStorage.setItem("sparklvc-theme", selected);
    } catch (_) {
      // Keep the current-page selection when storage is unavailable.
    }
  }
}

function formatTime(value) {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

function formatShortTime(value) {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  const now = new Date();
  const sameDay = parsed.toDateString() === now.toDateString();
  return sameDay
    ? parsed.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : parsed.toLocaleDateString([], { month: "short", day: "numeric" });
}

async function getJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${response.status} ${url}`);
  return response.json();
}

function setNotice(element, text, tone = "info") {
  element.textContent = text;
  element.title = text;
  element.classList.toggle("notice-warning", tone === "warning");
  element.classList.toggle("notice-danger", tone === "danger");
  element.hidden = !text;
}

function setModeTitle(button, mode, available) {
  button.title = available
    ? MODE_HELP[mode]
    : (mode === "overlay"
        ? "Select versions A and B to enable overlay comparison"
        : "Select versions A and B to highlight changed pixels");
}

function setHeaderDocument(doc) {
  if (!doc) {
    headerDocumentName.textContent = "No document open";
    headerDocumentName.title = "No document open";
    headerDocumentPath.textContent = "";
    headerDocumentPath.title = "";
    return;
  }
  headerDocumentName.textContent = doc.label;
  headerDocumentName.title = doc.path ?? doc.label;
  headerDocumentPath.textContent = doc.path ?? "";
  headerDocumentPath.title = doc.path ?? "";
}

function updatePaneHeaders(leftVersion, rightVersion) {
  const a = leftVersion ? `#${versionMetaById.get(leftVersion.id)?.number ?? "?"}` : "A";
  const b = rightVersion ? `#${versionMetaById.get(rightVersion.id)?.number ?? "?"}` : "B";
  document.querySelector("#left-header-name").textContent = leftVersion ? `Version ${a}` : "Version A";
  document.querySelector("#right-header-name").textContent = rightVersion ? `Version ${b}` : "Version B";
  document.querySelector("#left-header-meta").textContent = leftVersion
    ? `${leftVersion.width ?? "?"} Ã— ${leftVersion.height ?? "?"} Â· ${formatShortTime(leftVersion.saved_at)}`
    : "";
  document.querySelector("#right-header-meta").textContent = rightVersion
    ? `${rightVersion.width ?? "?"} Ã— ${rightVersion.height ?? "?"} Â· ${formatShortTime(rightVersion.saved_at)}`
    : "";
  document.querySelector("#overlay-header-name").textContent =
    leftVersion && rightVersion ? `Version ${a} / Version ${b}` : "Overlay";
  document.querySelector("#overlay-header-meta").textContent = rightVersion
    ? `A / B Â· ${formatShortTime(rightVersion.saved_at)}`
    : "";
  document.querySelector("#changes-header-name").textContent = rightVersion
    ? `Version ${a} â†’ Version ${b}`
    : "Changed pixels";
  document.querySelector("#changes-header-meta").textContent = rightVersion
    ? `Changed pixels Â· ${formatShortTime(rightVersion.saved_at)}`
    : "";
  document.querySelector("#left-key").dataset.selected = String(selection.left !== null);
  document.querySelector("#right-key").dataset.selected = String(selection.right !== null);
}

async function loadDocuments(autoOpen = true) {
  const selectedId = selection.document?.id;
  const { documents } = await getJson("/api/documents");
  documentsById = new Map(documents.map((doc) => [String(doc.id), doc]));
  documentsEl.replaceChildren();
  documentsCount.textContent = String(documents.length);
  if (!documents.length) {
    documentsEl.append(node("p", "empty", "No tracked documents yet. Save a supported design file or track one below."));
    setNotice(compareStatus, "No tracked documents yet.");
    selection.document = null;
    setHeaderDocument(null);
    timelineEl.replaceChildren(node("p", "empty", "Track a design file in Available files to start its history."));
    return;
  }

  let firstButton = null;
  for (const doc of documents) {
    const button = node("button", "document");
    button.dataset.documentId = String(doc.id);
    button.title = doc.path ?? doc.label;
    button.append(node("span", "document-name", doc.label));
    button.append(node("span", "document-count", String(doc.version_count)));
    button.addEventListener("click", () => loadTimeline(doc, button));
    documentsEl.append(button);
    if (!firstButton) firstButton = button;
  }

  // Auto-open the first document so the timeline and comparison are ready immediately.
  if (autoOpen && firstButton) {
    firstButton.click();
  } else if (selectedId !== undefined) {
    const selected = documentsEl.querySelector(`[data-document-id="${selectedId}"]`);
    if (selected) selected.classList.add("selected");
  }
}

function renderFileNodes(items, container, depth = 0) {
  for (const item of items) {
    if (item.type === "folder") {
      const wrapper = node("div", "tree-folder");
      wrapper.setAttribute("role", "treeitem");
      wrapper.setAttribute("aria-expanded", "true");
      wrapper.append(node("span", "tree-state", "DIR"));
      const name = node("strong", "tree-name", item.name);
      name.title = item.name;
      wrapper.append(name);
      container.append(wrapper);
      const children = node("div", "tree-children");
      children.setAttribute("role", "group");
      renderFileNodes(item.children ?? [], children, depth + 1);
      container.append(children);
      continue;
    }

    const row = node("div", "tree-file");
    row.setAttribute("role", "treeitem");
    row.style.paddingInlineStart = `${Math.min(depth, 4) * 6}px`;
    const open = node("button", "tree-name", item.name);
    open.type = "button";
    open.disabled = !item.tracked || !item.document_id || !documentsById.has(String(item.document_id));
    const hint = open.disabled
      ? (item.tracked ? "No saved history yet" : "Track this file to open its version history")
      : "Open this file's version history";
    open.title = `${hint}\n${item.path}`;
    open.addEventListener("click", () => {
      const doc = documentsById.get(String(item.document_id));
      if (doc) loadTimeline(doc);
    });
    const select = document.createElement("input");
    select.type = "checkbox";
    select.className = "tree-select";
    select.dataset.path = item.path;
    select.setAttribute("aria-label", `Select ${item.name}`);
    const count = Number(item.version_count ?? 0);
    const saved = item.latest_saved_at ? ` Â· ${formatTime(item.latest_saved_at)}` : " Â· not yet saved";
    row.append(node("span", "tree-state", "FILE"), select, open);
    const meta = node("span", "tree-meta", `${count} version${count === 1 ? "" : "s"}${saved}`);
    meta.title = meta.textContent;
    row.append(meta);
    const toggle = node("button", "btn btn-sm btn-ghost tree-toggle", item.tracked ? "Untrack" : "Track");
    toggle.type = "button";
    toggle.title = `${item.tracked ? "Stop watching this file; keep its saved history" : "Start watching this file"}\n${item.path}`;
    toggle.addEventListener("click", () => toggleFileTracking(item, toggle));
    row.append(toggle);
    container.append(row);
  }
}

async function loadFileTree() {
  try {
    const payload = await getJson("/api/files");
    watchedFolderPath.textContent = payload.watched_folder;
    watchedFolderPath.title = payload.watched_folder;
    fileTreeEl.replaceChildren();
    if (!payload.tree.length) {
      fileTreeEl.append(node("p", "empty", "No supported design files found. Add a supported file, then refresh."));
      return;
    }
    renderFileNodes(payload.tree, fileTreeEl);
  } catch (error) {
    fileTreeEl.replaceChildren(node("p", "empty", `Could not load watched folder: ${error.message}`));
  }
}

async function updateFileTracking(path, tracked) {
  const response = await fetch("/api/files/track", {
    method: "POST",
    headers: {
      "x-sparklvc-token": sessionToken,
      "content-type": "application/json",
    },
    body: JSON.stringify({ path, tracked }),
  });
  const body = await response.text();
  if (!response.ok) throw new Error(body || `${response.status}`);
}

async function refreshTrackingViews() {
  await loadDocuments(false);
  await loadFileTree();
}

async function toggleFileTracking(item, button) {
  button.disabled = true;
  setNotice(fileTreeStatus, "Updating trackingâ€¦");
  try {
    await updateFileTracking(item.path, !item.tracked);
    setNotice(fileTreeStatus, item.tracked
      ? `Stopped watching ${item.name}. History is kept.`
      : `Started watching ${item.name}.`);
    await refreshTrackingViews();
  } catch (error) {
    setNotice(fileTreeStatus, `Could not change tracking: ${error.message}`, "danger");
    button.disabled = false;
  }
}

async function trackSelectedFiles(tracked) {
  const paths = Array.from(fileTreeEl.querySelectorAll(".tree-select:checked"))
    .map((checkbox) => checkbox.dataset.path)
    .filter(Boolean);
  if (!paths.length) {
    setNotice(fileTreeStatus, "Select one or more files first.");
    return;
  }

  trackSelectedButton.disabled = true;
  untrackSelectedButton.disabled = true;
  setNotice(fileTreeStatus, tracked ? "Tracking selectedâ€¦" : "Untracking selectedâ€¦");
  try {
    for (const path of paths) await updateFileTracking(path, tracked);
    setNotice(fileTreeStatus, `${tracked ? "Tracking" : "Stopped watching"} ${paths.length} file${paths.length === 1 ? "" : "s"}.`);
    await refreshTrackingViews();
  } catch (error) {
    setNotice(fileTreeStatus, `Could not change tracking: ${error.message}`, "danger");
  } finally {
    trackSelectedButton.disabled = false;
    untrackSelectedButton.disabled = false;
  }
}

const restoredFolderPath = document.querySelector("#restored-folder-path");

async function loadStorageStatus() {
  const status = await getJson("/api/status");
  const backup = status.backup_folder ?? "Not configured";
  backupFolderPath.textContent = backup;
  backupFolderPath.title = backup;
  backupDot.classList.toggle("active", Boolean(status.backup_folder));
  const messages = (status.warnings ?? []).map((warning) => warning.message ?? warning);
  if (status.last_error) messages.push(`Backup failed: ${status.last_error}`);
  setNotice(storageStatus, messages.join(" "), "warning");
  if (status.restored_folder) {
    restoredFolderPath.textContent = status.restored_folder;
    restoredFolderPath.title = status.restored_folder;
  }
}

async function showRestoredFolder() {
  try {
    const response = await fetch("/api/restored-folder/open", {
      method: "POST",
      headers: { "x-sparklvc-token": sessionToken },
    });
    if (!response.ok) throw new Error((await response.text()) || `${response.status}`);
  } catch (error) {
    setNotice(restoreStatus, `Could not open restored folder: ${error.message}`, "danger");
  }
}

async function exportHistory() {
  exportButton.disabled = true;
  const original = exportButton.textContent;
  exportButton.textContent = "Exportingâ€¦";
  setNotice(exportStatus, "Exporting historyâ€¦");
  try {
    const response = await fetch("/api/export", {
      method: "POST",
      headers: { "x-sparklvc-token": sessionToken },
    });
    const body = await response.text();
    if (!response.ok) throw new Error(body || `${response.status}`);
    const payload = JSON.parse(body);
    setNotice(exportStatus, `Exported history to: ${payload.path}`);
  } catch (error) {
    setNotice(exportStatus, `Export failed: ${error.message}`, "danger");
  }
  exportButton.textContent = original;
  exportButton.disabled = false;
}

async function loadTimeline(doc, docButton) {
  document.querySelectorAll(".document.selected").forEach((item) => item.classList.remove("selected"));
  if (docButton) docButton.classList.add("selected");
  else {
    const matching = documentsEl.querySelector(`[data-document-id="${doc.id}"]`);
    if (matching) matching.classList.add("selected");
  }
  setHeaderDocument(doc);
  timelineTitle.textContent = `${doc.label} timeline`;
  setNotice(compareStatus, "Loading versionsâ€¦");
  const { versions } = await getJson(`/api/documents/${doc.id}/versions`);
  selection.document = doc;
  selection.left = null;
  selection.right = null;
  versionMetaById = new Map(versions.map((version, index) => [version.id, { ...version, number: index + 1 }]));
  overlayAvailable = false;
  changesAvailable = false;
  modeOverlay.disabled = true;
  modeChanges.disabled = true;
  overlaySlider.disabled = true;
  setModeTitle(modeOverlay, "overlay", false);
  setModeTitle(modeChanges, "changes", false);
  setMode("side");
  setNotice(restoreStatus, "");
  timelineEl.replaceChildren();
  if (!versions.length) {
    setNotice(compareStatus, "No versions captured yet for this document.");
    timelineEl.append(node("p", "empty", "No versions yet."));
    return;
  }

  versions.forEach((version, index) => {
    const card = node("article", "version");
    card.setAttribute("role", "listitem");
    card.dataset.versionId = String(version.id);

    const top = node("div", "version-top");
    top.append(node("span", "version-number", `#${index + 1}`));
    const chooseLeft = node("button", "choose", "A");
    chooseLeft.type = "button";
    chooseLeft.title = `Set version #${index + 1} as A (previous)`;
    chooseLeft.addEventListener("click", () => chooseVersion("left", version.id, chooseLeft));
    const chooseRight = node("button", "choose", "B");
    chooseRight.type = "button";
    chooseRight.title = `Set version #${index + 1} as B (latest)`;
    chooseRight.addEventListener("click", () => chooseVersion("right", version.id, chooseRight));
    top.append(chooseLeft, chooseRight);
    card.append(top);

    const thumb = node("div", "version-thumb");
    if (version.preview_url) {
      const image = document.createElement("img");
      image.src = version.preview_url;
      image.alt = `Preview saved at ${formatTime(version.saved_at)}`;
      image.loading = "lazy";
      thumb.append(image);
    } else {
      const missing = node("div", "no-preview", "No preview");
      if (version.reason) missing.title = version.reason;
      thumb.append(missing);
    }
    card.append(thumb);

    const meta = node("div", "version-meta");
    const time = node("time", "version-time", formatShortTime(version.saved_at));
    time.dateTime = version.saved_at;
    time.title = formatTime(version.saved_at);
    meta.append(time);
    if (version.width && version.height) {
      meta.append(node("span", "version-dims", `${version.width}Ã—${version.height}`));
    }
    card.append(meta);

    if (version.reason) {
      const reason = node("p", "version-reason", version.reason);
      reason.title = version.reason;
      card.append(reason);
    }

    const actions = node("div", "version-actions");
    const restore = node("button", "restore", "Restore copy");
    restore.type = "button";
    restore.title = "Save a new copy of this version outside your watched folder";
    restore.addEventListener("click", () => restoreVersion(version.id));
    actions.append(restore);
    card.append(actions);
    timelineEl.append(card);
  });

  // Auto-select the two most recent versions so Overlay and Changes work immediately.
  autoSelectVersions(versions, timelineEl);
}

function autoSelectVersions(versions, container) {
  const cards = Array.from(container.querySelectorAll(".version"));
  if (cards.length < 2) {
    setNotice(compareStatus, "Only one version saved so far. Save again to compare changes.");
    return;
  }
  const leftCard = cards[cards.length - 2];
  const rightCard = cards[cards.length - 1];
  const leftBtn = leftCard.querySelectorAll(".choose")[0];
  const rightBtn = rightCard.querySelectorAll(".choose")[1];
  if (leftBtn && rightBtn) {
    chooseVersion("left", versions[versions.length - 2].id, leftBtn);
    chooseVersion("right", versions[versions.length - 1].id, rightBtn);
  }
}

function chooseVersion(side, versionId, button) {
  selection[side] = versionId;
  const idx = side === "left" ? 0 : 1;
  document.querySelectorAll(".version").forEach((card) => {
    const buttons = card.querySelectorAll(".choose");
    buttons[idx]?.classList.toggle("selected", buttons[idx] === button);
    card.classList.toggle("selected-a", side === "left" && buttons[idx] === button);
    card.classList.toggle("selected-b", side === "right" && buttons[idx] === button);
  });

  if (selection.left !== null && selection.right !== null) {
    if (selection.left === selection.right) {
      setNotice(compareStatus, "Pick two different versions for a meaningful comparison.", "warning");
      return;
    }
    loadCompare(selection.document, selection.left, selection.right);
  } else {
    setNotice(compareStatus, "Select the other version (A or B) to compare.");
  }
}

async function restoreVersion(versionId) {
  setNotice(restoreStatus, "Restoring copyâ€¦");
  try {
    const response = await fetch(
      `/api/documents/${selection.document.id}/versions/${versionId}/restore`,
      {
        method: "POST",
        headers: { "x-sparklvc-token": sessionToken },
      }
    );
    const body = await response.text();
    if (!response.ok) throw new Error(body || `${response.status}`);
    const payload = JSON.parse(body);
    setNotice(restoreStatus, `Restored: ${payload.path}`);
  } catch (error) {
    setNotice(restoreStatus, `Restore failed: ${error.message}`, "danger");
  }
}

function setPreview(image, version, label) {
  const pane = image.closest(".pane");
  if (version?.preview_url) {
    pane?.classList.add("loading");
    pane?.classList.remove("is-empty");
    image.onload = () => {
      pane?.classList.remove("loading");
      measureFit();
    };
    image.onerror = () => {
      pane?.classList.remove("loading");
      pane?.classList.add("is-empty");
    };
    image.src = version.preview_url;
    image.alt = `${label} preview (${formatTime(version.saved_at)})`;
  } else {
    image.removeAttribute("src");
    image.alt = `${label} preview unavailable`;
    pane?.classList.remove("loading");
    pane?.classList.add("is-empty");
  }
}

async function loadCompare(doc, leftId, rightId) {
  setNotice(compareStatus, "Comparing versionsâ€¦");
  try {
    const payload = await getJson(
      `/api/documents/${doc.id}/compare?left=${leftId}&right=${rightId}`
    );
    setPreview(leftPreview, payload.left, "Version A");
    setPreview(rightPreview, payload.right, "Version B");
    setPreview(overlayLeft, payload.left, "Version A");
    setPreview(overlayRight, payload.right, "Version B");
    setPreview(changesBase, payload.right, "Version B");
    updatePaneHeaders(payload.left, payload.right);

    const messages = [];
    if (payload.size_warning) messages.push(payload.size_warning);
    if (!payload.left.preview_url && payload.left.reason) messages.push(`A: ${payload.left.reason}`);
    if (!payload.right.preview_url && payload.right.reason) messages.push(`B: ${payload.right.reason}`);
    setNotice(compareWarning, messages.join(" "), "warning");

    overlayAvailable = payload.overlay_available;
    overlaySlider.disabled = !overlayAvailable;
    modeOverlay.disabled = !overlayAvailable;
    setModeTitle(modeOverlay, "overlay", overlayAvailable);
    if (!overlayAvailable && activeMode === "overlay") setMode("side");

    await loadDiff(doc, leftId, rightId);

    setNotice(compareStatus, "");
    syncOverlaySlider();
    resetCompare();
    setMode(activeMode);
    measureFit();
  } catch (error) {
    setNotice(compareStatus, `Comparison failed: ${error.message}`, "danger");
    overlayAvailable = false;
    changesAvailable = false;
    modeOverlay.disabled = true;
    modeChanges.disabled = true;
    setMode("side");
  }
}

async function loadDiff(doc, leftId, rightId) {
  let payload;
  try {
    payload = await getJson(
      `/api/documents/${doc.id}/diff?left=${leftId}&right=${rightId}`
    );
  } catch (error) {
    changesAvailable = false;
    modeChanges.disabled = true;
    setModeTitle(modeChanges, "changes", false);
    changesOverlay.removeAttribute("src");
    setNotice(compareWarning, `Changed pixels unavailable: ${error}`, "warning");
    if (activeMode === "changes") setMode("side");
    return;
  }

  changesAvailable = payload.status === "ok";
  modeChanges.disabled = !changesAvailable;
  setModeTitle(modeChanges, "changes", changesAvailable);
  if (payload.diff_url) {
    changesOverlay.src = payload.diff_url;
  } else {
    changesOverlay.removeAttribute("src");
  }

  const messages = [];
  if (payload.status === "ok") {
    messages.push(`${payload.changed_pixels} of ${payload.total_pixels} pixels changed.`);
    document.querySelector("#changes-header-meta").textContent =
      `${payload.changed_pixels.toLocaleString()} px changed`;
  }
  if (payload.size_warning) messages.push(payload.size_warning);
  if (payload.reason) messages.push(payload.reason);
  if (payload.status === "missing_preview") messages.push("Preview unavailable.");
  setNotice(compareWarning, messages.join(" "), "warning");
  if (!changesAvailable && activeMode === "changes") setMode("side");
  syncChangesHighlight();
}

function measureFit() {
  const activePane = activeMode === "overlay" ? "#overlay-pane"
    : activeMode === "changes" ? "#changes-pane" : "#left-pane";
  const rect = document.querySelector(activePane)?.getBoundingClientRect();
  const images = [leftPreview, rightPreview, overlayLeft, overlayRight, changesBase, changesOverlay];
  const sizes = images
    .filter((image) => image.naturalWidth && image.naturalHeight)
    .map((image) => ({ width: image.naturalWidth, height: image.naturalHeight }));
  if (!rect || !rect.width || !rect.height || !sizes.length) return;
  const naturalWidth = Math.max(...sizes.map((size) => size.width));
  const naturalHeight = Math.max(...sizes.map((size) => size.height));
  const padding = 36;
  fitScale = Math.min(
    Math.max(rect.width - padding, 1) / naturalWidth,
    Math.max(rect.height - padding, 1) / naturalHeight
  );
  const width = `${naturalWidth * fitScale}px`;
  const height = `${naturalHeight * fitScale}px`;
  canvases.forEach((canvas) => {
    canvas.style.width = width;
    canvas.style.height = height;
  });
  applyCompareTransform();
}

function applyCompareTransform() {
  shell.style.setProperty("--zoom", String(compareTransform.scale));
  shell.style.setProperty("--pan-x", `${compareTransform.x}px`);
  shell.style.setProperty("--pan-y", `${compareTransform.y}px`);
  zoomPercent.textContent = `${Math.round(fitScale * compareTransform.scale * 100)}%`;
}

function syncZoom(direction) {
  const factor = direction > 0 ? 1.2 : 1 / 1.2;
  compareTransform.scale = Math.min(8, Math.max(0.25, compareTransform.scale * factor));
  applyCompareTransform();
}

function syncPan(dx, dy) {
  compareTransform.x += dx;
  compareTransform.y += dy;
  applyCompareTransform();
}

function resetCompare() {
  compareTransform.scale = 1;
  compareTransform.x = 0;
  compareTransform.y = 0;
  applyCompareTransform();
}

// --- Interaction handlers --------------------------------------------------
function setMode(mode) {
  const requested = mode === "overlay" || mode === "changes" ? mode : "side";
  const available =
    requested === "overlay" ? overlayAvailable : requested === "changes" ? changesAvailable : true;
  activeMode = available ? requested : "side";
  compareSection.hidden = activeMode !== "side";
  overlaySection.hidden = activeMode !== "overlay";
  changesSection.hidden = activeMode !== "changes";
  overlayControls.hidden = activeMode !== "overlay";
  changesControls.hidden = activeMode !== "changes";
  [[modeSide, "side"], [modeOverlay, "overlay"], [modeChanges, "changes"]].forEach(([button, name]) => {
    const selected = activeMode === name;
    button.classList.toggle("selected", selected);
    button.setAttribute("aria-pressed", String(selected));
  });
  measureFit();
}

function syncOverlaySlider() {
  const percent = Number(overlaySlider.value);
  overlayRight.style.clipPath = `inset(0 0 0 ${percent}%)`;
}

function syncChangesHighlight() {
  changesOverlay.style.opacity = highlightOpacity.value;
}

syncThemeButton();
themeToggleButton.addEventListener("click", () => {
  setTheme(rootElement.dataset.theme === "dark" ? "light" : "dark");
});

document.querySelector("#zoom-in").addEventListener("click", () => syncZoom(1));
document.querySelector("#zoom-out").addEventListener("click", () => syncZoom(-1));
document.querySelector("#zoom-reset").addEventListener("click", resetCompare);
modeSide.addEventListener("click", () => setMode("side"));
modeOverlay.addEventListener("click", () => {
  if (!overlayAvailable) {
    setNotice(compareStatus, "Overlay needs two different versions with previews. Select A and B first.");
    return;
  }
  setMode("overlay");
});
modeChanges.addEventListener("click", () => {
  if (!changesAvailable) {
    setNotice(compareStatus, "Changes needs two different versions with previews. Select A and B first.");
    return;
  }
  setMode("changes");
});
overlaySlider.addEventListener("input", syncOverlaySlider);
highlightOpacity.addEventListener("input", syncChangesHighlight);
modeOverlay.disabled = true;
modeChanges.disabled = true;
overlaySlider.disabled = true;
setModeTitle(modeOverlay, "overlay", false);
setModeTitle(modeChanges, "changes", false);
syncOverlaySlider();
syncChangesHighlight();
setMode("side");
panes.forEach((pane) => pane.classList.add("is-empty"));

panes.forEach((pane) => {
  pane.addEventListener(
    "wheel",
    (event) => {
      event.preventDefault();
      syncZoom(event.deltaY < 0 ? 1 : -1);
    },
    { passive: false }
  );
  pane.addEventListener("pointerdown", (event) => {
    drag = { pane, x: event.clientX, y: event.clientY };
    pane.setPointerCapture(event.pointerId);
  });
  pane.addEventListener("pointermove", (event) => {
    if (!drag || drag.pane !== pane) return;
    syncPan(event.clientX - drag.x, event.clientY - drag.y);
    drag = { pane, x: event.clientX, y: event.clientY };
  });
  const endDrag = () => {
    drag = null;
  };
  pane.addEventListener("pointerup", endDrag);
  pane.addEventListener("pointercancel", endDrag);
});

const workspace = document.querySelector(".workspace");
if (toggleSidebarButton && sidebar) {
  toggleSidebarButton.addEventListener("click", () => {
    const collapsed = sidebar.classList.toggle("collapsed");
    workspace.classList.toggle("sidebar-collapsed", collapsed);
    toggleSidebarButton.setAttribute("aria-expanded", String(!collapsed));
    toggleSidebarButton.setAttribute("title", collapsed ? "Show sidebar" : "Hide sidebar");
    measureFit();
  });
}

exportButton.addEventListener("click", () => exportHistory());
if (document.querySelector("#open-restored-folder")) {
  document.querySelector("#open-restored-folder").addEventListener("click", () => showRestoredFolder());
}
if (refreshFileTreeButton) {
  refreshFileTreeButton.addEventListener("click", refreshTrackingViews);
}
if (trackSelectedButton) {
  trackSelectedButton.addEventListener("click", () => trackSelectedFiles(true));
}
if (untrackSelectedButton) {
  untrackSelectedButton.addEventListener("click", () => trackSelectedFiles(false));
}

window.addEventListener("resize", measureFit);

window.addEventListener("keydown", (event) => {
  if (event.altKey || event.ctrlKey || event.metaKey) return;
  const tag = event.target?.tagName;
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
  if (event.key === "+" || event.key === "=") syncZoom(1);
  else if (event.key === "-") syncZoom(-1);
  else if (event.key === "0") resetCompare();
});

loadDocuments().catch((error) => {
  documentsEl.replaceChildren(node("p", "empty", String(error)));
});
loadFileTree();
loadStorageStatus().catch((error) => {
  setNotice(storageStatus, `Storage status unavailable: ${error}`, "warning");
});
setInterval(() => loadStorageStatus().catch(() => {}), 60000);
setInterval(() => {
  loadDocuments(false).then(loadFileTree).catch(() => {});
}, 10000);


