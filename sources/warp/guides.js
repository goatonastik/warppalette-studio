(() => {
  "use strict";
  const colors = { cyan: [0, 235, 255], magenta: [255, 62, 182], white: [255, 255, 255] };
  const cache = new WeakMap();

  function prepare(layer, index, project, threshold) {
    const style = layer.guideStyle;
    const color = layer.guideColor || (index === 0 ? "cyan" : "magenta");
    const projectScale = Math.min(1, 2560 / Math.max(project.width, project.height),
      Math.sqrt(4_000_000 / (project.width * project.height)));
    const scale = Math.min(projectScale, 2560 / Math.max(layer.renderWidth, layer.renderHeight),
      Math.sqrt(4_000_000 / (layer.renderWidth * layer.renderHeight)));
    const width = Math.max(1, Math.round(layer.renderWidth * scale));
    const height = Math.max(1, Math.round(layer.renderHeight * scale));
    const key = [style, color, width, height, threshold].join("/");
    const cached = cache.get(layer.source);
    if (cached?.key === key) return cached.canvas;
    const canvas = WarpLayers.canvas(width, height);
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(layer.source, 0, 0, width, height);
    const image = ctx.getImageData(0, 0, width, height);
    const pixels = image.data;
    const count = width * height;
    const intensity = new Float32Array(count);
    for (let i = 0; i < count; i++) {
      const j = i * 4;
      const luma = pixels[j] * 0.2126 + pixels[j + 1] * 0.7152 + pixels[j + 2] * 0.0722;
      intensity[i] = (luma - 128) * (pixels[j + 3] / 255) + 128;
    }

    // Separable binomial smoothing before taking Sobel derivatives.
    const blurred = new Float32Array(count);
    const passes = style === "broad" ? 4 : 1;
    for (let pass = 0; pass < passes; pass++) {
      for (let y = 0; y < height; y++) {
        for (let x = 0; x < width; x++) {
          const i = y * width + x;
          blurred[i] = (intensity[x ? i - 1 : i] + 2 * intensity[i] + intensity[x + 1 < width ? i + 1 : i]) / 4;
        }
      }
      for (let i = 0; i < count; i++) {
        intensity[i] = (blurred[i >= width ? i - width : i] + 2 * blurred[i] + blurred[i < count - width ? i + width : i]) / 4;
      }
    }
    const magnitude = blurred;
    magnitude.fill(0);
    const direction = new Uint8Array(count);
    for (let y = 1; y < height - 1; y++) {
      for (let x = 1; x < width - 1; x++) {
        const i = y * width + x;
        const a = i - width, b = i + width;
        const gx = intensity[a + 1] - intensity[a - 1] + 2 * (intensity[i + 1] - intensity[i - 1]) + intensity[b + 1] - intensity[b - 1];
        const gy = intensity[b - 1] - intensity[a - 1] + 2 * (intensity[b] - intensity[a]) + intensity[b + 1] - intensity[a + 1];
        magnitude[i] = Math.hypot(gx, gy);
        direction[i] = Math.abs(gy) <= 0.4142 * Math.abs(gx) ? 0 : Math.abs(gx) <= 0.4142 * Math.abs(gy) ? 2 : gx * gy > 0 ? 1 : 3;
      }
    }
    const axes = [1, width + 1, width, width - 1];
    const high = threshold ?? (style === "broad" ? 75 : 42);
    const edge = new Uint8Array(count);
    const stack = new Int32Array(count);
    let size = 0;
    for (let i = width + 1; i < count - width - 1; i++) {
      const value = magnitude[i], step = axes[direction[i]];
      if (value < high * 0.4 || value <= magnitude[i - step] || value < magnitude[i + step]) continue;
      edge[i] = value >= high ? 2 : 1;
      if (edge[i] === 2) stack[size++] = i;
    }
    // Keep weak ridges only when connected to a strong edge.
    const neighbors = [-width - 1, -width, -width + 1, -1, 1, width - 1, width, width + 1];
    while (size) {
      const i = stack[--size];
      for (const delta of neighbors) {
        const j = i + delta;
        if (edge[j] === 1) { edge[j] = 2; stack[size++] = j; }
      }
    }
    const [r,g,b] = colors[color];
    for (let i = 0; i < count; i++) {
      const j = i * 4;
      pixels[j] = r; pixels[j + 1] = g; pixels[j + 2] = b;
      pixels[j + 3] = edge[i] === 2 ? 255 : 0;
    }
    ctx.putImageData(image, 0, 0);
    cache.set(layer.source, { key, canvas });
    return canvas;
  }
  window.WarpGuides = { prepare, colors };
})();
