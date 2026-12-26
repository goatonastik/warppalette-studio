(() => {
  "use strict";

  const MAX_LAYERS = 64;
  const TOTAL_PIXELS = 96_000_000;
  const MAX_PIXELS = 48_000_000;
  const MAX_SIDE = 16_384;
  const blendModes = new Map([
    ["normal", "source-over"], ["multiply", "multiply"], ["screen", "screen"], ["overlay", "overlay"],
    ["darken", "darken"], ["lighten", "lighten"], ["color dodge", "color-dodge"], ["color burn", "color-burn"],
    ["hard light", "hard-light"], ["soft light", "soft-light"], ["difference", "difference"], ["exclusion", "exclusion"],
    ["hue", "hue"], ["saturation", "saturation"], ["color", "color"], ["luminosity", "luminosity"],
  ]);

  function checkSize(width, height) {
    if (!Number.isInteger(width) || !Number.isInteger(height) || width < 1 || height < 1 ||
        width > MAX_SIDE || height > MAX_SIDE || width * height > MAX_PIXELS) {
      throw new Error("Each image and output must fit within 48 megapixels and 16,384 px per side");
    }
  }

  function canvas(width, height) {
    const result = document.createElement("canvas");
    result.width = width;
    result.height = height;
    return result;
  }

  function layerId() {
    return Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("");
  }

  function duplicateLayer(item) {
    return { ...item, id: layerId(), name: item.name.slice(0, 235) + " copy",
      locked: false, mesh: structuredClone(item.mesh) };
  }

  function layer(source, name, settings = {}) {
    const { width, height } = source;
    const ratio = Math.min(1, 1800 / Math.max(width, height));
    const small = ratio === 1 ? source : canvas(Math.max(1, Math.round(width * ratio)), Math.max(1, Math.round(height * ratio)));
    if (small !== source) {
      const ctx = small.getContext("2d");
      ctx.imageSmoothingQuality = "high";
      ctx.drawImage(source, 0, 0, small.width, small.height);
    }
    return { id: layerId(), source, small, width, height, name, x: 0, y: 0, rotation: 0, renderWidth: width, renderHeight: height,
      opacity: 1, visible: true, locked: false, blend: "normal", mesh: Warp.create(), ...settings };
  }

  function checkStack(items) {
    if (items.length > MAX_LAYERS || items.reduce((sum, item) => sum + item.width * item.height, 0) > TOTAL_PIXELS) {
      throw new Error("A project can contain up to 64 layers and 96 megapixels of source images");
    }
  }

  function rasterMask(source, sourceLayer) {
    const mask = sourceLayer.mask;
    if (!mask || mask.disabled) return;
    const stored = agPsd.getLayerMaskCanvas(sourceLayer);
    if (!stored) return;
    const maskFrame = canvas(source.width, source.height);
    const ctx = maskFrame.getContext("2d");
    const outside = mask.defaultColor || 0;
    ctx.fillStyle = "rgb(" + outside + " " + outside + " " + outside + ")";
    ctx.fillRect(0, 0, source.width, source.height);
    const offsetX = (mask.left || 0) - sourceLayer.left;
    const offsetY = (mask.top || 0) - sourceLayer.top;
    ctx.drawImage(stored, offsetX, offsetY);
    const pixels = ctx.getImageData(0, 0, source.width, source.height);
    const density = mask.userMaskDensity ?? 1;
    for (let i = 0; i < pixels.data.length; i += 4) {
      pixels.data[i + 3] = 255 - (255 - pixels.data[i]) * density;
    }
    ctx.putImageData(pixels, 0, 0);
    const target = source.getContext("2d");
    target.save();
    target.globalCompositeOperation = "destination-in";
    target.drawImage(maskFrame, 0, 0);
    target.restore();
  }

  function readPsd(buffer, stack = []) {
    if (buffer.byteLength > 500_000_000) throw new Error("The PSD exceeds the 500 MB file limit");
    const header = new DataView(buffer);
    if (buffer.byteLength < 26 || header.getUint32(0) !== 0x38425053) throw new Error("This is not a PSD file");
    if (header.getUint16(4) !== 1) throw new Error("Open a PSD document. PSB large documents are unsupported.");
    checkSize(header.getUint32(18), header.getUint32(14));
    if (header.getUint16(22) !== 8 || ![1, 3].includes(header.getUint16(24))) {
      throw new Error("Convert the PSD to 8-bit RGB or grayscale before opening it");
    }
    const psd = agPsd.readPsd(buffer, { useRawData: true, skipCompositeImageData: true, skipThumbnail: true });
    const entries = [];
    let approximate = false;
    let visited = 0;
    function visit(items, prefix = "", shown = true, opacity = 1) {
      for (const item of items || []) {
        if (++visited > 512) throw new Error("This PSD has too many layer records");
        const name = item.name || "Layer";
        const visible = shown && !item.hidden;
        const alpha = opacity * (item.opacity ?? 1);
        if (item.children) {
          approximate ||= Boolean(item.mask || item.vectorMask || item.effects || (item.opacity ?? 1) !== 1 ||
            (item.blendMode && !["normal", "pass through"].includes(item.blendMode)));
          visit(item.children, prefix + name + " / ", visible, alpha);
          continue;
        }
        const width = item.right - item.left;
        const height = item.bottom - item.top;
        approximate ||= Boolean(item.effects || item.adjustment || item.clipping || item.vectorMask || item.realMask ||
          (item.blendMode && !blendModes.has(item.blendMode)) || item.mask?.userMaskFeather);
        if (!width || !height) continue;
        checkSize(width, height);
        if (item.mask && !item.mask.disabled) {
          const maskWidth = item.mask.right - item.mask.left;
          const maskHeight = item.mask.bottom - item.mask.top;
          if (maskWidth && maskHeight) checkSize(maskWidth, maskHeight);
        }
        entries.push({ item, width, height, name: (prefix + name).slice(0, 240), visible, opacity: alpha });
      }
    }
    visit(psd.children);
    checkStack([...stack, ...entries]);

    const layers = [];
    for (const { item, name, visible, opacity } of entries) {
      const source = agPsd.getLayerCanvas(item);
      if (source) rasterMask(source, item);
      delete item.rawData;
      if (!source) continue;
      layers.push(layer(source, name, { x: item.left, y: item.top, visible, opacity,
        blend: blendModes.has(item.blendMode) ? item.blendMode : "normal" }));
    }
    if (!layers.length) {
      checkStack([...stack, { width: psd.width, height: psd.height }]);
      const flat = agPsd.readPsd(buffer, { skipLayerImageData: true, skipThumbnail: true }).canvas;
      if (!flat) throw new Error("The PSD contains no usable image layers");
      layers.push(layer(flat, "Composite"));
      approximate = true;
    }
    return { width: psd.width, height: psd.height, layers, approximate };
  }

  function blend(ctx, item) {
    ctx.globalAlpha = item.opacity;
    ctx.globalCompositeOperation = blendModes.get(item.blend) || "source-over";
  }

  function writePsd(composite, children) {
    const bytes = agPsd.writePsdUint8Array({ width: composite.width, height: composite.height, canvas: composite, children },
      { noBackground: true });
    return new Blob([bytes], { type: "image/vnd.adobe.photoshop" });
  }

  window.WarpLayers = { MAX_LAYERS, TOTAL_PIXELS, canvas, checkSize, checkStack, layer, duplicateLayer, blend, blendModes, readPsd, writePsd };
})();

