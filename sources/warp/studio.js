(() => {
  "use strict";

  const W = window.Warp;
  const L = window.WarpLayers;
  const desktop = window.warpStudioDesktop ? window.chrome?.webview : null;
  const $ = (id) => document.getElementById(id);
  const viewport = $("viewport");
  const controlCursor = $("control-cursor");
  const overlay = $("overlay");
  const ctx = overlay.getContext("2d");
  const scene = $("scene");
  const sceneContext = scene.getContext("2d");
  const layerBlend = $("layer-blend");
  const layerOpacity = $("layer-opacity");
  const opacityValue = $("layer-opacity-value");
  layerBlend.replaceChildren(...Array.from(L.blendModes.keys(), (mode) =>
    new Option(mode.replace(/\b[a-z]/g, (letter) => letter.toUpperCase()), mode)));
  const icons = {
    folder: '<path d="M3 19V5h7l2 3h9v11z"/>',
    layers: '<path d="m12 3 9 5-9 5-9-5 9-5zM3 12l9 5 9-5M3 16l9 5 9-5"/>',
    chevron: '<path d="m6 9 6 6 6-6"/>',
    undo: '<path d="m8 5-5 5 5 5m-5-5h12a5 5 0 0 1 0 10h-3"/>',
    redo: '<path d="m16 5 5 5-5 5m5-5H9a5 5 0 0 0 0 10h3"/>',
    download: '<path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/>',
    cursor: '<path d="m5 3 14 10-7 1-3 6L5 3z"/>',
    pin: '<path d="M12 3v6m0 6v6M3 12h6m6 0h6"/><circle cx="12" cy="12" r="3"/>',
    hand: '<path d="M8 13V6a1.5 1.5 0 0 1 3 0v5-7a1.5 1.5 0 0 1 3 0v7-5a1.5 1.5 0 0 1 3 0v6-2a1.5 1.5 0 0 1 3 0v4a7 7 0 0 1-7 7h-1c-2 0-3-1-4-3l-4-5a1.6 1.6 0 0 1 2-2l2 2z"/>',
    move: '<path d="M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3m12-6 3 3-3 3"/>',
    grid: '<rect x="4" y="4" width="16" height="16" rx="1"/><path d="M4 12h16M12 4v16"/>',
    compare: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M12 3v18m-8-6 4-4 3 3m2 2 4-4 4 4"/>',
    help: '<circle cx="12" cy="12" r="9"/><path d="M9 9a3 3 0 1 1 4 3c-1 .4-1 1-1 2m0 3h.01"/>',
    image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8" cy="9" r="1.4"/><path d="m4 17 5-4 3 3 4-5 5 6"/>',
    minus: '<path d="M5 12h14"/>',
    plus: '<path d="M5 12h14m-7-7v14"/>',
    fit: '<path d="M9 4H4v5m11-5h5v5M4 15v5h5m11-5v5h-5"/><rect x="8" y="8" width="8" height="8" rx="1"/>',
    sliders: '<path d="M5 3v5m0 4v9m7-18v10m0 4v4m7-18v3m0 4v11M2 8h6m1 9h6m1-11h6"/>',
    grip: '<path d="M8 5h.01M16 5h.01M8 12h.01M16 12h.01M8 19h.01M16 19h.01" stroke-width="3"/>',
    trash: '<path d="M4 6h16m-14 0 1 15h10l1-15M9 6V3h6v3m-5 4v7m4-7v7"/>',
    eye: '<path d="M2 12s4-6 10-6 10 6 10 6-4 6-10 6-10-6-10-6z"/><circle cx="12" cy="12" r="2.5"/>',
    "eye-off": '<path d="m3 3 18 18M10 6a12 12 0 0 1 2 0c6 0 10 6 10 6a20 20 0 0 1-3 3M6 7.5A19 19 0 0 0 2 12s4 6 10 6a10 10 0 0 0 4-.8"/>',
    lock: '<rect x="5" y="10" width="14" height="10" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 4v2"/>',
    unlock: '<rect x="5" y="10" width="14" height="10" rx="2"/><path d="M8 10V7a4 4 0 0 1 7.5-2m-3.5 9v2"/>',
    duplicate: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M5 16H4V4h12v1"/>',
    brush: '<path d="m9 14 10-10a2.1 2.1 0 1 1 3 3L12 17m-3-3a3 3 0 0 0-4 3c0 2-2 3-3 3 5 2 10 0 10-3l-3-3z"/>',
    eraser: '<path d="m7 20-4-4a2 2 0 0 1 0-3L13 3a2 2 0 0 1 3 0l5 5a2 2 0 0 1 0 3l-9 9H7Zm-1-9 8 8m-2 1h10"/>',
    close: '<path d="m6 6 12 12M18 6 6 18"/>',
  };
  function drawIcon(element, icon) {
    if (element.dataset.renderedIcon === icon) return;
    element.dataset.icon = element.dataset.renderedIcon = icon;
    element.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + icons[icon] + '</svg>';
  }
  for (const span of document.querySelectorAll("[data-icon]")) drawIcon(span, span.dataset.icon);
  $("version").textContent = "v" + W.VERSION;

  const past = [];
  const future = [];
  let state = W.create();
  let doc = null;
  let project = null;
  let active = 0;
  let resolution = "native";
  let layerPickerKey = "";
  let layerActionKey = "";
  let layerDrag = null;
  let layerDropRow = null;
  const layerDragType = "application/x-warp-studio-layer";
  let selection = "g12";
  let preview = L.canvas(1, 1);
  let renderer;
  let mode = "warp";
  let space = false;
  let original = false;
  let showGrid = true;
  let showRadius = true;
  let showFolds = true;
  let quality = false;
  let zoom = 1;
  let offsetX = 0;
  let offsetY = 0;
  let fitted = true;
  let drag = null;
  let hover = null;
  let controlPointer = null;
  let request = 0;
  let loadToken = 0;
  let pendingImport = null;
  let pickerKey = "";
  let rangeBefore = null;
  let opacityBefore = null;
  let cachedMesh = null;
  let sceneDirty = true;
  let sceneKey = "";
  let scenePass = 0;
  const renderedLayers = [];
  const inactiveMeshes = new WeakMap();
  let gestureDirty = false;
  let projectDirty = false;
  let projectRevision = 0;
  let savingProject = null;
  window.warpStudioHasUnsavedChanges = () => projectDirty || Boolean(opacityBefore || rangeBefore || (drag && !drag.pan && gestureDirty));
  let view = null;

  const say = (message) => { $("status").textContent = message; };
  const isControlTool = () => mode === "brush" || mode === "eraser";
  const pressed = (id, on) => $(id).setAttribute("aria-pressed", String(on));
  const snapshot = () => ({
    active, selection,
    layers: project.layers.map((layer, index) => ({ ...layer, mesh: index === active ? structuredClone(state) : layer.mesh })),
  });
  const current = (key = selection) => key ? (key[0] === "p" ? state.pins : state.nodes)[Number(key.slice(1))] : null;
  const isPin = (key = selection) => Boolean(key?.startsWith("p"));
  const canEdit = (point, key = selection) => point && !doc?.locked && !doc?.control && !point.locked && !W.anchored(state, point, isPin(key));

  function startRenderer() {
    try {
      renderer = new W.WebRenderer(preview);
      $("renderer").lastChild.textContent = " WebGL 2";
      $("renderer").classList.remove("cpu");
      preview.addEventListener("webglcontextlost", () => {
        if (renderer instanceof W.WebRenderer) {
          softwarePreview();
          drawSoon();
        }
      });
    } catch {
      softwarePreview();
    }
  }

  function softwarePreview() {
    const oldRenderer = renderer;
    preview = L.canvas(1, 1);
    renderer = new W.SoftwareRenderer(preview);
    renderedLayers.length = 0;
    sceneDirty = true;
    oldRenderer?.release?.();
    $("renderer").lastChild.textContent = " CPU fallback";
    $("renderer").classList.add("cpu");
  }

  function commit(before) {
    projectDirty = true;
    projectRevision++;
    past.push({ before, after: snapshot() });
    if (past.length > 80) past.shift();
    future.length = 0;
    const measure = () => {
      const sources = new Set(project.layers.map((layer) => layer.source));
      for (const entry of past) {
        for (const layer of entry.before.layers) sources.add(layer.source);
        for (const layer of entry.after.layers) sources.add(layer.source);
      }
      return [...sources].reduce((sum, source) => sum + source.width * source.height, 0);
    };
    while (past.length && measure() > L.TOTAL_PIXELS * 1.5) past.shift();
    syncHistory();
  }

  function edit(callback, allowLocked = false) {
    if (!doc || drag || (doc.locked && !allowLocked)) return;
    commitOpacity();
    const before = snapshot();
    if (callback() === false) return;
    commit(before);
    changed();
    syncControls();
  }

  function syncHistory() {
    $("undo").disabled = !past.length;
    $("redo").disabled = !future.length;
  }

  function history(from, to) {
    if (drag) return;
    commitOpacity();
    if (!from.length) return;
    const entry = from.pop();
    to.push(entry);
    restoreSnapshot(from === past ? entry.before : entry.after);
    projectDirty = true;
    projectRevision++;
    changed();
    syncControls(true);
    say(from === past ? "Undid last edit" : "Redid last edit");
  }

  function restoreSnapshot(before) {
    project.layers = before.layers.map((layer) => ({ ...layer }));
    layerPickerKey = "";
    repairResolution();
    activate(before.active, before.selection);
  }

  function repairResolution() {
    if (resolution !== "native" && !project.layers.some((layer) => layer.id === resolution)) {
      resolution = "native";
    }
  }

  function activate(index, selected) {
    active = index;
    doc = project.layers[index];
    // Inactive meshes may be shared by history snapshots. Only the active copy is editable.
    state = doc.mesh = structuredClone(doc.mesh);
    selection = selected === undefined ? "g" + (Math.floor(state.rows / 2) * state.cols + Math.floor(state.cols / 2)) : selected;
    hover = null;
    rangeBefore = null;
  }

  function makeLayerRow(layer) {
    const row = document.createElement("li");
    row.className = "layer-row";
    row.classList.toggle("control-layer", Boolean(layer.control));
    row.dataset.layerId = layer.id;
    const action = (key) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "layer-" + key;
      if (key !== "name") button.classList.add("icon-button");
      button.onclick = () => layerAction(layer.id, key);
      return button;
    };
    const name = action("name");
    name.title = layer.name + " · Drag to reorder";
    name.draggable = true;
    const thumbnail = L.canvas(44, 44);
    thumbnail.className = "layer-thumbnail";
    thumbnail.setAttribute("aria-hidden", "true");
    const scale = 44 / Math.max(layer.width, layer.height);
    const width = layer.width * scale, height = layer.height * scale;
    thumbnail.getContext("2d").drawImage(layer.small, (44 - width) / 2, (44 - height) / 2, width, height);
    const caption = document.createElement("span");
    caption.textContent = layer.name;
    name.append(thumbnail, caption);
    row.append(action("eye"), name, action("lock"), action("duplicate"), action("delete"));
    return row;
  }

  function layerAction(id, action) {
    if (!doc || drag) return;
    const index = project.layers.findIndex((layer) => layer.id === id);
    if (index < 0) return;
    const layer = project.layers[index];
    if (action === "name") {
      if (index === active) return;
      commitOpacity();
      activate(index);
      changed();
      syncControls(true);
      return;
    }
    if (action === "duplicate") {
      const duplicate = L.duplicateLayer(layer);
      try {
        L.checkStack([...project.layers, duplicate]);
      } catch (error) {
        say(error.message);
        return;
      }
      edit(() => {
        project.layers.splice(index + 1, 0, duplicate);
        activate(index + 1);
      }, true);
    } else if (action === "delete") {
      if (layer.locked || project.layers.length < 2) return;
      edit(() => {
        project.layers.splice(index, 1);
        repairResolution();
        if (layer === doc) activate(Math.min(index, project.layers.length - 1));
        else active = project.layers.indexOf(doc);
      }, true);
    } else {
      edit(() => {
        if (action === "eye") layer.visible = !layer.visible;
        if (action === "lock") layer.locked = !layer.locked;
      }, true);
      return;
    }
    syncControls(true);
    $("layer-list").querySelector('[aria-current="true"]')?.focus({ preventScroll: true });
  }

  function syncLayers() {
    const rows = project?.layers || [];
    const list = $("layer-list");
    const key = JSON.stringify(rows.map((layer) => [layer.id, layer.name, layer.width, layer.height]));
    if (layerPickerKey !== key) {
      if (layerDrag) finishLayerDrag();
      layerPickerKey = key;
      layerActionKey = "";
      const label = (layer, index) => "Layer " + (index + 1) + " · " + layer.name;
      list.replaceChildren(...[...rows].reverse().map(makeLayerRow));
      $("resolution-layer").replaceChildren(...rows.map((layer, i) => new Option(label(layer, i) + " · " + layer.width + " × " + layer.height, layer.id)),
        new Option("Native frame dimensions", "native"));
    }
    const actionKey = JSON.stringify([key, active, rows.map((layer) => [layer.visible, layer.locked])]);
    if (layerActionKey !== actionKey) {
      layerActionKey = actionKey;
      const previousRow = list.querySelector(".selected");
      [...list.children].forEach((row, offset) => {
        const layer = rows[rows.length - 1 - offset];
        row.classList.toggle("selected", layer === doc);
        row.classList.toggle("layer-hidden", !layer.visible);
        const [eye, name, lock, duplicate, remove] = row.children;
        name.setAttribute("aria-current", String(layer === doc));
        for (const [button, icon, label] of [
          [eye, layer.visible ? "eye" : "eye-off", "Layer visibility"],
          [lock, layer.locked ? "lock" : "unlock", "Lock layer"],
          [duplicate, "duplicate", "Duplicate layer"],
          [remove, "trash", "Delete layer"],
        ]) {
          drawIcon(button, icon);
          button.setAttribute("aria-label", label + " · " + layer.name);
          button.title = label;
        }
        eye.setAttribute("aria-pressed", String(layer.visible));
        lock.setAttribute("aria-pressed", String(layer.locked));
        duplicate.disabled = rows.length >= L.MAX_LAYERS;
        remove.disabled = layer.locked || rows.length <= 1;
      });
      const selectedRow = list.children[rows.length - 1 - active];
      if (selectedRow && selectedRow !== previousRow) {
        const listTop = list.getBoundingClientRect().top + list.clientTop;
        const row = selectedRow.getBoundingClientRect();
        if (row.top < listTop) list.scrollTop += row.top - listTop;
        else if (row.bottom > listTop + list.clientHeight) list.scrollTop += row.bottom - listTop - list.clientHeight;
      }
    }
    $("resolution-layer").value = resolution;
    $("layer-count").textContent = rows.length ? String(rows.length) : "";
    const locked = !doc || doc.locked;
    $("add-control").disabled = !doc || rows.length >= L.MAX_LAYERS;
    $("layer-scale").disabled = $("apply-layer-scale").disabled = locked;
    $("guide-style").value = doc?.guideStyle || "off";
    $("guide-color").value = doc?.guideColor || (active === 0 ? "cyan" : "magenta");
    $("guide-style").disabled = $("guide-color").disabled = locked || doc?.control;
    layerBlend.disabled = layerOpacity.disabled = locked;
    layerBlend.value = doc?.blend ?? "normal";
    layerOpacity.value = String(Math.round((doc?.opacity ?? 1) * 100));
    opacityValue.textContent = doc ? layerOpacity.value + "%" : "—";
    $("layer-info").textContent = doc ? "Source " + doc.width.toLocaleString() + " × " + doc.height.toLocaleString() + " px" : "";
    for (const [id, key] of [["layer-width", "renderWidth"], ["layer-height", "renderHeight"], ["layer-x", "x"], ["layer-y", "y"], ["layer-rotation", "rotation"]]) {
      $(id).disabled = locked;
      if (document.activeElement !== $(id)) $(id).value = doc ? +doc[key].toFixed(2) : "";
    }
  }

  function syncControls(updateGrid = false) {
    syncLayers();
    const point = current();
    if (updateGrid) {
      $("cols").value = state.cols;
      $("rows").value = state.rows;
    }
    const hasDoc = Boolean(doc);
    $("export").disabled = !hasDoc;
    if (window.warpPaletteHost) syncPaletteTransferButtons();
    $("save-project").disabled = !hasDoc || Boolean(savingProject);
    for (const id of ["cols", "rows", "apply-grid", "reset-warp", "interpolation", "edges", "amount"]) $(id).disabled = !hasDoc || doc.locked || doc.control;
    const pinCount = state.pins.length;
    $("grid-count").textContent = state.nodes.length + " nodes" + (pinCount ? " + " + pinCount + (pinCount === 1 ? " pin" : " pins") : "");
    $("interpolation").value = state.interpolation;
    $("edges").checked = state.edges;
    $("show-radius").checked = showRadius;
    $("quality").checked = quality;
    $("node-kind").textContent = point ? (isPin() ? "Free pin" : cornerName(point) || "Grid node") : "None";
    $("no-node").hidden = Boolean(point && hasDoc);
    // Keep the keyboard node picker available after deselection.
    $("node-settings").hidden = !hasDoc || doc.control;
    const key = [state.cols, state.rows, state.pins.length].join("/");
    if (pickerKey !== key) {
      pickerKey = key;
      const options = [new Option("Select a node", "")];
      state.nodes.forEach((item, i) => options.push(new Option(cornerName(item) || "Row " + (Math.floor(i / state.cols) + 1) + " · Column " + (i % state.cols + 1), "g" + i)));
      state.pins.forEach((_, i) => options.push(new Option("Free pin " + (i + 1), "p" + i)));
      $("node-select").replaceChildren(...options);
    }
    $("node-select").value = point ? selection : "";
    const writable = Boolean(hasDoc && canEdit(point));
    const fixed = point && W.anchored(state, point, isPin());
    for (const id of ["node-x", "node-y", "strength", "influence", "radius", "spread", "angle", "falloff", "reset-node"]) $(id).disabled = !writable;
    $("locked").disabled = !point || fixed || doc?.locked || doc?.control;
    $("delete-node").disabled = !writable || !isPin();
    $("locked").checked = Boolean(point?.locked || fixed);
    $("falloff").value = point?.falloff || "smooth";
    if (document.activeElement !== $("node-x") || drag) $("node-x").value = point && doc ? +(point.dx * doc.renderWidth).toFixed(2) : "";
    if (document.activeElement !== $("node-y") || drag) $("node-y").value = point && doc ? +(point.dy * doc.renderHeight).toFixed(2) : "";
    for (const id of ["strength", "influence", "radius", "spread", "angle"]) {
      if (point) $(id).value = point[id];
      $(id + "-value").textContent = point ? Math.round(point[id]) + (id === "angle" ? "°" : "%") : "—";
    }
    $("amount").value = state.amount;
    $("amount-value").textContent = state.amount + "%";
    syncHistory();
    syncBrushControls();
    setHint();
    setCursor();
  }

  function cornerName(point) {
    if (![0, 1].includes(point.x) || ![0, 1].includes(point.y)) return "";
    return (point.y ? "Bottom" : "Top") + (point.x ? " right" : " left") + " corner";
  }

  function changed() {
    if (doc) doc.mesh = state;
    for (let i = renderedLayers.length - 1; i >= 0; i--) {
      if (!project.layers.some((layer) => layer.id === renderedLayers[i].id)) renderedLayers.splice(i, 1);
    }
    cachedMesh = null;
    compositionChanged();
  }

  function compositionChanged() {
    exportLayers = null;
    sceneDirty = true;
    drawSoon();
  }

  function drawSoon() {
    if (!request) request = requestAnimationFrame(draw);
  }

  function mesh() {
    if (!cachedMesh) {
      const identity = original || !W.hasWarp(state);
      cachedMesh = W.tessellate(state, doc.width, doc.height, identity ? 1 : quality ? 136 : 64, identity);
    }
    return cachedMesh;
  }

  function layerMesh(layer) {
    if (layer === doc) return mesh();
    if (!W.hasWarp(layer.mesh)) return null;
    const cached = inactiveMeshes.get(layer.mesh);
    if (cached?.quality === quality) return cached.surface;
    const surface = W.tessellate(layer.mesh, layer.width, layer.height, quality ? 136 : 64);
    inactiveMeshes.set(layer.mesh, { quality, surface });
    return surface;
  }

  function normalizeAngle(degrees) {
    const angle = degrees % 360;
    return angle > 180 ? angle - 360 : angle < -180 ? angle + 360 : angle;
  }

  function rotateVector(x, y, degrees) {
    if (!degrees) return [x, y];
    const radians = degrees * Math.PI / 180;
    const c = Math.abs(degrees) === 90 ? 0 : Math.cos(radians);
    const s = Math.abs(degrees) === 180 ? 0 : Math.sin(radians);
    return [x * c - y * s, x * s + y * c];
  }

  function localPoint(x, y) {
    const cx = view.left + view.width / 2, cy = view.top + view.height / 2;
    const [dx, dy] = rotateVector(x - cx, y - cy, -doc.rotation);
    return [cx + dx, cy + dy];
  }

  // Rotate after mesh deformation, in document pixels. Keep the editing mesh local.
  const rotations = new WeakMap();
  function renderSurface(layer, surface) {
    if (!layer.rotation) return surface;
    const { rotation, renderWidth: w, renderHeight: h } = layer;
    const cached = rotations.get(layer);
    if (cached && cached.base === surface && cached.rotation === rotation && cached.w === w && cached.h === h)
      return cached.result;
    const base = surface || W.tessellate(layer.mesh, layer.width, layer.height, 1, true);
    const vertices = base.vertices.slice();
    const bounds = { left: Infinity, top: Infinity, right: -Infinity, bottom: -Infinity };
    const [c, s] = rotateVector(1, 0, rotation);
    for (let i = 0; i < vertices.length; i += 4) {
      const x = (vertices[i] - .5) * w, y = (vertices[i + 1] - .5) * h;
      const u = vertices[i] = .5 + (x * c - y * s) / w;
      const v = vertices[i + 1] = .5 + (x * s + y * c) / h;
      bounds.left = Math.min(bounds.left, u);
      bounds.right = Math.max(bounds.right, u);
      bounds.top = Math.min(bounds.top, v);
      bounds.bottom = Math.max(bounds.bottom, v);
    }
    const result = { ...base, vertices, bounds };
    rotations.set(layer, { base: surface, rotation, w, h, result });
    return result;
  }

  function placement(layer, surface, position) {
    const outer = surface?.bounds || { left: 0, top: 0, right: 1, bottom: 1 };
    return {
      left: position.left + outer.left * position.width,
      top: position.top + outer.top * position.height,
      right: position.left + outer.right * position.width,
      bottom: position.top + outer.bottom * position.height,
    };
  }

  function relativeBounds(rect, position) {
    return {
      left: (rect.left - position.left) / position.width, top: (rect.top - position.top) / position.height,
      right: (rect.right - position.left) / position.width, bottom: (rect.bottom - position.top) / position.height,
    };
  }

  function previewLayer(layer, surface, position, width, height, dpr) {
    L.blend(sceneContext, layer);
    if (!surface || (!layer.rotation && layer === doc && (original || !W.hasWarp(state)))) {
      sceneContext.drawImage(layer.source, position.left, position.top, position.width, position.height);
      return;
    }
    const outer = placement(layer, surface, position);
    const rect = {
      left: Math.max(0, outer.left), top: Math.max(0, outer.top),
      right: Math.min(width, outer.right), bottom: Math.min(height, outer.bottom),
    };
    const rw = rect.right - rect.left;
    const rh = rect.bottom - rect.top;
    if (rw <= 0 || rh <= 0) return;
    const gpu = renderer instanceof W.WebRenderer;
    const budget = gpu ? 3_000_000 : quality ? 1_200_000 : 360_000;
    const scale = Math.min(dpr, Math.sqrt(budget / (rw * rh)));
    const frameWidth = Math.max(1, Math.round(rw * scale));
    const frameHeight = Math.max(1, Math.round(rh * scale));
    const bounds = relativeBounds(rect, position);
    const key = [bounds.left, bounds.top, bounds.right, bounds.bottom, frameWidth, frameHeight].join("/");
    const index = renderedLayers.findIndex((frame) => frame.id === layer.id && frame.source === layer.source);
    let frame = renderedLayers[index];
    if (frame?.surface !== surface || frame?.key !== key) {
      const source = gpu && layer.width <= renderer.textureLimit && layer.height <= renderer.textureLimit ? layer.source : layer.small;
      renderer.draw(source, surface, bounds, frameWidth, frameHeight);
      if (index !== -1) renderedLayers.splice(index, 1);
      const pixels = frameWidth * frameHeight;
      let cachedPixels = renderedLayers.reduce((sum, entry) => sum + entry.pixels, 0);
      while (cachedPixels + pixels > 24_000_000) {
        const stale = renderedLayers.findIndex((entry) => entry.pass !== scenePass);
        if (stale === -1) {
          sceneContext.drawImage(preview, rect.left, rect.top, rw, rh);
          return;
        }
        cachedPixels -= renderedLayers[stale].pixels;
        renderedLayers.splice(stale, 1);
      }
      const layerCanvas = frame?.canvas || L.canvas(1, 1);
      W.resizeCanvas(layerCanvas, frameWidth, frameHeight);
      const copy = layerCanvas.getContext("2d");
      copy.globalCompositeOperation = "copy";
      copy.drawImage(preview, 0, 0);
      frame = { id: layer.id, source: layer.source, canvas: layerCanvas, surface, key, pixels };
      renderedLayers.push(frame);
    }
    frame.pass = scenePass;
    sceneContext.drawImage(frame.canvas, rect.left, rect.top, rw, rh);
  }

  function draw() {
    request = 0;
    if (!doc) return;
    const width = viewport.clientWidth;
    const height = viewport.clientHeight;
    if (!width || !height) return;
    const stageLeft = (width - project.width * zoom) / 2 + offsetX;
    const stageTop = (height - project.height * zoom) / 2 + offsetY;
    const locate = (layer) => ({ left: stageLeft + layer.x * zoom, top: stageTop + layer.y * zoom,
      width: layer.renderWidth * zoom, height: layer.renderHeight * zoom });
    view = locate(doc);
    if (isControlTool()) setCursor();
    const documentFrame = { left: stageLeft, top: stageTop, width: project.width * zoom, height: project.height * zoom };
    const surface = mesh();
    const dpr = Math.min(2, devicePixelRatio || 1);
    const key = [width, height, stageLeft, stageTop, zoom, dpr].join("/");
    if (sceneDirty || sceneKey !== key) {
      const drawLayers = () => {
        scenePass++;
        W.resizeCanvas(scene, Math.max(1, Math.round(width * dpr)), Math.max(1, Math.round(height * dpr)));
        sceneContext.setTransform(dpr, 0, 0, dpr, 0, 0);
        sceneContext.clearRect(0, 0, width, height);
        sceneContext.imageSmoothingQuality = "high";
        for (const layer of project.layers) {
          if (layer.visible && layer.opacity) previewLayer(layer, renderSurface(layer, layerMesh(layer)), locate(layer), width, height, dpr);
        }
        if ($("show-guides").checked) {
          project.layers.forEach((layer, index) => {
            if (!layer.guideStyle || layer.guideStyle === "off") return;
            const guide = outlineLayer(layer, index);
            const warped = layer === doc ? W.hasWarp(state) && !original : W.hasWarp(layer.mesh);
            previewLayer(guide, renderSurface(layer, warped ? layerMesh(layer) : null), locate(layer), width, height, dpr);
          });
        }
        if (project.layers.length > 1) {
          sceneContext.save();
          sceneContext.globalAlpha = 0.72;
          sceneContext.globalCompositeOperation = "destination-out";
          sceneContext.beginPath();
          sceneContext.rect(0, 0, width, height);
          sceneContext.rect(documentFrame.left, documentFrame.top, documentFrame.width, documentFrame.height);
          sceneContext.fill("evenodd");
          sceneContext.restore();
        }
      };
      try {
        try {
          drawLayers();
        } catch (error) {
          if (!(renderer instanceof W.WebRenderer)) throw error;
          softwarePreview();
          drawLayers();
        }
      } catch (error) {
        say("Preview failed. " + error.message);
      }
      sceneDirty = false;
      sceneKey = key;
    }
    drawOverlay(surface, width, height, documentFrame);
    $("zoom-level").textContent = +(zoom * 100).toFixed(1) + "%";
  }

  function screen([x, y]) {
    return [view.left + x * view.width, view.top + y * view.height];
  }

  const resizeHandles = [
    [-1, -1], [0, -1], [1, -1], [1, 0],
    [1, 1], [0, 1], [-1, 1], [-1, 0],
  ];
  let hoverResize = null;
  let rotateHeld = false;
  let rotateLabel = "Ctrl";
  const arc = "M6 19A10 10 0 1 1 23 10M17 9L24 12L25 4";
  const rotateCursor = 'url("data:image/svg+xml,' + encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" width="28" height="28" fill="none" stroke-linecap="round" stroke-linejoin="round">' +
    '<path d="' + arc + '" stroke="white" stroke-width="5"/><path d="' + arc + '" stroke="black" stroke-width="2"/></svg>'
  ) + '") 14 14, crosshair';

  function updateRotateModifier(event) {
    const held = warpBindings ? warpBinding(event, "Left mouse") === "rotateLayer" :
      event.ctrlKey && !event.altKey && !event.shiftKey && !event.metaKey;
    if (held !== rotateHeld) {
      rotateHeld = held;
      setCursor();
      drawSoon();
    }
  }
  window.addEventListener("keydown", updateRotateModifier, true);
  window.addEventListener("keyup", updateRotateModifier, true);

  function resizeHandlePosition(rect, [horizontal, vertical]) {
    return [
      rect.left + (rect.right - rect.left) * (horizontal + 1) / 2,
      rect.top + (rect.bottom - rect.top) * (vertical + 1) / 2,
    ];
  }

  function hitResizeHandle(rect, x, y, touch) {
    let nearest = null;
    let distance = touch ? 20 : 10;
    if (x > rect.left && x < rect.right && y > rect.top && y < rect.bottom) {
      distance = Math.min(distance, (rect.right - rect.left) / 3, (rect.bottom - rect.top) / 3);
    }
    for (const handle of resizeHandles) {
      const [px, py] = resizeHandlePosition(rect, handle);
      const gap = Math.hypot(x - px, y - py);
      if (gap < distance) {
        nearest = handle;
        distance = gap;
      }
    }
    return nearest;
  }

  function resizeCursor([horizontal, vertical]) {
    const angle = Math.atan2(vertical, horizontal) + doc.rotation * Math.PI / 180;
    return ["ew-resize", "nwse-resize", "ns-resize", "nesw-resize"][Math.round(angle * 4 / Math.PI) & 3];
  }

  function resizeAxis(origin, size, low, high, direction) {
    const opposite = direction === 0 ? (low + high) / 2 : direction < 0 ? high : low;
    const anchor = origin + size * opposite;
    let min = 1, max = 16_384;
    if (opposite) {
      const a = (anchor - 100_000) / opposite;
      const b = (anchor + 100_000) / opposite;
      // The starting size is valid, including when a position limit rounds during division.
      min = Math.min(size, Math.max(min, Math.min(a, b)));
      max = Math.max(size, Math.min(max, Math.max(a, b)));
    }
    return { origin, size, direction, opposite, anchor, min, max, span: high - low };
  }

  function resizeLayer(gesture, dx, dy, shift) {
    const { horizontal: x, vertical: y } = gesture;
    const changeX = dx / gesture.zoom * x.direction;
    const changeY = dy / gesture.zoom * y.direction;
    const visibleWidth = x.direction ? x.size * x.span : 0;
    const visibleHeight = y.direction ? y.size * y.span : 0;
    let width = x.size, height = y.size;
    if (shift && x.direction && y.direction) {
      if (!gesture.axis) {
        if (Math.max(Math.abs(dx), Math.abs(dy)) < 2) return;
        gesture.axis = Math.abs(dx) >= Math.abs(dy) ? "x" : "y";
      }
    } else gesture.axis = null;
    if (!shift) {
      const squaredLength = visibleWidth ** 2 + visibleHeight ** 2;
      if (!squaredLength) return;
      const factor = 1 + (changeX * visibleWidth + changeY * visibleHeight) /
        squaredLength;
      const scale = W.clamp(factor, Math.max(x.min / x.size, y.min / y.size), Math.min(x.max / x.size, y.max / y.size));
      width *= scale;
      height *= scale;
    } else {
      if (x.direction && x.span && gesture.axis !== "y") width = W.clamp(x.size + changeX / x.span, x.min, x.max);
      if (y.direction && y.span && gesture.axis !== "x") height = W.clamp(y.size + changeY / y.span, y.min, y.max);
    }
    doc.renderWidth = W.clamp(width, x.min, x.max);
    doc.renderHeight = W.clamp(height, y.min, y.max);
    const dw = x.size - doc.renderWidth, dh = y.size - doc.renderHeight;
    const [ax, ay] = rotateVector(dw * (x.opposite - .5), dh * (y.opposite - .5), doc.rotation);
    doc.x = W.clamp(x.origin + dw / 2 + ax, -100_000, 100_000);
    doc.y = W.clamp(y.origin + dh / 2 + ay, -100_000, 100_000);
    gestureDirty = doc.renderWidth !== x.size || doc.renderHeight !== y.size;
    compositionChanged();
    syncControls();
  }

  function drawOverlay(surface, width, height, documentFrame) {
    const dpr = Math.min(2, devicePixelRatio || 1);
    W.resizeCanvas(overlay, Math.max(1, Math.round(width * dpr)), Math.max(1, Math.round(height * dpr)));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);
    if (project.layers.length > 1) {
      ctx.strokeStyle = "#9aabba92";
      ctx.lineWidth = 1;
      ctx.strokeRect(documentFrame.left, documentFrame.top, documentFrame.width, documentFrame.height);
    }
    if (doc.rotation) {
      const cx = view.left + view.width / 2, cy = view.top + view.height / 2;
      ctx.translate(cx, cy);
      ctx.rotate(doc.rotation * Math.PI / 180);
      ctx.translate(-cx, -cy);
    }
    $("fold-hint").hidden = !(doc.visible && showFolds && surface.overlap);
    if (!doc.visible) return;
    if (original) {
      ctx.strokeStyle = "#bec7d277";
      ctx.strokeRect(view.left, view.top, view.width, view.height);
      return;
    }
    if (mode === "move") {
      const rect = placement(doc, surface, view);
      ctx.strokeStyle = "#c9f66c";
      ctx.lineWidth = 1.2;
      ctx.strokeRect(rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top);
      if (doc.locked) return;
      if (drag?.rotate || (rotateHeld && !drag && !space)) {
        ctx.beginPath();
        ctx.arc(view.left + view.width / 2, view.top + view.height / 2, 4, 0, 2 * Math.PI);
        ctx.fillStyle = "#151a10";
        ctx.fill();
        ctx.stroke();
      }
      for (const handle of resizeHandles) {
        const [x, y] = resizeHandlePosition(rect, handle);
        ctx.fillStyle = hoverResize === handle || drag?.resize === handle ? "#fff" : "#c9f66c";
        ctx.fillRect(x - 4, y - 4, 8, 8);
        ctx.strokeStyle = "#252d1a";
        ctx.strokeRect(x - 4, y - 4, 8, 8);
      }
      return;
    }
    if (isControlTool() || doc.control) return;
    if (showFolds && surface.folds.length) {
      ctx.beginPath();
      for (let i = 0; i < surface.folds.length; i += 3) {
        for (let j = 0; j < 3; j++) {
          const at = surface.folds[i + j];
          const [x, y] = screen([surface.vertices[at], surface.vertices[at + 1]]);
          if (j) ctx.lineTo(x, y);
          else ctx.moveTo(x, y);
        }
        ctx.closePath();
      }
      ctx.fillStyle = "#fa535388";
      ctx.fill();
    }
    const locate = (point) => screen(surface.position(point.x, point.y));
    const point = current();
    if (showRadius && point && (showGrid || isPin())) {
      const [x, y] = locate(point);
      const radius = Math.min(doc.width, doc.height) * point.radius / 100;
      const angle = point.angle * Math.PI / 180;
      const cosine = Math.cos(angle);
      const sine = Math.sin(angle);
      ctx.beginPath();
      for (let i = 0; i <= 96; i++) {
        const t = i * Math.PI / 48;
        const along = Math.cos(t) * radius;
        const across = Math.sin(t) * radius * point.spread / 100;
        const px = x + (along * cosine - across * sine) * view.width / doc.width;
        const py = y + (along * sine + across * cosine) * view.height / doc.height;
        if (i) ctx.lineTo(px, py);
        else ctx.moveTo(px, py);
      }
      ctx.closePath();
      ctx.fillStyle = "#c9f66c12";
      ctx.fill();
      ctx.setLineDash([5, 5]);
      ctx.strokeStyle = "#e0ffa5c4";
      ctx.lineWidth = 1.15;
      ctx.stroke();
      ctx.setLineDash([]);
    }
    if (showGrid) {
      ctx.beginPath();
      const { vertices, us, vs } = surface;
      const trace = (index, step, length) => {
        for (let i = 0; i < length; i++, index += step) {
          const [x, y] = screen([vertices[index], vertices[index + 1]]);
          if (i) ctx.lineTo(x, y);
          else ctx.moveTo(x, y);
        }
      };
      const knot = (stops, value) => stops.findIndex((stop) => Math.abs(stop - value) < 1e-8);
      for (let col = 0; col < state.cols; col++) trace(knot(us, col / (state.cols - 1)) * 4, us.length * 4, vs.length);
      for (let row = 0; row < state.rows; row++) trace(knot(vs, row / (state.rows - 1)) * us.length * 4, 4, us.length);
      ctx.strokeStyle = "#141b2bb0";
      ctx.lineWidth = 2.4;
      ctx.stroke();
      ctx.strokeStyle = "#e2e9ffba";
      ctx.lineWidth = 0.85;
      ctx.stroke();
    }
    function handle(point, key) {
      const [x, y] = locate(point);
      const focus = key === selection;
      const radius = focus ? 5.8 : key === hover ? 5 : 3.25;
      const fixed = !canEdit(point, key);
      ctx.beginPath();
      if (key[0] === "p") {
        ctx.moveTo(x, y - radius - 1);
        ctx.lineTo(x + radius + 1, y);
        ctx.lineTo(x, y + radius + 1);
        ctx.lineTo(x - radius - 1, y);
        ctx.closePath();
      } else if (fixed) {
        ctx.rect(x - radius, y - radius, radius * 2, radius * 2);
      } else {
        ctx.arc(x, y, radius, 0, Math.PI * 2);
      }
      ctx.lineWidth = focus ? 2 : 1.35;
      ctx.strokeStyle = "#172215";
      ctx.fillStyle = focus ? "#d3ff7b" : key[0] === "p" ? "#f6b5ff" : fixed ? "#b3bbc9" : "#eef3ff";
      ctx.fill();
      ctx.stroke();
    }
    if (showGrid) state.nodes.forEach((point, index) => { if (selection !== "g" + index) handle(point, "g" + index); });
    state.pins.forEach((point, index) => { if (selection !== "p" + index) handle(point, "p" + index); });
    if (point && (showGrid || isPin())) handle(point, selection);
  }

  function fit() {
    if (!doc) return;
    fitted = true;
    const padding = viewport.clientWidth < 470 ? 30 : 85;
    let left = 0;
    let top = 0;
    let right = project.width;
    let bottom = project.height;
    if (project.layers.length === 1 && doc.visible) {
      const rect = placement(doc, renderSurface(doc, mesh()), { left: doc.x, top: doc.y, width: doc.renderWidth, height: doc.renderHeight });
      left = Math.min(left, rect.left);
      top = Math.min(top, rect.top);
      right = Math.max(right, rect.right);
      bottom = Math.max(bottom, rect.bottom);
    }
    zoom = W.clamp(Math.min((viewport.clientWidth - padding) / (right - left),
      (viewport.clientHeight - 82) / (bottom - top), 1), .004, 24);
    offsetX = (project.width - left - right) * zoom / 2;
    offsetY = (project.height - top - bottom) * zoom / 2 - 6;
    drawSoon();
  }

  function zoomTo(next, x = viewport.clientWidth / 2, y = viewport.clientHeight / 2) {
    if (!doc) return;
    next = W.clamp(next, .004, 24);
    const relativeX = x - viewport.clientWidth / 2;
    const relativeY = y - viewport.clientHeight / 2;
    const factor = next / zoom;
    offsetX = relativeX - (relativeX - offsetX) * factor;
    offsetY = relativeY - (relativeY - offsetY) * factor;
    zoom = next;
    fitted = false;
    drawSoon();
  }

  function setMode(value) {
    mode = value;
    hoverResize = null;
    for (const button of document.querySelectorAll("[data-tool]")) {
      button.setAttribute("aria-pressed", String(button.dataset.tool === mode));
    }
    setHint();
    setCursor();
    syncBrushControls();
    drawSoon();
  }

  function syncBrushControls() {
    $("brush-controls").hidden = !isControlTool() && !doc?.control;
    $("brush-settings").hidden = mode === "eraser";
    $("eraser-settings").hidden = mode !== "eraser";
    $("brush-color-setting").hidden = mode === "eraser";
  }

  function setHint() {
    const hint = $("mode-hint");
    const action = mode === "eraser" ? "erase" : "draw";
    hint.textContent = original ? "Original active layer" : doc?.locked && mode !== "pan" ? "Layer locked" :
      isControlTool() ? (doc?.control ?
        (doc.visible ? (mode === "eraser" ? "Erase marks on the active control layer" : "Draw on the active control layer") :
          "Show the control layer to " + action) : "Select or create a control layer to " + action) :
      mode === "pin" ? "Click the active layer to add a free pin" :
      mode === "move" ? (rotateLabel ? rotateLabel + " + drag to rotate. " : "") + "Drag handles to resize. Shift limits resizing to one axis." : "";
    hint.hidden = !hint.textContent;
  }

  function setCursor() {
    const control = isControlTool() && !original && doc?.control && doc.visible && !doc.locked;
    const circle = control && controlPointer && view && !drag?.pan && !space && $(mode + "-cursor").value === "circle";
    controlCursor.hidden = !circle;
    if (circle) {
      const bounds = drag?.paint ? drag.box : view;
      const width = drag?.paint ? drag.paint.radius * 2 : $(mode + "-width").valueAsNumber;
      const [x, y] = controlPointer;
      Object.assign(controlCursor.style, {
        left: x + "px", top: y + "px",
        transform: "translate(-50%, -50%) rotate(" + doc.rotation + "deg)",
        width: width * bounds.width / doc.width + "px", height: width * bounds.height / doc.height + "px",
      });
    }
    viewport.style.cursor = drag?.rotate ? rotateCursor : drag?.pan || drag?.move ? "grabbing" : space || mode === "pan" ? "grab" :
      doc?.locked ? "default" :
      control ? (circle ? "none" : "crosshair") :
      mode === "move" && !original && doc?.visible ? (rotateHeld && !drag ? rotateCursor :
        drag?.resize || hoverResize ? resizeCursor(drag?.resize || hoverResize) : "move") :
      original ? "default" : hover ? (canEdit(current(hover), hover) ? "move" : "pointer") :
      mode === "pin" ? "crosshair" : "default";
  }

  function toggleOriginal() {
    original = !original;
    pressed("original", original);
    setHint();
    setCursor();
    changed();
  }

  function pointFromEvent(event) {
    const rect = viewport.getBoundingClientRect();
    return [event.clientX - rect.left, event.clientY - rect.top];
  }

  function hit(x, y, touch = false) {
    let best = touch ? 21 : 12;
    let found = null;
    const locate = mesh().position;
    const test = (point, key) => {
      const [px, py] = screen(locate(point.x, point.y));
      const d = Math.hypot(x - px, y - py);
      if (d <= best) { best = d; found = key; }
    };
    if (showGrid) state.nodes.forEach((point, i) => test(point, "g" + i));
    state.pins.forEach((point, i) => test(point, "p" + i));
    return found;
  }

  function select(key) {
    selection = key || null;
    syncControls();
    drawSoon();
  }

  function addControlLayer(source, title) {
    if (!doc || drag) return;
    const { width, height, layers } = project;
    try {
      L.checkStack([...layers, { width, height }]);
      let number = 1;
      const prefix = source ? title + " control " : "Control ";
      while (layers.some((layer) => layer.name === prefix + number)) number++;
      const canvas = L.canvas(width, height);
      if (source) canvas.getContext("2d").drawImage(source, 0, 0, width, height);
      const layer = L.layer(canvas, prefix + number, { control: true });
      edit(() => {
        layers.push(layer);
        activate(layers.length - 1);
      }, true);
      syncControls(true);
      setMode("brush");
      say("Added " + layer.name);
      return true;
    } catch (error) {
      say("Could not add a control layer. " + error.message);
      throw error;
    }
  }

  function brushPoint(x, y, bounds) {
    return [(x - bounds.left) * doc.width / bounds.width, (y - bounds.top) * doc.height / bounds.height];
  }

  function startBrush(event, x, y) {
    if (!doc.control) return;
    const point = brushPoint(x, y, view);
    if (point[0] < 0 || point[0] >= doc.width || point[1] < 0 || point[1] >= doc.height) return;
    const before = snapshot();
    const stroke = new WarpBrush(doc.source, {
      width: $(mode + "-width").valueAsNumber,
      softness: $(mode + "-softness").valueAsNumber,
      smoothing: $(mode + "-smoothing").valueAsNumber,
      color: $("brush-color").value,
      erase: mode === "eraser",
    }, point);
    drag = { paint: stroke, box: view, id: event.pointerId, before, x, y };
    doc.source = doc.small = stroke.canvas;
    delete doc.url;
    compositionChanged();
  }

  function moveBrush(x, y, release = false) {
    const [bx, by] = brushPoint(x, y, drag.box);
    const radius = drag.paint.radius;
    const point = [W.clamp(bx, -radius, doc.width + radius), W.clamp(by, -radius, doc.height + radius)];
    if (release) drag.paint.finish(point);
    else drag.paint.move(point);
  }

  function removePin() {
    if (!isPin() || !canEdit(current())) return;
    edit(() => {
      state.pins.splice(Number(selection.slice(1)), 1);
      selection = null;
    });
    say("Removed free pin");
  }

  viewport.addEventListener("pointerdown", (event) => {
    if (!doc || !view || drag || (event.button !== 0 && event.button !== 1)) return;
    commitOpacity();
    updateRotateModifier(event);
    const [rawX, rawY] = pointFromEvent(event);
    const [x, y] = localPoint(rawX, rawY);
    controlPointer = event.pointerType !== "touch" ? [rawX, rawY] : null;
    viewport.focus({ preventScroll: true });
    if (space || mode === "pan" || event.button === 1) {
      drag = { pan: true, id: event.pointerId, x: rawX, y: rawY, fromX: offsetX, fromY: offsetY };
    } else {
      if (original || !doc.visible || doc.locked) return;
      if (isControlTool()) {
        startBrush(event, x, y);
        if (!drag) return;
      } else if (mode === "move") {
        const surface = mesh();
        const rect = placement(doc, surface, view);
        const handle = hitResizeHandle(rect, x, y, event.pointerType === "touch");
        if (rotateHeld) {
          const cx = view.left + view.width / 2, cy = view.top + view.height / 2;
          const start = Math.hypot(rawX - cx, rawY - cy) < 3 ? null : Math.atan2(rawY - cy, rawX - cx);
          drag = { rotate: true, id: event.pointerId, cx, cy, start, angle: doc.rotation, before: snapshot() };
        } else if (handle) {
          const { left, right, top, bottom } = surface.bounds;
          const [horizontal, vertical] = handle;
          drag = { resize: handle, id: event.pointerId, x: rawX, y: rawY, zoom, before: snapshot(),
            horizontal: resizeAxis(doc.x, doc.renderWidth, left, right, horizontal),
            vertical: resizeAxis(doc.y, doc.renderHeight, top, bottom, vertical),
          };
        } else {
          if (x < rect.left || x > rect.right || y < rect.top || y > rect.bottom) return;
          drag = { move: true, id: event.pointerId, x: rawX, y: rawY, fromX: doc.x, fromY: doc.y, before: snapshot() };
        }
      } else {
        if (doc.control) return;
        const found = hit(x, y, event.pointerType === "touch");
        if (mode === "pin" && !found) {
          const uv = W.inverse(mesh(), (x - view.left) / view.width, (y - view.top) / view.height);
          if (!uv) { say("Click inside the image to place a pin"); return; }
          if (state.pins.length >= W.MAX_PINS) { say("This project has the maximum of " + W.MAX_PINS + " free pins"); return; }
          edit(() => {
            selection = "p" + state.pins.length;
            state.pins.push(W.node(...uv, true));
          });
          say("Free pin added. Drag it to warp the image.");
          return;
        }
        select(found);
        const point = current();
        if (!canEdit(point)) return;
        drag = { id: event.pointerId, x, y, fromX: point.dx, fromY: point.dy, before: snapshot() };
      }
    }
    gestureDirty = Boolean(drag.paint);
    viewport.setPointerCapture(event.pointerId);
    setCursor();
    event.preventDefault();
  });

  viewport.addEventListener("pointermove", (event) => {
    if (!doc || !view) return;
    updateRotateModifier(event);
    const [rawX, rawY] = pointFromEvent(event);
    const [x, y] = localPoint(rawX, rawY);
    controlPointer = event.pointerType !== "touch" && rawX >= 0 && rawY >= 0 && rawX < viewport.clientWidth && rawY < viewport.clientHeight ? [rawX, rawY] : null;
    if (isControlTool()) setCursor();
    if (!drag) {
      const resize = mode === "move" && !original && doc.visible && !doc.locked && !space ?
        hitResizeHandle(placement(doc, mesh(), view), x, y, event.pointerType === "touch") : null;
      if (resize !== hoverResize) { hoverResize = resize; setCursor(); drawSoon(); }
      const next = original || !doc.visible || doc.locked || doc.control || space ||
        mode === "pan" || mode === "move" || isControlTool() ? null : hit(x, y);
      if (next !== hover) { hover = next; setCursor(); drawSoon(); }
      return;
    }
    if (event.pointerId !== drag.id) return;
    if (drag.rotate) {
      if (Math.hypot(rawX - drag.cx, rawY - drag.cy) < 3) return;
      const angle = Math.atan2(rawY - drag.cy, rawX - drag.cx);
      drag.start ??= angle;
      doc.rotation = normalizeAngle(drag.angle + (angle - drag.start) * 180 / Math.PI);
      gestureDirty = doc.rotation !== drag.angle;
      compositionChanged();
      syncLayers();
      return;
    }
    const absolute = drag.pan || drag.move || drag.resize;
    let dx = (absolute ? rawX : x) - drag.x;
    let dy = (absolute ? rawY : y) - drag.y;
    if (event.shiftKey && !drag.pan && !drag.resize) {
      if (Math.abs(dx) > Math.abs(dy)) dy = 0;
      else dx = 0;
    }
    if (drag.pan) {
      fitted = false;
      offsetX = drag.fromX + dx;
      offsetY = drag.fromY + dy;
      drawSoon();
    } else if (drag.paint) {
      moveBrush(x, y);
      compositionChanged();
    } else if (drag.resize) {
      resizeLayer(drag, ...rotateVector(dx, dy, -doc.rotation), event.shiftKey);
    } else if (drag.move) {
      doc.x = W.clamp(drag.fromX + dx / zoom, -100_000, 100_000);
      doc.y = W.clamp(drag.fromY + dy / zoom, -100_000, 100_000);
      gestureDirty = doc.x !== drag.fromX || doc.y !== drag.fromY;
      sceneDirty = true;
      syncLayers();
      drawSoon();
    } else {
      const point = current();
      point.dx = W.clamp(drag.fromX + dx / view.width, -2, 2);
      point.dy = W.clamp(drag.fromY + dy / view.height, -2, 2);
      gestureDirty = point.dx !== drag.fromX || point.dy !== drag.fromY;
      changed();
      syncControls();
    }
  });

  function endDrag(event, cancel = false) {
    if (!drag || event.pointerId !== drag.id) return;
    if (drag.rotate && typeof event.ctrlKey === "boolean") updateRotateModifier(event);
    if (!drag.pan && gestureDirty) {
      if (cancel) restoreSnapshot(drag.before);
      else {
        if (drag.paint) {
          if (typeof event.clientX === "number") moveBrush(...localPoint(...pointFromEvent(event)), true);
          layerPickerKey = "";
        }
        commit(drag.before);
      }
      changed();
    }
    drag = null;
    syncControls();
    setCursor();
  }

  function finishGesture(cancel) {
    if (!drag) return;
    const pointerId = drag.id;
    endDrag({ pointerId }, cancel);
    if (viewport.hasPointerCapture(pointerId)) viewport.releasePointerCapture(pointerId);
  }

  viewport.addEventListener("pointerup", endDrag);
  viewport.addEventListener("pointercancel", (event) => endDrag(event, true));
  viewport.addEventListener("lostpointercapture", (event) => endDrag(event, true));
  viewport.addEventListener("pointerleave", () => { controlPointer = hover = hoverResize = null; setCursor(); drawSoon(); });
  window.addEventListener("blur", () => { rotateHeld = false; controlPointer = null; setCursor(); drawSoon(); });
  viewport.addEventListener("wheel", (event) => {
    event.preventDefault();
    if (drag) return;
    const [x, y] = pointFromEvent(event);
    const delta = event.deltaY * (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? viewport.clientHeight : 1);
    zoomTo(zoom * Math.exp(-W.clamp(delta, -300, 300) * .0022), x, y);
  }, { passive: false });
  new ResizeObserver(() => { if (fitted && !drag) fit(); else drawSoon(); }).observe(viewport);


  function applyGrid() {
    const cols = W.count($("cols").value);
    const rows = W.count($("rows").value);
    if (cols !== state.cols || rows !== state.rows) {
      edit(() => {
        const point = current();
        const keepPin = isPin();
        state = W.remesh(state, cols, rows, doc.width, doc.height);
        if (!keepPin && point) selection = "g" + (Math.round(point.y * (rows - 1)) * cols + Math.round(point.x * (cols - 1)));
      });
      say("Applied " + cols + " × " + rows + " grid");
    }
    syncControls(true);
  }

  function resetWarp() {
    edit(() => {
      const next = W.create(state.cols, state.rows);
      next.interpolation = state.interpolation;
      next.edges = state.edges;
      next.amount = state.amount;
      state = next;
      if (isPin()) selection = null;
    });
    say("Reset all nodes and removed free pins");
  }

  for (const button of document.querySelectorAll("[data-tool]")) button.onclick = () => setMode(button.dataset.tool);
  $("undo").onclick = () => history(past, future);
  $("redo").onclick = () => history(future, past);
  $("apply-grid").onclick = applyGrid;
  for (const id of ["cols", "rows"]) $(id).onkeydown = (event) => {
    if (event.key === "Enter") { event.preventDefault(); applyGrid(); }
  };
  $("reset-warp").onclick = resetWarp;
  $("grid-toggle").onclick = () => {
    showGrid = !showGrid;
    hover = null;
    pressed("grid-toggle", showGrid);
    setCursor();
    drawSoon();
  };
  $("original").onclick = toggleOriginal;
  $("zoom-in").onclick = () => zoomTo(zoom * 1.25);
  $("zoom-out").onclick = () => zoomTo(zoom / 1.25);
  $("zoom-level").onclick = () => zoomTo(1);
  $("fit").onclick = fit;
  $("interpolation").onchange = (event) => edit(() => { state.interpolation = event.target.value; });
  $("edges").onchange = (event) => edit(() => { state.edges = event.target.checked; });
  $("show-radius").onchange = (event) => { showRadius = event.target.checked; drawSoon(); };
  $("quality").onchange = (event) => { quality = event.target.checked; changed(); };
  $("folds").onchange = (event) => { showFolds = event.target.checked; drawSoon(); };
  $("node-select").onchange = (event) => select(event.target.value);
  $("delete-node").onclick = removePin;
  $("reset-node").onclick = () => edit(() => {
    const point = current();
    if (!canEdit(point) || (!point.dx && !point.dy && !point.baseX && !point.baseY)) return false;
    point.dx = point.dy = point.baseX = point.baseY = 0;
  });
  $("locked").onchange = (event) => edit(() => {
    const point = current();
    if (!point || W.anchored(state, point, isPin())) return false;
    if (event.target.checked && !isPin()) {
      const [x, y] = W.field(state, doc.width, doc.height)(point.x, point.y);
      point.holdX = x - point.x;
      point.holdY = y - point.y;
    }
    point.locked = event.target.checked;
  });
  $("falloff").onchange = (event) => edit(() => {
    const point = current();
    if (!canEdit(point)) return false;
    point.falloff = event.target.value;
  });
  for (const [id, axis, dimension] of [["node-x", "dx", "renderWidth"], ["node-y", "dy", "renderHeight"]]) {
    const control = $(id);
    control.onchange = () => {
      const point = current();
      const value = control.valueAsNumber;
      if (!canEdit(point)) return;
      const next = Number.isFinite(value) ? W.clamp(value / doc[dimension], -2, 2) : point[axis];
      if (next !== point[axis]) edit(() => { point[axis] = next; });
      control.value = +(point[axis] * doc[dimension]).toFixed(2);
    };
    control.onkeydown = (event) => {
      if (event.key === "Enter") control.blur();
      if (event.key === "Escape") {
        control.value = +(current()[axis] * doc[dimension]).toFixed(2);
        control.blur();
      }
    };
  }
  for (const id of ["strength", "influence", "radius", "spread", "angle", "amount"]) {
    const control = $(id);
    control.oninput = () => {
      const point = id === "amount" ? state : current();
      if (!doc || doc.locked || (id !== "amount" && !canEdit(point))) return;
      rangeBefore ??= snapshot();
      point[id] = control.valueAsNumber;
      $(id + "-value").textContent = point[id] + (id === "angle" ? "°" : "%");
      changed();
    };
    const storeRange = () => {
      if (rangeBefore) {
        if (JSON.stringify(rangeBefore.layers[active].mesh) !== JSON.stringify(state)) commit(rangeBefore);
        rangeBefore = null;
      }
    };
    control.onchange = storeRange;
    control.onblur = storeRange;
  }

  const warpCommands = {
    undo: () => history(past, future),
    redo: () => history(future, past),
    save: () => window.warpPaletteTransfer?.projectShortcut("save"),
    saveAs: () => window.warpPaletteTransfer?.projectShortcut("saveAs"),
    moveNode: () => setMode("warp"),
    addPin: () => setMode("pin"),
    pan: () => setMode("pan"),
    moveLayer: () => setMode("move"),
    draw: () => setMode("brush"),
    erase: () => setMode("eraser"),
    grid: () => $("grid-toggle").click(),
    original: toggleOriginal,
    fit,
    actual: () => zoomTo(1),
    deletePin: () => { if (!original) removePin(); },
  };
  let warpBindings = null;
  const keyNames = { Enter: "Return", Delete: "Del", Insert: "Ins", PageUp: "PgUp", PageDown: "PgDown" };
  const mouseNames = ["Left mouse", "Middle mouse", "Right mouse", "Mouse 4", "Mouse 5"];

  function inputChord(event, name) {
    return [event.ctrlKey && "Ctrl", event.altKey && "Alt", event.shiftKey && "Shift",
      event.metaKey && "Meta", name].filter(Boolean).join("+");
  }

  function warpBinding(event, name) {
    return name && warpBindings?.get(inputChord(event, name));
  }

  if (window.warpPaletteHost) {
    const toolCommands = { warp: "moveNode", pin: "addPin", pan: "pan", move: "moveLayer",
      brush: "draw", eraser: "erase" };
    window.warpPaletteSetKeys = (bindings) => {
      warpBindings = new Map(Object.entries(bindings).flatMap(([command, keys]) => keys.map((key) => [key, command])));
      rotateLabel = (bindings.rotateLayer || []).map(key => key.replace(/\+Left mouse$/, "")).join(" / ");
      rotateHeld = false;
      setHint();
      setCursor();
      const description = (command) => bindings[command]?.join(" / ") || "Unassigned";
      for (const button of document.querySelectorAll("[data-tool]")) {
        const binding = description(toolCommands[button.dataset.tool]);
        button.title = button.getAttribute("aria-label") + (binding === "Unassigned" ? "" : " (" + binding + ")");
      }
      for (const command of ["undo", "redo"]) {
        const button = $(command);
        const binding = description(command);
        button.title = button.getAttribute("aria-label") + (binding === "Unassigned" ? "" : " (" + binding + ")");
      }
      for (const hint of document.querySelectorAll("[data-bindings]")) {
        hint.textContent = hint.dataset.bindings.split(" ").map(description).join(" · ");
      }
    };
    if (window.warpPaletteKeys) window.warpPaletteSetKeys(window.warpPaletteKeys);

    window.warpPaletteHistoryKey = (command) => {
      if ((command === "undo" || command === "redo") && doc && !drag && !document.querySelector("dialog[open]")) {
        warpCommands[command]();
      }
    };
    const capturedButtons = new Set();
    document.addEventListener("pointerdown", (event) => {
      if (event.pointerType !== "mouse") return;
      capturedButtons.delete(event.button);
      if (!viewport.contains(event.target) || !doc || drag || document.querySelector("dialog[open]")) return;
      const command = warpBinding(event, mouseNames[event.button]);
      if (!command || command === "rotateLayer") return;
      capturedButtons.add(event.button);
      event.preventDefault();
      event.stopImmediatePropagation();
      warpCommands[command]();
    }, true);
    for (const type of ["pointerup", "mouseup", "auxclick", "contextmenu", "click"]) {
      document.addEventListener(type, (event) => {
        if (type === "click" && event.detail === 0) return;
        if (!capturedButtons.has(event.button) || (type === "contextmenu" && event.button !== 2)) return;
        event.preventDefault();
        event.stopImmediatePropagation();
      }, true);
    }
  }

  document.addEventListener("keydown", (event) => {
    if (document.querySelector("dialog[open]")) return;
    const formField = event.target.closest("input, select, textarea, [contenteditable]");
    const key = (event.key ?? "").toLowerCase();
    if (key === "escape" && (drag?.resize || drag?.move || drag?.rotate || drag?.paint)) {
      event.preventDefault();
      finishGesture(true);
      return;
    }
    if (warpBindings && !event.isComposing && !event.getModifierState("AltGraph")) {
      const upper = event.key?.toUpperCase();
      const name = keyNames[event.key] ?? (upper?.length === 1 ? upper : event.key);
      let command = warpBinding(event, name);
      if (!command && (event.ctrlKey || event.metaKey) && name?.length === 1 && name.charCodeAt(0) > 127 &&
          /^Key[A-Z]$/.test(event.code)) {
        command = warpBinding(event, event.code.slice(3));
      }
      const historyKey = command === "undo" || command === "redo";
      const saveKey = command === "save" || command === "saveAs";
      if (command && (!formField || (historyKey && event.target === layerOpacity) ||
          (saveKey && (event.ctrlKey || event.metaKey)))) {
        event.preventDefault();
        if (!event.repeat && !drag && (doc || saveKey)) warpCommands[command]();
        return;
      }
    }
    if (!warpBindings && (event.ctrlKey || event.metaKey) && (key === "z" || key === "y")) {
      if (formField && event.target !== layerOpacity) return;
      event.preventDefault();
      if (key === "y" || event.shiftKey) history(future, past);
      else history(past, future);
      return;
    }
    if (formField || event.ctrlKey || event.metaKey || event.altKey || drag || !doc) return;
    if (key === " " && !event.target.closest("button")) {
      event.preventDefault();
      space = true;
      setCursor();
      return;
    }
    if (!warpBindings) {
      const command = { v: "moveNode", p: "addPin", h: "pan", m: "moveLayer", d: "draw", e: "erase",
        f: "fit", 1: "actual", g: "grid", b: "original", delete: "deletePin" }[key];
      if (command) warpCommands[command]();
    }
    const direction = { arrowleft: [-1, 0], arrowright: [1, 0], arrowup: [0, -1], arrowdown: [0, 1] }[key];
    const point = current();
    if (direction && doc.visible && canEdit(point) && !original && mode !== "move" && event.target === viewport) {
      event.preventDefault();
      edit(() => {
        const step = event.shiftKey ? 10 : 1;
        point.dx = W.clamp(point.dx + direction[0] * step / doc.renderWidth, -2, 2);
        point.dy = W.clamp(point.dy + direction[1] * step / doc.renderHeight, -2, 2);
      });
    }
  });
  window.addEventListener("keyup", (event) => {
    if (event.code === "Space") { space = false; setCursor(); }
  });
  window.addEventListener("blur", () => { space = false; setCursor(); });

  function readData(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new Error("The file could not be read"));
      reader.readAsDataURL(file);
    });
  }

  function decode(url) {
    return new Promise((resolve, reject) => {
      const image = new Image();
      image.onload = () => resolve(image);
      image.onerror = () => reject(new Error("This browser could not decode the image"));
      image.src = url;
    });
  }

  async function decodeLayer(url, name, settings, stack) {
    const image = await decode(url);
    const width = image.naturalWidth;
    const height = image.naturalHeight;
    L.checkSize(width, height);
    if (stack) L.checkStack([...stack, { width, height }]);
    const source = L.canvas(width, height);
    source.getContext("2d").drawImage(image, 0, 0);
    return L.layer(source, name, stack ? settings : { url, ...settings });
  }

  function mount(next, token, sample = false) {
    if (token !== loadToken) return;
    opacityBefore = null;
    finishGesture(true);
    project = next;
    layerPickerKey = "";
    projectDirty = false;
    projectRevision++;
    resolution = next.resolution ?? "native";
    const firstVisible = next.layers.findIndex((layer) => layer.visible);
    activate(next.active ?? Math.max(0, firstVisible));
    original = false;
    pressed("original", false);
    setMode("warp");
    past.length = future.length = 0;
    renderedLayers.length = 0;
    $("filename").textContent = next.name;
    $("sample-tag").hidden = !sample;
    $("dimensions").textContent = next.width.toLocaleString() + " × " + next.height.toLocaleString() + " px";
    const notice = next.approximate ? " · Some PSD features were simplified" : "";
    say(sample ? "Drag a grid node to warp the sample image" : "Opened " + next.name + notice);
    $("filename").title = notice ? "PSD imported as raster layers. Some masks, effects or blending may differ." : "";
    changed();
    syncControls(true);
    for (const dock of document.querySelectorAll("[data-dock]")) dock.scrollTop = dock.scrollLeft = 0;
    fit();
  }

  async function loadSample() {
    const token = ++loadToken;
    try {
      const layer = await decodeLayer(window.WARP_SAMPLE, "The Starry Night.jpg");
      mount({ name: layer.name, width: layer.width, height: layer.height, layers: [layer] }, token, true);
    } catch (error) {
      if (token === loadToken) say(error.message);
    }
  }

  function validateMesh(state) {
    if (!state) throw new Error("The project mesh is missing");
    const { cols, rows, nodes, pins } = state;
    if (!Number.isInteger(cols) || !Number.isInteger(rows) || W.count(cols) !== cols || W.count(rows) !== rows ||
        !Array.isArray(nodes) || nodes.length !== cols * rows || !Array.isArray(pins) || pins.length > W.MAX_PINS ||
        !["smooth", "linear"].includes(state.interpolation) || typeof state.edges !== "boolean") {
      throw new Error("The project mesh is invalid");
    }
    const next = W.create(cols, rows);
    next.interpolation = state.interpolation;
    next.edges = state.edges;
    if (state.amount !== undefined && !inRange(state.amount, 0, 150)) throw new Error("The project warp amount is invalid");
    next.amount = state.amount ?? 100;
    const limits = { dx: [-2, 2], dy: [-2, 2], strength: [0, 200], influence: [0, 100], radius: [1, 150],
      holdX: [-3000, 3000], holdY: [-3000, 3000], baseX: [-6000, 6000], baseY: [-6000, 6000],
      spread: [20, 300], angle: [-180, 180] };
    const optional = new Set(["baseX", "baseY", "spread", "angle"]);
    function restore(point, stored) {
      if (!stored || !["smooth", "sharp", "linear"].includes(stored.falloff) || typeof stored.locked !== "boolean") throw new Error("The project contains an invalid node");
      for (const [key, [min, max]] of Object.entries(limits)) {
        if (optional.has(key) && stored[key] === undefined) continue;
        if (!Number.isFinite(stored[key]) || stored[key] < min || stored[key] > max) throw new Error("A project node contains an invalid value");
        point[key] = stored[key];
      }
      point.falloff = stored.falloff;
      point.locked = stored.locked;
      return point;
    }
    next.nodes.forEach((point, index) => restore(point, nodes[index]));
    for (const pin of pins) {
      if (![pin?.x, pin?.y].every((value) => Number.isFinite(value) && value >= 0 && value <= 1)) {
        throw new Error("The project contains an invalid free pin");
      }
      next.pins.push(restore(W.node(pin.x, pin.y, true), pin));
    }
    return next;
  }

  const imageUrl = (value) => typeof value === "string" && /^data:image\/[a-z0-9.+-]+;base64,/i.test(value);
  const nameOf = (name, fallback) => typeof name === "string" && name.trim() ? name.slice(0, 240) : fallback;
  const inRange = (value, lo, hi) => Number.isFinite(value) && value >= lo && value <= hi;

  async function readProject(file, token) {
    if (file.size > 700_000_000) throw new Error("The project exceeds the 700 MB file limit");
    const saved = JSON.parse(await file.text());
    if (saved?.type !== "warp-studio") throw new Error("This file is not a Warp Studio project");
    const name = nameOf(saved.name, file.name);
    if (saved.schema === 1) {
      if (!imageUrl(saved.image)) throw new Error("The project source image is invalid");
      const layer = await decodeLayer(saved.image, name, { mesh: validateMesh(saved.mesh) });
      return { name, width: layer.width, height: layer.height, layers: [layer] };
    }
    if (saved.schema !== 2 || !Array.isArray(saved.layers) || !saved.layers.length || saved.layers.length > L.MAX_LAYERS) {
      throw new Error("The project version or layer list is invalid");
    }
    L.checkSize(saved.width, saved.height);
    const layers = [];
    const ids = new Set();
    for (const layer of saved.layers) {
      if (token !== loadToken) return null;
      if (!imageUrl(layer?.image) || typeof layer.id !== "string" || !/^[a-f0-9]{32}$/.test(layer.id) || ids.has(layer.id) ||
          !inRange(layer.x, -100_000, 100_000) || !inRange(layer.y, -100_000, 100_000) ||
          !inRange(layer.renderWidth, 1, 16_384) || !inRange(layer.renderHeight, 1, 16_384) ||
          (layer.rotation !== undefined && !inRange(layer.rotation, -180, 180)) ||
          !inRange(layer.opacity, 0, 1) || typeof layer.visible !== "boolean" || !L.blendModes.has(layer.blend)) {
        throw new Error("The project contains an invalid layer");
      }
      ids.add(layer.id);
      layers.push(await decodeLayer(layer.image, nameOf(layer.name, "Layer"), {
        id: layer.id, x: layer.x, y: layer.y, rotation: layer.rotation ?? 0, renderWidth: layer.renderWidth, renderHeight: layer.renderHeight,
        opacity: layer.opacity, visible: layer.visible, locked: layer.locked === true,
        control: layer.control === true, blend: layer.blend,
        mesh: layer.control === true ? W.create() : validateMesh(layer.mesh),
        guideStyle: layer.control !== true && ["fine", "broad"].includes(layer.guideStyle) ? layer.guideStyle : "off",
        guideColor: Object.hasOwn(WarpGuides.colors, layer.guideColor) ? layer.guideColor : undefined,
      }));
      L.checkStack(layers);
    }
    const resolution = ids.has(saved.resolution) ? saved.resolution : "native";
    const active = Number.isInteger(saved.active) && saved.active >= 0 && saved.active < layers.length ? saved.active : 0;
    return { name, width: saved.width, height: saved.height, layers, resolution, active };
  }

  async function readImageDocument(file, token, stack) {
    if (/\.psd$/i.test(file.name) || file.type === "image/vnd.adobe.photoshop") {
      if (file.size > 500_000_000) throw new Error("The PSD exceeds the 500 MB file limit");
      const buffer = await file.arrayBuffer();
      if (token !== loadToken) return;
      return { name: file.name, ...L.readPsd(buffer, stack) };
    }
    if (stack) {
      const url = URL.createObjectURL(file);
      try {
        const layer = await decodeLayer(url, file.name, undefined, stack);
        return { name: file.name, width: layer.width, height: layer.height, layers: [layer] };
      } finally {
        URL.revokeObjectURL(url);
      }
    }
    const data = await readData(file);
    if (token !== loadToken) return;
    const image = /^data:image\//i.test(data) ? data : data.replace(/^data:[^;]*;/i, "data:image/octet-stream;");
    const layer = await decodeLayer(image, file.name);
    return { name: file.name, width: layer.width, height: layer.height, layers: [layer] };
  }

  async function openFile(file, add = false, recentId = null) {
    if (!file) return;
    const token = ++loadToken;
    say((add ? "Importing " : "Opening ") + file.name + "…");
    try {
      let next;
      const projectFile = /\.(warp|json)$/i.test(file.name);
      if (projectFile) {
        if (add && doc) throw new Error("Drop a .warp project on the canvas to open it.");
        next = await readProject(file, token);
      } else {
        next = await readImageDocument(file, token);
      }
      if (token !== loadToken || !next) return;
      if (!add || !doc) {
        mount(next, token);
        if (desktop && /\.warp$/i.test(file.name)) {
          if (recentId) desktop.postMessage("recent-used:" + recentId);
          else {
            try { desktop.postMessageWithAdditionalObjects("recent-remember", [file]); } catch {}
          }
        }
      } else if (next.layers.length > 1) chooseImport(next, token);
      else importLayers(next.layers, next.approximate);
      return true;
    } catch (error) {
      if (token === loadToken) {
        const message = (add ? "Could not import layer. " : "Could not open file. ") + error.message;
        say(message);
        if (recentId) $("recent-projects-status").textContent = message;
      }
    }
  }

  async function openLayerFiles(files) {
    if (!files.length) return;
    if (files.length === 1) return openFile(files[0], true);
    const token = ++loadToken;
    say("Importing " + files.length + " files…");
    let first;
    let name = "";
    let approximate = false;
    let layered = false;
    const layers = [];
    try {
      const existing = project?.layers ?? [];
      if (files.length + existing.length > L.MAX_LAYERS) throw new Error("The selected files would exceed the 64-layer limit.");
      if (files.some((file) => /\.(warp|json)$/i.test(file.name))) {
        throw new Error("Drop a .warp project by itself to open it.");
      }
      for (const file of files) {
        name = file.name;
        const result = await readImageDocument(file, token, [...existing, ...layers]);
        if (token !== loadToken || !result) return;
        first ??= result;
        layers.push(...result.layers);
        approximate ||= result.approximate === true;
        layered ||= result.layers.length > 1;
      }
      name = "";
      if (!doc) mount({ ...first, layers, approximate }, token);
      else if (layered) chooseImport({ layers, approximate }, token);
      else importLayers(layers, approximate);
      return true;
    } catch (error) {
      if (token === loadToken) say("Could not import " + (name || "layers") + ". " + error.message);
    }
  }

  function importLayers(layers, approximate, focus = true) {
    L.checkStack([...project.layers, ...layers]);
    finishGesture(false);
    const previous = doc;
    edit(() => {
      const firstControl = project.layers.findIndex((layer) => layer.control);
      const index = firstControl < 0 ? project.layers.length : firstControl;
      project.layers.splice(index, 0, ...layers);
      activate(focus ? index + Math.max(0, layers.findIndex((layer) => layer.visible)) : project.layers.indexOf(previous));
    }, true);
    syncControls(true);
    if (fitted) fit();
    say("Imported " + layers.length + (layers.length === 1 ? " layer" : " layers") +
      (approximate ? " · Some PSD features were simplified" : ""));
  }

  function chooseImport(next, token) {
    const choices = next.layers.map((layer) => {
      const row = document.createElement("label");
      const check = document.createElement("input");
      check.type = "checkbox";
      check.checked = true;
      row.append(check, layer.name + " · " + layer.width + " × " + layer.height);
      return row;
    });
    $("import-choices").replaceChildren(...choices);
    $("import-selected").disabled = false;
    pendingImport = { next, token };
    $("import-dialog").showModal();
  }
  $("import-choices").onchange = () => {
    $("import-selected").disabled = !$("import-choices").querySelector("input:checked");
  };
  $("import-dialog").onclose = () => {
    if (pendingImport?.token === loadToken) say("Layer import canceled");
    pendingImport = null;
    $("import-choices").replaceChildren();
  };
  $("import-selected").onclick = () => {
    if (pendingImport?.token !== loadToken) return;
    const checks = [...$("import-choices").querySelectorAll("input")];
    const { next } = pendingImport;
    const chosen = next.layers.filter((_, index) => checks[index].checked);
    try {
      importLayers(chosen, next.approximate);
      pendingImport = null;
      $("import-dialog").close();
    } catch (error) {
      pendingImport = null;
      $("import-dialog").close();
      say("Could not import layers. " + error.message);
    }
  };

  $("guide-style").onchange = (event) => edit(() => {
    doc.guideStyle = event.target.value;
    doc.guideColor ??= active === 0 ? "cyan" : "magenta";
  });
  $("guide-color").onchange = (event) => edit(() => { doc.guideColor = event.target.value; });
  $("show-guides").onchange = () => { sceneDirty = true; drawSoon(); };

  function outlineLayer(layer, index) {
    const source = WarpGuides.prepare(layer, index, project);
    return { ...layer, source, small: source, name: layer.name + " outline", width: source.width, height: source.height,
      visible: true, opacity: 1, blend: "normal" };
  }
  layerBlend.onchange = () => {
    if (!doc || doc.locked || drag) { syncLayers(); return; }
    edit(() => {
      if (!L.blendModes.has(layerBlend.value) || doc.blend === layerBlend.value) return false;
      doc.blend = layerBlend.value;
    });
  };
  layerOpacity.oninput = () => {
    if (!doc || doc.locked || drag) { syncLayers(); return; }
    opacityBefore ??= snapshot();
    doc.opacity = layerOpacity.valueAsNumber / 100;
    opacityValue.textContent = layerOpacity.value + "%";
    compositionChanged();
  };
  function commitOpacity() {
    if (!opacityBefore) return;
    const before = opacityBefore;
    opacityBefore = null;
    if (before.layers[active].opacity !== doc.opacity) commit(before);
  }
  layerOpacity.onchange = commitOpacity;
  layerOpacity.onblur = commitOpacity;
  $("add-layer").onclick = () => $("layer-file").click();
  $("add-control").onclick = () => {
    if (!doc || drag) return;
    commitOpacity();
    const originalProject = project, revision = projectRevision;
    const artwork = project.layers.filter(layer => !layer.control);
    const check = () => {
      if (originalProject !== project || revision !== projectRevision || drag)
        throw new Error("Artwork changed. Reopen New control layer.");
      L.checkStack([...project.layers, project]);
    };
    WarpControls.open(artwork, doc, id => {
      check();
      const layout = plan({ content: "stack", includeControls: false, boundsMode: "canvas", resolutionId: "" });
      if (id) {
        layout.entries = layout.entries.filter(entry => entry.layer.id === id).map(entry => ({
          ...entry, layer: { ...entry.layer, visible: true, opacity: 1, blend: "normal" },
        }));
      }
      const scale = Math.min(1, 2560 / Math.max(project.width, project.height),
        Math.sqrt(4_000_000 / (project.width * project.height)));
      layout.width = Math.max(1, Math.round(project.width * scale));
      layout.height = Math.max(1, Math.round(project.height * scale));
      layout.scaleX = layout.width / project.width;
      layout.scaleY = layout.height / project.height;
      layout.clip = { left: 0, top: 0, right: layout.width, bottom: layout.height };
      return renderOutput(layout, "png").composite;
    }, (source, title) => {
      check();
      return addControlLayer(source, title);
    });
  };
  for (const [id, property, paired] of [
    ["layer-width", "renderWidth", "renderHeight"], ["layer-height", "renderHeight", "renderWidth"],
    ["layer-x", "x"], ["layer-y", "y"], ["layer-rotation", "rotation"],
  ]) {
    const control = $(id);
    control.onchange = () => {
      const value = control.valueAsNumber;
      if (!doc) return;
      if (Number.isFinite(value)) edit(() => {
        const limit = paired ? [1, 16_384] : [-100_000, 100_000];
        const next = property === "rotation" ? normalizeAngle(value) : W.clamp(value, ...limit);
        if (next === doc[property]) return false;
        if (paired && $("aspect").checked) {
          const scale = W.clamp(next / doc[property], 1 / Math.min(doc[property], doc[paired]),
            16_384 / Math.max(doc[property], doc[paired]));
          doc[property] = W.clamp(doc[property] * scale, 1, 16_384);
          doc[paired] = W.clamp(doc[paired] * scale, 1, 16_384);
        } else doc[property] = next;
      });
      control.value = +doc[property].toFixed(2);
    };
    control.onkeydown = (event) => { if (event.key === "Enter") control.blur(); };
  }

  $("layer-scale-form").onsubmit = (event) => {
    event.preventDefault();
    const input = $("layer-scale");
    const percent = input.valueAsNumber;
    if (!Number.isFinite(percent) || percent <= 0 || !doc || drag) return;
    edit(() => {
      const scale = W.clamp(percent / 100,
        1 / Math.min(doc.renderWidth, doc.renderHeight), 16_384 / Math.max(doc.renderWidth, doc.renderHeight));
      if (scale === 1) return false;
      doc.renderWidth = W.clamp(doc.renderWidth * scale, 1, 16_384);
      doc.renderHeight = W.clamp(doc.renderHeight * scale, 1, 16_384);
    });
    input.value = 100;
  };

  $("open").onclick = () => $("image-file").click();
  $("project").onclick = () => {
    $("project-dialog").showModal();
    desktop?.postMessage("recent-list");
  };
  $("help").onclick = () => $("help-dialog").showModal();
  $("load-project").onclick = () => { $("project-dialog").close(); $("project-file").click(); };
  $("demo").onclick = () => { $("project-dialog").close(); loadSample(); };
  for (const id of ["image-file", "project-file", "layer-file"]) $(id).onchange = (event) => {
    const files = [...event.target.files];
    event.target.value = "";
    if (id === "layer-file") openLayerFiles(files);
    else openFile(files[0]);
  };
  const isFileDrag = (event) => event.dataTransfer?.types.includes("Files");
  async function openDroppedTabs(files) {
    const bridge = window.warpPaletteTransfer;
    if (!bridge?.stageDroppedFile) {
      say("WarpPalette is still starting. Try dropping the file again.");
      return;
    }
    for (const file of files) {
      const url = URL.createObjectURL(file);
      const accepted = await new Promise((resolve) => bridge.stageDroppedFile(url, file.name, file.size, resolve));
      if (accepted) saveBlob(file, "warppalette-drop", url);
      else {
        URL.revokeObjectURL(url);
        say("Could not open " + file.name + " in a new tab.");
      }
    }
  }
  for (const [target, layersPanel] of [[viewport, false], ...Array.from(document.querySelectorAll(".dock"), dock => [dock, true])]) {
    let dragDepth = 0;
    target.addEventListener("dragenter", (event) => {
      if (!isFileDrag(event)) return;
      event.preventDefault();
      dragDepth++;
      target.classList.add("dragging");
    });
    target.addEventListener("dragover", (event) => {
      if (!isFileDrag(event)) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = "copy";
    });
    target.addEventListener("dragleave", () => {
      dragDepth = Math.max(0, dragDepth - 1);
      if (!dragDepth) target.classList.remove("dragging");
    });
    target.addEventListener("drop", (event) => {
      dragDepth = 0;
      target.classList.remove("dragging");
      if (!isFileDrag(event)) return;
      event.preventDefault();
      const files = [...event.dataTransfer.files];
      const projectDrop = files.some(file => /\.(warp|json|warppalette)$/i.test(file.name));
      if (layersPanel && projectDrop) say("Drop projects on the canvas to open them.");
      else if (layersPanel || (!projectDrop && window.warpPaletteTransfer?.dropAsLayers)) openLayerFiles(files);
      else if (window.warpPaletteTabbed) openDroppedTabs(files);
      else if (files.length > 1) openLayerFiles(files);
      else openFile(files[0]);
    });
  }
  for (const type of ["dragover", "drop"]) {
    window.addEventListener(type, (event) => {
      if (!event.defaultPrevented && isFileDrag(event)) event.preventDefault();
    });
  }

  function showLayerDrop(row, above = false) {
    layerDropRow?.classList.remove("drop-above", "drop-below");
    layerDropRow = row;
    row?.classList.add(above ? "drop-above" : "drop-below");
  }

  function finishLayerDrag() {
    showLayerDrop(null);
    layerDrag = null;
  }

  function layerDropTarget(event) {
    if (!layerDrag || layerDrag.project !== project || !event.dataTransfer?.types.includes(layerDragType)) return null;
    const row = event.target.closest(".layer-row") ||
      [...layerList.children].find((child) => event.clientY < child.getBoundingClientRect().bottom) ||
      layerList.lastElementChild;
    if (!row) return null;
    const { top, height } = row.getBoundingClientRect();
    return { row, above: event.clientY < top + height / 2 };
  }

  $("layer-list").addEventListener("dragstart", (event) => {
    const row = event.target.closest(".layer-name")?.closest(".layer-row");
    if (!row || drag || !project || project.layers.length < 2) {
      event.preventDefault();
      return;
    }
    layerDrag = { project, id: row.dataset.layerId };
    event.dataTransfer.setData(layerDragType, layerDrag.id);
    event.dataTransfer.effectAllowed = "move";
  });
  $("layer-list").addEventListener("dragover", (event) => {
    const target = layerDropTarget(event);
    if (!target) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    showLayerDrop(target.row, target.above);
  });
  $("layer-list").addEventListener("dragleave", (event) => {
    if (layerDrag && !event.currentTarget.contains(event.relatedTarget)) showLayerDrop(null);
  });
  $("layer-list").addEventListener("drop", (event) => {
    const target = layerDropTarget(event);
    if (!target) return;
    event.preventDefault();
    const id = layerDrag.id;
    finishLayerDrag();
    if (event.dataTransfer.getData(layerDragType) !== id) return;
    const layers = project.layers;
    const from = layers.findIndex((layer) => layer.id === id);
    const to = layers.findIndex((layer) => layer.id === target.row.dataset.layerId);
    if (from < 0 || to < 0 || from === to) return;
    // The list shows the top layer first, in reverse of the render order.
    const boundary = to + Number(target.above);
    const destination = boundary - Number(from < boundary);
    if (destination === from) return;
    edit(() => {
      const [moved] = layers.splice(from, 1);
      layers.splice(destination, 0, moved);
      active = layers.indexOf(doc);
    }, true);
    say("Reordered layers");
  });
  window.addEventListener("dragend", finishLayerDrag);

  function saveBlob(blob, filename, url = URL.createObjectURL(blob)) {
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30_000);
    return url;
  }

  function baseName(name) {
    return name.replace(/\.[^.]+$/, "").replace(/[<>:"/\\|?*\x00-\x1f]/g, "_").slice(0, 140).trim() || "image";
  }

  function originalArtworkName(name) {
    return (name.replace(/\.(?:png|jpe?g|webp|gif|bmp|psd|warp)$/i, "")
      .replace(/(?: - (?:warp|palette))+$/i, "").replace(/[<>:"/\\|?*\x00-\x1f]/g, "_")
      .slice(0, 140).trim().replace(/[. ]+$/, "")) || "image";
  }

  function projectBlob() {
    const layers = project.layers.map((layer) => {
      const { id, name, x, y, rotation, renderWidth, renderHeight, opacity, visible, locked, control, blend, mesh } = layer;
      return { id, name, x, y, rotation, renderWidth, renderHeight, opacity, visible, locked, control, blend, mesh,
        guideStyle: layer.guideStyle, guideColor: layer.guideColor,
        image: layer.url || layer.source.toDataURL("image/png") };
    });
    const data = { type: "warp-studio", schema: 2, appVersion: W.VERSION, name: project.name,
      width: project.width, height: project.height, active, resolution, layers };
    return new Blob([JSON.stringify(data)], { type: "application/json" });
  }

  $("save-project").onclick = () => {
    if (!doc || savingProject) return;
    try {
      const url = saveBlob(projectBlob(), baseName(project.name) + ".warp");
      if (desktop || window.warpPaletteHost) {
        savingProject = { url, project, revision: projectRevision, timer: setTimeout(() => {
          finishProjectSave(url);
        }, 120_000) };
        $("save-project").disabled = true;
      } else projectDirty = false;
      $("project-dialog").close();
      say(savingProject ? "Saving editable project…" : "Saved editable project");
    } catch (error) {
      $("project-dialog").close();
      say("Could not save project. " + error.message);
    }
  };

  function finishProjectSave(url, saved) {
    if (savingProject?.url !== url) return;
    clearTimeout(savingProject.timer);
    if (saved && savingProject.project === project && savingProject.revision === projectRevision) projectDirty = false;
    savingProject = null;
    $("save-project").disabled = !doc;
    say(saved ? "Saved editable project" : saved === false ? "The project save was cancelled or interrupted." :
      "Warp Studio could not confirm the save. Check the project file before closing the editor.");
  }

  let exportLayers = null;
  let exportBusy = false;
  let paletteTransfer = null;

  function syncPaletteTransferButtons() {
    $("export-layer").disabled = exportBusy || !doc || doc.control;
    $("send-layer-to-palette").disabled = exportBusy || !doc || doc.control;
    $("send-file-to-palette").disabled = exportBusy || !project?.layers.some((layer) => !layer.control);
  }

  function plan({ content = $("export-content").value, includeControls = $("export-controls").checked,
    boundsMode = $("bounds").value, resolutionId = resolution } = {}) {
    if (!exportLayers) {
      exportLayers = project.layers.map((layer) => {
        const density = layer.width * layer.height > 4_000_000 ? 240 : 160;
        const surface = W.hasWarp(layer.mesh) ? W.tessellate(layer.mesh, layer.width, layer.height, density) : null;
        return { layer: { ...layer }, surface: renderSurface(layer, surface) };
      });
    }
    let entries = exportLayers;
    if (content !== "stack") {
      const { layer, surface } = entries[active];
      const artwork = content === "guide" ? outlineLayer(layer, active) : { ...layer, visible: true, opacity: 1, blend: "normal" };
      entries = [{ layer: artwork, surface }];
    } else if (!includeControls) {
      entries = entries.filter(({ layer }) => !layer.control);
    }
    const reference = project.layers.find((layer) => layer.id === resolutionId);
    const matchingLayer = boundsMode === "reference" && reference;
    if (matchingLayer) {
      const { x, y, renderWidth, renderHeight, width, height } = reference;
      return { entries, width, height, matchingLayer,
        frame: { left: x, top: y }, clip: { left: 0, top: 0, right: width, bottom: height },
        scaleX: width / renderWidth, scaleY: height / renderHeight };
    }

    const frame = { left: 0, top: 0, right: project.width, bottom: project.height };
    if (boundsMode === "fit") {
      const visible = entries.filter(({ layer }) => layer.visible && layer.opacity);
      if (visible.length) {
        const rects = visible.map(({ layer, surface }) =>
          placement(layer, surface, { left: layer.x, top: layer.y, width: layer.renderWidth, height: layer.renderHeight }));
        frame.left = Math.floor(Math.min(...rects.map((rect) => rect.left)));
        frame.top = Math.floor(Math.min(...rects.map((rect) => rect.top)));
        frame.right = Math.ceil(Math.max(...rects.map((rect) => rect.right)));
        frame.bottom = Math.ceil(Math.max(...rects.map((rect) => rect.bottom)));
      }
    }
    const frameWidth = Math.max(1, frame.right - frame.left);
    const frameHeight = Math.max(1, frame.bottom - frame.top);
    const width = reference?.width ?? frameWidth;
    const height = reference?.height ?? frameHeight;
    const scale = Math.min(width / frameWidth, height / frameHeight);
    const left = (width - frameWidth * scale) / 2;
    const top = (height - frameHeight * scale) / 2;
    const clip = { left, top, right: left + frameWidth * scale, bottom: top + frameHeight * scale };
    return { entries, width, height, frame, clip, scaleX: scale, scaleY: scale };
  }

  function suggestedExportName(content, format) {
    const source = content === "stack" ? project.name : doc.name;
    const name = window.warpPaletteHost ? originalArtworkName(source) : baseName(source);
    const suffix = window.warpPaletteHost ? "." : content === "guide" ? "-outline." : "-warped.";
    return name + suffix + (format === "jpeg" ? "jpg" : format);
  }

  function exportOptions() {
    $("export-controls-row").hidden = $("export-content").value !== "stack" ||
      !project.layers.some((layer) => layer.control);
    const outline = $("export-content").querySelector('[value="guide"]');
    outline.disabled = !doc.guideStyle || doc.guideStyle === "off";
    if (outline.disabled && $("export-content").value === "guide") $("export-content").value = "active";
    const { entries, width, height, matchingLayer, scaleX, clip } = plan();
    $("download").disabled = exportBusy || !entries.length;
    $("send-palette").disabled = $("send-palette-image").disabled = exportBusy || !doc || doc.control;
    const format = $("format").value;
    $("export-name").placeholder = suggestedExportName($("export-content").value, format);
    $("export-size").textContent = width.toLocaleString() + " × " + height.toLocaleString() + " px";
    $("encoding-row").hidden = format !== "jpeg" && format !== "webp";
    $("encoding-value").textContent = $("encoding").value + "%";
    const padded = clip.left > 0.01 || clip.top > 0.01;
    const note = padded ? "The frame is fitted proportionally with " + (format === "jpeg" ? "white" : "transparent") + " margins." :
      format === "jpeg" ? "Transparent areas use a white background." : "";
    $("export-note").textContent = entries.length ?
      (matchingLayer ? "Clips to " + matchingLayer.name + " at its source resolution." :
        [note, scaleX > 1.001 ? "The selected resolution enlarges the frame." : ""].filter(Boolean).join(" ")) :
      "Enable control layers or choose Active artwork only to export.";
    $("export-note").hidden = !$("export-note").textContent;
  }

  let exportFavoriteFolders = [];

  function updateExportFavorite() {
    const value = $("export-folder").value.trim().replace(/\\/g, "/").toLowerCase();
    $("export-favorite").textContent = exportFavoriteFolders.some((folder) =>
      folder.replace(/\\/g, "/").toLowerCase() === value) ? "Remove favorite" : "Add favorite";
  }

  async function loadExportLocations(resetFolder = false) {
    const bridge = window.warpPaletteTransfer;
    if (!bridge?.exportLocations) return;
    const raw = await new Promise((resolve) => bridge.exportLocations(resolve));
    const locations = JSON.parse(raw);
    $("export-location").hidden = !locations.enabled;
    if (!locations.enabled) return;
    if (resetFolder) $("export-folder").value = locations.folder;
    exportFavoriteFolders = locations.favorites;
    for (const [id, values] of [["export-recent", locations.recent], ["export-favorites", locations.favorites]]) {
      $(id).replaceChildren(new Option("Choose a location…", ""), ...values.map((path) => new Option(path, path)));
    }
    updateExportFavorite();
  }

  function exportLocationStatus(message) {
    $("export-location-status").textContent = message;
    $("export-location-status").hidden = !message;
  }

  $("export-folder").oninput = updateExportFavorite;
  for (const id of ["export-folder", "export-name", "export-append"]) {
    $(id).onkeydown = (event) => { if (event.key === "Enter") event.preventDefault(); };
  }
  for (const id of ["export-recent", "export-favorites"]) $(id).onchange = (event) => {
    if (event.target.value) $("export-folder").value = event.target.value;
    event.target.value = "";
    updateExportFavorite();
  };
  $("export-browse").onclick = async () => {
    const folder = await new Promise((resolve) => window.warpPaletteTransfer.browseExportFolder($("export-folder").value, resolve));
    if (folder) $("export-folder").value = folder;
    exportLocationStatus("");
    updateExportFavorite();
  };
  $("export-favorite").onclick = async () => {
    const error = await new Promise((resolve) => window.warpPaletteTransfer.toggleExportFavorite($("export-folder").value, resolve));
    exportLocationStatus(error);
    if (!error) await loadExportLocations();
  };

  function openExport(content) {
    if (content) $("export-content").value = content;
    $("export-name").value = $("export-append").value = "";
    exportOptions();
    $("export-dialog").showModal();
    exportLocationStatus("");
    loadExportLocations(true).catch((error) => exportLocationStatus(error.message));
  }
  $("export").onclick = () => openExport(window.warpPaletteHost ? "stack" : null);
  for (const id of ["bounds", "format", "encoding", "export-content", "export-controls"]) $(id).oninput = exportOptions;
  $("resolution-layer").onchange = (event) => { resolution = event.target.value; exportOptions(); };

  function canvasBlob(canvas, mime, quality) {
    return new Promise((resolve, reject) => canvas.toBlob((blob) => {
      if (blob?.type === mime) resolve(blob);
      else reject(new Error("This browser could not encode " + mime.split("/")[1].toUpperCase()));
    }, mime, quality));
  }

  if (window.warpPaletteHost) {
    $("export-layer").hidden = false;
    $("export-layer").onclick = () => openExport("active");
    window.warpPaletteProjectSaved = finishProjectSave;
    window.warpPaletteRevision = () => projectRevision;
    window.warpPaletteCancelDocument = () => { loadToken++; };
    window.warpPaletteMarkSaved = (revision) => {
      if (revision === projectRevision) projectDirty = false;
    };
    window.warpPaletteMarkDirty = () => { projectDirty = true; return true; };
    window.warpPaletteDropTarget = (x, y) => {
      const target = document.elementFromPoint(x, y);
      if (target?.closest(".dock")) return "layers";
      return target?.closest("#viewport") ? "canvas" : "";
    };
    window.warpPaletteWriteProject = (request) => {
      try {
        if (!doc || savingProject || drag || rangeBefore || opacityBefore) {
          throw new Error("Finish the current Warp edit before saving.");
        }
        const blob = projectBlob();
        if (blob.size > 700_000_000) throw new Error("The Warp document exceeds its 700 MB limit.");
        saveBlob(blob, "warppalette-" + request + ".warp");
        return JSON.stringify({ revision: projectRevision, dirty: projectDirty });
      } catch (error) {
        return JSON.stringify({ error: error.message });
      }
    };
    window.warpPaletteReadProject = async (request, size) => {
      const bridge = window.warpPaletteTransfer;
      const token = ++loadToken;
      try {
        const parts = [];
        const chunkSize = 256 * 1024;
        for (let offset = 0; offset < size; offset += chunkSize) {
          const encoded = await new Promise((resolve) => bridge.projectChunk(request, offset, resolve));
          const binary = atob(encoded);
          if (binary.length !== Math.min(chunkSize, size - offset)) throw new Error("The Warp document could not be read.");
          parts.push(Uint8Array.from(binary, (char) => char.charCodeAt(0)));
        }
        const next = await readProject(new File(parts, "project.warp"), token);
        if (!next || token !== loadToken) throw new Error("Opening the Warp document was interrupted.");
        mount(next, token);
        bridge.projectLoaded(request, "", projectRevision);
      } catch (error) {
        bridge?.projectLoaded(request, error.message, -1);
      }
    };
    window.warpPaletteReadPalette = async (request) => {
      const bridge = window.warpPaletteTransfer;
      const token = ++loadToken;
      const revision = projectRevision;
      try {
        if (!bridge || drag || rangeBefore || opacityBefore || exportBusy) throw new Error("Finish the current Warp edit first.");
        const layers = [];
        const files = [];
        const chunkSize = 256 * 1024;
        for (const [index, [name, visible, opacity, size]] of request.entries.entries()) {
          const bytes = new Uint8Array(size);
          for (let offset = 0; offset < size; offset += chunkSize) {
            const encoded = await new Promise((resolve) => bridge.paletteChunk(request.token, index, offset, resolve));
            const text = atob(encoded);
            if (text.length !== Math.min(chunkSize, size - offset) || token !== loadToken) {
              throw new Error("The Palette layer could not be read.");
            }
            bytes.set(Uint8Array.from(text, (char) => char.charCodeAt(0)), offset);
          }
          if (request.kind === "native") {
            const approved = await new Promise((resolve) => bridge.approvePaletteTransfer(request.token, resolve));
            if (!approved) return;
            if (revision !== projectRevision || !await openFile(new File([bytes], name))) {
              throw new Error("Warp could not open " + name + ".");
            }
            bridge.paletteReceived(request.token, "");
            return;
          }
          if (request.kind === "native-layers") {
            files.push(new File([bytes], name));
            continue;
          }
          const url = await readData(new Blob([bytes], { type: "image/png" }));
          layers.push(await decodeLayer(url, name, { visible, opacity: opacity / 100 }));
        }
        L.checkStack(layers);
        const approved = await new Promise((resolve) => bridge.approvePaletteTransfer(request.token, resolve));
        if (!approved) return;
        if (token !== loadToken || revision !== projectRevision || drag || rangeBefore ||
            opacityBefore || exportBusy) {
          throw new Error("The Warp document changed during the transfer.");
        }
        if (request.kind === "native-layers") {
          if (!await openLayerFiles(files)) throw new Error($("status").textContent);
        } else if (request.kind === "layer" && doc) {
          importLayers(layers, false, request.focus);
        } else {
          const { width, height } = layers[0];
          const active = request.focus ? Math.min(layers.length - 1, request.selected) : undefined;
          mount({ name: request.name, width, height, layers, active }, token);
          projectDirty = true;
        }
        bridge.paletteReceived(request.token, "");
      } catch (error) {
        bridge?.paletteReceived(request.token, String(error.message || error));
      }
    };
    window.warpPaletteRender = (id, width, height, kind) => {
      const transfer = window.warpPaletteTransfer;
      if (!transfer) return "The Warp transfer is still opening. Try again.";
      const file = kind === "file";
      if (!doc || (!file && doc.control) || drag || rangeBefore || opacityBefore || exportBusy) {
        return "Select artwork and finish the current edit first.";
      }
      if (width && (project.width !== width || project.height !== height)) {
        return "The Warp canvas is " + project.width + " × " + project.height +
          " px. The selected Palette frame is " + width + " × " + height + " px.";
      }
      exportBusy = true;
      syncPaletteTransferButtons();
      window.warpPaletteRenderError = null;
      (async () => {
        try {
          window.warpPaletteTransferPhase = "rendering";
          const output = plan({ content: file ? "stack" : "active", includeControls: false,
            boundsMode: "original", resolutionId: "native" });
          L.checkSize(output.width, output.height);
          if (file) {
            if (!output.entries.length || output.entries.length > 64 ||
                output.entries.length * output.width * output.height > L.TOTAL_PIXELS) {
              throw new Error("A Palette file can contain up to 64 artwork layers and 96 megapixels of layer canvases.");
            }
            const entries = output.entries.map(({ layer }) =>
              [String(layer.name ?? "").slice(0, 180), Boolean(layer.visible), Math.round(layer.opacity * 100)]);
            const manifest = JSON.stringify([output.width, output.height, entries]);
            if (!await new Promise((resolve) => transfer.beginFile(id, manifest, resolve))) return;
          }
          const chunkSize = 192 * 1024;
          for (const { layer, surface } of output.entries) {
            window.warpPaletteTransferPhase = "rendering";
            const artwork = file ? { ...layer, visible: true, opacity: 1, blend: "normal" } : layer;
            const { composite } = renderOutput({ ...output, entries: [{ layer: artwork, surface }] }, "png");
            window.warpPaletteTransferPhase = "encoding";
            const blob = await canvasBlob(composite, "image/png");
            window.warpPaletteTransferPhase = "transferring";
            for (let offset = 0; offset < blob.size; offset += chunkSize) {
              const end = Math.min(offset + chunkSize, blob.size);
              const bytes = new Uint8Array(await blob.slice(offset, end).arrayBuffer());
              let binary = "";
              for (let index = 0; index < bytes.length; index += 8192) {
                binary += String.fromCharCode(...bytes.subarray(index, index + 8192));
              }
              const accepted = await new Promise((resolve) => transfer.receive(id, btoa(binary), end === blob.size, resolve));
              if (!accepted) return;
            }
          }
        } catch (error) {
          window.warpPaletteRenderError = { id, message: String(error?.message || error || "Could not render the PNG.") };
        } finally {
          exportBusy = false;
          syncPaletteTransferButtons();
          window.warpPaletteTransferPhase = "finished";
        }
      })();
      return "";
    };
  }

  function renderOutput(plan, format) {
    const { entries, width, height, frame, clip, scaleX, scaleY } = plan;
    const composite = L.canvas(width, height);
    const context = composite.getContext("2d");
    const layered = format === "psd";
    const children = [];
    const scratch = L.canvas(1, 1);
    const software = new W.SoftwareRenderer(scratch);
    let gpu;
    let exportedPixels = 0;
    try {
      if (renderer instanceof W.WebRenderer) {
        try {
          gpu = new W.WebRenderer(L.canvas(1, 1), true);
        } catch {
          // The software renderer uses the same coordinates and triangle order.
        }
      }
      for (const { layer, surface } of entries) {
        if (!layered && (!layer.visible || !layer.opacity)) continue;
        const position = {
          left: clip.left + (layer.x - frame.left) * scaleX, top: clip.top + (layer.y - frame.top) * scaleY,
          width: layer.renderWidth * scaleX, height: layer.renderHeight * scaleY,
        };
        const outer = placement(layer, surface, position);
        const x = Math.max(Math.floor(clip.left), Math.floor(outer.left));
        const y = Math.max(Math.floor(clip.top), Math.floor(outer.top));
        const right = Math.min(Math.ceil(clip.right), Math.ceil(outer.right));
        const bottom = Math.min(Math.ceil(clip.bottom), Math.ceil(outer.bottom));
        const rw = right - x;
        const rh = bottom - y;
        if (rw <= 0 || rh <= 0) {
          if (layered) children.push({ name: layer.name, canvas: L.canvas(1, 1), hidden: !layer.visible,
            opacity: layer.opacity, blendMode: layer.blend });
          continue;
        }
        if (layered && (exportedPixels += rw * rh) > L.TOTAL_PIXELS) throw new Error("Layered PSD output exceeds the 96 megapixel layer limit");
        const cropped = layered ? L.canvas(rw, rh) : null;
        const target = layered ? cropped.getContext("2d") : context;
        const targetX = layered ? 0 : x;
        const targetY = layered ? 0 : y;
        target.save();
        target.beginPath();
        target.rect(clip.left - x + targetX, clip.top - y + targetY, clip.right - clip.left, clip.bottom - clip.top);
        target.clip();
        if (!layered) L.blend(target, layer);
        if (surface) {
          const bounds = relativeBounds({ left: x, top: y, right, bottom }, position);
          let rendered;
          if (gpu && layer.width <= gpu.textureLimit && layer.height <= gpu.textureLimit &&
              rw <= gpu.viewportLimit[0] && rh <= gpu.viewportLimit[1]) {
            try {
              gpu.draw(layer.source, surface, bounds, rw, rh);
              rendered = gpu.canvas;
            } catch {
              gpu.release();
              gpu = null;
            }
          }
          if (!rendered) {
            software.draw(layer.source, surface, bounds, rw, rh);
            rendered = scratch;
          }
          target.drawImage(rendered, targetX, targetY);
        } else {
          target.imageSmoothingQuality = "high";
          target.drawImage(layer.source, position.left - x + targetX, position.top - y + targetY, position.width, position.height);
        }
        target.restore();
        if (layered) {
          children.push({ name: layer.name, canvas: cropped, left: x, top: y, hidden: !layer.visible,
            opacity: layer.opacity, blendMode: layer.blend });
          if (layer.visible && layer.opacity) {
            L.blend(context, layer);
            context.drawImage(cropped, x, y);
          }
        }
      }
    } finally {
      gpu?.release();
    }
    if (format === "jpeg") {
      context.globalAlpha = 1;
      context.globalCompositeOperation = "destination-over";
      context.fillStyle = "#fff";
      context.fillRect(0, 0, width, height);
    }
    return { composite, children };
  }

  function showPaletteResult(state, message) {
    const result = $("palette-result");
    result.dataset.state = state;
    result.textContent = message;
    result.hidden = false;
    say(message);
  }

  function paletteMessage(id, command, data, final = false) {
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => resolve({
        state: "error",
        message: final ? "Warp Studio did not get a transfer result. Check the Layers tab in Cell Palette Studio before retrying." :
          "Warp Studio could not stage the PNG. Try sending again or download the PNG from Export.",
      }), final ? 45_000 : 10_000);
      paletteTransfer = {
        id,
        finish(result) {
          clearTimeout(timer);
          resolve(result);
        },
      };
      try {
        window.chrome.webview.postMessage("palette-" + command + ":" + id + (data ? ":" + data : ""));
      } catch (error) {
        clearTimeout(timer);
        reject(error);
      }
    });
  }

  async function sendPalettePng(blob, mode) {
    const id = crypto.randomUUID().replaceAll("-", "");
    let sent = false;
    try {
      let reply = await paletteMessage(id, "start");
      const chunkSize = Number(reply.message);
      if (reply.state === "ready" && (!Number.isSafeInteger(chunkSize) || chunkSize < 1 || chunkSize > 1024 * 1024)) {
        throw new Error("Warp Studio returned an invalid transfer chunk size.");
      }
      for (let offset = 0; reply.state === "ready" && offset < blob.size; offset += chunkSize) {
        const chunk = blob.slice(offset, offset + chunkSize);
        const data = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(reader.result.split(",", 2)[1]);
          reader.onerror = () => reject(reader.error);
          reader.readAsDataURL(chunk);
        });
        reply = await paletteMessage(id, "data", data);
      }
      if (reply.state === "ready") {
        reply = await paletteMessage(id, "send", mode === "image" ? "new" : "", true);
        sent = true;
      }
      showPaletteResult(reply.state, reply.message);
    } finally {
      if (!sent) {
        try { window.chrome.webview.postMessage("palette-cancel:" + id); } catch {}
      }
    }
  }

  async function exportImage(toPalette) {
    const button = $("download");
    if (!doc || exportBusy || (toPalette ? doc.control : button.disabled)) return;
    exportBusy = true;
    button.disabled = true;
    $("send-palette").disabled = $("send-palette-image").disabled = true;
    const format = toPalette ? "png" : $("format").value;
    const encoding = $("encoding").valueAsNumber / 100;
    const content = $("export-content").value;
    const extension = format === "jpeg" ? "jpg" : format;
    const filename = suggestedExportName(content, format);
    const destination = $("export-location").hidden ? null :
      [$("export-folder").value, filename, $("export-name").value, $("export-append").value];
    let exportError;
    try {
      const outputPlan = toPalette ?
        plan({ content: "active", boundsMode: "original", resolutionId: "native" }) : plan();
      const { width, height } = outputPlan;
      L.checkSize(width, height);
      if (toPalette) showPaletteResult("sending", "Preparing the PNG for Cell Palette Studio…");
      const fileHandle = !toPalette && !desktop && !window.warpPaletteHost && window.showSaveFilePicker ?
        await window.showSaveFilePicker({
          suggestedName: filename,
          types: [{ description: format.toUpperCase(), accept: {
            [format === "psd" ? "image/vnd.adobe.photoshop" : "image/" + format]: ["." + extension],
          } }],
        }) : null;
      $("export-size").textContent = "Rendering " + width.toLocaleString() + " × " + height.toLocaleString() + " px…";
      await new Promise((resolve) => setTimeout(resolve, 35));
      const { composite, children } = renderOutput(outputPlan, format);
      const blob = format === "psd" ? L.writePsd(composite, children) : await canvasBlob(composite, "image/" + format, encoding);
      if (toPalette) {
        showPaletteResult("sending", "Sending " + width.toLocaleString() + " × " + height.toLocaleString() + " PNG to Cell Palette Studio…");
        await sendPalettePng(blob, toPalette);
      } else {
        if (fileHandle) {
          const stream = await fileHandle.createWritable();
          await stream.write(blob);
          await stream.close();
        } else if (destination) {
          const url = URL.createObjectURL(blob);
          try {
            const target = JSON.parse(await new Promise((resolve) =>
              window.warpPaletteTransfer.stageExport(url, ...destination, resolve)));
            if (target.error) throw new Error(target.error);
            if (target.canceled) return;
            saveBlob(blob, target.filename, url);
          } finally {
            setTimeout(() => URL.revokeObjectURL(url), 30_000);
          }
        } else {
          saveBlob(blob, filename);
        }
        $("export-dialog").close();
        say((fileHandle ? "Saved " : "Exported ") + width.toLocaleString() + " × " + height.toLocaleString() + " " + format.toUpperCase());
      }
    } catch (error) {
      if (error.name !== "AbortError") exportError = "Export failed. " + error.message;
      if (toPalette) showPaletteResult("error", exportError);
    } finally {
      paletteTransfer = null;
      exportBusy = false;
      if (doc && $("export-dialog").open) exportOptions();
      else button.disabled = $("send-palette").disabled = $("send-palette-image").disabled = false;
      if (exportError && !toPalette) $("export-size").textContent = exportError;
    }
  }
  $("download").onclick = () => exportImage(false);
  if (window.warpPaletteHost) {
    for (const kind of ["layer", "file"]) {
      const button = $("send-" + kind + "-to-palette");
      button.hidden = false;
      button.onclick = () => {
        if (window.warpPaletteTransfer) {
          window.warpPaletteTransfer.sendArtwork(kind, originalArtworkName(kind === "file" ? project.name : doc.name));
        } else {
          say("The Palette connection is still opening. Try again.");
        }
      };
    }
  }
  if (desktop) {
    $("send-palette").hidden = false;
    $("send-palette-image").hidden = false;
    for (const [id, mode] of [["send-palette", "layer"], ["send-palette-image", "image"]]) {
      $(id).onclick = () => exportImage(mode);
    }
  }
  if (desktop) {
    $("desktop-settings").hidden = false;
    $("update-desktop").onclick = () => window.chrome.webview.postMessage("check-for-update");
    $("recent-projects").hidden = false;
    let openingRecent = null;
    const recentStatus = $("recent-projects-status");
    $("project-dialog").addEventListener("close", () => { openingRecent = null; });
    function showRecentProjects(projects) {
      if (!openingRecent) recentStatus.textContent = projects.length ? "" : "Opened and saved projects will appear here.";
      $("recent-projects-list").replaceChildren(...projects.map((project) => {
        const item = document.createElement("li");
        const button = document.createElement("button");
        button.type = "button";
        button.title = project.directory;
        const name = document.createElement("span");
        name.textContent = project.name;
        const directory = document.createElement("span");
        directory.className = "recent-directory";
        directory.textContent = project.directory;
        button.append(name, directory);
        button.onclick = () => {
          if (openingRecent) return;
          if (window.warpStudioHasUnsavedChanges() && !window.confirm("Open this project and discard unsaved changes?")) return;
          openingRecent = project.id;
          recentStatus.textContent = "Opening " + project.name + "…";
          desktop.postMessage("recent-open:" + project.id);
        };
        item.append(button);
        return item;
      }));
    }
    desktop.addEventListener("message", async (event) => {
      const { type, projects, id, message, url, saved } = event.data ?? {};
      if (type === "project-save-result") finishProjectSave(url, saved);
      else if (type === "recent-projects") showRecentProjects(projects);
      else if (type === "recent-error") {
        if (id && id === openingRecent) {
          openingRecent = null;
          recentStatus.textContent = message;
        } else if (!id && !openingRecent) recentStatus.textContent = message;
        say(message);
      } else if (type === "recent-project" && id === openingRecent) {
        try {
          const file = await event.additionalObjects[0].getFile();
          if (openingRecent === id) {
            if (await openFile(file, false, id)) $("project-dialog").close();
            else if (recentStatus.textContent.startsWith("Opening ")) recentStatus.textContent = "";
          }
        } catch (error) {
          recentStatus.textContent = "Could not open the project. " + error.message;
        } finally {
          if (openingRecent === id) openingRecent = null;
        }
      }
    });
    window.chrome.webview.addEventListener("message", (event) => {
      if (typeof event.data !== "string") return;
      if (event.data.startsWith("palette-result:")) {
        const reply = /^palette-result:([a-f0-9]{32}):(ready|success|error):([\s\S]*)$/.exec(event.data);
        if (reply && paletteTransfer?.id === reply[1]) {
          paletteTransfer.finish({ state: reply[2], message: reply[3] });
        }
      } else say(event.data);
    });
  }

  const settingsKey = "warp-studio.preferences.v1";
  const dockLayout = window.WarpDock;
  const layerPanel = $("layer-panel");
  const layerList = $("layer-list");
  const layerListResize = $("layer-list-resize");
  const minLayerListHeight = parseInt(getComputedStyle(layerList).minHeight, 10);
  let layerListDrag;
  const brushFields = ["brush-width", "brush-softness", "brush-smoothing"];
  const eraserFields = ["eraser-width", "eraser-softness", "eraser-smoothing"];
  const controlFields = [...brushFields, ...eraserFields, "brush-cursor", "eraser-cursor"];
  const settingFields = ["show-guides", "show-radius", "quality", "folds", "aspect", "format", "bounds", "encoding",
    "export-content", "export-controls", "brush-color", ...controlFields];
  let preferences = {};

  function syncBrushReadouts() {
    for (const id of [...brushFields, ...eraserFields]) $(id + "-value").textContent = $(id).value + (id.endsWith("-width") ? " px" : "%");
    setCursor();
  }
  for (const id of controlFields) $(id).oninput = syncBrushReadouts;
  window.warpStudioCursorOptions = () => {
    $("project-dialog").close();
    if (!$("cursor-dialog").open) $("cursor-dialog").showModal();
  };
  $("cursor-options").onclick = window.warpStudioCursorOptions;

  function checkedPreferences(values) {
    const result = {};
    for (const id of settingFields) {
      const field = $(id);
      const value = values?.[id];
      if (field.type === "checkbox" && typeof value === "boolean") result[id] = value;
      if (field.type === "color" && typeof value === "string" && /^#[0-9a-f]{6}$/i.test(value)) result[id] = value;
      if (field.type === "range" && Number.isFinite(value) &&
          value >= +(field.min || 0) && value <= +(field.max || 100)) result[id] = value;
      if (field.tagName === "SELECT" && [...field.options].some((option) => option.value === value)) result[id] = value;
    }
    if (typeof values?.grid === "boolean") result.grid = values.grid;
    if (Number.isSafeInteger(values?.layerListHeight) && values.layerListHeight >= minLayerListHeight) {
      result.layerListHeight = values.layerListHeight;
    }
    const layout = dockLayout.checkedLayout(values?.dockLayout);
    if (layout) result.dockLayout = layout;
    return result;
  }

  function savePreferences() {
    try {
      localStorage.setItem(settingsKey, JSON.stringify(preferences));
      return true;
    } catch {
      return false;
    }
  }

  function maxLayerListHeight() {
    return Math.max(minLayerListHeight, Math.floor(parseFloat(getComputedStyle(layerList).maxHeight) || minLayerListHeight));
  }

  function syncLayerListResize() {
    layerPanel.closest(".studio").style.setProperty("--layer-panel-height", layerPanel.offsetHeight + "px");
    layerListResize.setAttribute("aria-valuemin", minLayerListHeight);
    layerListResize.setAttribute("aria-valuemax", maxLayerListHeight());
    const current = layerList.offsetHeight || minLayerListHeight;
    layerListResize.setAttribute("aria-valuenow", current);
    layerListResize.setAttribute("aria-valuetext", current + " pixels");
  }

  function resizeLayerList(height) {
    const nextHeight = W.clamp(Math.round(height), minLayerListHeight, maxLayerListHeight());
    if (nextHeight === layerList.offsetHeight) return false;
    preferences.layerListHeight = nextHeight;
    applyLayerListHeight();
    return true;
  }

  function applyLayerListHeight() {
    if (preferences.layerListHeight === undefined) layerList.style.removeProperty("--layer-list-height");
    else layerList.style.setProperty("--layer-list-height", preferences.layerListHeight + "px");
  }

  function saveLayerListHeight() {
    if (!savePreferences()) say("Browser storage is unavailable. Use Export settings to keep your preferences.");
  }

  layerListResize.onpointerdown = (event) => {
    if (event.button !== 0 || layerListDrag) return;
    layerListResize.setPointerCapture(event.pointerId);
    layerListDrag = { id: event.pointerId, startY: event.clientY, height: layerList.offsetHeight, previous: preferences.layerListHeight };
  };
  layerListResize.onpointermove = (event) => {
    if (layerListDrag?.id !== event.pointerId) return;
    resizeLayerList(layerListDrag.height + event.clientY - layerListDrag.startY);
  };
  layerListResize.onlostpointercapture = (event) => {
    if (layerListDrag?.id !== event.pointerId) return;
    if (preferences.layerListHeight !== layerListDrag.previous) saveLayerListHeight();
    layerListDrag = null;
  };
  function cancelLayerListResize(pointerId) {
    if (layerListDrag?.id !== pointerId) return;
    if (layerListDrag.previous === undefined) delete preferences.layerListHeight;
    else preferences.layerListHeight = layerListDrag.previous;
    applyLayerListHeight();
    layerListDrag = null;
    if (layerListResize.hasPointerCapture(pointerId)) layerListResize.releasePointerCapture(pointerId);
  }
  layerListResize.onpointercancel = (event) => cancelLayerListResize(event.pointerId);
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !layerListDrag) return;
    event.preventDefault();
    event.stopPropagation();
    cancelLayerListResize(layerListDrag.id);
  }, true);
  layerListResize.onkeydown = (event) => {
    if (event.ctrlKey || event.altKey || event.metaKey) return;
    const targets = {
      ArrowDown: layerList.offsetHeight + 24, ArrowUp: layerList.offsetHeight - 24,
      Home: minLayerListHeight, End: maxLayerListHeight(),
    };
    if (!Object.hasOwn(targets, event.key)) return;
    event.preventDefault();
    event.stopPropagation();
    if (resizeLayerList(targets[event.key])) saveLayerListHeight();
  };
  const layerListObserver = new ResizeObserver(syncLayerListResize);
  layerListObserver.observe(layerList);
  layerListObserver.observe(layerPanel);
  window.addEventListener("resize", syncLayerListResize);

  function applyPreferences() {
    dockLayout.applyLayout(preferences.dockLayout);
    applyLayerListHeight();
    for (const id of settingFields) applySetting(id);
    showGrid = preferences.grid ?? true;
    showRadius = $("show-radius").checked;
    quality = $("quality").checked;
    showFolds = $("folds").checked;
    pressed("grid-toggle", showGrid);
    syncBrushReadouts();
    if (doc) changed();
  }

  function applySetting(id) {
    const field = $(id);
    if (field.type === "checkbox") field.checked = preferences[id] ?? field.defaultChecked;
    else if (field.tagName === "SELECT") {
      const option = [...field.options].find((item) => item.defaultSelected) ?? field.options[0];
      field.value = preferences[id] ?? option.value;
    } else field.value = preferences[id] ?? field.defaultValue;
  }

  try { preferences = checkedPreferences(JSON.parse(localStorage.getItem(settingsKey))); } catch {}
  applyPreferences();
  window.addEventListener("storage", (event) => {
    if (event.key !== settingsKey) return;
    let next;
    try { next = checkedPreferences(JSON.parse(event.newValue)); } catch { return; }
    for (const id of [...controlFields, "brush-color"]) {
      if (next[id] === undefined) delete preferences[id];
      else preferences[id] = next[id];
      applySetting(id);
    }
    syncBrushReadouts();
  });
  dockLayout.onChange((layout, message) => {
    preferences.dockLayout = layout;
    if (!savePreferences()) say("Browser storage is unavailable. Use Export settings to keep your workspace layout.");
    else if (message) say(message);
  });
  $("reset-workspace").onclick = () => {
    delete preferences.dockLayout;
    delete preferences.layerListHeight;
    dockLayout.applyLayout();
    applyLayerListHeight();
    $("project-dialog").close();
    say(savePreferences() ? "Reset workspace layout" : "Reset workspace layout for this session");
  };

  for (const id of settingFields) {
    const field = $(id);
    field.addEventListener("change", () => {
      preferences[id] = field.type === "checkbox" ? field.checked :
        field.type === "range" ? field.valueAsNumber : field.value;
      if (!savePreferences()) say("Browser storage is unavailable. Use Export settings to keep your preferences.");
    });
  }
  $("grid-toggle").addEventListener("click", () => {
    preferences.grid = showGrid;
    if (!savePreferences()) say("Browser storage is unavailable. Use Export settings to keep your preferences.");
  });
  $("export-settings").onclick = () => {
    const data = { type: "warp-studio-settings", schema: 1, preferences };
    saveBlob(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }), "Warp-Studio-settings.json");
    $("project-dialog").close();
  };
  const settingsFile = $("settings-file");
  $("import-settings").onclick = () => settingsFile.click();
  settingsFile.onchange = async () => {
    const file = settingsFile.files[0];
    settingsFile.value = "";
    if (!file) return;
    try {
      if (file.size > 64_000) throw new Error("The settings file is too large");
      const data = JSON.parse(await file.text());
      if (data?.type !== "warp-studio-settings" || data.schema !== 1 ||
          !data.preferences || typeof data.preferences !== "object" || Array.isArray(data.preferences)) {
        throw new Error("Choose a Warp Studio settings file");
      }
      preferences = checkedPreferences(data.preferences);
      applyPreferences();
      say(savePreferences() ? "Imported and saved settings" : "Imported settings for this session");
    } catch (error) {
      say("Could not import settings. " + error.message);
    }
    $("project-dialog").close();
  };

  startRenderer();
  syncControls(true);
  loadSample();
})();

