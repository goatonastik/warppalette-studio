(() => {
  "use strict";

  class BrushStroke {
    constructor(source, { width, softness, smoothing, color, erase = false }, point) {
      this.canvas = WarpLayers.canvas(source.width, source.height);
      this.context = this.canvas.getContext("2d");
      this.context.drawImage(source, 0, 0);
      if (erase) {
        this.context.globalCompositeOperation = "destination-out";
        color = "#000000";
      }
      this.radius = width / 2;
      this.spacing = Math.max(0.5, width * 0.16);
      this.remaining = this.spacing;
      this.response = 1 / (1 + smoothing * 0.09);
      this.filtered = this.last = point;

      this.stamp = WarpLayers.canvas(Math.ceil(width) + 4, Math.ceil(width) + 4);
      const ctx = this.stamp.getContext("2d");
      const center = this.stamp.width / 2;
      ctx.fillStyle = color;
      if (softness) {
        const gradient = ctx.createRadialGradient(center, center, this.radius * (1 - softness / 100),
          center, center, this.radius);
        gradient.addColorStop(0, color);
        gradient.addColorStop(1, color + "00");
        ctx.fillStyle = gradient;
      }
      ctx.beginPath();
      ctx.arc(center, center, this.radius, 0, 2 * Math.PI);
      ctx.fill();
      this.dab(point[0], point[1]);
    }

    dab(x, y) {
      const half = this.stamp.width / 2;
      this.context.drawImage(this.stamp, x - half, y - half);
    }

    trace(point) {
      const [x, y] = this.last;
      const dx = point[0] - x, dy = point[1] - y;
      const length = Math.hypot(dx, dy);
      if (!length) return;
      for (; this.remaining <= length; this.remaining += this.spacing) {
        const fraction = this.remaining / length;
        this.dab(x + dx * fraction, y + dy * fraction);
      }
      this.remaining -= length;
      this.last = point;
    }

    move(point) {
      this.filtered = this.filtered.map((coordinate, axis) => coordinate + (point[axis] - coordinate) * this.response);
      this.trace(this.filtered);
    }

    finish(point) {
      if (this.response === 1) this.trace(point);
    }
  }
  window.WarpBrush = BrushStroke;
})();
