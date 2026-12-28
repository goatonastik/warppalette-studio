(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const canvas = (w, h) => WarpLayers.canvas(w, h);
  const hints = {
    blank: "Start with a transparent layer and draw with the control brush.",
    edge: "Thin white edges trace contrast and transparency changes.",
    silhouette: "Fill the alpha mask. For opaque artwork, remove similar colors connected to the corners.",
    outline: "Trace the silhouette without interior details. Use a cutout for the cleanest contour.",
    lineart: "Extract dark strokes on transparency. Increase detail to keep lighter marks.",
    depth: "Estimated relative depth. Near areas are lighter. Flat artwork may need manual corrections.",
    normal: "Approximate surface direction from estimated depth. Increase detail for stronger relief.",
  };

  let runningDepth = Promise.resolve();
  function depthMap(source) {
    const bridge = window.warpPaletteTransfer;
    if (!bridge?.estimateDepth) throw Error("Depth requires the WarpPalette desktop app.");
    const scale = Math.min(1, 784 / Math.max(source.width, source.height));
    const small = canvas(Math.max(1, Math.round(source.width * scale)), Math.max(1, Math.round(source.height * scale)));
    const ctx = small.getContext("2d");
    ctx.fillStyle = "#808080";
    ctx.fillRect(0, 0, small.width, small.height);
    ctx.drawImage(source, 0, 0, small.width, small.height);
    const token = crypto.randomUUID();
    return new Promise((resolve, reject) => {
      const finish = (key, data, error) => {
        if (key !== token) return;
        clearTimeout(timeout);
        bridge.depthReady.disconnect(finish);
        if (error) return reject(Error(error));
        const image = new Image();
        image.src = "data:image/png;base64," + data;
        image.decode().then(() => resolve(image), reject);
      };
      const timeout = setTimeout(() => finish(token, "", "Depth estimation timed out."), 60000);
      bridge.depthReady.connect(finish);
      bridge.estimateDepth(token, small.toDataURL().split(",")[1]);
    });
  }

  function silhouette(pixels, w, h, detail) {
    const mask = new Uint8Array(w * h);
    let opaque = true;
    for (let i = 0; i < mask.length; i++) {
      mask[i] = pixels[4 * i + 3];
      if (mask[i] < 250) opaque = false;
    }
    if (!opaque) {
      const gamma = 2 ** ((50 - detail) / 25);
      for (let i = 0; i < mask.length; i++) {
        if (mask[i] && mask[i] < 255) mask[i] = Math.round(255 * (mask[i] / 255) ** gamma);
      }
      return mask;
    }
    // Flood from each corner, comparing with its original color to avoid gradient drift.
    const queue = new Int32Array(mask.length);
    const tolerance = 4 + (100 - detail) * .9;
    for (const origin of [0, w - 1, w * (h - 1), mask.length - 1]) {
      let end = 0;
      const push = i => {
        if (!mask[i]) return;
        for (let c = 0; c < 3; c++) {
          if (Math.abs(pixels[i * 4 + c] - pixels[origin * 4 + c]) > tolerance) return;
        }
        mask[i] = 0;
        queue[end++] = i;
      };
      push(origin);
      for (let k = 0; k < end; k++) {
        const i = queue[k];
        if (i % w) push(i - 1);
        if (i % w < w - 1) push(i + 1);
        if (i >= w) push(i - w);
        if (i + w < mask.length) push(i + w);
      }
    }
    return mask;
  }

  function generate(kind, source, depth, detail, invert) {
    const { width: w, height: h } = source;
    const result = canvas(w, h);
    const ctx = result.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(source, 0, 0);
    const image = ctx.getImageData(0, 0, w, h), px = image.data;
    let aux, mask;
    if (kind === "edge") {
      const edges = WarpGuides.prepare({ source, renderWidth: w, renderHeight: h,
        guideStyle: "fine", guideColor: "white" }, 0, source, 12 + (100 - detail) * 1.5);
      aux = edges.getContext("2d").getImageData(0, 0, w, h).data;
      mask = new Uint8Array(w * h);
      for (let i = 0; i < mask.length; i++) mask[i] = px[i * 4 + 3];
    } else if (kind === "silhouette" || kind === "outline") {
      mask = silhouette(px, w, h, detail);
    } else {
      if (kind === "lineart") {
        // Extend the outer pixels through the blur radius to avoid an artificial frame.
        const radius = Math.max(1.5, Math.min(w, h) / 170);
        const pad = Math.ceil(4 * radius);
        const padded = canvas(w + 2 * pad, h + 2 * pad);
        const brush = padded.getContext("2d");
        for (const [sx, sw, x, width] of [[0, 1, 0, pad], [0, w, pad, w], [w - 1, 1, w + pad, pad]]) {
          for (const [sy, sh, y, height] of [[0, 1, 0, pad], [0, h, pad, h], [h - 1, 1, h + pad, pad]]) {
            brush.drawImage(source, sx, sy, sw, sh, x, y, width, height);
          }
        }
        ctx.fillStyle = "white";
        ctx.fillRect(0, 0, w, h);
        ctx.filter = "blur(" + radius + "px)";
        ctx.drawImage(padded, -pad, -pad);
        ctx.filter = "none";
      } else {
        ctx.drawImage(depth, 0, 0, w, h);
      }
      aux = ctx.getImageData(0, 0, w, h).data;
    }
    if (kind === "depth") {
      // Transparent padding can otherwise consume most of the depth range.
      let low = 255, high = 0;
      for (let j = 0; j < px.length; j += 4) {
        if (px[j + 3] < 128) continue;
        low = Math.min(low, aux[j]);
        high = Math.max(high, aux[j]);
      }
      if (high - low > 8) {
        for (let j = 0; j < px.length; j += 4) aux[j] = (aux[j] - low) * 255 / (high - low);
      }
    }
    const luma = (p, j) => p[j] * .213 + p[j + 1] * .715 + p[j + 2] * .072;
    let visible = false;
    for (let i = 0; i < w * h; i++) {
      const j = i * 4, left = i % w ? i - 1 : i, right = i % w < w - 1 ? i + 1 : i;
      const up = i >= w ? i - w : i, down = i + w < w * h ? i + w : i;
      let alpha = px[j + 3], value = 255;
      if (kind === "normal") {
        const strength = (.2 + detail * .036) * Math.max(w, h) / 10000;
        const x = (aux[left * 4] - aux[right * 4]) * strength;
        const y = (aux[down * 4] - aux[up * 4]) * strength;
        const scale = 127.5 / Math.hypot(x, y, 1);
        px[j] = 127.5 + x * scale;
        px[j + 1] = 127.5 + y * scale;
        px[j + 2] = 127.5 + scale;
      } else {
        if (kind === "depth") value = aux[j];
        if (kind === "silhouette") alpha = mask[i];
        if (kind === "outline" || kind === "edge") {
          const inner = Math.min(mask[left], mask[right], mask[up], mask[down]);
          alpha = Math.max(kind === "edge" ? aux[j + 3] : 0, mask[i] - inner);
        }
        if (kind === "lineart") {
          value = 0;
          const contrast = luma(aux, j) - luma(px, j);
          alpha *= Math.max(0, Math.min(1, (contrast - (100 - detail) * .24) / 42));
        }
        px[j] = px[j + 1] = px[j + 2] = invert ? 255 - value : value;
        px[j + 3] = alpha;
      }
      if (px[j + 3]) visible = true;
    }
    if (!visible) throw Error("No marks found. Try another source or adjust Detail.");
    ctx.putImageData(image, 0, 0);
    return result;
  }

  function open(layers, active, render, create) {
    const dialog = $("control-dialog"), source = $("control-source"), sample = $("control-sample");
    const apply = $("control-create"), message = $("control-message"), detail = $("control-detail");
    const invert = $("control-invert"), buttons = [...$("control-kinds").children];
    source.replaceChildren(new Option("Visible artwork", ""));
    for (const layer of [...layers].reverse()) source.add(new Option(layer.name, layer.id));
    source.value = active.control ? "" : active.id;
    let kind, title, input, depth, output, timer, generation = 0;

    function status(text) {
      message.textContent = text;
      message.hidden = !text;
      sample.hidden = Boolean(text);
    }

    function refresh() {
      const ticket = ++generation;
      clearTimeout(timer);
      const blank = kind === "blank", model = kind === "depth" || kind === "normal";
      $("control-preview").classList.toggle("light", !blank && !model && (kind === "lineart") !== invert.checked);
      source.disabled = blank;
      $("control-detail-row").hidden = blank || kind === "depth";
      $("control-invert-row").hidden = blank || kind === "normal";
      $("control-help").textContent = hints[kind];
      apply.disabled = !blank;
      output = null;
      if (blank) return status("Transparent canvas");
      status(model ? "Estimating depth locally…" : "Rendering…");
      timer = setTimeout(async () => {
        try {
          input ??= render(source.value);
          if (model && !depth) {
            // Only enqueue the latest source after an in-flight estimate has finished.
            await runningDepth;
            if (ticket !== generation) return;
            const pending = depthMap(input);
            depth = pending;
            runningDepth = pending.then(() => {}, () => {
              if (depth === pending) depth = null;
            });
          }
          const map = model ? await depth : null;
          if (ticket !== generation) return;
          output = generate(kind, input, map, detail.valueAsNumber, invert.checked);
          const scale = Math.min(1, 900 / Math.max(output.width, output.height));
          sample.width = Math.max(1, Math.round(output.width * scale));
          sample.height = Math.max(1, Math.round(output.height * scale));
          sample.getContext("2d").drawImage(output, 0, 0, sample.width, sample.height);
          status("");
          apply.disabled = false;
        } catch (error) {
          if (ticket !== generation) return;
          if (model) depth = null;
          status(error.message);
        }
      }, 75);
    }
    function select(button) {
      kind = button.dataset.kind;
      title = button.textContent;
      detail.value = 50;
      invert.checked = false;
      for (const item of buttons) item.setAttribute("aria-pressed", String(item === button));
      refresh();
    }
    for (const button of buttons) button.onclick = () => select(button);
    source.onchange = () => { input = depth = null; refresh(); };
    detail.oninput = invert.onchange = refresh;
    apply.onclick = () => {
      try {
        if (create(output, title)) dialog.close();
      } catch (error) {
        status(error.message);
      }
    };
    $("control-close").onclick = $("control-cancel").onclick = () => dialog.close();
    dialog.onclose = () => {
      generation++;
      clearTimeout(timer);
      input = depth = output = null;
    };
    select(buttons[0]);
    dialog.showModal();
    apply.focus();
  }

  window.WarpControls = { open };
})();
