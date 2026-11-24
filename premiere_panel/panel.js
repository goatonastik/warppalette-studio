(() => {
  "use strict";

  const button = document.getElementById("send");
  const status = document.getElementById("status");
  const fallback = document.getElementById("fallback");
  const sendPng = document.getElementById("send-png");
  const fs = window.cep_node.require("fs");
  const path = window.cep_node.require("path");
  const crypto = window.cep_node.require("crypto");
  const Buffer = window.cep_node.Buffer;
  const local = window.cep_node.process.env.LOCALAPPDATA;
  const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  function requestFrame(token) {
    return new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(new Error("Premiere took too long to export the frame.")), 45000);
      window.__adobe_cep__.evalScript("warpPaletteExportFrame(" + JSON.stringify(token) + ")", (response) => {
        clearTimeout(timeout);
        const parts = String(response).split("\n");
        if (parts[0] !== "ok") {
          reject(new Error(parts.slice(1).join("\n") || "Premiere could not run the frame exporter."));
          return;
        }
        try {
          resolve({ sequence: decodeURIComponent(parts[1]), timecode: decodeURIComponent(parts[2]) });
        } catch (error) {
          reject(error);
        }
      });
    });
  }

  async function findFrame(job) {
    const end = Date.now() + 6000;
    const target = path.join(job, "frame.png");
    while (Date.now() < end) {
      for (const name of ["frame.png", "frame", "frame.png.png"]) {
        const file = path.join(job, name);
        try {
          const handle = await fs.promises.open(file, "r");
          try {
            const size = (await handle.stat()).size;
            const trailer = Buffer.alloc(12);
            if (size < 20) continue;
            const read = await handle.read(trailer, 0, 12, size - 12);
            if (read.bytesRead !== 12 || trailer.toString("ascii", 4, 8) !== "IEND") continue;
          } finally {
            await handle.close();
          }
          if (file !== target) await fs.promises.rename(file, target);
          return;
        } catch (error) {
          if (!["ENOENT", "EBUSY", "EPERM", "EACCES"].includes(error.code)) throw error;
        }
      }
      await delay(100);
    }
    throw new Error("Premiere did not produce a complete PNG. Check that the playhead is over a frame.");
  }

  async function clean(job) {
    for (const name of ["frame", "frame.png", "frame.png.png", "request.tmp", "request.json", "result.tmp", "result.json"]) {
      try { await fs.promises.unlink(path.join(job, name)); } catch {}
    }
    for (let attempt = 0; attempt < 5; attempt++) {
      try {
        await fs.promises.rmdir(job);
        return;
      } catch (error) {
        if (error.code !== "ENOTEMPTY" && error.code !== "EBUSY") return;
        await delay(100);
      }
    }
  }

  async function pruneAcknowledgments(inbox) {
    for (const entry of await fs.promises.readdir(inbox, { withFileTypes: true })) {
      if (!entry.isDirectory() || !/^[0-9a-f]{32}$/.test(entry.name)) continue;
      const job = path.join(inbox, entry.name);
      try {
        const result = await fs.promises.stat(path.join(job, "result.json"));
        if (Date.now() - result.mtimeMs > 60 * 1000) await clean(job);
      } catch {}
    }
  }

  async function send(source) {
    if (!local) {
      status.textContent = "The Windows app data folder is unavailable.";
      return;
    }
    button.disabled = true;
    sendPng.disabled = true;
    status.textContent = source ? "Preparing the saved PNG…" : "Exporting the frame…";
    const token = crypto.randomBytes(16).toString("hex");
    const inbox = path.join(local, "WarpPalette Premiere", "Inbox");
    const job = path.join(inbox, token);
    let queued = false;
    try {
      await fs.promises.mkdir(inbox, { recursive: true });
      await pruneAcknowledgments(inbox);
      await fs.promises.mkdir(job);
      let sequence, timecode;
      if (source) {
        const file = await fs.promises.stat(source);
        if (!file.isFile() || file.size > 480000000) throw new Error("Choose a PNG under 480 MB.");
        await fs.promises.copyFile(source, path.join(job, "frame.png"));
        sequence = path.basename(source, path.extname(source));
        timecode = "";
      } else {
        try {
          ({ sequence, timecode } = await requestFrame(token));
          await findFrame(job);
        } catch (error) {
          fallback.hidden = false;
          throw error;
        }
        fallback.hidden = true;
      }
      const name = sequence.replace(/[<>:"/\\|?*\x00-\x1f]/g, "_").slice(0, 70).trim() || "Premiere";
      const frame = timecode.replace(/[^0-9]+/g, "-").replace(/^-|-$/g, "");
      await fs.promises.writeFile(path.join(job, "request.tmp"), JSON.stringify({ name: frame ? name + " " + frame : name }), "utf8");
      await fs.promises.rename(path.join(job, "request.tmp"), path.join(job, "request.json"));
      queued = true;
      status.textContent = "Waiting for WarpPalette…";
      const deadline = Date.now() + 6500;
      do {
        try {
          const result = JSON.parse(await fs.promises.readFile(path.join(job, "result.json"), "utf8"));
          status.textContent = result.ok ? "Frame opened in WarpPalette." : result.message;
          await clean(job);
          return;
        } catch (error) {
          if (error.code !== "ENOENT") throw error;
        }
        await delay(250);
      } while (Date.now() < deadline);
      status.textContent = "Frame queued. Open WarpPalette or answer its project prompt to receive it.";
    } catch (error) {
      status.textContent = error.message;
      if (!queued) await clean(job);
    } finally {
      button.disabled = false;
      sendPng.disabled = false;
    }
  }

  button.addEventListener("click", () => send());
  sendPng.addEventListener("click", () => {
    const result = window.cep.fs.showOpenDialogEx(false, false, "Select the PNG exported from Premiere", "", ["png"], "PNG images", "Send");
    if (result.err) status.textContent = "Premiere could not open the file picker (" + result.err + ").";
    else if (result.data && result.data.length) return send(result.data[0]);
  });
})();
