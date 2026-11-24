function warpPaletteExportFrame(token) {
    var stage = "check the active timeline";
    try {
        if (typeof token !== "string" || !/^[0-9a-f]{32}$/.test(token)) {
            return "error\nInvalid frame request.";
        }
        var active = app.project && app.project.activeSequence;
        if (!active) {
            return "error\nOpen a sequence and position its playhead first.";
        }
        var local = $.getenv("LOCALAPPDATA");
        if (!local) {
            return "error\nThe Windows app data folder is unavailable.";
        }
        stage = "locate the transfer folder";
        var job = new Folder(local + "/WarpPalette Premiere/Inbox/" + token);
        if (!job.exists) {
            return "error\nThe frame transfer folder is missing.";
        }
        stage = "open Premiere's frame exporter";
        app.enableQE();
        var sequence = qe.project.getActiveSequence();
        if (!sequence || !sequence.CTI) {
            return "error\nSelect the timeline sequence before sending a frame.";
        }
        var timecode = sequence.CTI.timecode;
        var response = "ok\n" + encodeURIComponent(active.name) + "\n" + encodeURIComponent(timecode);
        stage = "export the frame at " + timecode;
        var output = new File(job.fullName + "/frame");
        try {
            sequence.exportFramePNG(timecode, output.fsName);
        } catch (firstError) {
            sequence.exportFramePNG(timecode, new File(job.fullName + "/frame.png").fsName);
        }
        return response;
    } catch (error) {
        return "error\nPremiere could not " + stage + ". " + error.toString();
    }
}
