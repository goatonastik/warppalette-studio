(() => {
  "use strict";

  const VERSION = "1.9.11";
  const MAX_PINS = 32;
  const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
  const mix = (a, b, t) => a + (b - a) * t;
  const count = (value) => clamp(Math.round(Number(value) || 5), 2, 24);

  function node(x, y, pin = false) {
    return {
      x, y, dx: 0, dy: 0, strength: 100, influence: pin ? 100 : 28,
      radius: pin ? 25 : 40, spread: 100, angle: 0, falloff: "smooth", locked: false, holdX: 0, holdY: 0, baseX: 0, baseY: 0,
    };
  }

  function grid(cols, rows) {
    return Array.from({ length: cols * rows }, (_, index) =>
      node((index % cols) / (cols - 1), Math.floor(index / cols) / (rows - 1))
    );
  }

  function create(cols = 5, rows = 5) {
    return { cols, rows, nodes: grid(cols, rows), pins: [], interpolation: "smooth", edges: false, amount: 100 };
  }

  function atEdge(point) {
    return point.x === 0 || point.x === 1 || point.y === 0 || point.y === 1;
  }

  function anchored(state, point, pin = false) {
    return !pin && state.edges && atEdge(point);
  }

  function cubic(a, b, c, d, t) {
    const ab = (c - a) * 0.5;
    const cd = (d - b) * 0.5;
    const value = ((2 * (b - c) + ab + cd) * t + 3 * (c - b) - 2 * ab - cd) * t * t + ab * t + b;
    return clamp(value, Math.min(b, c), Math.max(b, c));
  }

  function sampleGrid(values, cols, rows, x, y, smooth) {
    const gx = clamp(x, 0, 1) * (cols - 1);
    const gy = clamp(y, 0, 1) * (rows - 1);
    const ix = Math.min(Math.floor(gx), cols - 2);
    const iy = Math.min(Math.floor(gy), rows - 2);
    const tx = gx - ix;
    const ty = gy - iy;
    const top = iy * cols + ix;
    if (!smooth) {
      return mix(mix(values[top], values[top + 1], tx), mix(values[top + cols], values[top + cols + 1], tx), ty);
    }
    const left = Math.max(0, ix - 1);
    const right = Math.min(cols - 1, ix + 2);
    const row = (index) => {
      const base = clamp(index, 0, rows - 1) * cols;
      return cubic(values[base + left], values[base + ix], values[base + ix + 1], values[base + right], tx);
    };
    return cubic(row(iy - 1), row(iy), row(iy + 1), row(iy + 2), ty);
  }

  function weight(distance, falloff) {
    const t = Math.max(0, 1 - distance);
    if (falloff === "linear") return t;
    if (falloff === "sharp") return t * t * t;
    return t * t * (3 - 2 * t);
  }

  function hasWarp(state) {
    return state.amount !== 0 && [...state.nodes, ...state.pins].some((p) =>
      (p.strength && (p.dx || p.dy)) || p.baseX || p.baseY || (p.locked && (p.holdX || p.holdY)));
  }

  function field(state, width, height) {
    const shorter = Math.min(width, height);
    const aspectX = width / shorter;
    const aspectY = height / shorter;
    const { nodes, pins, cols, rows } = state;
    const smooth = state.interpolation === "smooth";
    const movableGrid = nodes.filter((point) => !anchored(state, point));
    const sources = [...movableGrid, ...pins].filter((point) => point.strength && (point.dx || point.dy));
    const activePins = pins.filter((point) => point.strength && (point.dx || point.dy));
    const pinSet = new Set(activePins);
    const directions = new Map(sources.map((point) => {
      const radians = point.angle * Math.PI / 180;
      return [point, [Math.cos(radians), Math.sin(radians), 100 / point.spread]];
    }));
    const xs = new Float64Array(nodes.length);
    const ys = new Float64Array(nodes.length);
    const pinXs = new Float64Array(nodes.length);
    const pinYs = new Float64Array(nodes.length);

    const influence = (point, x, y) => {
      const xx = (point.x - x) * aspectX;
      const yy = (point.y - y) * aspectY;
      const radius = point.radius / 100;
      const [cosine, sine, inverseSpread] = directions.get(point);
      const along = xx * cosine + yy * sine;
      const across = (yy * cosine - xx * sine) * inverseSpread;
      const squared = along * along + across * across;
      return squared >= radius * radius ? 0 : weight(Math.sqrt(squared) / radius, point.falloff) * point.strength / 100;
    };

    nodes.forEach((point, index) => {
      const fixed = anchored(state, point);
      if (!fixed) {
        xs[index] = point.locked ? point.holdX : point.baseX + point.dx * point.strength / 100;
        ys[index] = point.locked ? point.holdY : point.baseY + point.dy * point.strength / 100;
      }
      for (const source of sources) {
        if (source === point) continue;
        const isPin = pinSet.has(source);
        if ((!source.influence || point.locked || fixed) && !isPin) continue;
        const amount = influence(source, point.x, point.y);
        if (isPin) {
          pinXs[index] += source.dx * amount;
          pinYs[index] += source.dy * amount;
        }
        if (!point.locked && !fixed && source.influence) {
          xs[index] += source.dx * amount * source.influence / 100;
          ys[index] += source.dy * amount * source.influence / 100;
        }
      }
    });

    function position(x, y) {
      let dx = sampleGrid(xs, cols, rows, x, y, smooth);
      let dy = sampleGrid(ys, cols, rows, x, y, smooth);
      if (activePins.length && !(state.edges && (x === 0 || x === 1 || y === 0 || y === 1))) {
        for (const point of activePins) {
          const amount = influence(point, x, y);
          dx += point.dx * amount;
          dy += point.dy * amount;
        }
        dx -= sampleGrid(pinXs, cols, rows, x, y, smooth);
        dy -= sampleGrid(pinYs, cols, rows, x, y, smooth);
        // Ease the free-pin residual to zero at anchored borders.
        if (state.edges) {
          const edge = Math.min(x * (cols - 1), (1 - x) * (cols - 1), y * (rows - 1), (1 - y) * (rows - 1), 1);
          dx = mix(sampleGrid(xs, cols, rows, x, y, smooth), dx, edge);
          dy = mix(sampleGrid(ys, cols, rows, x, y, smooth), dy, edge);
        }
      }
      return [x + dx, y + dy];
    }

    return position;
  }

  function remesh(state, cols, rows, width, height) {
    const old = state.nodes;
    const params = ["strength", "influence", "radius", "spread"];
    const values = Object.fromEntries(params.map((key) => [key, old.map((point) => point[key])]));
    const next = grid(cols, rows);
    for (const point of next) {
      const nearest = old[Math.round(point.y * (state.rows - 1)) * state.cols + Math.round(point.x * (state.cols - 1))];
      if (Math.abs(point.x - nearest.x) + Math.abs(point.y - nearest.y) < 1e-8) {
        Object.assign(point, nearest);
        continue;
      }
      for (const key of params) {
        point[key] = sampleGrid(values[key], state.cols, state.rows, point.x, point.y, false);
      }
      point.falloff = nearest.falloff;
      point.angle = nearest.angle;
    }
    const resized = { ...state, cols, rows, nodes: next };
    const before = field({ ...state, pins: [] }, width, height);
    const after = field({ ...resized, pins: [] }, width, height);
    // Carry the inherited shape without turning resampled nodes into new influence sources.
    for (const point of next) {
      if (point.locked || anchored(resized, point)) continue;
      const [oldX, oldY] = before(point.x, point.y);
      const [newX, newY] = after(point.x, point.y);
      point.baseX += oldX - newX;
      point.baseY += oldY - newY;
    }
    return resized;
  }

  function axis(points, knots, target, coordinate, aspect) {
    const steps = Math.max(1, Math.ceil(target / (knots - 1)));
    const size = steps * (knots - 1);
    const stops = Array.from({ length: size + 1 }, (_, index) => index / size);
    for (const point of points) {
      stops.push(point[coordinate]);
      const angle = point.angle * Math.PI / 180;
      const cosine = Math.cos(angle);
      const sine = Math.sin(angle);
      const spread = point.spread / 100;
      const primary = coordinate === "x" ? cosine : sine;
      const perpendicular = coordinate === "x" ? sine : cosine;
      const radius = point.radius / (100 * aspect);
      const span = radius * Math.hypot(primary, perpendicular * spread);
      const minor = radius * Math.min(1, spread);
      const spans = span > 2 * minor ? [span, minor] : [span];
      for (const extent of spans) if (extent * size < 6) {
        for (const edge of [-1, -0.5, 0.5, 1]) stops.push(clamp(point[coordinate] + extent * edge, 0, 1));
      }
    }
    stops.sort((a, b) => a - b);
    return stops.filter((value, i) => i === 0 || value - stops[i - 1] > 1e-9);
  }

  function crossedOutline(vertices, cols, rows) {
    const outline = [];
    for (let col = 0; col < cols; col++) outline.push(col * 4);
    for (let row = 1; row < rows; row++) outline.push((row * cols + cols - 1) * 4);
    for (let col = cols - 2; col >= 0; col--) outline.push(((rows - 1) * cols + col) * 4);
    for (let row = rows - 2; row > 0; row--) outline.push(row * cols * 4);
    const segments = outline.map((index, i) => {
      const next = outline[(i + 1) % outline.length];
      const x = vertices[index];
      const y = vertices[index + 1];
      const right = vertices[next];
      const bottom = vertices[next + 1];
      return { x, y, right, bottom, minX: Math.min(x, right), maxX: Math.max(x, right),
        minY: Math.min(y, bottom), maxY: Math.max(y, bottom) };
    });
    const side = (segment, x, y) => (segment.right - segment.x) * (y - segment.y) -
      (segment.bottom - segment.y) * (x - segment.x);
    for (let i = 0; i < segments.length; i++) {
      const a = segments[i];
      const end = i === 0 ? segments.length - 1 : segments.length;
      for (let j = i + 2; j < end; j++) {
        const b = segments[j];
        if (a.maxX < b.minX || b.maxX < a.minX || a.maxY < b.minY || b.maxY < a.minY) continue;
        if (side(a, b.x, b.y) * side(a, b.right, b.bottom) < 0 &&
            side(b, a.x, a.y) * side(b, a.right, a.bottom) < 0) return true;
      }
    }
    return false;
  }

  function tessellate(state, width, height, target, original = false) {
    const amount = state.amount / 100;
    const displaced = original ? null : field(state, width, height);
    const position = displaced ? (x, y) => {
      const [px, py] = displaced(x, y);
      return [mix(x, px, amount), mix(y, py, amount)];
    } : (x, y) => [x, y];
    const aspectX = width / Math.min(width, height);
    const aspectY = height / Math.min(width, height);
    const pins = original ? [] : state.pins.filter((point) => point.strength && (point.dx || point.dy));
    const us = axis(pins, state.cols, target, "x", aspectX);
    const vs = axis(pins, state.rows, target, "y", aspectY);
    const vertices = new Float32Array(us.length * vs.length * 4);
    const indices = new Uint32Array((us.length - 1) * (vs.length - 1) * 6);
    const bounds = { left: Infinity, top: Infinity, right: -Infinity, bottom: -Infinity };
    let offset = 0;
    let element = 0;
    for (let row = 0; row < vs.length; row++) {
      for (let col = 0; col < us.length; col++) {
        const u = us[col];
        const v = vs[row];
        const [x, y] = position(u, v);
        vertices[offset++] = x;
        vertices[offset++] = y;
        vertices[offset++] = u;
        vertices[offset++] = v;
        bounds.left = Math.min(bounds.left, x);
        bounds.top = Math.min(bounds.top, y);
        bounds.right = Math.max(bounds.right, x);
        bounds.bottom = Math.max(bounds.bottom, y);
        if (col && row) {
          const d = row * us.length + col;
          const a = d - us.length - 1;
          indices[element++] = a;
          indices[element++] = a + 1;
          indices[element++] = d;
          indices[element++] = a;
          indices[element++] = d;
          indices[element++] = d - 1;
        }
      }
    }
    const folds = [];
    if (!original) for (let i = 0; i < indices.length; i += 3) {
      const a = indices[i] * 4;
      const b = indices[i + 1] * 4;
      const c = indices[i + 2] * 4;
      const determinant = (vertices[b] - vertices[a]) * (vertices[c + 1] - vertices[a + 1]) -
        (vertices[b + 1] - vertices[a + 1]) * (vertices[c] - vertices[a]);
      if (determinant <= 0) folds.push(a, b, c);
    }
    const overlap = folds.length > 0 || (!original && crossedOutline(vertices, us.length, vs.length));
    return { vertices, indices, bounds, position, us, vs, folds, overlap };
  }

  function inverse(mesh, x, y) {
    const { vertices, indices } = mesh;
    for (let i = indices.length - 3; i >= 0; i -= 3) {
      const a = indices[i] * 4;
      const b = indices[i + 1] * 4;
      const c = indices[i + 2] * 4;
      const bx = vertices[b] - vertices[a];
      const by = vertices[b + 1] - vertices[a + 1];
      const cx = vertices[c] - vertices[a];
      const cy = vertices[c + 1] - vertices[a + 1];
      const ax = x - vertices[a];
      const ay = y - vertices[a + 1];
      const determinant = bx * cy - by * cx;
      if (Math.abs(determinant) < 1e-12) continue;
      const u = (ax * cy - ay * cx) / determinant;
      const v = (bx * ay - by * ax) / determinant;
      if (u < -1e-7 || v < -1e-7 || u + v > 1 + 1e-7) continue;
      return [
        clamp(vertices[a + 2] * (1 - u - v) + vertices[b + 2] * u + vertices[c + 2] * v, 0, 1),
        clamp(vertices[a + 3] * (1 - u - v) + vertices[b + 3] * u + vertices[c + 3] * v, 0, 1),
      ];
    }
    return null;
  }

  function shader(gl, type, source) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
    return shader;
  }

  class WebRenderer {
    constructor(canvas, highQuality = false) {
      this.canvas = canvas;
      const gl = canvas.getContext("webgl2", {
        alpha: true, antialias: false, preserveDrawingBuffer: true, failIfMajorPerformanceCaveat: true,
      });
      if (!gl) throw new Error("WebGL 2 unavailable");
      this.gl = gl;
      this.textureLimit = gl.getParameter(gl.MAX_TEXTURE_SIZE);
      this.viewportLimit = gl.getParameter(gl.MAX_VIEWPORT_DIMS);
      const vertex = shader(gl, gl.VERTEX_SHADER, `#version 300 es
        in vec4 point;
        uniform vec4 bounds;
        out vec2 uv;
        void main() {
          vec2 p = (point.xy - bounds.xy) / bounds.zw;
          gl_Position = vec4(p.x * 2.0 - 1.0, 1.0 - p.y * 2.0, 0, 1);
          uv = point.zw;
        }`);
      const fragment = shader(gl, gl.FRAGMENT_SHADER, `#version 300 es
        precision highp float;
        uniform sampler2D source;
        uniform bool highQuality;
        in vec2 uv;
        out vec4 color;
        vec4 weights(float t) {
          float a = t * t;
          float b = a * t;
          return vec4(-0.5*t + a - 0.5*b, 1.0 - 2.5*a + 1.5*b,
            0.5*t + 2.0*a - 1.5*b, -0.5*a + 0.5*b);
        }
        void main() {
          ivec2 size = textureSize(source, 0);
          vec2 p = uv * vec2(size) - 0.5;
          vec2 gradX = dFdx(uv);
          vec2 gradY = dFdy(uv);
          float footprint = max(length(gradX * vec2(size)), length(gradY * vec2(size)));
          if (!highQuality || footprint > 1.0) {
            color = textureGrad(source, uv, gradX, gradY);
            return;
          }
          vec4 wx = weights(fract(p.x));
          vec4 wy = weights(fract(p.y));
          ivec2 origin = ivec2(floor(p)) - 1;
          vec4 value = vec4(0);
          for (int y = 0; y < 4; ++y) {
            for (int x = 0; x < 4; ++x) {
              ivec2 at = clamp(origin + ivec2(x, y), ivec2(0), size - 1);
              value += texelFetch(source, at, 0) * wx[x] * wy[y];
            }
          }
          float alpha = clamp(value.a, 0.0, 1.0);
          color = vec4(clamp(value.rgb, 0.0, alpha), alpha);
        }`);
      this.program = gl.createProgram();
      gl.attachShader(this.program, vertex);
      gl.attachShader(this.program, fragment);
      gl.linkProgram(this.program);
      if (!gl.getProgramParameter(this.program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(this.program));
      gl.deleteShader(vertex);
      gl.deleteShader(fragment);
      gl.useProgram(this.program);
      gl.uniform1i(gl.getUniformLocation(this.program, "highQuality"), highQuality ? 1 : 0);
      this.bounds = gl.getUniformLocation(this.program, "bounds");
      this.vertices = gl.createBuffer();
      this.indices = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, this.vertices);
      const point = gl.getAttribLocation(this.program, "point");
      gl.vertexAttribPointer(point, 4, gl.FLOAT, false, 0, 0);
      gl.enableVertexAttribArray(point);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, this.indices);
      this.texture = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, this.texture);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      const anisotropic = gl.getExtension("EXT_texture_filter_anisotropic");
      if (anisotropic) {
        gl.texParameterf(gl.TEXTURE_2D, anisotropic.TEXTURE_MAX_ANISOTROPY_EXT,
          Math.min(8, gl.getParameter(anisotropic.MAX_TEXTURE_MAX_ANISOTROPY_EXT)));
      }
    }

    draw(source, mesh, bounds, width, height) {
      const gl = this.gl;
      if (gl.isContextLost() || width > this.viewportLimit[0] || height > this.viewportLimit[1] ||
          source.width > this.textureLimit || source.height > this.textureLimit) {
        throw new Error("Image or output exceeds WebGL limits");
      }
      if (source !== this.source) {
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
        gl.generateMipmap(gl.TEXTURE_2D);
        if (gl.getError() !== gl.NO_ERROR) throw new Error("Could not upload the image texture");
        this.source = source;
      }
      resizeCanvas(this.canvas, width, height);
      if (gl.drawingBufferWidth !== width || gl.drawingBufferHeight !== height) throw new Error("Could not allocate WebGL drawing buffer");
      gl.viewport(0, 0, width, height);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.uniform4f(this.bounds, bounds.left, bounds.top, bounds.right - bounds.left, bounds.bottom - bounds.top);
      gl.bufferData(gl.ARRAY_BUFFER, mesh.vertices, gl.DYNAMIC_DRAW);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, mesh.indices, gl.DYNAMIC_DRAW);
      gl.drawElements(gl.TRIANGLES, mesh.indices.length, gl.UNSIGNED_INT, 0);
      if (gl.getError() !== gl.NO_ERROR) throw new Error("WebGL render failed");
    }

    release() {
      this.gl.getExtension("WEBGL_lose_context")?.loseContext();
    }
  }

  function resizeCanvas(canvas, width, height) {
    if (canvas.width !== width) canvas.width = width;
    if (canvas.height !== height) canvas.height = height;
  }

  class SoftwareRenderer {
    constructor(canvas) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
    }

    level(index) {
      while (this.levels.length <= index) {
        const previous = this.levels.at(-1);
        if (previous.width === 1 && previous.height === 1) return previous;
        const width = Math.max(1, Math.ceil(previous.width / 2));
        const height = Math.max(1, Math.ceil(previous.height / 2));
        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext("2d");
        ctx.imageSmoothingQuality = "high";
        ctx.drawImage(previous.canvas, 0, 0, width, height);
        this.levels.push({ width, height, canvas, pixels: ctx.getImageData(0, 0, width, height).data });
      }
      return this.levels[index];
    }

    draw(source, mesh, bounds, width, height) {
      resizeCanvas(this.canvas, width, height);
      if (source !== this.source) {
        this.levels = [{ width: source.width, height: source.height, canvas: source,
          pixels: source.getContext("2d").getImageData(0, 0, source.width, source.height).data }];
        this.source = source;
      }
      const frame = this.ctx.createImageData(width, height);
      const data = frame.data;
      const { vertices, indices } = mesh;
      const scaleX = width / (bounds.right - bounds.left);
      const scaleY = height / (bounds.bottom - bounds.top);
      const coords = new Float64Array(vertices.length / 2);
      for (let i = 0; i < vertices.length; i += 4) {
        coords[i / 2] = (vertices[i] - bounds.left) * scaleX;
        coords[i / 2 + 1] = (vertices[i + 1] - bounds.top) * scaleY;
      }
      for (let i = 0; i < indices.length; i += 3) {
        const a = indices[i] * 2;
        const b = indices[i + 1] * 2;
        const c = indices[i + 2] * 2;
        const ax = coords[a];
        const ay = coords[a + 1];
        const bx = coords[b] - ax;
        const by = coords[b + 1] - ay;
        const cx = coords[c] - ax;
        const cy = coords[c + 1] - ay;
        const det = bx * cy - by * cx;
        if (Math.abs(det) < 1e-8) continue;
        const minX = Math.max(0, Math.ceil(Math.min(ax, coords[b], coords[c]) - 0.5));
        const maxX = Math.min(width - 1, Math.floor(Math.max(ax, coords[b], coords[c]) - 0.5));
        const minY = Math.max(0, Math.ceil(Math.min(ay, coords[b + 1], coords[c + 1]) - 0.5));
        const maxY = Math.min(height - 1, Math.floor(Math.max(ay, coords[b + 1], coords[c + 1]) - 0.5));
        const au = vertices[a * 2 + 2];
        const av = vertices[a * 2 + 3];
        const bu = vertices[b * 2 + 2] - au;
        const bv = vertices[b * 2 + 3] - av;
        const cu = vertices[c * 2 + 2] - au;
        const cv = vertices[c * 2 + 3] - av;
        // The inverse triangle derivatives estimate the source footprint of a destination pixel.
        const duDx = (bu * cy - cu * by) * source.width / det;
        const duDy = (cu * bx - bu * cx) * source.width / det;
        const dvDx = (bv * cy - cv * by) * source.height / det;
        const dvDy = (cv * bx - bv * cx) * source.height / det;
        const footprint = Math.max(1, Math.hypot(duDx, dvDx), Math.hypot(duDy, dvDy));
        const maxLevel = Math.ceil(Math.log2(Math.max(source.width, source.height)));
        const { width: sw, height: sh, pixels } = this.level(Math.min(maxLevel, Math.floor(Math.log2(footprint))));
        for (let y = minY; y <= maxY; y++) {
          const yy = y + 0.5 - ay;
          for (let x = minX; x <= maxX; x++) {
            const xx = x + 0.5 - ax;
            const s = (xx * cy - yy * cx) / det;
            const t = (bx * yy - by * xx) / det;
            if (s < -1e-8 || t < -1e-8 || s + t > 1 + 1e-8) continue;
            const u = clamp((au + bu * s + cu * t) * sw - 0.5, 0, sw - 1);
            const v = clamp((av + bv * s + cv * t) * sh - 0.5, 0, sh - 1);
            const u0 = Math.floor(u);
            const v0 = Math.floor(v);
            const fu = u - u0;
            const fv = v - v0;
            const p = (v0 * sw + u0) * 4;
            const q = p + (u0 < sw - 1 ? 4 : 0);
            const r = p + (v0 < sh - 1 ? sw * 4 : 0);
            const k = r + q - p;
            const pa = pixels[p + 3] * (1 - fu) * (1 - fv);
            const qa = pixels[q + 3] * fu * (1 - fv);
            const ra = pixels[r + 3] * (1 - fu) * fv;
            const ka = pixels[k + 3] * fu * fv;
            const alpha = pa + qa + ra + ka;
            const out = (y * width + x) * 4;
            for (let channel = 0; channel < 3; channel++) {
              data[out + channel] = alpha ? (pixels[p + channel] * pa + pixels[q + channel] * qa +
                pixels[r + channel] * ra + pixels[k + channel] * ka) / alpha : 0;
            }
            data[out + 3] = alpha;
          }
        }
      }
      this.ctx.putImageData(frame, 0, 0);
    }
  }

  window.Warp = { VERSION, MAX_PINS, clamp, count, node, create, anchored, field, hasWarp, remesh, tessellate, inverse, WebRenderer, SoftwareRenderer, resizeCanvas };
})();
