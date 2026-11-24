(() => {
  "use strict";

  const studio = document.querySelector(".studio");
  const docks = new Map([...studio.querySelectorAll("[data-dock]")].map((dock) => [dock.dataset.dock, dock]));
  const panels = new Map([...studio.querySelectorAll("[data-panel]")].map((panel) => [panel.dataset.panel, panel]));
  const dialog = document.getElementById("dock-dialog");
  const defaultLayout = { right: [[...panels.keys()]], left: [], top: [], bottom: [], collapsed: [] };
  const isColumn = (side) => side === "left" || side === "right";
  const groupPanels = (group) => [...group.querySelectorAll(":scope > [data-panel]")];
  let moving = null;
  let marker = null;
  let menuPanel = null;
  let saveLayout;

  function checkedLayout(input) {
    if (!input || typeof input !== "object") return null;
    const seen = new Set();
    const layout = {};
    for (const side of docks.keys()) {
      if (!Array.isArray(input[side]) || input[side].length > 32) return null;
      const groups = input[side].some(Array.isArray) ? input[side] : [input[side]];
      layout[side] = groups.filter(Array.isArray).map((ids) => ids.filter((id) => {
        if (!panels.has(id) || seen.has(id)) return false;
        seen.add(id);
        return true;
      })).filter((ids) => ids.length);
    }
    const missing = [...panels.keys()].filter((id) => !seen.has(id));
    if (missing.length) {
      if (!layout.right.length) layout.right.push([]);
      layout.right[0].push(...missing);
    }
    layout.collapsed = [...panels.keys()].filter((id) => Array.isArray(input.collapsed) && input.collapsed.includes(id));
    return layout;
  }

  function setCollapsed(panel, collapsed) {
    const button = panel.querySelector(".dock-toggle");
    const title = panel.querySelector("h2").textContent;
    panel.querySelector(".dock-body").hidden = collapsed;
    button.setAttribute("aria-expanded", String(!collapsed));
    button.setAttribute("aria-label", (collapsed ? "Expand " : "Collapse ") + title);
  }

  function updateDocks() {
    for (const dock of docks.values()) {
      for (const group of [...dock.children]) if (!groupPanels(group).length) group.remove();
      dock.style.setProperty("--dock-groups", dock.childElementCount);
      dock.hidden = !dock.childElementCount;
    }
  }

  function makeGroup(side, prepend = false) {
    const group = document.createElement("div");
    group.className = "dock-group";
    const target = document.createElement("span");
    target.className = "dock-group-target";
    target.textContent = isColumn(side) ? "Add to column" : "Add to row";
    group.append(target);
    const dock = docks.get(side);
    if (prepend) dock.prepend(group);
    else dock.append(group);
    return group;
  }

  function applyLayout(input) {
    const layout = checkedLayout(input) ?? defaultLayout;
    for (const [side, dock] of docks) {
      dock.replaceChildren();
      for (const ids of layout[side]) {
        const group = makeGroup(side);
        for (const id of ids) group.append(panels.get(id));
      }
    }
    for (const [id, panel] of panels) setCollapsed(panel, layout.collapsed.includes(id));
    updateDocks();
    for (const dock of docks.values()) dock.scrollTop = dock.scrollLeft = 0;
  }

  function save(message) {
    const layout = Object.fromEntries([...docks].map(([side, dock]) => [
      side, [...dock.children].map((group) => groupPanels(group).map((panel) => panel.dataset.panel)),
    ]));
    layout.collapsed = [...panels].filter(([, panel]) => panel.querySelector(".dock-body").hidden).map(([id]) => id);
    saveLayout(layout, message);
  }

  function samePosition(panel, dock, before) {
    return panel === before || (panel.parentElement === dock && panel.nextElementSibling === before);
  }

  function move(panel, group, before) {
    if (samePosition(panel, group, before)) return;
    group.insertBefore(panel, before);
    const side = group.parentElement.dataset.dock;
    updateDocks();
    const grip = panel.querySelector(".dock-grip");
    grip.focus({ preventScroll: true });
    grip.scrollIntoView({ block: "nearest", inline: "nearest" });
    save("Moved " + panel.querySelector("h2").textContent + " in the " + side + " dock");
  }

  function clearMarker() {
    if (marker) marker.element.classList.remove(marker.style);
    marker = null;
  }

  function dropTarget(x, y) {
    const hit = document.elementFromPoint(x, y);
    const edge = hit?.closest("[data-dock-edge]");
    if (edge) return { side: edge.dataset.dockEdge, before: null, element: edge, style: "dock-edge-active" };
    const group = hit?.closest(".dock-group");
    if (!group) return null;
    const label = hit.closest(".dock-group-target");
    if (label) return { group, before: null, element: label, style: "dock-edge-active" };
    const panel = hit.closest("[data-panel]") ?? groupPanels(group).at(-1);
    if (!panel) return null;
    const bounds = panel.getBoundingClientRect();
    const horizontal = !isColumn(group.parentElement.dataset.dock);
    const before = horizontal ? x < bounds.left + bounds.width / 2 : y < bounds.top + bounds.height / 2;
    return {
      group, before: before ? panel : panel.nextElementSibling, element: panel,
      style: before ? "dock-drop-before" : "dock-drop-after",
    };
  }

  function endMove(event, accept) {
    if (moving?.id !== event.pointerId) return;
    const { panel, grip, started } = moving;
    const target = accept && started ? dropTarget(event.clientX, event.clientY) : null;
    moving = null;
    clearMarker();
    studio.classList.remove("docking");
    if (!started) return;
    grip.dataset.dragged = "true";
    if (target) {
      const group = target.group ?? makeGroup(target.side, target.side === "top" || target.side === "left");
      move(panel, group, target.before);
    }
  }

  for (const panel of panels.values()) {
    const grip = panel.querySelector(".dock-grip");
    panel.querySelector(".dock-toggle").onclick = () => {
      setCollapsed(panel, !panel.querySelector(".dock-body").hidden);
      save();
    };
    grip.onpointerdown = (event) => {
      if (moving || event.button !== 0) return;
      delete grip.dataset.dragged;
      grip.setPointerCapture(event.pointerId);
      moving = { id: event.pointerId, grip, panel, x: event.clientX, y: event.clientY, started: false };
    };
    grip.onpointermove = (event) => {
      if (moving?.id !== event.pointerId) return;
      if (Math.hypot(event.clientX - moving.x, event.clientY - moving.y) >= 6) moving.started = true;
      if (!moving.started) return;
      studio.classList.add("docking");
      clearMarker();
      marker = dropTarget(event.clientX, event.clientY);
      if (marker && (!marker.group || !samePosition(panel, marker.group, marker.before))) marker.element.classList.add(marker.style);
    };
    grip.onpointerup = (event) => endMove(event, true);
    grip.onlostpointercapture = (event) => endMove(event, false);
    grip.onclick = (event) => {
      if (event.detail && grip.dataset.dragged) {
        delete grip.dataset.dragged;
        return;
      }
      menuPanel = panel;
      dialog.returnValue = "cancel";
      document.getElementById("dock-dialog-title").textContent = "Move " + panel.querySelector("h2").textContent;
      const group = panel.parentElement;
      const siblings = groupPanels(group);
      const index = siblings.indexOf(panel);
      const horizontal = !isColumn(group.parentElement.dataset.dock);
      for (const [value, label, sibling] of [
        ["earlier", horizontal ? "Move left" : "Move up", siblings[index - 1]],
        ["later", horizontal ? "Move right" : "Move down", siblings[index + 1]],
      ]) {
        const button = dialog.querySelector('[value="' + value + '"]');
        button.textContent = label;
        button.disabled = !sibling;
      }
      dialog.showModal();
    };
  }

  dialog.onclose = () => {
    const side = dialog.returnValue;
    if (docks.has(side)) move(menuPanel, makeGroup(side, side === "top" || side === "left"), null);
    else if (side === "earlier" && menuPanel.previousElementSibling?.matches("[data-panel]")) {
      move(menuPanel, menuPanel.parentElement, menuPanel.previousElementSibling);
    }
    else if (side === "later" && menuPanel.nextElementSibling) {
      move(menuPanel, menuPanel.parentElement, menuPanel.nextElementSibling.nextElementSibling);
    }
    menuPanel = null;
  };

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !moving) return;
    event.preventDefault();
    event.stopPropagation();
    const { id: pointerId, grip } = moving;
    endMove({ pointerId }, false);
    if (grip.hasPointerCapture(pointerId)) grip.releasePointerCapture(pointerId);
  }, true);

  window.WarpDock = {
    checkedLayout, applyLayout,
    onChange(callback) { saveLayout = callback; },
  };
})();
